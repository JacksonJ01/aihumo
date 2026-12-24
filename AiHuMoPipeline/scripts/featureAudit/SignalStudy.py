"""Aggregate clock and measurement checks. Source data is read-only."""

from pathlib import Path
import numpy as np, json, subprocess, sys
import pyarrow.parquet as pq

if len(sys.argv) < 2:
    raise SystemExit(
        "Pass a recording directory with original.mp4 and features.parquet"
    )
import os

job = Path(
    os.environ.get("AIHUMO_AUDIT_OUTPUT", "AiHuMoPipeline/reports/featureAudit")
).resolve()
job.mkdir(parents=True, exist_ok=True)
result = {}
for i, directory in enumerate(sys.argv[1:]):
    name = "Home" if i == 0 else f"Clip{i + 1}"
    path = Path(directory)
    raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "packet=pts",
            "-show_entries",
            "stream=time_base:packet=pts",
            "-of",
            "json",
            str(path / "original.mp4"),
        ]
    )
    j = json.loads(raw)
    num, den = map(int, j["streams"][0]["time_base"].split("/"))
    t = np.sort([int(x["pts"]) for x in j["packets"]])
    t = (t - t[0]) * num / den
    dt = np.diff(t)
    assert np.all(dt > 0)
    ratio = (dt[:-1] + dt[1:]) / (2 * dt[1:])
    result[name] = dict(
        frames=len(t),
        medianMs=float(np.median(dt) * 1000),
        minMs=float(dt.min() * 1000),
        maxMs=float(dt.max() * 1000),
        above5=int((abs(ratio - 1) > 0.05).sum()),
        above1=int((abs(ratio - 1) > 0.01).sum()),
        worstPercent=float(abs(ratio - 1).max() * 100),
    )
    if name == "Home":
        f = path / "features.parquet"
        names = [
            "timestamp_s",
            "pose_present",
            "frame_id",
            "lm15_visibility",
            "lm11_visibility",
            "review_world_distance_left_shoulder_to_wrist",
            "review_world_distance_rate_left_shoulder_to_wrist",
            "review_world_distance_acceleration_left_shoulder_to_wrist",
            "review_world_lm15_ax",
            "review_world_lm15_ay",
            "review_world_lm15_az",
            "review_world_lm15_speed",
            "review_world_distance_left_hip_left_knee",
            "review_world_distance_right_hip_right_knee",
            "n15_speed",
            "n15_acceleration_magnitude",
        ]
        df = pq.read_table(f, columns=names).to_pandas()
        assert len(df) == len(t)
        result[name]["maxSavedVsSourceMs"] = float(abs(df.timestamp_s - t).max() * 1000)
        q = df[names[5]].to_numpy()
        v = df[names[6]].to_numpy()
        a = df[names[7]].to_numpy()
        vis = df[names[3:5]].min(axis=1).to_numpy()
        ok = (vis >= 0.8) & np.isfinite(a)
        good = ok & np.roll(ok, 1) & np.roll(ok, 2)
        low = (vis < 0.5) & np.isfinite(a)
        m = df[names[8:11]].to_numpy()
        acc = np.linalg.norm(m, axis=1)
        speed = df[names[11]].to_numpy()

        def dist(x):
            return (
                np.nanpercentile(abs(x), [50, 95, 99]).round(5).tolist()
                if np.isfinite(x).any()
                else []
            )

        result["signal"] = dict(
            high=int(good.sum()),
            low=int(low.sum()),
            highAcc=dist(a[good]),
            lowAcc=dist(a[low]),
            highRate=dist(v[good]),
            lowRate=dist(v[low]),
            highWristSpeed=dist(speed[good]),
            highWristAcc=dist(acc[good]),
            highLowThresholds=[0.8, 0.5],
        )
        # Illustrate one actual interval with consistently visible landmarks.
        opts = [k for k in range(0, len(t) - 91, 5) if good[k : k + 91].all()]
        if not opts:
            raise ValueError(
                "No 91-frame interval with adequate shoulder and wrist visibility"
            )
        i = max(opts, key=lambda i: np.ptp(q[i : i + 91]))
        result["interval"] = dict(
            first=i,
            last=i + 90,
            minimum=float(q[i : i + 91].min()),
            maximum=float(q[i : i + 91].max()),
            q=q[i : i + 91].round(6).tolist(),
            v=v[i : i + 91].round(6).tolist(),
            a=a[i : i + 91].round(6).tolist(),
        )
        print("interval", i, i + 90, len(opts))
print({k: v for k, v in result.items() if k != "interval"})
(job / "SignalStudy.json").write_text(json.dumps(result, indent=2))
