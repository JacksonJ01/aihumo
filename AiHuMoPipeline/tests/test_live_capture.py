from dataclasses import replace
from pathlib import Path

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog

from app.AIHuMoDataStudio import HomeWindow
from app.live_capture import AtomicCameraRecorder, LiveCaptureDialog, record_prerecorded_video
from app.preferences import PreferenceStore


class _FakeCapture:
    def __init__(self, index):
        self.index = index
        self.released = False

    def isOpened(self):
        return not self.released

    def get(self, _property):
        return 25.0

    def read(self):
        return True, np.zeros((48, 64, 3), dtype=np.uint8)

    def release(self):
        self.released = True


class _FakeWriter:
    def __init__(self, path, *_args):
        self.path = Path(path)
        self.opened = True
        self.frames = 0

    def isOpened(self):
        return self.opened

    def write(self, _frame):
        self.frames += 1
        self.path.write_bytes(b"aihumo-camera-frame")

    def release(self):
        self.opened = False


class _FiniteFakeCapture(_FakeCapture):
    def __init__(self, index):
        super().__init__(index)
        self.remaining = 3

    def get(self, _property):
        return 3.0

    def read(self):
        if self.remaining <= 0:
            return False, None
        self.remaining -= 1
        return True, np.zeros((48, 64, 3), dtype=np.uint8)


def test_atomic_camera_recording_finalizes_without_overwriting(tmp_path, monkeypatch):
    monkeypatch.setattr("app.live_capture.cv2.VideoCapture", _FakeCapture)
    monkeypatch.setattr("app.live_capture.cv2.VideoWriter", _FakeWriter)
    monkeypatch.setattr("app.live_capture.cv2.VideoWriter_fourcc", lambda *_args: 0)
    recorder = AtomicCameraRecorder()
    recorder.open_camera(2)
    frame = recorder.read()
    output = tmp_path / "camera.mp4"
    recorder.start_recording(output, frame)
    recorder.write(frame)
    finalized = recorder.finish_recording()

    assert finalized == output
    assert output.read_bytes() == b"aihumo-camera-frame"
    assert recorder.frames_written == 2
    assert not (tmp_path / "camera.recording.mp4").exists()
    recorder.close_camera()


def test_prerecorded_source_uses_same_atomic_live_recorder(tmp_path, monkeypatch):
    monkeypatch.setattr("app.live_capture.cv2.VideoCapture", _FiniteFakeCapture)
    monkeypatch.setattr("app.live_capture.cv2.VideoWriter", _FakeWriter)
    monkeypatch.setattr("app.live_capture.cv2.VideoWriter_fourcc", lambda *_args: 0)
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    output = tmp_path / "recorded.mp4"

    result = record_prerecorded_video(source, output, preview_interval_frames=1)

    assert result.source_path == source.resolve()
    assert result.recording_path == output
    assert result.frames_written == 3
    assert output.is_file()


def test_live_capture_dialog_exposes_post_analysis_view_choice(qt_app, tmp_path):
    store = PreferenceStore(tmp_path / "settings.json")
    store.save(replace(
        store.values,
        default_output_directory=str(tmp_path / "data" / "processed"),
    ))
    dialog = LiveCaptureDialog(preferences=store)
    try:
        assert dialog.windowState() & Qt.WindowState.WindowMaximized
        assert dialog.splitter.count() == 2
        assert dialog.media_viewport.content is dialog.preview
        assert Path(dialog.output_edit.text()) == (
            tmp_path / "data" / "processed" / "Mode5" / "S0001"
            / "recordings" / "live_0001.mp4"
        )
        assert dialog.graph_variant == "2d"
        dialog.view_combo.setCurrentIndex(dialog.view_combo.findData("3d"))
        assert dialog.graph_variant == "3d"
        assert not dialog.record_button.isEnabled()
        assert not dialog.analyze_button.isEnabled()
    finally:
        dialog.close()


def test_launcher_hands_recording_to_canonical_mode_zero(qt_app, tmp_path, monkeypatch):
    recording = tmp_path / "recording.mp4"
    recording.write_bytes(b"video")

    class AcceptedCapture:
        recorded_path = recording
        graph_variant = "3d"

        def __init__(self, *_args, **_kwargs):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

    calls = []
    monkeypatch.setattr("app.AIHuMoDataStudio.LiveCaptureDialog", AcceptedCapture)
    monkeypatch.setattr(
        HomeWindow,
        "open_process",
        lambda self, **kwargs: calls.append(kwargs),
    )
    home = HomeWindow(state_dir=tmp_path / "state", processed_root=tmp_path / "processed")
    try:
        home.open_live_capture()
        assert len(calls) == 1
        assert calls[0]["auto_start"] is True
        assert calls[0]["post_process_graph"] == "3d"
        assert calls[0]["setup"]["files"]["sourceVideo"] == str(recording)
        assert calls[0]["setup"]["identifiers"]["openAnnotation"] is False
    finally:
        home.close()



def testLibraryCamera(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr("app.live_capture.cv2.VideoCapture", _FakeCapture)
    monkeypatch.setattr("app.live_capture.cv2.VideoWriter", _FakeWriter)
    store = PreferenceStore(tmp_path / "settings.json")
    store.save(replace(store.values, default_participant="Tester"))
    (tmp_path / "recordingLibrary.json").write_text('{"version":1}')
    dialog = LiveCaptureDialog(preferences=store,output_root=tmp_path)
    dialog.recorder.open_camera(2)
    dialog.latest_frame = dialog.recorder.read()
    try:
        for session in ("S0001","S0002"):
            dialog.toggle_recording()
            dialog.toggle_recording()
            folder = tmp_path/"Tester"/session/"V0001"
            assert dialog.recorded_path == folder/"original.mp4"
            assert (folder/"recording.json").is_file()
    finally:
        dialog.recorder.close_camera()
        dialog.close()
