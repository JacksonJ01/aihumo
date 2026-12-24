"""Read-only controls for desktop feature construction. Run from AIHMapps."""

from pathlib import Path
import numpy as np, pandas as pd, sys, json
import pyarrow.parquet as pq

root = Path("AiHuMoPipeline").resolve()
sys.path[:0] = [str(root / "src")]
from aihumo.features import FeatureEngine, validateMotion
from aihumo import denseReview as dense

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


out = {}
t = np.arange(61) / 30
z = sample(t, 0.3 + 2 * t, -1 * t)
np.testing.assert_allclose(z.review_world_lm15_vx[1:], 2)
np.testing.assert_allclose(z.review_world_lm15_vy[1:], -1)
np.testing.assert_allclose(z.review_world_lm15_speed[1:], np.sqrt(5))
np.testing.assert_allclose(z.review_world_lm15_ax[2:], 0, atol=1e-10)
out["constantVelocity"] = True
z = sample(t, 1 + t * t)
for c in ["review_world_lm15_ax", "review_world_distance_acceleration_wrist_to_wrist"]:
    np.testing.assert_allclose(z[c][2:], 2)
out["uniformQuadratic"] = True
z = sample(t, np.cos(t), np.sin(t))
q = np.hypot(z.review_world_lm15_ax, z.review_world_lm15_ay)
np.testing.assert_allclose(q[2:], 1, atol=1e-4)
np.testing.assert_allclose(
    z.review_world_distance_rate_wrist_to_wrist[1:], 0, atol=1e-11
)
out["circular"] = {
    "speedRange": float(np.ptp(z.review_world_lm15_speed[1:])),
    "medianAcceleration": float(np.median(q[2:])),
    "maxDistanceRate": float(
        abs(z.review_world_distance_rate_wrist_to_wrist[1:]).max()
    ),
}
z = sample(t, abs(t - 1) + 0.05)
assert (
    z.review_world_distance_rate_wrist_to_wrist[20] < -0.99
    and z.review_world_distance_rate_wrist_to_wrist[40] > 0.99
)
out["closingOpening"] = True
z = sample(
    t,
    1 + t * t,
    brk=lambda df: df.loc.__setitem__((slice(30, None), "target_track_id"), 2),
)
assert (
    np.isnan(z.review_world_lm15_vx[30])
    and np.isnan(z.review_world_distance_acceleration_wrist_to_wrist[31])
    and np.isfinite(z.review_world_lm15_ax[32])
)
out["trackBreak"] = True
z = sample(t, 1 + t * t, brk=lambda df: df.loc.__setitem__((30, "lm32_z"), np.nan))
out["unrelatedMissingToe"] = {
    c: bool(np.isfinite(z.loc[30, c]))
    for c in ["n15_x", "n15_vx", "review_legacy_lm15_vx", "review_world_lm15_vx"]
}
t = np.array([0, 0.04, 0.12, 0.16, 0.24])
z = sample(t, 1 + t * t)
validateMotion(z)
v = np.diff(1 + t * t) / np.diff(t)
a = np.diff(v) / np.diff((t[1:] + t[:-1]) / 2)
np.testing.assert_allclose(a, 2)
out["irregularQuadratic"] = dict(
    t=t.tolist(),
    trueAcceleration=2,
    actual=z.review_world_lm15_ax[2:].round(8).tolist(),
    distance=z.review_world_distance_acceleration_wrist_to_wrist[2:].round(8).tolist(),
    midpoint=a.round(8).tolist(),
)
t = np.array([0, 0.04, 0.08, 0.60, 0.64, 0.68])
z = sample(t, t)
out["gap520ms"] = float(z.review_world_lm15_vx[3])
if len(sys.argv) > 1:
    p = Path(sys.argv[1])
    m = json.loads((p.parent / "metadata.json").read_text(encoding="utf-8-sig"))
    size = tuple(m["resolution"][s] for s in ("width", "height"))
    raw = pq.ParquetFile(p).read(columns=dense.base + dense.raw).to_pandas()
    block = raw.assign(sourceFrame=raw.frame_id).iloc[:1500]
    r = dense.build(block, size)
    assert list(r) == json.loads((root / "assets/denseReview/schema.json").read_text())
    i, x = dense.windows(r)
    out["dense"] = dict(
        windowCount=len(i),
        schema=len(r.columns),
        shape=list(x.shape),
        controls=dense.controls,
        rateCount=sum("_distance_rate_" in c for c in r),
        accCount=sum("_distance_acceleration_" in c for c in r),
    )
print(out, flush=True)
(job / "ControlResults.json").write_text(json.dumps(out, indent=2))
