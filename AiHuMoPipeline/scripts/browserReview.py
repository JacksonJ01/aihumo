"""Read browser samples on stdin. No user filenames or video bytes are accepted."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from aihumo.denseReview import analyze, raw


def convert(frames):
    if not 10 <= len(frames) <= 10000:
        raise ValueError("Expected 10 to 10,000 samples")
    clock = np.array([r[0] for r in frames], dtype=float)
    if (
        not np.isfinite(clock).all()
        or clock[0] < 0
        or (np.diff(clock) <= 0).any()
        or clock[-1] > 601
    ):
        raise ValueError("Invalid recording clock")
    points = np.full((len(clock), len(raw)), np.nan)
    for index, (_, image, world) in enumerate(frames):
        if not image or not world:
            continue
        if len(image) != 33 or len(world) != 33:
            raise ValueError("Incomplete landmarks")
        row = []
        for a, b in zip(image, world):
            # Browser Pose does not normally expose presence. Use a neutral
            # multiplier for detected joints so visibility alone gates quality.
            row.extend(
                [
                    a["x"],
                    a["y"],
                    a["z"],
                    a["visibility"],
                    a.get("presence", 1),
                    b["x"],
                    b["y"],
                    b["z"],
                ]
            )
        points[index] = row
    ok = np.isfinite(points).all(axis=1)
    points[~ok] = np.nan
    return pd.DataFrame(points, columns=raw).assign(
        frame_id=np.arange(len(clock)),
        timestamp_s=clock,
        fps=1 / np.median(np.diff(clock)),
        pose_present=ok.astype(int),
        session_id="browser",
        video_id="local",
        camera_id="primary",
        participant_id="unknown",
    )


if __name__ == "__main__":
    data = json.load(sys.stdin)
    width, height = int(data["width"]), int(data["height"])
    if not 0 < min(width, height) <= max(width, height) <= 16384:
        raise ValueError("Invalid dimensions")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "samples.parquet"
        convert(data["frames"]).to_parquet(path, index=False)
        dest = path.with_suffix(".json")
        analyze(path, width, height, dest, "activity_state,exercise,set,rep,phase,form")
        sys.stdout.buffer.write(dest.read_bytes())
