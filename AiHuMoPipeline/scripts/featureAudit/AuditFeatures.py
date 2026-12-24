"""Run from AIHMapps. Output contains numeric summaries and column names only."""

from pathlib import Path
import sys, json, csv, collections, re, time
import numpy as np
import pyarrow.parquet as pq
import pyarrow as pa

root = Path("AiHuMoPipeline").resolve()
import os

job = Path(
    os.environ.get("AIHUMO_AUDIT_OUTPUT", "AiHuMoPipeline/reports/featureAudit")
).resolve()
job.mkdir(parents=True, exist_ok=True)
schema = json.loads((root / "assets/denseReview/schema.json").read_text())
targets = dict(
    elbow_to_elbow=(13, 14),
    wrist_to_wrist=(15, 16),
    knee_to_knee=(25, 26),
    ankle_to_ankle=(27, 28),
    left_shoulder_to_wrist=(11, 15),
    right_shoulder_to_wrist=(12, 16),
    left_hip_to_ankle=(23, 27),
    right_hip_to_ankle=(24, 28),
)


def family(c):
    if c.startswith("review_omega"):
        return "Angular velocity"
    if c.startswith("review_alpha"):
        return "Angular acceleration"
    if c.endswith("_source_count"):
        return "Angle availability"
    if "distance_" in c:
        return (
            "Distance acceleration"
            if "_acceleration_" in c
            else "Separation rate"
            if "_rate_" in c
            else "Pair distance"
        )
    if c.startswith(("angle_", "review_cross_mean_angle_")):
        return "Angle"
    if re.search(r"_(a[xyz]|acceleration_magnitude)$", c):
        return (
            "Acceleration magnitude"
            if c.endswith("magnitude")
            else "Linear acceleration"
        )
    if re.search(r"_v[xyz]$", c):
        return "Linear velocity"
    if c.endswith("_speed"):
        return "Speed"
    if c.endswith(("_visibility", "_presence")):
        return "Landmark confidence"
    if c.startswith("review_"):
        return "Review positions and geometry"
    if re.match(r"(n|world|lm)\d+_[xyz]$", c):
        return "Landmark coordinates"
    if c.endswith(("_x", "_y", "_z", "_width", "_length", "_magnitude", "_valid")):
        return "Body geometry"
    return "Identifiers, time and context"


def run(path, label):
    start = time.monotonic()
    manifest = json.loads(
        (path.parent / "featureManifest.json").read_text(encoding="utf-8-sig")
    )
    p = pq.ParquetFile(path)
    names = p.schema_arrow.names
    assert len(set(names)) == len(names)
    d = {
        c: dict(
            column=c,
            group=family(c),
            dtype=str(p.schema_arrow.field(c).type),
            standardInput=c in manifest["feature_names"],
            denseSchema=c in schema,
            valid=0,
            inf=0,
            lo=None,
            hi=None,
            checked=False,
            errors=0,
            maxError=0.0,
            firstError=None,
        )
        for c in names
    }
    baselines = manifest["distance_definitions"]
    ts = []
    pose = []
    tail = {}
    n = 0
    dtTerms = []
    nAlias = collections.Counter()
    fields = [
        f.name
        for f in p.schema_arrow
        if not (pa.types.is_string(f.type) or pa.types.is_large_string(f.type))
    ]
    for batch in p.iter_batches(batch_size=8192, columns=fields, use_threads=False):
        b = {}
        for c, v in zip(batch.schema.names, batch.columns):
            a = v.to_numpy(zero_copy_only=False).astype("float64", copy=False)
            f = d[c]
            valid = np.isfinite(a)
            f["valid"] += int(valid.sum())
            f["inf"] += int(np.isinf(a).sum())
            if valid.any():
                lo, hi = float(np.nanmin(a)), float(np.nanmax(a))
                f["lo"] = lo if f["lo"] == None else min(lo, f["lo"])
                f["hi"] = hi if f["hi"] == None else max(hi, f["hi"])
            b[c] = np.r_[tail[c], a] if tail else a
        offset = 2 if tail else 0
        end = slice(offset, None)
        t = b["timestamp_s"]
        dt = np.diff(t, prepend=np.nan)
        ok = (np.diff(b["frame_id"], prepend=np.nan) == 1) & (dt > 0) & np.isfinite(dt)
        present = b["pose_present"] == 1
        ok &= present & np.roll(present, 1)
        if "target_track_id" in b:
            u = b["target_track_id"]
            w = np.roll(u, 1)
            ok &= (u == w) | (np.isnan(u) & np.isnan(w))
        ts.extend(t[end])
        pose.extend(present[end])
        eligible = ok & np.roll(ok, 1)
        ratio = np.divide(
            np.roll(dt, 1) + dt, 2 * dt, out=np.full_like(dt, np.nan), where=eligible
        )
        dtTerms.extend(ratio[end][eligible[end]])

        def check(c, m):
            actual = b[c][end]
            expected = m[end]
            f = d[c]
            f["checked"] = True
            bad = ~np.isclose(actual, expected, rtol=1e-5, atol=1e-7, equal_nan=True)
            if bad.any():
                if f["firstError"] == None:
                    f["firstError"] = int(np.flatnonzero(bad)[0] + n)
                f["errors"] += int(bad.sum())
            mask = np.isfinite(expected) & np.isfinite(actual)
            if mask.any():
                f["maxError"] = max(
                    f["maxError"], float(np.max(np.abs(actual[mask] - expected[mask])))
                )

        def rate(x):
            w = np.diff(x, axis=0, prepend=np.full_like(x[:1], np.nan))
            yes = ok.copy()
            if x.ndim == 2:
                yes &= np.isfinite(w).all(1)
            return np.divide(
                w,
                dt if x.ndim == 1 else dt[:, None],
                out=np.full_like(w, np.nan),
                where=yes if x.ndim == 1 else yes[:, None],
            )

        def coords(prefix, axes):
            return np.column_stack([b[prefix + a] for a in axes])

        for c in names:
            if c.endswith("_vx"):
                pre = c[:-2]
                axes = "xyz" if pre + "z" in b else "xy"
                pos = coords(pre, axes)
                vel = rate(pos)
                acc = rate(vel)
                for i, ax in enumerate(axes):
                    check(pre + "v" + ax, vel[:, i])
                    check(pre + "a" + ax, acc[:, i])
                check(pre + "speed", np.sqrt(np.sum(vel**2, axis=1)))
                if pre + "acceleration_magnitude" in b:
                    check(
                        pre + "acceleration_magnitude", np.sqrt(np.sum(acc**2, axis=1))
                    )
            if c.startswith("review_omega_"):
                q = b[c[len("review_omega_") :]]
                v = rate(q)
                check(c, v)
                check(c.replace("omega", "alpha"), rate(v))
        for prefix, axis in [
            ("", "xyz"),
            ("review_world_", "xyz"),
            ("review_legacy_", "xyz"),
            ("review_torso2d_", "xy"),
            ("review_cross_mean_", "xy"),
        ]:
            for label, (i, j) in {**baselines, **targets}.items():
                name = prefix + "distance_" + label
                if name not in b:
                    continue
                pre = prefix + "lm" if prefix else "n"
                x = coords(pre + str(i) + "_", axis) - coords(pre + str(j) + "_", axis)
                dist = np.sqrt(np.sum(x * x, axis=1))
                check(name, dist)
                if label in targets:
                    v = rate(dist)
                    check(prefix + "distance_rate_" + label, v)
                    check(prefix + "distance_acceleration_" + label, rate(v))
            for alias, main in [
                ("left_hand_right_hand", "wrist_to_wrist"),
                ("left_foot_right_foot", "ankle_to_ankle"),
            ]:
                x, y = [prefix + "distance_" + k for k in (alias, main)]
                if x in b and y in b:
                    nAlias[x] += int(
                        (~np.isclose(b[x][end], b[y][end], equal_nan=True)).sum()
                    )
        tail = {k: v[-2:].copy() for k, v in b.items()}
        n += len(batch)
        if n % 40960 == 0:
            print(path.parts[-4], n, round(time.monotonic() - start, 1), flush=True)
    assert n == p.metadata.num_rows
    if n < 2:
        raise ValueError("At least two frames required")
    for c in names:
        if c not in fields:
            d[c]["valid"] = None
    dt = np.diff(ts)
    rat = np.array(dtTerms)
    stats = dict(
        rows=n,
        count=len(names),
        columnsChecked=sum(f["checked"] for f in d.values()),
        mismatches=sum(f["errors"] for f in d.values()),
        poseCount=int(sum(pose)),
        nonIncreasing=int(sum(dt <= 0)),
        gapsAbove200ms=int(sum(dt > 0.2)),
        deltaQuantileMs=(np.quantile(dt, [0, 0.05, 0.5, 0.95, 1]) * 1000).tolist(),
        quadraticFactorQuantile=(
            np.quantile(rat, [0, 0.01, 0.05, 0.5, 0.95, 0.99, 1]).tolist()
            if len(rat)
            else []
        ),
        factorSamples=len(rat),
        over5=int(sum(abs(rat - 1) > 0.05)),
        over1=int(sum(abs(rat - 1) > 0.01)),
        aliases=nAlias,
        inf=sum(f["inf"] for f in d.values()),
        modelInputs=len(manifest["feature_names"]),
        missingInputs=sorted(set(manifest["feature_names"]) - set(names)),
        denseColumns=len(schema),
        groups=collections.Counter(f["group"] for f in d.values()),
        constantNumeric=sum(f["lo"] != None and f["lo"] == f["hi"] for f in d.values()),
        allMissing=[c for c in fields if not d[c]["valid"]],
    )

    with (job / (label + "Columns.csv")).open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(file, fieldnames=list(d[names[0]]))
        writer.writeheader()
        writer.writerows(d.values())
    (job / (label + "Summary.json")).write_text(json.dumps(stats, indent=2))
    print(
        label,
        n,
        stats["columnsChecked"],
        stats["mismatches"],
        stats["over5"],
        stats["factorSamples"],
        list((k, f["errors"]) for k, f in d.items() if f["errors"])[:6],
        flush=True,
    )


if len(sys.argv) < 2:
    raise SystemExit(
        "Pass one or more features.parquet paths with sibling featureManifest.json"
    )
for i, arg in enumerate(sys.argv[1:], 1):
    run(Path(arg), f"Recording{i}")
