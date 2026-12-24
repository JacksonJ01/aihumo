from types import SimpleNamespace

import numpy as np
import pandas as pd

from aihumo.denseStream import streamDense


def testStreamKeepsGlobalWindowStrideAndFrames(tmp_path):
    n = 1000
    frame = pd.DataFrame({"frame_id": np.arange(n), "timestamp_s": np.arange(n) / 30,
                          "pose_present": True, "lm0_presence": 1.0, "angle": 42.0})
    path = tmp_path / "input.parquet"
    def build(block, size):
        return block.assign(angle=42.0)
    def windows(block, visibilityOnly=False):
        t = block.timestamp_s.to_numpy()
        anchors = np.array([i for i in range(0, len(t), 5)
                            if t[i] >= t[0] + 1.5 and t[i] <= t[-1] - 1.5])
        return pd.DataFrame({"sample": anchors, "visibilityPresence": 1.0}), np.zeros((len(anchors), 2))
    review = SimpleNamespace(base=["frame_id", "timestamp_s", "pose_present"], raw=["lm0_presence"],
        controls=["frame_id", "timestamp_s", "pose_present", "sourceFrame"], angles=["angle"],
        build=build, windows=windows, validateMotion=lambda d: None, names=["Other"],
        estimate=lambda bundle, x: (np.zeros(len(x), dtype=int), np.ones(len(x))))
    frame = frame.drop(columns=["angle"])
    frame.to_parquet(path, index=False)
    compact, info, fallback = streamDense(path, (1, 1), {"schema": []}, review, chunkSize=103)
    expected = [i for i in range(0, n, 5) if i / 30 >= 1.5 and i / 30 <= (n - 1) / 30 - 1.5]
    assert info["sample"].tolist() == expected
    assert compact.frame_id.tolist() == list(range(n))
    assert not fallback
