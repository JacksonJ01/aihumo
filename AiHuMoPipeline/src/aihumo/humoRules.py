"""Experimental, review-only HuMoAI rules over versioned AIHuMo landmarks.

All windows use source seconds. No labels, identities or learned predictions enter
the rules. Thresholds are hypotheses and require independent validation.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.signal import find_peaks, savgol_filter

from .annotation_suggestions import _proposal
from .geometry import vectorized_angles
from .movementMatch import compareMovements
from .storage import save_json_atomic

RuleMethod = "HuMoAI rules v1"
JointTargets = {
    "left_elbow": (11, 13, 15), "right_elbow": (12, 14, 16),
    "left_shoulder": (13, 11, 23), "right_shoulder": (14, 12, 24),
    "left_hip": (11, 23, 25), "right_hip": (12, 24, 26),
    "left_knee": (23, 25, 27), "right_knee": (24, 26, 28),
}
WindowDurations = (2.0, 3.0, 5.0, 6.0)
MaxGap = 0.2
MinQuality = 0.55
RuleTargets = {
    "Squat": ("left_knee", "right_knee"),
    "Curl": ("left_elbow", "right_elbow"),
    "Extension": ("left_elbow", "right_elbow"),
    "Pushup": ("left_elbow", "right_elbow"),
    "Jack": ("left_shoulder", "right_shoulder"),
}


def sampleTrace(t, values, quality, points=32):
    """Resample one continuous trace. Refuse gaps and low visibility."""
    t = np.asarray(t, dtype=float)
    q = np.asarray(values, dtype=float)
    visibility = np.asarray(quality, dtype=float)
    if t.ndim != 1 or q.ndim != 2 or len(t) < 4 or q.shape[0] != len(t) or visibility.shape != q.shape:
        return None
    if (not np.isfinite(t).all() or not np.isfinite(q).all()
            or not np.isfinite(visibility).all() or np.min(visibility) < MinQuality
            or np.any(np.diff(t) <= 0) or np.any(np.diff(t) > MaxGap)):
        return None
    grid = np.linspace(t[0], t[-1], points)
    signal = np.column_stack([np.interp(grid, t, col) for col in q.T])
    signal = savgol_filter(signal, 7, 2, axis=0)
    dt = np.diff(grid)[:, None]
    velocity = np.diff(signal, axis=0) / dt
    acceleration = np.diff(velocity, axis=0) / dt[:-1]
    return dict(signal=signal, velocity=velocity, acceleration=acceleration,
                travel=np.abs(np.diff(signal, axis=0)).sum(axis=0),
                signed=signal[-1] - signal[0], ranges=np.ptp(signal, axis=0),
                coverage=float(np.min(visibility)))


def evaluateWindow(t, joints, quality, tilt, stance):
    """Return competing explicit rule evidence and an optional unambiguous label."""
    evidence = {}
    traces = {}
    for name, pair in RuleTargets.items():
        traces[name] = sampleTrace(t, np.column_stack([joints[x] for x in pair]),
                                  np.column_stack([quality[x] for x in pair]))
    for name, trace in traces.items():
        if trace is None:
            evidence[name] = dict(passed=False, reason="missing or low-quality joints")
            continue
        s, ranges = trace["signal"], trace["ranges"]
        side = int(np.argmax(ranges))
        y = s[:, side]
        amplitude = float(ranges[side])
        changes = np.diff(y)
        bothDirections = (np.maximum(changes, 0).sum() >= 0.7 * amplitude
                          and np.maximum(-changes, 0).sum() >= 0.7 * amplitude)
        returned = abs(float(trace["signed"][side])) <= max(18.0, amplitude * 0.45) or bothDirections
        travel = float(trace["travel"][side]) >= 1.25 * amplitude
        checks = dict(excursion=amplitude >= 25, returnToStart=returned, travel=travel)
        if name == "Squat":
            hips = sampleTrace(t, np.column_stack([joints["left_hip"], joints["right_hip"]]),
                               np.column_stack([quality["left_hip"], quality["right_hip"]]))
            checks.update(kneeExcursion=amplitude >= 35, kneeBends=float(y.min()) <= 125,
                          hipMotion=hips is not None and float(max(hips["ranges"])) >= 15,
                          bilateral=float(min(ranges)) >= 25)
        elif name in ("Curl", "Extension"):
            shoulders = sampleTrace(t, np.column_stack([joints["left_shoulder"], joints["right_shoulder"]]),
                                    np.column_stack([quality["left_shoulder"], quality["right_shoulder"]]))
            raised = shoulders is not None and float(np.median(shoulders["signal"][:, side])) >= 105
            lowArm = shoulders is not None and float(np.median(shoulders["signal"][:, side])) < 75
            checks.update(elbowBends=float(y.min()) <= 125, armPosition=lowArm if name == "Curl" else raised)
        elif name == "Pushup":
            checks.update(horizontalTorso=np.isfinite(tilt).mean() >= 0.9 and float(np.nanmedian(tilt)) >= 55,
                          bilateral=float(min(ranges)) >= 22)
        elif name == "Jack":
            finiteStance = stance[np.isfinite(stance)]
            checks.update(armExcursion=amplitude >= 55, bilateral=float(min(ranges)) >= 45,
                          stanceChange=len(finiteStance) >= 0.9 * len(t) and float(np.ptp(finiteStance)) >= 0.35)
        passed = all(checks.values())
        evidence[name] = dict(passed=bool(passed), checks={k: bool(v) for k, v in checks.items()},
                              rangeDegrees=round(amplitude, 2), side="left" if side == 0 else "right",
                              travelDegrees=round(float(trace["travel"][side]), 2),
                              quality=round(trace["coverage"], 3))
    matches = [name for name, item in evidence.items() if item["passed"]]
    return (matches[0] if len(matches) == 1 else None), evidence


def readObservations(path, width, height):
    """Project only source fields; use a single coordinate space per recording."""
    schema = set(pq.read_schema(path).names)
    required = {"frame_id", "timestamp_s", "pose_present"}
    if not required <= schema:
        raise ValueError(f"Missing source fields: {sorted(required - schema)}")
    ids = sorted({i for triple in JointTargets.values() for i in triple} | {27, 28})
    world = {f"world{i}_{a}" for i in ids for a in "xyz"}
    image = {f"lm{i}_{a}" for i in ids for a in "xy"}
    if world <= schema:
        prefix, axes, space = "world", "xyz", "estimated world 3D"
    elif image <= schema and min(width, height) > 0:
        prefix, axes, space = "lm", "xy", "pixel-scaled image 2D"
    else:
        raise ValueError("Complete world landmarks or image XY with verified dimensions required")
    vis = {f"lm{i}_visibility" for i in ids}
    if not vis <= schema:
        raise ValueError("Landmark visibility is required for HuMoAI rules")
    optional = {"target_track_id", "sourceFrame"} | {f"lm{i}_presence" for i in ids}
    columns = sorted(required | (world if prefix == "world" else image) | vis | (optional & schema))
    df = pd.read_parquet(path, columns=columns)
    t = df.timestamp_s.to_numpy(dtype=float)
    f = df.get("sourceFrame", df.frame_id).to_numpy(dtype=int)
    if np.any(np.diff(f) != 1) or not np.array_equal(f, df.frame_id.to_numpy(dtype=int)):
        raise ValueError("Sampled research caches need source-frame mapping before opening in Studio; use the original recording features")
    if len(t) < 4 or not np.isfinite(t).all() or np.any(np.diff(t) <= 0) or np.any(np.diff(f) <= 0):
        raise ValueError("Source timestamps and frame IDs must increase")
    if "target_track_id" in df and df.target_track_id.dropna().nunique() > 1:
        raise ValueError("Separate tracked subjects before analysis")
    points = np.full((len(df), 33, len(axes)), np.nan)
    confidence = {}
    for i in ids:
        points[:, i] = df[[f"{prefix}{i}_{a}" for a in axes]].to_numpy(dtype=float)
        if prefix == "lm":
            points[:, i] *= (width, height)
        v = df[f"lm{i}_visibility"].to_numpy(dtype=float)
        if f"lm{i}_presence" in df:
            p = df[f"lm{i}_presence"].to_numpy(dtype=float)
            v = np.minimum(v, p)
        confidence[i] = v
    joints = vectorized_angles(points, JointTargets)
    quality = {name: np.minimum.reduce([confidence[i] for i in triple])
               for name, triple in JointTargets.items()}
    shoulder = (points[:, 11] + points[:, 12]) / 2
    hip = (points[:, 23] + points[:, 24]) / 2
    torso = shoulder - hip
    length = np.linalg.norm(torso, axis=1)
    tilt = np.degrees(np.arccos(np.clip(np.abs(torso[:, 1]) / np.where(length > 1e-8, length, np.nan), 0, 1)))
    stance = np.linalg.norm(points[:, 27] - points[:, 28], axis=1) / np.where(length > 1e-8, length, np.nan)
    torsoQuality = np.minimum.reduce([confidence[i] for i in (11, 12, 23, 24)])
    stanceQuality = np.minimum(torsoQuality, np.minimum(confidence[27], confidence[28]))
    tilt = np.where(torsoQuality >= MinQuality, tilt, np.nan)
    stance = np.where(stanceQuality >= MinQuality, stance, np.nan)
    present = df.pose_present.fillna(False).to_numpy(dtype=bool)
    for name in quality:
        quality[name] = np.where(present, quality[name], np.nan)
    return t, f, joints, quality, tilt, stance, present, space


def candidateCycles(t, signal, threshold):
    """Find complete low-point cycles with observed return on both sides."""
    y = np.asarray(signal, dtype=float)
    if len(y) < 9 or not np.isfinite(y).all() or np.any(np.diff(t) > MaxGap):
        return []
    y = savgol_filter(y, 5, 2)
    minima = find_peaks(-y, prominence=threshold, distance=max(1, int(0.65 / np.median(np.diff(t)))))[0]
    result = []
    for k, turn in enumerate(minima):
        lo = int(minima[k - 1]) if k else 0
        hi = int(minima[k + 1]) if k + 1 < len(minima) else len(y) - 1
        start = lo + int(np.argmax(y[lo:turn]))
        end = turn + int(np.argmax(y[turn:hi + 1]))
        if not 0.65 <= t[end] - t[start] <= 8 or min(t[turn] - t[start], t[end] - t[turn]) < 0.12:
            continue
        excursion = min(y[start], y[end]) - y[turn]
        if excursion < threshold or abs(y[start] - y[end]) > 0.6 * excursion:
            continue
        result.append((start, int(turn), end))
    return result


def compareCycles(first, second, radius=4):
    """Compare normalized cycle shapes by bounded RMS angular error in degrees."""
    a, b = np.asarray(first, float), np.asarray(second, float)
    if (a.shape != b.shape or a.ndim != 1 or len(a) < 2 or not np.isfinite([a, b]).all()
            or not isinstance(radius, int) or not 0 <= radius <= 8):
        raise ValueError("DTW requires matching finite traces and a radius from zero to eight")
    times = np.linspace(0, 1, len(a))
    return compareMovements(times, a[:, None], times, b[:, None], featureScales=[1.0],
                            maxGapSeconds=1.0, warpFraction=radius / 32).distance


def analyze(path, width, height, dest, layers):
    t, f, joints, quality, tilt, stance, present, space = readObservations(path, int(width), int(height))
    enabled = set(layers.split(","))
    if "form" in enabled:
        enabled.add("form_interval")
    if "exercise" in enabled:
        enabled.add("set")
    votes = []
    counts = Counter()
    for center in range(0, len(t), 8):
        choices = []
        for duration in WindowDurations:
            lo, hi = np.searchsorted(t, [t[center] - duration / 2, t[center] + duration / 2])
            if hi - lo < 10 or t[hi - 1] - t[lo] < duration * 0.92:
                continue
            name, evidence = evaluateWindow(t[lo:hi], {k: v[lo:hi] for k, v in joints.items()},
                                            {k: v[lo:hi] for k, v in quality.items()}, tilt[lo:hi], stance[lo:hi])
            if name:
                choices.append((name, evidence[name], duration))
        labels = Counter(c[0] for c in choices)
        label = labels.most_common(1)[0][0] if labels and len(labels) == 1 else None
        if label:
            counts[label] += 1
        votes.append((center, label, choices[0][1] if label else None))
    rows = []
    def add(layer, label, a, b, **extra):
        if layer not in enabled or b <= a:
            return
        row = _proposal(layer=layer, label=label, start_index=a, end_index=b,
            frame_ids=f, timestamps=t, confidence=0.0, method=RuleMethod,
            parameters={"confidenceMeaning": "uncalibrated; use rule evidence", "space": space,
                        "windowsSeconds": list(WindowDurations), "samples": 32, "maxGapSeconds": MaxGap},
            supporting_features=list(JointTargets), extra=extra)
        row["confidence"] = None  # Rule checks are not calibrated probabilities.
        rows.append(row)
    groups = []
    for center, label, evidence in votes:
        if not groups or groups[-1][0] != label:
            groups.append((label, []))
        groups[-1][1].append((center, evidence))
    setId = 0
    for name, group in groups:
        if not name or len(group) < 4:
            continue
        a = max(0, group[0][0] - 4)
        b = min(len(t) - 1, group[-1][0] + 4)
        if t[b] - t[a] < 1.0 or not present[a:b + 1].all() or np.any(np.diff(t[a:b + 1]) > MaxGap):
            continue
        pair = RuleTargets[name]
        spans = [np.nanpercentile(joints[k][a:b + 1], 95) - np.nanpercentile(joints[k][a:b + 1], 5) for k in pair]
        side = int(np.argmax(spans))
        signal = joints[pair[side]][a:b + 1]
        if name == "Jack":
            signal = -signal
        threshold = 35 if name == "Squat" else 45 if name == "Jack" else 25
        cycles = candidateCycles(t[a:b + 1], signal, threshold)
        if not cycles:
            continue
        setId += 1
        evidence = group[len(group) // 2][1] or group[0][1]
        context = dict(set_id=setId, ruleEvidence=evidence)
        if "exercise" in enabled:
            context["exercise_hint"] = name
        add("activity_state", "active", a, b, ruleEvidence=evidence)
        add("set", name if "exercise" in enabled else "Set", a, b, **context)
        previous = None
        for rep, (start, turn, end) in enumerate(cycles, 1):
            start, turn, end = start + a, turn + a, end + a
            trace = np.interp(np.linspace(t[start], t[end], 32), t[start:end + 1], joints[pair[side]][start:end + 1])
            distance = compareCycles(previous, trace) if previous is not None else None
            previous = trace
            info = dict(context, rep_id=rep, previousCycleDtwDegrees=distance)
            add("rep", f"Rep {rep}", start, end - 1, **info)
            if name != "Jack":
                phases = ("eccentric", "concentric") if name in ("Squat", "Pushup", "Extension") else ("concentric", "eccentric")
                add("phase", phases[0], start, turn - 1, **info)
                add("phase", phases[1], turn, end - 1, **info)
            if "form_interval" in enabled and name in ("Squat", "Pushup"):
                left, right = (joints[k][start:end + 1] for k in pair)
                valid = np.minimum(quality[pair[0]][start:end + 1], quality[pair[1]][start:end + 1]) >= MinQuality
                if valid.all() and np.mean(np.abs(left - right) > 25) >= 0.3:
                    add("form_interval", "Review bilateral difference", start, end - 1, **info)
    save_json_atomic(dict(suggestions=rows, analysis={"method": RuleMethod, "space": space,
        "windowMatches": dict(counts), "unmatchedWindows": sum(v[1] is None for v in votes),
        "limitations": "Experimental offline rules. Idle, transitions, form, press and dip require review or the dense model."}), Path(dest))
