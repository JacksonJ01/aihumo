"""Dense inference and provisional annotations for desktop Mode 1."""

from pathlib import Path
import hashlib
import json
import warnings

import joblib
import numpy as np
import pandas as pd
from scipy.signal import find_peaks, savgol_filter

from .features import FeatureEngine, WORLD_ANGLE_PREFIX, validateMotion
from .annotation_suggestions import _proposal
from .storage import save_json_atomic

root = Path(__file__).resolve().parents[2]
out = root / "assets" / "denseReview"
ModelDigest = "6ea484f9a87ee04496b34af2767653e5ee701db32cad9ff402dab558da2fdaf5"
cfg = json.loads((root / "configs/config.json").read_text(encoding="utf-8-sig"))
engine = FeatureEngine(cfg)
names = [
    "Other",
    "Curl",
    "Extension",
    "Squat",
    "Jack",
    "Pushup",
    "Seated lat pulldown",
    "Seated machine press",
    "Seated machine dip",
]
keys = [
    s + "_" + j
    for j in ["elbow", "shoulder", "hip", "knee", "wrist", "ankle"]
    for s in ["left", "right"]
] + [
    "torso_vertical",
    "torso_nose_shoulder_hip",
    "shoulder_midpoint_hip_midpoint_knee_midpoint",
]
angles = [WORLD_ANGLE_PREFIX + k for k in keys]
raw = [
    f"{prefix}{i}_{axis}"
    for i in range(33)
    for prefix, axes in [
        ("lm", ["x", "y", "z", "visibility", "presence"]),
        ("world", "xyz"),
    ]
    for axis in axes
]
base = [
    "session_id",
    "video_id",
    "camera_id",
    "participant_id",
    "frame_id",
    "timestamp_s",
    "fps",
    "pose_present",
]


def legacy(d):
    t = d.timestamp_s.to_numpy()
    points = (
        d[[f"lm{i}_{a}" for i in range(33) for a in "xyz"]]
        .to_numpy()
        .reshape(-1, 33, 3)
    )
    scale = np.linalg.norm(points[:, 11] - points[:, 12], axis=1)
    norm = (points - points[:, 11:13].mean(1)[:, None, :]) / np.where(
        scale > 1e-8, scale, np.nan
    )[:, None, None]

    def rate(x):
        return (
            np.diff(x, axis=0, prepend=np.full_like(x[:1], np.nan))
            / np.diff(t, prepend=np.nan)[:, None, None]
        )

    vel = rate(norm)
    acc = rate(vel)
    vals = {}
    for i in range(33):
        for prefix, arr in [("", norm), ("v", vel), ("a", acc)]:
            for j, axis in enumerate("xyz"):
                vals[f"n{i}_{prefix}{axis}"] = arr[:, i, j]
        vals[f"n{i}_speed"] = np.linalg.norm(vel[:, i], axis=1)
        vals[f"n{i}_acceleration_magnitude"] = np.linalg.norm(acc[:, i], axis=1)
    for label, (i, j) in {
        "shoulders": (11, 12),
        "left_hand_right_hand": (15, 16),
        "left_foot_right_foot": (27, 28),
        "left_hip_left_knee": (23, 25),
        "right_hip_right_knee": (24, 26),
    }.items():
        vals["distance_" + label] = np.linalg.norm(norm[:, i] - norm[:, j], axis=1)
    return pd.DataFrame(vals)


def build(d, size):
    missing = [c for c in raw if c not in d]
    if any(not c.endswith("_presence") for c in missing):
        raise ValueError(f"Missing required landmark fields: {missing[:12]}")
    if missing:
        d = d.assign(**{c: np.nan for c in missing})
    if not np.all(np.diff(d.timestamp_s) > 0):
        raise ValueError("Non-increasing timestamps")
    table = engine.build(d[base + raw].copy(), frame_size=size).dataframe
    cols = [x for x in table if x not in base]
    assert set(angles) <= set(cols)
    old = legacy(d)
    old = old.add_prefix("shoulderScale.")
    return pd.concat(
        [
            d[["frame_id", "timestamp_s", "pose_present", "sourceFrame"]],
            table[cols],
            old,
        ],
        axis=1,
    )


controls = ["frame_id", "timestamp_s", "pose_present", "sourceFrame"]


def kinetic(t, q):
    # Interpolate inside a continuous segment before taking derivatives.
    grid = np.linspace(t[0], t[-1], 32)
    signal = np.column_stack([np.interp(grid, t, x) for x in q.T])
    signal = savgol_filter(signal, 7, 2, axis=0)
    dt = np.diff(grid)[:, None]
    delta = np.diff(signal, axis=0)
    vel = delta / dt
    acc = np.diff(vel, axis=0) / dt[:-1]
    travel = np.abs(delta).sum(0)
    left = vel[:, :12:2]
    right = vel[:, 1:12:2]
    sync = (left * right).sum(0) / np.maximum(
        1e-8, np.linalg.norm(left, axis=0) * np.linalg.norm(right, axis=0)
    )
    diff = np.mean(abs(signal[:, :12:2] - signal[:, 1:12:2]), axis=0)
    speed = np.median(np.abs(vel[:, :8]))
    return np.r_[
        vel.reshape(31, -1).ravel(),
        acc.ravel(),
        travel,
        signal[-1] - signal[0],
        sync,
        diff,
        speed,
    ], speed


def symmetric(q, wrist):
    # Sort each pair as a unit by range so a single-arm example transfers across sides.
    grid = np.linspace(0, len(q) - 1, 16)
    trace = np.stack([np.interp(grid, np.arange(len(q)), y) for y in q.T])
    order = []
    for j in range(0, 12, 2):
        order.extend(j + np.argsort(np.ptp(trace[j : j + 2], axis=1)))
    lo, hi = np.percentile(q, [5, 95], axis=0)
    pooled = np.concatenate(
        [np.sort(a[:12].reshape(6, 2), axis=1).ravel() for a in [lo, hi, hi - lo]]
    )
    return np.r_[
        pooled,
        np.sort(np.ptp(wrist, axis=0)) * 100,
        trace[order].ravel(),
        trace[12:].ravel(),
    ]


def windows(d, *, trailing=False, visibilityOnly=False):
    schema = json.loads((out / "schema.json").read_text())
    if list(d) != schema:
        raise ValueError("Schema changed or reordered")
    t = d.timestamp_s.to_numpy()
    if not np.all(np.diff(t) > 0):
        raise ValueError("Invalid clock")
    x = d.drop(columns=controls).to_numpy(dtype=np.float32)
    x[~np.isfinite(x)] = np.nan
    q = d[angles].to_numpy()
    conf = d[[f"lm{i}_visibility" for i in range(11, 29)]].to_numpy()
    presence = d[[f"lm{i}_presence" for i in range(11, 29)]].to_numpy()
    lm = d[[f"lm{i}_y" for i in (11, 12, 15, 16, 23, 24)]].to_numpy()
    wr = (lm[:, 2:4] - lm[:, :2]) / np.maximum(0.05, abs(lm[:, 4:] - lm[:, :2]))
    ok = d.pose_present.to_numpy().astype(bool) & np.isfinite(q).all(1)
    rows = []
    info = []
    for i in range(0, len(t), 5):
        if trailing:
            l, h = t.searchsorted(t[i] - 3.0, side="right"), i + 1
        else:
            l, h = t.searchsorted([t[i] - 1.5, t[i] + 1.5])
        if (
            h - l < 10
            or t[h - 1] - t[l] < 2.8
            or not ok[l:h].all()
            or np.diff(t[l:h]).max() > 0.2
        ):
            continue
        # Summarize every measurement separately in chronological quarters.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            parts = np.array([np.nanmean(a, axis=0) for a in np.array_split(x[l:h], 4)])
        motion, speed = kinetic(t[l:h], q[l:h])
        quality = np.nanmedian(conf[l:h] if visibilityOnly else conf[l:h] * presence[l:h])
        if not np.isfinite(quality):
            continue
        rows.append(
            np.r_[parts.ravel(), motion, quality, symmetric(q[l:h], wr[l:h])].astype(
                "float32"
            )
        )
        info.append(
            [i, int(d.sourceFrame.iloc[i]), t[i], t[l], t[h - 1], quality, speed]
        )
    return pd.DataFrame(
        info,
        columns=[
            "sample",
            "frame",
            "seconds",
            "start",
            "end",
            "visibilityPresence",
            "medianSpeed",
        ],
    ), np.asarray(rows)


def probs(bundle, x):
    from sklearn.metrics.pairwise import euclidean_distances

    bundle["forest"].n_jobs = 1
    f = bundle["forest"].predict_proba(x)
    distances = euclidean_distances(x[:, -278:], bundle["sides"])
    idx = np.argpartition(distances, 4, axis=1)[:, :5]
    weights = 1 / np.maximum(np.take_along_axis(distances, idx, axis=1), 0.01)
    vote = (np.eye(len(names))[bundle["targets"][idx]] * weights[:, :, None]).sum(
        1
    ) / weights.sum(1, keepdims=True)
    return 0.5 * f + 0.5 * vote


def estimate(bundle, x):
    # Never use labels, time, identifiers or the old model for inference.
    x = np.where(np.isfinite(x), x, bundle["fill"])
    votes = probs(bundle, x)
    return votes.argmax(1), votes.max(1).round(10)


def cycles(t, y, minRange):
    # Peak-centered cycles require a visible excursion on both sides.
    step = np.median(np.diff(t))
    if len(t) < 9 or np.any(np.diff(t) > 0.2) or not np.isfinite(y).all():
        return []
    filt = savgol_filter(y, 5, 2)
    peaks = find_peaks(filt, prominence=minRange, distance=max(1, round(0.65 / step)))[
        0
    ]
    results = []
    for j, i in enumerate(peaks):
        left = peaks[j - 1] if j else 0
        right = peaks[j + 1] if j + 1 < len(peaks) else len(y) - 1
        a = left + int(np.argmin(filt[left:i]))
        b = i + int(np.argmin(filt[i : right + 1]))
        if not 0.65 <= t[b] - t[a] <= 8 or min(t[i] - t[a], t[b] - t[i]) < 0.12:
            continue
        excursion = filt[i] - max(filt[a], filt[b])
        if excursion < minRange or abs(filt[a] - filt[b]) > 0.6 * excursion:
            continue
        clock = np.r_[np.linspace(t[a], t[i], 17)[:-1], np.linspace(t[i], t[b], 16)]
        aligned = np.interp(clock, t, filt)
        results.append((a, i, b, aligned))
    return results


def propose(d, info):
    q = d[angles].to_numpy()
    t = d.timestamp_s.to_numpy()
    f = d.sourceFrame.to_numpy()
    events = []
    for _, group in info.groupby(
        (
            (info.suggestion != info.suggestion.shift()) | (info.seconds.diff() > 0.46)
        ).cumsum()
    ):
        name = group.suggestion.iloc[0]
        if name in ["Other", "review"] or len(group) < 3:
            continue
        l, h = t.searchsorted(
            [group.seconds.iloc[0] - 0.16, group.seconds.iloc[-1] + 0.16]
        )
        if h - l < 10 or not d.pose_present.iloc[l:h].all():
            continue
        elbow = q[l:h, :2]
        side = int(np.argmax(np.ptp(elbow, axis=0)))
        if name == "Extension":
            # For overhead extensions, prefer the elevated arm over a noisy resting arm.
            elevation = np.median(q[l:h, 2:4], axis=0)
            if elevation.max() > 120 and np.ptp(elevation) > 35:
                side = int(elevation.argmax())
        y, limit, phase = {
            "Curl": (-elbow[:, side], 20, ["flexion", "extension"]),
            "Extension": (-elbow[:, side], 13, ["flexion", "extension"]),
            "Squat": (-q[l:h, 6:8].mean(1), 40, ["down", "up"]),
            "Jack": (q[l:h, 2:4].mean(1), 65, ["open", "close"]),
            "Pushup": (-elbow.mean(1), 30, ["down", "up"]),
            names[6]: (-q[l:h, 2:4].mean(1), 35, ["pull", "return"]),
            names[7]: (elbow[:, side], 18, ["press", "return"]),
            names[8]: (elbow.mean(1), 16, ["press", "return"]),
        }[name]
        prev = None
        for a, i, b, y32 in cycles(t[l:h], y, limit):
            score = None
            if prev is not None:
                score = round(float(np.corrcoef(prev, y32)[0, 1]), 4)
            prev = y32
            a += l
            i += l
            b += l
            # Boundaries are half-open. The shared end frame belongs to the next cycle.
            events.append(
                dict(
                    exercise=name,
                    start=int(f[a]),
                    turn=int(f[i]),
                    stopExclusive=int(f[b]),
                    startSeconds=float(t[a]),
                    turnSeconds=float(t[i]),
                    stopSeconds=float(t[b]),
                    phases=phase,
                    previousSimilarity=score,
                    alignedSignal=y32.round(3).tolist(),
                    status="needs review",
                )
            )
    return events


def timeline(d, info, enabled):
    t = d.timestamp_s.to_numpy()
    f = d.sourceFrame.to_numpy(dtype=int)
    q = d[angles].to_numpy()
    labels = info.suggestion.copy()
    # Suppress isolated flips only inside a continuous, trusted neighborhood.
    gap = info.seconds.diff().gt(0.46)
    bridge = (
        (labels.shift() == labels.shift(-1)) & ~gap & ~gap.shift(-1, fill_value=True)
    )
    labels.loc[bridge & (labels != "review")] = labels.shift()[
        bridge & (labels != "review")
    ]
    # Bridge brief background interruptions only between matching exercise
    # predictions with continuous pose coverage and local cyclic evidence.
    for _, block in info.groupby((gap | labels.ne(labels.shift())).cumsum()):
        lo, hi = block.index[0], block.index[-1]
        if not lo or hi + 1 >= len(info) or labels[lo] != "Other":
            continue
        before, after = labels[lo - 1], labels[hi + 1]
        if before != after or before in ("Other", "review"):
            continue
        if (
            gap.loc[lo : hi + 1].any()
            or info.seconds[hi + 1] - info.seconds[lo - 1] > 4
        ):
            continue
        if min(info.vote[lo - 1], info.vote[hi + 1]) < 0.55:
            continue
        context = info.loc[lo - 1 : hi + 1].assign(suggestion=before)
        if propose(d, context):
            labels.loc[lo:hi] = before
    info = info.assign(suggestion=labels)
    rows = []

    def add(layer, label, a, b, score, **extra):
        if layer not in enabled or b <= a:
            return
        if layer == "form":
            layer = "form_interval"
        rows.append(
            _proposal(
                layer=layer,
                label=label,
                start_index=a,
                end_index=b,
                frame_ids=f,
                timestamps=t,
                confidence=score,
                method="Dense research v2",
                parameters={"confidenceMeaning": "parent exercise vote, uncalibrated"},
                supporting_features=angles,
                extra=extra,
            )
        )

    setId = 0
    for _, g in info.groupby((gap | labels.ne(labels.shift())).cumsum()):
        name = g.suggestion.iloc[0]
        if name == "review" or len(g) < 3:
            continue
        first, last = g.index[0], g.index[-1]
        left = g.seconds.iloc[0] - 0.16
        right = g.seconds.iloc[-1] + 0.16
        if first and not gap[first]:
            left = (info.seconds[first - 1] + g.seconds.iloc[0]) / 2
        if last + 1 < len(info) and not gap[last + 1]:
            right = (info.seconds[last + 1] + g.seconds.iloc[-1]) / 2
        a, b = t.searchsorted([left, right])
        b -= 1
        if (
            b <= a
            or not d.pose_present.iloc[a : b + 1].all()
            or np.any(np.diff(t[a : b + 1]) > 0.2)
        ):
            continue
        vote = float(g.vote.mean())
        if name == "Other":
            # Detect unilateral movement too. Do not bridge missing observations.
            transitions = []
            for i in g["sample"]:
                u, v = t.searchsorted([t[i] - 0.45, t[i] + 0.45])
                transitions.append(np.max(np.ptp(q[u:v, :12], axis=0)) > 15)
            cuts = [0] + list(np.flatnonzero(np.diff(transitions)) + 1) + [len(g)]
            edges = (
                [a]
                + [
                    int(t.searchsorted(g.seconds.iloc[k - 1 : k + 1].mean()))
                    for k in cuts[1:-1]
                ]
                + [b + 1]
            )
            for k, j in enumerate(cuts[:-1]):
                add(
                    "activity_state",
                    "transition" if transitions[j] else "idle",
                    edges[k],
                    edges[k + 1] - 1,
                    vote,
                )
            continue
        if vote < 0.56:
            continue
        events = propose(d, g)
        events = [
            e for e in events if f[a] <= e["start"] < e["stopExclusive"] <= f[b] + 1
        ]
        # Require a complete cycle for weak evidence. Retain sustained strong
        # exercise votes even if no complete repetition is visible.
        if vote < 0.60 and len(events) < 2:
            continue
        if not events and (vote < 0.72 or t[b] - t[a] < 3):
            continue
        add("activity_state", "active", a, b, vote, exercise_hint=name)
        bouts = []
        for e in events:
            if not bouts or e["startSeconds"] - bouts[-1][-1]["stopSeconds"] > 3:
                bouts.append([])
            bouts[-1].append(e)
        if not bouts:
            setId += 1
            add(
                "set",
                name if "exercise" in enabled else "Set",
                a,
                b,
                vote,
                set_id=setId,
                exercise_hint=name,
            )
        for index, bout in enumerate(bouts):
            setId += 1
            context = dict(set_id=setId, exercise_hint=name)
            begin = a if index == 0 else int(f.searchsorted(bout[0]["start"]))
            end = (
                b
                if index == len(bouts) - 1
                else int(f.searchsorted(bout[-1]["stopExclusive"])) - 1
            )
            if "exercise" in enabled and "set" not in enabled:
                add("exercise", name, begin, end, vote, **context)
            add(
                "set",
                name if "exercise" in enabled else "Set",
                begin,
                end,
                vote,
                **context,
            )
            for rep, e in enumerate(bout, 1):
                i, j, k = [
                    int(f.searchsorted(e[x]))
                    for x in ("start", "turn", "stopExclusive")
                ]
                context.update(rep_id=rep)
                add("rep", f"Rep {rep}", i, k - 1, vote, **context)
                # Jumping jacks have directional phases, not a single contraction label.
                if name != "Jack":
                    phases = (
                        ("eccentric", "concentric")
                        if name in ("Squat", "Pushup", "Extension")
                        else ("concentric", "eccentric")
                    )
                    add("phase", phases[0], i, j - 1, vote, **context)
                    add("phase", phases[1], j, k - 1, vote, **context)
                if name in (
                    "Squat",
                    "Pushup",
                    "Seated machine press",
                    "Seated machine dip",
                ):
                    axis = 6 if name == "Squat" else 0
                    # Compare against the same set to suppress persistent view offsets.
                    difference = q[a : b + 1, axis] - q[a : b + 1, axis + 1]
                    delta = abs(q[i:k, axis] - q[i:k, axis + 1] - np.median(difference))
                    if np.mean(delta > 25) >= 0.3 and g.visibilityPresence.min() > 0.65:
                        add(
                            "form",
                            "Review bilateral difference",
                            i,
                            k - 1,
                            vote,
                            **context,
                        )
    if "exercise" not in enabled:
        for row in rows:
            row.pop("exercise_hint", None)
    return rows


def analyze(path, width, height, dest, layers):
    model = out / "denseModel.joblib"
    if hashlib.sha256(model.read_bytes()).hexdigest() != ModelDigest:
        raise ValueError("Dense model checksum mismatch")

    import pyarrow.parquet as pq
    bundle = joblib.load(out / "denseModel.joblib")
    source = pq.ParquetFile(path)
    visibilityOnly = not all(c in source.schema_arrow.names for c in raw if c.endswith("_presence"))
    if source.metadata.num_rows > 12000:
        from .denseStream import streamDense
        import sys
        d, info, visibilityOnly = streamDense(path, (int(width), int(height)), bundle, sys.modules[__name__])
        rows = timeline(d, info, set(layers.split(",")))
        for row in rows:
            row["parameters"]["qualitySource"] = "visibility only; presence unavailable" if visibilityOnly else "visibility times presence"
        save_json_atomic(dict(suggestions=rows), Path(dest))
        return
    d = pd.read_parquet(path)
    if "sourceFrame" in d and not np.array_equal(d.sourceFrame, d.frame_id):
        raise ValueError("Sampled research caches require source-frame mapping before Studio use")
    if not np.all(np.diff(d.frame_id) == 1):
        raise ValueError("Continuous frame IDs required")
    if list(d) != bundle["schema"]:
        if "target_track_id" in d and d.target_track_id.dropna().nunique() > 1:
            raise ValueError("Separate tracked subjects before analysis")
        d = build(d.assign(sourceFrame=d.frame_id), (int(width), int(height)))
    validateMotion(d)
    info, x = windows(d, visibilityOnly=visibilityOnly)
    if info.empty:
        raise ValueError("No valid three-second pose windows")
    pred, vote = estimate(bundle, x)
    info["vote"] = vote
    info["suggestion"] = np.where(
        (vote < 0.45) | (info.visibilityPresence < 0.45),
        "review",
        np.array(names)[pred],
    )
    rows = timeline(d, info, set(layers.split(",")))
    for row in rows:
        row["parameters"]["qualitySource"] = "visibility only; presence unavailable" if visibilityOnly else "visibility times presence"
    save_json_atomic(dict(suggestions=rows), Path(dest))
