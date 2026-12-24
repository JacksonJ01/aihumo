"""Camera recording entry point for the Mode 5 live-analysis workflow.

This module deliberately records an ordinary source video.  Final pose and
feature data are produced by Mode 0 after recording, so live capture cannot
drift away from the canonical AIHuMo feature schema or recovery pipeline.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from fractions import Fraction
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import cv2
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QSpinBox, QSplitter, QVBoxLayout, QWidget,
)

from AiHMapps.shared.app_paths import user_data_dir
from AiHMapps.shared.common import BoundedMediaViewport
from AiHMapps.shared.preferences import PreferenceStore
from AiHMapps.shared.output_layout import mode_output_root, next_artifact_path, next_session_id
from AiHMapps.shared.subapp_style import subapp_stylesheet


class LosslessWriter:
    """Preserve the exact decoded BGR pixels for derivative-sensitive work."""

    def __init__(self, path, width, height, fps):
        binary = shutil.which("ffmpeg")
        if not binary:
            raise RuntimeError("Lossless recording needs FFmpeg with libx264rgb. Choose Compact or install FFmpeg.")
        self.path = path
        self.frames = 0
        self.checkSpace()
        self.encoder = subprocess.Popen([
            binary, "-nostdin", "-loglevel", "error", "-n", "-f", "rawvideo",
            "-pixel_format", "bgr24", "-video_size", f"{width}x{height}",
            "-framerate", str(Fraction(fps).limit_denominator(100000)), "-i", "pipe:0",
            "-an", "-c:v", "libx264rgb", "-crf", "0", "-preset", "ultrafast",
            "-threads", "3", str(path),
        ], stdin=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def checkSpace(self):
        if shutil.disk_usage(self.path.parent).free < 5_500_000_000:
            raise OSError("Lossless recording needs more free space. Keep 5 GB in reserve.")

    def isOpened(self):
        return self.encoder.poll() is None

    def write(self, frame):
        if self.frames and self.frames % 30 == 0:
            self.checkSpace()
        self.encoder.stdin.write(frame.tobytes())
        self.frames += 1

    def release(self):
        try:
            self.encoder.stdin.close()
        finally:
            try:
                result = self.encoder.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.encoder.kill()
                self.encoder.wait()
                raise RuntimeError("Lossless encoder timed out. Recording was not finalized.")
        if result:
            raise RuntimeError("Lossless recording failed. Check FFmpeg libx264rgb support and free space.")


class AtomicCameraRecorder:
    """Capture camera frames and atomically finalize a playable MP4."""

    def __init__(self) -> None:
        self.capture = None
        self.writer = None
        self.final_path: Path | None = None
        self.partial_path: Path | None = None
        self.frame_size: tuple[int, int] | None = None
        self.fps = 30.0
        self.frames_written = 0

    @property
    def camera_open(self) -> bool:
        return self.capture is not None and bool(self.capture.isOpened())

    @property
    def recording(self) -> bool:
        return self.writer is not None

    def open_source(self, source: int | str | Path) -> None:
        self.close_camera()
        capture_source = int(source) if isinstance(source, int) else str(Path(source))
        capture = cv2.VideoCapture(capture_source)
        if not capture.isOpened():
            capture.release()
            raise RuntimeError(
                f"Video source {source} could not be opened. Check that the camera or file is "
                "available and not locked by another app."
            )
        self.capture = capture
        measured_fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        self.fps = measured_fps if 1.0 <= measured_fps <= 240.0 else 30.0

    def open_camera(self, camera_index: int) -> None:
        self.open_source(int(camera_index))

    def read(self):
        if not self.camera_open:
            return None
        ok, frame = self.capture.read()
        return frame if ok else None

    def start_recording(self, final_path: str | Path, first_frame, *, lossless=False) -> None:
        if not self.camera_open:
            raise RuntimeError("Start the camera before recording.")
        if first_frame is None or getattr(first_frame, "ndim", 0) != 3:
            raise RuntimeError("A camera frame is not available yet.")
        final_path = Path(final_path).expanduser()
        if final_path.suffix.casefold() != ".mp4":
            final_path = final_path.with_suffix(".mp4")
        final_path.parent.mkdir(parents=True, exist_ok=True)
        if final_path.exists():
            raise FileExistsError(f"The recording already exists: {final_path}")
        partial_path = final_path.with_name(f"{final_path.stem}.recording.mp4")
        if partial_path.exists():
            raise FileExistsError(f"An unfinished recording already exists: {partial_path}")
        height, width = first_frame.shape[:2]
        writer = LosslessWriter(partial_path, width, height, self.fps) if lossless else cv2.VideoWriter(
            str(partial_path), cv2.VideoWriter_fourcc(*"mp4v"), self.fps, (width, height)
        )
        if not writer.isOpened():
            writer.release()
            raise RuntimeError("The MP4 recorder could not be initialized for this camera.")
        self.writer = writer
        self.final_path = final_path
        self.partial_path = partial_path
        self.frame_size = (width, height)
        self.frames_written = 0
        self.write(first_frame)

    def write(self, frame) -> None:
        if not self.recording:
            return
        height, width = frame.shape[:2]
        if (width, height) != self.frame_size:
            frame = cv2.resize(frame, self.frame_size)
        try:
            self.writer.write(frame)
        except (OSError, cv2.error):
            failed, self.writer = self.writer, None
            failed.release()
            raise
        self.frames_written += 1

    def finish_recording(self) -> Path:
        if not self.recording or self.partial_path is None or self.final_path is None:
            raise RuntimeError("No recording is in progress.")
        writer, partial, final = self.writer, self.partial_path, self.final_path
        self.writer = None
        writer.release()
        if self.frames_written <= 0 or not partial.is_file() or partial.stat().st_size <= 0:
            raise RuntimeError("No camera frames were written; the recording was not finalized.")
        if final.exists():
            raise FileExistsError(f"Recording destination already exists. Kept {partial}")
        if os.name == "nt":
            os.rename(partial, final)
        else:
            os.link(partial, final)
            partial.unlink()
        self.partial_path = None
        return final

    def close_camera(self) -> None:
        if self.writer is not None:
            self.writer.release()
            self.writer = None
        if self.capture is not None:
            self.capture.release()
            self.capture = None


@dataclass(frozen=True)
class PrerecordedCaptureResult:
    """Summary of a file replayed through the live recorder."""

    source_path: Path
    recording_path: Path
    frames_written: int
    expected_frames: int
    fps: float


def record_prerecorded_video(
    source_path: str | Path,
    recording_path: str | Path,
    *,
    progress_callback: Callable[[float, str], None] | None = None,
    preview_callback: Callable[[object, float], None] | None = None,
    preview_interval_frames: int = 150,
    lossless: bool = False,
    cancel_check: Callable[[], bool] | None = None,
) -> PrerecordedCaptureResult:
    """Replay every frame through the same atomic writer used by a live camera.

    This is intentionally a QA entry point, not a second processing pipeline.
    The finalized MP4 is still handed to Mode 0 for landmark and feature
    generation. Reading as fast as possible keeps a multi-minute recording test
    practical without changing frame order, FPS, or the recording code path.
    """

    source = Path(source_path).expanduser().resolve(strict=True)
    destination = Path(recording_path).expanduser()
    recorder = AtomicCameraRecorder()
    recorder.open_source(source)
    expected_frames = int(recorder.capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    interval = max(1, int(preview_interval_frames))
    try:
        first_frame = recorder.read()
        if first_frame is None:
            raise RuntimeError(f"The prerecorded source has no readable frames: {source}")
        recorder.start_recording(destination, first_frame, lossless=lossless)
        if preview_callback is not None:
            preview_callback(first_frame, 1.0 / max(expected_frames, 1))
        while True:
            if cancel_check is not None and cancel_check():
                raise InterruptedError("Prerecorded live-capture QA was cancelled.")
            frame = recorder.read()
            if frame is None:
                break
            recorder.write(frame)
            completed = recorder.frames_written
            fraction = completed / max(expected_frames, completed, 1)
            if preview_callback is not None and (
                completed % interval == 0 or completed >= expected_frames
            ):
                preview_callback(frame, fraction)
            if progress_callback is not None and (
                completed % interval == 0 or completed >= expected_frames
            ):
                progress_callback(
                    min(1.0, fraction),
                    f"Replaying prerecorded source as live capture: {completed:,} / "
                    f"{expected_frames:,} frames",
                )
        finalized = recorder.finish_recording()
        if progress_callback is not None:
            progress_callback(1.0, f"Live recording finalized: {recorder.frames_written:,} frames")
        return PrerecordedCaptureResult(
            source_path=source,
            recording_path=finalized,
            frames_written=recorder.frames_written,
            expected_frames=expected_frames,
            fps=recorder.fps,
        )
    finally:
        recorder.close_camera()


class LiveCaptureDialog(QDialog):
    """Preview and record a camera source before canonical Mode 0 analysis."""

    def __init__(self, parent=None, *, preferences: PreferenceStore,
                 output_root: str | Path | None = None):
        super().__init__(parent)
        self.preferences = preferences
        configured = output_root or preferences.values.default_output_directory or user_data_dir() / "data" / "processed"
        self.output_root = mode_output_root(configured, "5A")
        from aihumo.recordings import managed
        from AiHMapps.shared.output_layout import participant_output_root
        self.recordingLibrary = managed(self.output_root)
        if self.recordingLibrary:
            self.output_root = participant_output_root(self.output_root, "5A", preferences.values.default_participant)
        self.output_session_id = next_session_id(self.output_root)
        self.setWindowTitle("AIHuMo — Record & Analyze")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.setWindowState(Qt.WindowState.WindowMaximized)
        self.setStyleSheet(subapp_stylesheet(
            preferences.values.theme, preferences.values.appearance_for("pipeline")
        ))
        self.recorder = AtomicCameraRecorder()
        self.recorded_path: Path | None = None
        self.latest_frame = None
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._read_camera)
        self.finished.connect(self._cleanup)

        root = QVBoxLayout(self)
        header = QHBoxLayout()
        back = QPushButton("Back to AIHuMo Pipeline")
        back.clicked.connect(self.reject)
        header.addWidget(back)
        title = QLabel("Mode 5 · Live Record & Analyze")
        title.setObjectName("subAppTitle")
        header.addWidget(title, 1)
        self.overlay_button = QPushButton("Display Overlay")
        self.overlay_button.setEnabled(False)
        self.overlay_button.setToolTip("Angle overlays become available after Mode 0 validates the recording.")
        self.skeleton_button = QPushButton("Show Skeleton")
        self.skeleton_button.setEnabled(False)
        self.skeleton_button.setToolTip("Skeleton display becomes available in the processed graph viewer.")
        header.addWidget(self.overlay_button)
        header.addWidget(self.skeleton_button)
        root.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        self.preview = QLabel("Start the camera to preview your recording.")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet("QLabel { border: 1px solid #536985; border-radius: 12px; }")
        self.media_viewport = BoundedMediaViewport(self.preview, height_fraction=0.56)
        left_layout.addWidget(self.media_viewport, 1)
        self.status = QLabel("Camera is off.")
        self.status.setWordWrap(True)
        left_layout.addWidget(self.status)
        controls = QHBoxLayout()
        self.camera_button = QPushButton("Start Camera")
        self.camera_button.clicked.connect(self.toggle_camera)
        self.record_button = QPushButton("Start Recording")
        self.record_button.setEnabled(False)
        self.record_button.clicked.connect(self.toggle_recording)
        controls.addWidget(self.camera_button)
        controls.addWidget(self.record_button)
        controls.addStretch(1)
        left_layout.addLayout(controls)
        splitter.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        frame_status = QLabel("Live source · graphs are generated after recording")
        frame_status.setObjectName("subAppDescription")
        frame_status.setWordWrap(True)
        right_layout.addWidget(frame_status)
        setup = QGroupBox("Recording and analysis setup")
        form = QFormLayout(setup)
        self.camera_index = QSpinBox()
        self.camera_index.setRange(0, 15)
        self.camera_index.setValue(0)
        self.view_combo = QComboBox()
        self.view_combo.addItem("2D graphs", "2d")
        self.view_combo.addItem("3D pose + graphs", "3d")
        self.output_edit = QLineEdit(str(self._suggested_path()))
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse_output)
        output_row = QWidget()
        output_layout = QHBoxLayout(output_row)
        output_layout.setContentsMargins(0, 0, 0, 0)
        output_layout.addWidget(self.output_edit, 1)
        output_layout.addWidget(browse)
        form.addRow("Camera", self.camera_index)
        self.captureFormat = QComboBox()
        self.captureFormat.addItem("Compact MP4 (lossy)", False)
        self.captureFormat.addItem("Lossless RGB MP4 (large)", True)
        self.captureFormat.setToolTip("Lossless preserves decoded pixels for motion derivatives. Requires FFmpeg and extra disk space.")
        form.addRow("Recording format", self.captureFormat)
        form.addRow("Open after analysis", self.view_combo)
        form.addRow("Save source video", output_row)
        note = QLabel(
            "Use Lossless RGB for motion derivatives. It needs FFmpeg, more storage and a fast disk. "
            "Compact recording may change fine motion. Graphs and pose data are available after "
            "you stop and run Mode 0 analysis."
        )
        note.setWordWrap(True)
        form.addRow(note)
        right_layout.addWidget(setup)
        self.analysis_placeholder = QLabel(
            "The synchronized 2D or 3D graph layout will open here after the recording is "
            "finalized and processed. The feature Parquet remains the canonical source."
        )
        self.analysis_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.analysis_placeholder.setWordWrap(True)
        self.analysis_placeholder.setStyleSheet(
            "QLabel { border: 1px solid #536985; border-radius: 12px; padding: 24px; }"
        )
        right_layout.addWidget(self.analysis_placeholder, 1)
        self.analyze_button = QPushButton("Analyze Recording")
        self.analyze_button.setEnabled(False)
        self.analyze_button.clicked.connect(self.accept)
        right_layout.addWidget(self.analyze_button)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 5)
        splitter.setStretchFactor(1, 7)
        splitter.setSizes([500, 700])
        root.addWidget(splitter, 1)
        self.splitter = splitter

    @property
    def graph_variant(self) -> str:
        return str(self.view_combo.currentData() or "2d")

    def _suggested_path(self) -> Path:
        if self.recordingLibrary:
            return self.output_root / self.output_session_id / "V0001/original.mp4"
        recordings = self.output_root / self.output_session_id / "recordings"
        return next_artifact_path(recordings, "live", ".mp4")

    def _browse_output(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save camera recording", self.output_edit.text(), "MP4 Video (*.mp4)"
        )
        if path:
            self.output_edit.setText(path)

    def toggle_camera(self) -> None:
        if self.recorder.camera_open:
            if self.recorder.recording:
                QMessageBox.information(self, "Recording in progress", "Stop the recording before closing the camera.")
                return
            self.timer.stop()
            self.recorder.close_camera()
            self.camera_button.setText("Start Camera")
            self.record_button.setEnabled(False)
            self.preview.setPixmap(QPixmap())
            self.preview.setText("Camera is off.")
            self.status.setText("Camera is off.")
            return
        try:
            self.recorder.open_camera(self.camera_index.value())
        except Exception as exc:
            QMessageBox.warning(self, "Camera unavailable", str(exc))
            return
        self.timer.start(max(1, round(1000 / self.recorder.fps)))
        self.camera_button.setText("Stop Camera")
        self.record_button.setEnabled(True)
        self.status.setText("Camera preview is active. Press Start Recording when ready.")

    def finishCapture(self):
        self.captureFormat.setEnabled(True)
        path = Path(self.recorder.finish_recording())
        if self.recordingLibrary and path == self._suggested_path():
            from aihumo.recordings import prepareOriginal
            prepareOriginal(path, path.parent, dict(participant_id=self.output_root.name,
                            session_id=self.output_session_id, video_id="V0001"))
        return path

    def toggle_recording(self) -> None:
        if self.recorder.recording:
            try:
                self.recorded_path = self.finishCapture()
            except Exception as exc:
                QMessageBox.critical(self, "Could not finalize recording", str(exc))
                return
            self.record_button.setText("Start New Recording")
            self.analyze_button.setEnabled(True)
            self.status.setText(
                f"Saved {self.recorder.frames_written:,} frames to {self.recorded_path}. "
                "Choose Analyze Recording to run Mode 0 and open the selected viewer."
            )
            self.analysis_placeholder.setText(
                "Recording saved. Select Analyze Recording to calculate features and open the "
                f"{self.view_combo.currentText()} viewer."
            )
            return
        try:
            self.recorded_path = None
            if self.recordingLibrary and Path(self.output_edit.text().strip()) == self._suggested_path() and self._suggested_path().exists():
                self.output_session_id = next_session_id(self.output_root)
                self.output_edit.setText(str(self._suggested_path()))
            self.recorder.start_recording(self.output_edit.text().strip(), self.latest_frame,
                                          lossless=self.captureFormat.currentData())
            self.captureFormat.setEnabled(False)
        except Exception as exc:
            QMessageBox.warning(self, "Could not start recording", str(exc))
            return
        self.record_button.setText("Stop Recording")
        self.analyze_button.setEnabled(False)
        self.status.setText("Recording… Stop when finished. The source video is finalized before analysis begins.")

    def _read_camera(self) -> None:
        frame = self.recorder.read()
        if frame is None:
            self.status.setText("The camera stopped returning frames. Stop and restart the camera.")
            return
        self.latest_frame = frame
        if self.recorder.recording:
            try:
                self.recorder.write(frame)
            except (OSError, RuntimeError, cv2.error) as exc:
                self.record_button.setText("Start Recording")
                self.captureFormat.setEnabled(True)
                self.status.setText(f"Recording interrupted. Partial file retained. {exc}")
                return
        self._display_frame(frame)

    def _display_frame(self, frame) -> None:
        """Render one BGR frame in the fixed live-preview viewport."""
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        height, width, channels = rgb.shape
        image = QImage(rgb.data, width, height, channels * width, QImage.Format.Format_RGB888).copy()
        pixmap = QPixmap.fromImage(image).scaled(
            self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        self.preview.setPixmap(pixmap)

    def reject(self) -> None:
        if self.recorder.recording:
            choice = QMessageBox.question(
                self, "Stop recording?", "Stop and preserve the current recording before closing?"
            )
            if choice != QMessageBox.StandardButton.Yes:
                return
            try:
                self.recorded_path = self.finishCapture()
            except Exception as exc:
                QMessageBox.critical(self, "Could not finalize recording", str(exc))
                return
        super().reject()

    def closeEvent(self, event) -> None:
        if self.recorder.recording:
            event.ignore()
            self.reject()
            return
        self.timer.stop()
        self.recorder.close_camera()
        event.accept()

    def _cleanup(self, _result: int) -> None:
        self.timer.stop()
        self.recorder.close_camera()

