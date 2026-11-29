from __future__ import annotations

import logging
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QObject, QThread, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QProgressBar, QPushButton, QScrollArea, QTextEdit, QVBoxLayout, QWidget,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from aihumo.config import load_config
from aihumo.processing import process_video, processing_job_status
from aihumo.performance import observed_processing_fps
from aihumo.resource_estimation import PROFILES, apply_processing_profile, estimate_processing_resources
from .preflight import PreflightDialog, format_bytes, format_duration
from AIHMapps.shared.preferences import ParticipantPicker, PreferenceStore, PreferencesDialog
from AIHMapps.shared.app_paths import default_processed_root, user_data_dir
from .processing_resume import restore_processing_fields
from AIHMapps.shared.output_layout import (
    next_session_id, next_video_id, participant_output_root, promote_completed_output,
)
from AIHMapps.shared.subapp_style import fit_window_to_available_screen, subapp_stylesheet
from .trim_subvideos import processed_inventory

LOGGER = logging.getLogger("AIHuMoDataStudio.Mode0")

CAMERA_ANGLE_OPTIONS = [
    ("N/A", "N/A"),
    ("Front", "Front"),
    ("Side", "Side"),
    ("Rear", "Rear"),
    ("Three-quarter", "Three-quarter"),
    ("Low angle", "Low angle"),
    ("High angle", "High angle"),
    ("Camera adjustment", "Camera adjustment"),
    ("Unknown", "Unknown"),
]


class ProcessingWorker(QObject):
    progress = pyqtSignal(float, str)
    stage_progress = pyqtSignal(object)
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)
    cancelled = pyqtSignal(str)

    def __init__(self, kwargs: dict[str, Any]):
        super().__init__()
        self.kwargs = kwargs
        self.cancel_requested = False

    def cancel(self) -> None:
        self.cancel_requested = True

    def run(self) -> None:
        try:
            result = process_video(
                **self.kwargs,
                progress_callback=self.progress.emit,
                stage_progress_callback=self.stage_progress.emit,
                cancel_check=lambda: self.cancel_requested,
            )
            self.finished.emit(result)
        except InterruptedError as exc:
            self.cancelled.emit(str(exc))
        except Exception as exc:
            LOGGER.exception("Video processing failed")
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class ProcessVideoDialog(QDialog):
    """Mode 0: prepare a recording and launch crash-safe processing."""

    def __init__(self, parent=None, *, preferences: PreferenceStore | None = None,
                 output_root: str | Path | None = None, output_mode: str = "0A"):
        super().__init__(parent)
        self.setWindowTitle("AIHuMo — Process New Video")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        fit_window_to_available_screen(
            self, preferred=(920, 720), minimum=(720, 520), coverage=(0.80, 0.80)
        )
        self.result = None
        self.thread: QThread | None = None
        self.worker: ProcessingWorker | None = None
        self._finish_after_thread_stops = False
        self.config_path = PROJECT_ROOT / "configs" / "config.json"
        self.preferences = preferences or PreferenceStore(user_data_dir() / "settings.json")
        self.output_mode = str(output_mode).upper()
        self.setStyleSheet(subapp_stylesheet(
            self.preferences.values.theme, self.preferences.values.appearance_for("pipeline")
        ))

        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        form = QFormLayout(content)
        form.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        self.video_edit = QLineEdit()
        self.model_edit = QLineEdit()
        self.participant_picker = ParticipantPicker(self.preferences)
        self.participant_edit = self.participant_picker.edit
        base_output = Path(
            output_root
            or self.preferences.values.default_output_directory
            or default_processed_root()
        )
        managed_output = participant_output_root(
            base_output, self.output_mode, self.participant_edit.text()
        )
        initial_session = next_session_id(managed_output)
        self._session_id_user_edited = False
        self._video_id_user_edited = False
        self.session_edit = QLineEdit(initial_session)
        self.video_id_edit = QLineEdit(next_video_id(managed_output / initial_session))
        self._last_auto_session_id = self.session_edit.text()
        self._last_auto_video_id = self.video_id_edit.text()
        self.camera_id_edit = QLineEdit(self.preferences.values.default_camera_name or "camera_01")
        self.camera_name_edit = QLineEdit(self.preferences.values.default_camera_name)
        self.recording_date_edit = QLineEdit()
        self.exercise_edit = QLineEdit()
        self.viewpoint_edit = QLineEdit(self.preferences.values.default_viewpoint)
        self.camera_angle_combo = QComboBox()
        for label, value in CAMERA_ANGLE_OPTIONS:
            self.camera_angle_combo.addItem(label, value)
        self.camera_angle_combo.setCurrentText(self.preferences.values.default_camera_angle)
        self.environment_edit = QLineEdit()
        self.operator_edit = QLineEdit()
        self.notes_edit = QTextEdit(); self.notes_edit.setMaximumHeight(80)
        self.output_edit = QLineEdit(str(managed_output))
        self.profile_combo = QComboBox()
        for profile in PROFILES.values():
            self.profile_combo.addItem(profile.title, profile.id)
        self.profile_combo.setCurrentIndex(self.profile_combo.findData("research"))
        self.open_mode1_check = QCheckBox("Open Mode 1 automatically after successful processing")
        self.open_mode1_check.setChecked(True)

        form.addRow("Source video*", self._browse_row(self.video_edit, self.browse_video, "Video Files (*.mp4 *.mov *.avi *.mkv *.webm);;All Files (*)"))
        form.addRow("Session ID*", self.session_edit)
        form.addRow("Video ID*", self.video_id_edit)
        form.addRow("Participant ID*", self.participant_picker)
        form.addRow("Camera ID*", self.camera_id_edit)
        form.addRow("Camera name", self.camera_name_edit)
        form.addRow("Recording date", self.recording_date_edit)
        form.addRow("Exercise hint", self.exercise_edit)
        form.addRow("Viewpoint", self.viewpoint_edit)
        form.addRow("Camera angle", self.camera_angle_combo)
        form.addRow("Environment", self.environment_edit)
        form.addRow("Operator / annotator", self.operator_edit)
        form.addRow("Notes", self.notes_edit)
        form.addRow("MediaPipe model", self._browse_row(self.model_edit, self.browse_model, "MediaPipe Task (*.task);;All Files (*)"))
        form.addRow("Output root", self._browse_row(self.output_edit, self.browse_output, ""))
        form.addRow("Output profile", self.profile_combo)
        self.processed_inventory_label = QLabel()
        self.processed_inventory_label.setWordWrap(True)
        form.addRow("Processed inventory", self.processed_inventory_label)
        form.addRow("Next step", self.open_mode1_check)
        self.status = QLabel("Required: source video, participant ID, session ID, video ID, and camera ID.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.job_status = QLabel("")
        self.job_status.setWordWrap(True)
        layout.addWidget(self.job_status)
        self.progress_label = QLabel("")
        layout.addWidget(self.progress_label)
        self.video_progress_bar = QProgressBar()
        self.video_progress_bar.setRange(0, 1000)
        self.video_progress_bar.setFormat("Current video: %p%")
        layout.addWidget(self.video_progress_bar)
        self.stage_progress_bar = QProgressBar()
        self.stage_progress_bar.setRange(0, 1000)
        self.stage_progress_bar.setFormat("Current stage: %p%")
        layout.addWidget(self.stage_progress_bar)
        self.progress_metrics = QLabel("")
        self.progress_metrics.setWordWrap(True)
        layout.addWidget(self.progress_metrics)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Process Video")
        self.settings_button = self.buttons.addButton("Settings", QDialogButtonBox.ButtonRole.ActionRole)
        self.settings_button.clicked.connect(self.open_settings)
        self.buttons.accepted.connect(self.start_processing)
        self.buttons.rejected.connect(self.cancel_or_close)
        layout.addWidget(self.buttons)

        default_model = PROJECT_ROOT / "full_model" / "pose_landmarker_full.task"
        if default_model.exists():
            self.model_edit.setText(str(default_model))
        self.video_edit.textChanged.connect(self.refresh_job_status)
        self.session_edit.textEdited.connect(self._mark_session_id_edited)
        self.video_id_edit.textEdited.connect(self._mark_video_id_edited)
        self.session_edit.textChanged.connect(self.refresh_job_status)
        self.video_id_edit.textChanged.connect(self.refresh_job_status)
        self.model_edit.textChanged.connect(self.refresh_job_status)
        self.output_edit.textChanged.connect(self.refresh_job_status)
        self.profile_combo.currentIndexChanged.connect(self.refresh_job_status)
        self.output_edit.textChanged.connect(self.refresh_processed_inventory)
        self.output_edit.editingFinished.connect(self._apply_output_layout)
        self.participant_edit.textChanged.connect(self._participant_changed)
        self.refresh_processed_inventory()

    def _mark_session_id_edited(self, _value: str) -> None:
        self._session_id_user_edited = True

    def _mark_video_id_edited(self, _value: str) -> None:
        self._video_id_user_edited = True

    def _participant_changed(self, _value: str) -> None:
        self._apply_output_layout()
        self.refresh_job_status()
        self.refresh_processed_inventory()

    def _apply_output_layout(self) -> None:
        root = participant_output_root(
            self.output_edit.text().strip() or default_processed_root(),
            self.output_mode,
            self.participant_edit.text(),
        )
        if self.output_edit.text().strip() != str(root):
            self.output_edit.setText(str(root))
        if (not self._session_id_user_edited
                and self.session_edit.text() != self._last_auto_session_id):
            self._session_id_user_edited = True
        if (not self._video_id_user_edited
                and self.video_id_edit.text() != self._last_auto_video_id):
            self._video_id_user_edited = True
        if not self._session_id_user_edited:
            self._last_auto_session_id = next_session_id(root)
            self.session_edit.setText(self._last_auto_session_id)
        if not self._video_id_user_edited:
            self._last_auto_video_id = next_video_id(root / self.session_edit.text().strip())
            self.video_id_edit.setText(self._last_auto_video_id)

    def open_settings(self) -> None:
        if PreferencesDialog(self.preferences, self).exec() == QDialog.DialogCode.Accepted:
            self.setStyleSheet(subapp_stylesheet(
                self.preferences.values.theme, self.preferences.values.appearance_for("pipeline")
            ))

    @staticmethod
    def _browse_row(edit: QLineEdit, callback, file_filter: str):
        row = QWidget(); layout = QHBoxLayout(row); layout.setContentsMargins(0, 0, 0, 0)
        button = QPushButton("Browse…"); button.clicked.connect(callback)
        layout.addWidget(edit, 1); layout.addWidget(button)
        return row

    def browse_video(self):
        start_dir = self.preferences.values.default_source_directory or ""
        path, _ = QFileDialog.getOpenFileName(self, "Select source video", start_dir, "Video Files (*.mp4 *.mov *.avi *.mkv *.webm);;All Files (*)")
        if path:
            self.video_edit.setText(path)

    def restore_setup(self, video, fields):
        # Participant restoration updates the managed output branch.  Mark the
        # saved identifiers as intentional before signals can recalculate them.
        self._session_id_user_edited = True
        self._video_id_user_edited = True
        restore_processing_fields(self, fields)
        self.video_edit.setText(str(video))
        self._apply_output_layout()

    def browse_model(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select MediaPipe model", str(PROJECT_ROOT / "models"), "MediaPipe Task (*.task);;All Files (*)")
        if path:
            self.model_edit.setText(path)

    def browse_output(self):
        path = QFileDialog.getExistingDirectory(self, "Select output root", self.output_edit.text())
        if path:
            self.output_edit.setText(str(participant_output_root(
                path, self.output_mode, self.participant_edit.text()
            )))
            self._apply_output_layout()

    def refresh_processed_inventory(self):
        try:
            inventory = processed_inventory(self.output_edit.text().strip())
            self.processed_inventory_label.setText(
                f"{inventory['sessionCount']} session folder(s), "
                f"{inventory['recordingCount']} recording folder(s); "
                f"next available session: {inventory['nextSessionId']}"
            )
        except Exception as exc:
            self.processed_inventory_label.setText(f"Inventory unavailable: {type(exc).__name__}")

    def refresh_job_status(self):
        source = Path(self.video_edit.text().strip())
        model = Path(self.model_edit.text().strip())
        if not source.is_file() or not model.is_file() or not self.session_edit.text().strip() or not self.video_id_edit.text().strip():
            self.job_status.clear()
            return
        try:
            cfg = apply_processing_profile(load_config(self.config_path), self.profile_combo.currentData())
            status = processing_job_status(
                source_video=source,
                model_path=model,
                cfg=cfg,
                output_root=Path(self.output_edit.text().strip()),
                session_id=self.session_edit.text().strip(),
                video_id=self.video_id_edit.text().strip(),
            )
        except Exception as exc:
            self.job_status.setText(f"Job check failed: {type(exc).__name__}: {exc}")
            return
        if status["status"] == "resumable":
            self.job_status.setText(
                f"Existing compatible processing job found: stage={status.get('stage')}, "
                f"next frame={status.get('next_frame')}. Starting will resume it."
            )
        elif status["status"] == "complete":
            self.job_status.setText("A completed compatible processing job already exists. Results will be validated and reused.")
        elif status["status"] == "conflict":
            self.job_status.setText(status.get("message", "Existing job conflicts with current inputs."))
        elif status["status"] == "existing_artifacts_without_state":
            self.job_status.setText("Output artifacts already exist without recovery state; AIHuMo will refuse to overwrite them.")
        else:
            self.job_status.setText("No existing processing job found. A new crash-safe job will be created.")

    def start_processing(self):
        self._apply_output_layout()
        source_video = Path(self.video_edit.text().strip())
        model_path = Path(self.model_edit.text().strip())
        if not source_video.is_file():
            QMessageBox.warning(self, "Missing source video", "Select a valid source video.")
            return
        if not model_path.is_file():
            QMessageBox.warning(self, "Missing MediaPipe model", "Select a valid .task model file.")
            return
        required = {
            "participant_id": self.participant_edit.text().strip(),
            "session_id": self.session_edit.text().strip(),
            "video_id": self.video_id_edit.text().strip(),
            "camera_id": self.camera_id_edit.text().strip(),
        }
        if not all(required.values()):
            QMessageBox.warning(self, "Missing metadata", "Participant ID, Session ID, Video ID, and Camera ID are required.")
            return

        cfg = load_config(self.config_path)
        profile_id = self.profile_combo.currentData()
        effective_cfg = apply_processing_profile(cfg, profile_id)
        output_root = Path(self.output_edit.text().strip())
        optional = {
            "camera_name": self.camera_name_edit.text().strip() or None,
            "recording_date": self.recording_date_edit.text().strip() or None,
            "exercise_hint": self.exercise_edit.text().strip() or None,
            "viewpoint": self.viewpoint_edit.text().strip() or None,
            "camera_angle": self.camera_angle_combo.currentData() or "N/A",
            "environment": self.environment_edit.text().strip() or None,
            "operator": self.operator_edit.text().strip() or None,
            "notes": self.notes_edit.toPlainText().strip() or None,
        }
        optional = {key: value for key, value in optional.items() if value is not None}
        identifiers = required

        try:
            status = processing_job_status(
                source_video=source_video,
                model_path=model_path,
                cfg=effective_cfg,
                output_root=output_root,
                session_id=required["session_id"],
                video_id=required["video_id"],
                identifiers=identifiers,
            )
            if status["status"] == "conflict":
                QMessageBox.critical(self, "Processing conflict", status.get("message", "Existing job is incompatible."))
                return
            if status["status"] == "existing_artifacts_without_state":
                QMessageBox.critical(self, "Existing output", "AIHuMo will not overwrite an output directory that lacks a compatible recovery state. Choose a new session/video ID or inspect the existing directory.")
                return
        except Exception as exc:
            QMessageBox.critical(self, "Job check failed", f"{type(exc).__name__}: {exc}")
            return

        try:
            estimate = estimate_processing_resources(
                [source_video], output_root, profile=profile_id,
                feature_count=int(cfg.get("features", {}).get("estimated_feature_count", 450)),
                safety_margin_bytes=(
                    int(self.preferences.values.minimum_free_storage_gib * 1024 ** 3)
                    if self.preferences.values.minimum_free_storage_gib > 0 else None
                ),
                observed_processing_fps=observed_processing_fps(
                    output_root / ".aihumo" / "performance_history.json",
                    profile=str(profile_id),
                ),
            )
        except Exception as exc:
            QMessageBox.critical(self, "Preflight failed", f"{type(exc).__name__}: {exc}")
            return
        if PreflightDialog(estimate, self).exec() != QDialog.DialogCode.Accepted:
            return

        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.status.setText(
            "Processing in worker thread. Landmark extraction resumes from saved chunks; "
            "an interrupted MP4 restarts only its atomic encoding pass."
        )
        self.thread = QThread(self)
        self.worker = ProcessingWorker({
            "source_video": source_video,
            "model_path": model_path,
            "cfg": cfg,
            "identifiers": identifiers,
            "optional_metadata": optional,
            "output_root": output_root,
            "skeleton_line_color": self.preferences.values.skeleton_line,
            "skeleton_joint_color": self.preferences.values.skeleton_joint,
            "processing_profile_name": profile_id,
            "disk_safety_margin_bytes": estimate.safety_margin_bytes,
        })
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.stage_progress.connect(self.on_stage_progress)
        self.worker.finished.connect(self.on_finished)
        self.worker.failed.connect(self.on_failed)
        self.worker.cancelled.connect(self.on_cancelled)
        self.worker.finished.connect(self.thread.quit)
        self.worker.failed.connect(self.thread.quit)
        self.worker.cancelled.connect(self.thread.quit)
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.finished.connect(self._finish_success_after_thread)
        self.thread.start()

    def on_progress(self, fraction: float, message: str):
        self.status.setText(message)
        self.progress_label.setText(f"Progress: {fraction * 100:.1f}%")
        self.video_progress_bar.setValue(int(max(0.0, min(1.0, fraction)) * 1000))

    def on_stage_progress(self, progress) -> None:
        self.stage_progress_bar.setValue(int(progress.stage_fraction * 1000))
        self.stage_progress_bar.setFormat(
            f"{progress.stage.replace('_', ' ').title()}: %p%"
        )
        details = [f"Elapsed {format_duration(progress.elapsed_s)}"]
        if progress.estimated_remaining_s is not None:
            details.append(f"Estimated remaining {format_duration(progress.estimated_remaining_s)}")
        if progress.throughput_fps is not None:
            details.append(f"Throughput {progress.throughput_fps:.1f} FPS")
        if progress.available_storage_bytes is not None:
            details.append(f"Available storage {format_bytes(progress.available_storage_bytes)}")
        self.progress_metrics.setText("  ·  ".join(details))

    def on_finished(self, result):
        # Mode 0 is recovery-only. Once validation succeeds, move the complete
        # recording into Mode 1/A and update every displayed artifact path.
        try:
            completed_dir = promote_completed_output(result.output_dir)
            path_fields = (
                "output_dir", "landmarks_path", "features_path", "processed_video_path",
                "metadata_path", "feature_manifest_path", "quality_report_path",
                "processing_state_path", "graph_manifest_path", "annotation_suggestions_path",
                "processing_performance_path",
            )
            updates = {}
            for field in path_fields:
                value = getattr(result, field, None)
                if value is not None:
                    updates[field] = completed_dir / Path(value).relative_to(result.output_dir)
            self.result = replace(result, **updates)
        except Exception as exc:
            LOGGER.exception("Could not promote completed output to Mode 1/A")
            self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
            QMessageBox.critical(
                self, "Output promotion failed",
                f"Processing completed, but the canonical Mode 1/A output could not be created:\n{exc}",
            )
            return
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        self.status.setText("Processing complete and validated.")
        self._finish_after_thread_stops = True
        # The worker's finished signal also requests thread.quit(), but doing
        # it explicitly here makes the lifetime boundary clear. Do not call
        # accept() until QThread.finished; destroying this dialog first can
        # tear down MediaPipe/OpenCV state while the worker thread is alive.
        if self.thread is not None and self.thread.isRunning():
            self.thread.quit()
            return
        self._finish_success_after_thread()

    def _finish_success_after_thread(self):
        if not self._finish_after_thread_stops:
            return
        self._finish_after_thread_stops = False
        QMessageBox.information(
            self,
            "Processing complete",
            f"Features:\n{self.result.features_path}\n\n"
            f"Skeleton video:\n{self.result.processed_video_path}\n\n"
            f"Quality report:\n{self.result.quality_report_path}",
        )
        self.accept()

    def on_failed(self, message: str):
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        self.status.setText("Processing failed. The recovery state was preserved when possible.")
        QMessageBox.critical(self, "Processing error", message)
        self.refresh_job_status()

    def on_cancelled(self, message: str):
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        self.status.setText("Processing cancelled. Saved recovery checkpoints can be resumed later.")
        QMessageBox.information(self, "Processing cancelled", message)
        self.refresh_job_status()

    def cancel_or_close(self):
        if self.worker and self.thread and self.thread.isRunning():
            self.worker.cancel()
            self.status.setText("Cancellation requested. The current persisted checkpoint will remain recoverable.")
            self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setEnabled(False)
            return
        self.reject()

    def closeEvent(self, event):
        if self.worker and self.thread and self.thread.isRunning():
            self.cancel_or_close()
            event.ignore()
            return
        event.accept()
