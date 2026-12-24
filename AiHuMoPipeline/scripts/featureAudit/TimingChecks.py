"""Read-only controls for desktop feature construction. Run from AIHMapps."""

from pathlib import Path
import numpy as np, pandas as pd, sys, json

root = Path("AiHuMoPipeline").resolve()
sys.path[:0] = [str(root / "src")]
from aihumo.features import FeatureEngine

cfg = json.loads((root / "configs/config.json").read_text(encoding="utf-8-sig"))
engine = FeatureEngine(cfg)
import os

job = Path(
    os.environ.get("AIHUMO_AUDIT_OUTPUT", "AiHuMoPipeline/reports/featureAudit")
).resolve()
job.mkdir(parents=True, exist_ok=True)


def sample(t, x, y=0, brk=None):
    d = dict(
        frame_id=np.arange(len(t)),
        timestamp_s=t,
        pose_present=np.ones(len(t)),
        target_track_id=np.ones(len(t)),
        fps=30.0,
    )
    for k in range(33):
        for axis in "xyz":
            a = {"x": k / 100.0, "y": (k % 5) / 20.0, "z": (k % 7) / 40.0}[axis]
            if k == 15:
                a = {"x": x, "y": y, "z": 0.0}[axis]
            if k == 16:
                a = 0.0
            for prefix in ("lm", "world"):
                d[f"{prefix}{k}_{axis}"] = a
    df = pd.DataFrame(d)
    if brk:
        brk(df)
    r = engine.build(df, frame_size=(1920, 1080)).dataframe
    return r


import subprocess

out = {}
t = np.arange(9) / 30
z = sample(t, 1 + t * t, brk=lambda d: d.loc.__setitem__((3, "pose_present"), 0))
for k in [
    "review_world_lm15_vx",
    "review_world_distance_rate_wrist_to_wrist",
    "review_omega_angle_3d_left_elbow",
]:
    assert z[k][3:5].isna().all() and np.isfinite(z[k][5]), k
for k in [
    "review_world_lm15_ax",
    "review_world_distance_acceleration_wrist_to_wrist",
    "review_alpha_angle_3d_left_elbow",
]:
    assert z[k][3:6].isna().all() and np.isfinite(z[k][6]), k
out["gapControl"] = "Missing pose at 3. Velocity resumes at 5, acceleration at 6."
q = sample(
    np.array([0.0, 0.04, 0.12, 0.16, 0.24]),
    1 + np.array([0.0, 0.04, 0.12, 0.16, 0.24]) ** 2,
)
for key in [
    "review_world_lm15_ax",
    "review_world_distance_acceleration_wrist_to_wrist",
]:
    e = q[key].to_numpy()[2:] - 2
    out[key] = dict(
        signed=e.round(9).tolist(),
        mae=round(float(np.mean(abs(e))), 9),
        bias=round(float(e.mean()), 9),
    )
# Check derivative on native intervals, reproducing changes without reindexing labels.
for index, arg in enumerate(sys.argv[1:], 1):
    p = Path(arg)
    name = f"Clip{index}"
    j = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=time_base:packet=pts",
                "-of",
                "json",
                str(p),
            ]
        )
    )
    num, den = map(int, j["streams"][0]["time_base"].split("/"))
    t = np.sort([int(r["pts"]) for r in j["packets"]])
    t = (t - t[0]) * num / den
    assert np.all(np.diff(t) > 0)
    # For constant acceleration 2, each secant velocity equals sum of endpoints.
    v = engine._derivative(1 + t * t, t)
    a = engine._derivative(v, t)
    e = a[2:] - 2
    mid = np.diff(v[1:]) / np.diff((t[1:] + t[:-1]) / 2)
    out[name] = dict(
        n=len(e),
        bias=float(e.mean()),
        mae=float(abs(e).mean()),
        maxError=float(abs(e).max()),
        over5=int((abs(e) > 0.1).sum()),
        midpointMaxError=float(abs(mid - 2).max()),
    )
    assert np.allclose(mid, 2, rtol=1e-6)
# Rotation at fixed distance vs signed separation at straight approach already tested in MotionControls.
print(out)
(job / "TimingResults.json").write_text(json.dumps(out, indent=2))
