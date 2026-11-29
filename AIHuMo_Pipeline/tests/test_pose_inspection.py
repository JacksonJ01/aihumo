from __future__ import annotations

from pathlib import Path

import aihumo.pose as pose


class _Capture:
    def __init__(self, readable_frames: int):
        self.readable_frames = readable_frames
        self.grabbed = 0

    def isOpened(self):
        return True

    def get(self, prop):
        values = {
            pose.cv2.CAP_PROP_FPS: 30.0,
            pose.cv2.CAP_PROP_FRAME_COUNT: 10.0,
            pose.cv2.CAP_PROP_FRAME_WIDTH: 1080.0,
            pose.cv2.CAP_PROP_FRAME_HEIGHT: 1920.0,
            pose.cv2.CAP_PROP_FOURCC: 0.0,
        }
        return values.get(prop, 0.0)

    def set(self, prop, value):
        return prop == pose.cv2.CAP_PROP_POS_FRAMES

    def read(self):
        return False, None

    def grab(self):
        if self.grabbed >= self.readable_frames:
            return False
        self.grabbed += 1
        return True

    def release(self):
        return None


def test_inspect_video_corrects_overreported_tail(monkeypatch, tmp_path: Path):
    source = tmp_path / "split.mov"
    source.touch()
    captures = iter((_Capture(0), _Capture(7)))
    monkeypatch.setattr(pose.cv2, "VideoCapture", lambda _path: next(captures))

    info = pose.inspect_video(source)

    assert info["declared_frame_count"] == 10
    assert info["frame_count"] == 7
    assert info["duration_s"] == 7 / 30.0
