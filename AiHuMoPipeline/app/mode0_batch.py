from __future__ import annotations

"""Batch Mode 0 processing for one participant across multiple session folders.

The batch dialog deliberately keeps shared metadata separate from recording
identity.  A selected folder represents one session; every video discovered
under that folder receives a unique video ID and is processed independently.
This prevents a convenient multi-folder action from accidentally merging
recordings or creating one ambiguous Parquet file for several videos.
"""

import logging
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QObject, QSignalBlocker, QThread, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from aihumo.config import load_config
from aihumo.batch_manifest import BatchManifest
from aihumo.processing import process_video, processing_job_status
from aihumo.performance import observed_processing_fps
from aihumo.resource_estimation import (
    PROFILES, DiskSpaceGuard, InsufficientStorageError, apply_processing_profile,
    estimate_processing_resources, estimate_video_peak_bytes,
)
from .preflight import PreflightDialog, format_bytes, format_duration
from AiHMapps.shared.preferences import ParticipantPicker, PreferenceStore, PreferencesDialog
from AiHMapps.shared.app_paths import default_processed_root, user_data_dir
from .processing_resume import processing_fields, restore_processing_fields
from AiHMapps.shared.output_layout import (
    next_session_id, next_video_id, participant_output_root, retainCompletedOutput,
)
from AiHMapps.shared.subapp_style import fit_window_to_available_screen, subapp_stylesheet
from .trim_subvideos import processed_inventory

LOGGER = logging.getLogger("AIHuMoDataStudio.Mode0Batch")

VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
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


def safe_identifier(value: str, fallback: str) -> str:
    """Make a stable filesystem-safe ID without silently returning an empty ID."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", value.strip()).strip("_-")
    return cleaned or fallback


def discover_session_videos(folder: str | Path) -> list[Path]:
    """Return videos below *folder* in deterministic order, without duplicates."""
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        return []
    found: dict[str, Path] = {}
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS:
            if any(part.name in {"history", "exports", ".processing"} for part in path.parents):
                continue
            if (path.parent / "recording.json").is_file() and path.stem != "original":
                continue
            found[str(path.resolve()).casefold()] = path.resolve()
    return sorted(found.values(), key=lambda path: str(path).casefold())


def unique_video_id(stem: str, used: set[str]) -> str:
    base = safe_identifier(stem, "video")
    candidate = base
    suffix = 2
    while candidate.casefold() in {item.casefold() for item in used}:
        candidate = f"{base}_{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def infer_camera_angle(stem: str) -> str:
    """Infer only an explicit filename hint; otherwise leave the value N/A."""
    normalized = re.sub(r"[^a-z0-9]+", "_", stem.casefold())
    tokens = set(filter(None, normalized.split("_")))
    if "three_quarter" in normalized or "threequarter" in normalized or "3q" in tokens:
        return "Three-quarter"
    for token, label in (
        ("front", "Front"),
        ("side", "Side"),
        ("rear", "Rear"),
        ("back", "Rear"),
        ("low", "Low angle"),
        ("high", "High angle"),
    ):
        if token in tokens:
            return label
    return "N/A"


@dataclass
class BatchRecording:
    folder: Path
    session_id: str
    source_video: Path
    video_id: str
    camera_id: str
    camera_angle: str


class BatchProcessingWorker(QObject):
    progress = pyqtSignal(float, float, str)
    stage_progress = pyqtSignal(object)
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)
    cancelled = pyqtSignal(str)
    paused = pyqtSignal(str)

    def __init__(
        self,
        jobs: list[dict[str, Any]],
        frame_weights: list[float] | None = None,
        *,
        manifest_path: str | Path | None = None,
        projected_peak_bytes: list[int] | None = None,
    ):
        super().__init__()
        self.jobs = jobs
        supplied = frame_weights or [1] * len(jobs)
        if len(supplied) != len(jobs):
            raise ValueError("Batch frame weights must match the number of jobs.")
        self.frame_weights = [max(1.0, float(weight)) for weight in supplied]
        self.manifest_path = Path(manifest_path) if manifest_path is not None else None
        supplied_peaks = projected_peak_bytes or [0] * len(jobs)
        if len(supplied_peaks) != len(jobs):
            raise ValueError("Projected peak estimates must match the number of jobs.")
        self.projected_peak_bytes = [max(0, int(value)) for value in supplied_peaks]
        self.cancel_requested = False

    @staticmethod
    def _duration_text(seconds: float | None) -> str:
        if seconds is None or seconds < 0 or not float(seconds) < float("inf"):
            return "calculating…"
        rounded = int(round(seconds))
        hours, remainder = divmod(rounded, 3600)
        minutes, secs = divmod(remainder, 60)
        if hours:
            return f"{hours}h {minutes:02d}m"
        if minutes:
            return f"{minutes}m {secs:02d}s"
        return f"{secs}s"

    @staticmethod
    def _eta(elapsed: float, fraction: float) -> float | None:
        if elapsed < 0.25 or fraction < 0.01:
            return None
        return elapsed * max(0.0, 1.0 - fraction) / max(fraction, 1e-9)

    def cancel(self) -> None:
        self.cancel_requested = True

    def run(self) -> None:
        results = []
        total = max(1, len(self.jobs))
        total_weight = max(1, sum(self.frame_weights))
        completed_weight = 0
        completed_output_bytes = 0
        batch_started = time.monotonic()
        manifest: BatchManifest | None = None
        active_index: int | None = None
        try:
            if self.manifest_path is not None:
                manifest = BatchManifest.load(self.manifest_path)
            if manifest is not None:
                manifest.set_batch_status("running")
            for index, job in enumerate(self.jobs):
                if self.cancel_requested:
                    raise InterruptedError("Batch processing was cancelled before the next recording.")
                name = f"{job['identifiers']['session_id']}/{job['identifiers']['video_id']}"
                reserve = max(0, int(job.get("disk_safety_margin_bytes", 0)))
                if job.get("output_root") is not None:
                    try:
                        DiskSpaceGuard(job["output_root"], minimum_free_bytes=reserve).check_projected(
                            self.projected_peak_bytes[index], name,
                        )
                    except InsufficientStorageError as exc:
                        if manifest is not None:
                            manifest.update_job(
                                index, status="paused_storage", stage="queued", error=str(exc),
                            )
                            manifest.set_batch_status("paused_storage")
                        self.paused.emit(str(exc))
                        return
                active_index = index
                weight = self.frame_weights[index]
                video_started = time.monotonic()
                last_manifest_update = 0.0
                last_manifest_stage: str | None = None
                if manifest is not None:
                    manifest.update_job(index, status="running", stage="inspection_and_decoding")

                def emit_progress(fraction: float, message: str) -> None:
                    current = max(0.0, min(1.0, fraction))
                    overall = (completed_weight + weight * current) / total_weight
                    now = time.monotonic()
                    current_eta = self._eta(now - video_started, current)
                    batch_eta = self._eta(now - batch_started, overall)
                    summary = (
                        f"Video {index + 1}/{total} · {name} · Current {current * 100:.1f}% "
                        f"(ETA {self._duration_text(current_eta)}) · Batch {overall * 100:.1f}% "
                        f"(ETA {self._duration_text(batch_eta)})"
                    )
                    self.progress.emit(overall, current, f"{summary}\n{message}")

                def on_progress(fraction: float, message: str) -> None:
                    emit_progress(fraction, message)

                def on_stage_progress(progress) -> None:
                    nonlocal last_manifest_update, last_manifest_stage
                    current = max(0.0, min(1.0, progress.video_fraction))
                    overall = (completed_weight + weight * current) / total_weight
                    self.stage_progress.emit({
                        "video_index": index + 1,
                        "video_total": total,
                        "video_name": name,
                        "overall_fraction": overall,
                        "progress": progress,
                    })
                    now = time.monotonic()
                    stage_changed = progress.stage != last_manifest_stage
                    if manifest is not None and (stage_changed or now - last_manifest_update >= 2.0 or current >= 1.0):
                        manifest.update_job(
                            index,
                            stage=progress.stage,
                            progress=current,
                            completed_stage=(last_manifest_stage if stage_changed else None),
                        )
                        last_manifest_update = now
                        last_manifest_stage = progress.stage

                emit_progress(0.0, "Preparing recording")
                result = process_video(
                    **job,
                    progress_callback=on_progress,
                    stage_progress_callback=on_stage_progress,
                    cancel_check=lambda: self.cancel_requested,
                )
                # Mode 0 remains the canonical owner of processing artifacts.
                # Later modes reference this result without relocating it.
                retainCompletedOutput(result.output_dir)
                results.append(result)
                result_output_dir = getattr(result, "output_dir", None)
                actual_output_bytes = sum(
                    path.stat().st_size
                    for path in Path(result_output_dir).rglob("*")
                    if path.is_file() and ".processing" not in path.parts
                ) if result_output_dir is not None else 0
                completed_output_bytes += actual_output_bytes
                if manifest is not None:
                    manifest.update_job(
                        index,
                        status="completed",
                        stage="completed",
                        progress=1.0,
                        completed_stage=last_manifest_stage,
                        result=result,
                    )
                emit_progress(
                    1.0,
                    f"Recording complete and validated · Actual output {actual_output_bytes / (1024 ** 2):.1f} MB "
                    f"· Completed batch outputs {completed_output_bytes / (1024 ** 2):.1f} MB",
                )
                completed_weight += weight
                active_index = None
            if manifest is not None:
                manifest.set_batch_status("completed")
            self.finished.emit(results)
        except InterruptedError as exc:
            if manifest is not None:
                if active_index is not None:
                    manifest.update_job(active_index, status="cancelled", error=str(exc))
                manifest.set_batch_status("cancelled")
            self.cancelled.emit(str(exc))
        except Exception as exc:
            LOGGER.exception("Batch video processing failed")
            if manifest is not None:
                if active_index is not None:
                    manifest.update_job(
                        active_index,
                        status="failed",
                        error=f"{type(exc).__name__}: {exc}",
                    )
                manifest.set_batch_status("failed")
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class BatchSessionDialog(QDialog):
    """Select multiple session folders and process them with shared metadata."""

    def __init__(self, parent=None, *, preferences: PreferenceStore | None = None,
                 output_root: str | Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("AIHuMo — Process Multiple Session Folders")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.setWindowFlag(Qt.WindowType.WindowMinimizeButtonHint)
        fit_window_to_available_screen(
            self, preferred=(1080, 760), minimum=(760, 520), coverage=(0.80, 0.80)
        )
        self.preferences = preferences or PreferenceStore(user_data_dir() / "settings.json")
        self.setStyleSheet(subapp_stylesheet(
            self.preferences.values.theme, self.preferences.values.appearance_for("pipeline")
        ))
        self.results: list[Any] = []
        self.thread: QThread | None = None
        self.worker: BatchProcessingWorker | None = None
        self._finish_after_thread_stops = False
        self.config_path = PROJECT_ROOT / "configs" / "config.json"
        self._folders: list[Path] = []
        self._session_ids: dict[Path, str] = {}
        self._recordings: list[BatchRecording] = []

        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        description = QLabel(
            "Each selected folder becomes one session. Videos inside a folder are "
            "processed independently; participant and camera metadata below is shared. "
            "A batch session may contain any number of videos; Mode 1B alignment later uses exactly two."
        )
        description.setWordWrap(True)
        body.addWidget(description)

        folder_buttons = QHBoxLayout()
        self.add_folder_button = QPushButton("Add session folder…")
        self.remove_folder_button = QPushButton("Remove selected")
        self.add_folder_button.clicked.connect(self.add_folder)
        self.remove_folder_button.clicked.connect(self.remove_selected_folder)
        folder_buttons.addWidget(self.add_folder_button)
        folder_buttons.addWidget(self.remove_folder_button)
        folder_buttons.addStretch(1)
        body.addLayout(folder_buttons)

        self.folder_list = QListWidget()
        self.folder_list.setMinimumHeight(130)
        body.addWidget(self.folder_list)

        recordings_description = QLabel(
            "Recordings found. Each row is processed separately. For multiple camera angles "
            "in one session, set the Camera ID and Camera angle on each row. Rows default to "
            "distinct camera IDs; obvious filename hints such as front/side are detected."
        )
        recordings_description.setWordWrap(True)
        body.addWidget(recordings_description)
        self.recording_table = QTableWidget(0, 5)
        self.recording_table.setHorizontalHeaderLabels([
            "Session", "Video ID", "Source video", "Camera ID", "Camera angle"
        ])
        self.recording_table.setMinimumHeight(180)
        self.recording_table.setAlternatingRowColors(True)
        self.recording_table.setEditTriggers(
            QTableWidget.EditTrigger.DoubleClicked
            | QTableWidget.EditTrigger.EditKeyPressed
            | QTableWidget.EditTrigger.SelectedClicked
        )
        header = self.recording_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        body.addWidget(self.recording_table)

        form = QFormLayout()
        self.participant_picker = ParticipantPicker(self.preferences)
        self.participant_edit = self.participant_picker.edit
        self.camera_id_edit = QLineEdit(self.preferences.values.default_camera_name or "camera_01")
        self.camera_name_edit = QLineEdit(self.preferences.values.default_camera_name)
        self.camera_angle_combo = QComboBox()
        for label, value in CAMERA_ANGLE_OPTIONS:
            self.camera_angle_combo.addItem(label, value)
        self.camera_angle_combo.setCurrentText(self.preferences.values.default_camera_angle)
        self.apply_camera_defaults_button = QPushButton("Apply shared camera defaults to all rows")
        self.apply_camera_defaults_button.clicked.connect(self.apply_camera_defaults)
        self.recording_date_edit = QLineEdit()
        self.environment_edit = QLineEdit()
        self.operator_edit = QLineEdit()
        self.notes_edit = QTextEdit()
        self.notes_edit.setMaximumHeight(70)
        self.model_edit = QLineEdit()
        base_output = Path(
            output_root
            or self.preferences.values.default_output_directory
            or default_processed_root()
        )
        self.output_edit = QLineEdit(str(participant_output_root(
            base_output, "0B", self.participant_edit.text()
        )))
        self.profile_combo = QComboBox()
        for profile in PROFILES.values():
            self.profile_combo.addItem(profile.title, profile.id)
        self.profile_combo.setCurrentIndex(self.profile_combo.findData("research"))
        self.open_mode1_check = QCheckBox("Open the first completed recording in Mode 1")
        self.open_mode1_check.setChecked(True)
        form.addRow("Participant ID*", self.participant_picker)
        form.addRow("Camera ID*", self.camera_id_edit)
        form.addRow("Camera name", self.camera_name_edit)
        form.addRow("Camera angle", self.camera_angle_combo)
        form.addRow("Per-recording camera values", self.apply_camera_defaults_button)
        form.addRow("Recording date", self.recording_date_edit)
        form.addRow("Environment", self.environment_edit)
        form.addRow("Operator / annotator", self.operator_edit)
        form.addRow("Shared notes", self.notes_edit)
        form.addRow("MediaPipe model", self._browse_row(self.model_edit, self.browse_model, "MediaPipe Task (*.task);;All Files (*)"))
        form.addRow("Output root", self._browse_row(self.output_edit, self.browse_output, ""))
        form.addRow("Output profile", self.profile_combo)
        self.processed_inventory_label = QLabel()
        self.processed_inventory_label.setWordWrap(True)
        form.addRow("Processed inventory", self.processed_inventory_label)
        form.addRow("Next step", self.open_mode1_check)
        body.addLayout(form)

        self.status = QLabel("Add at least one session folder and provide the participant ID.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.current_progress_bar = QProgressBar()
        self.current_progress_bar.setRange(0, 1000)
        self.current_progress_bar.setValue(0)
        self.current_progress_bar.setFormat("Current video: %p%")
        layout.addWidget(self.current_progress_bar)
        self.stage_progress_bar = QProgressBar()
        self.stage_progress_bar.setRange(0, 1000)
        self.stage_progress_bar.setValue(0)
        self.stage_progress_bar.setFormat("Current stage: %p%")
        layout.addWidget(self.stage_progress_bar)
        self.batch_progress_bar = QProgressBar()
        self.batch_progress_bar.setRange(0, 1000)
        self.batch_progress_bar.setValue(0)
        self.batch_progress_bar.setFormat("Overall batch: %p%")
        layout.addWidget(self.batch_progress_bar)
        self.progress_metrics = QLabel("")
        self.progress_metrics.setWordWrap(True)
        layout.addWidget(self.progress_metrics)
        # Backward-compatible alias for code that previously addressed the
        # single aggregate progress bar.
        self.progress_bar = self.batch_progress_bar

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Process folders")
        self.settings_button = self.buttons.addButton("Settings", QDialogButtonBox.ButtonRole.ActionRole)
        self.settings_button.clicked.connect(self.open_settings)
        self.buttons.accepted.connect(self.start_processing)
        self.buttons.rejected.connect(self.cancel_or_close)
        layout.addWidget(self.buttons)

        default_model = PROJECT_ROOT / "full_model" / "pose_landmarker_full.task"
        if default_model.exists():
            self.model_edit.setText(str(default_model))
        self.output_edit.textChanged.connect(self.refresh_processed_inventory)
        self.output_edit.editingFinished.connect(self._apply_output_layout)
        self.participant_edit.textChanged.connect(
            lambda _value: self._apply_output_layout(reset_sessions=True)
        )
        self.refresh_processed_inventory()
        self.refresh_recording_table()

    def open_settings(self) -> None:
        if PreferencesDialog(self.preferences, self).exec() == QDialog.DialogCode.Accepted:
            self.setStyleSheet(subapp_stylesheet(
                self.preferences.values.theme, self.preferences.values.appearance_for("pipeline")
            ))

    @staticmethod
    def _browse_row(edit: QLineEdit, callback, file_filter: str):
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        button = QPushButton("Browse…")
        button.clicked.connect(callback)
        row_layout.addWidget(edit, 1)
        row_layout.addWidget(button)
        return row

    def add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Select a session folder", self.preferences.values.default_source_directory or ""
        )
        if not folder:
            return
        path = Path(folder).expanduser().resolve()
        if path in self._folders:
            return
        videos = discover_session_videos(path)
        if not videos:
            QMessageBox.warning(self, "No videos found", f"No supported videos were found under:\n{path}")
            return
        self._folders.append(path)
        self.refresh_folder_list()

    def remove_selected_folder(self) -> None:
        row = self.folder_list.currentRow()
        if row < 0:
            return
        self._folders.pop(row)
        self.refresh_folder_list()

    def resume_setup(self):
        fields = processing_fields(self)
        fields["folders"] = [{"path": str(path), "session": self._session_ids[path]} for path in self._folders]
        fields["recordings"] = [
            {"folder": str(row.folder), "session": row.session_id, "source": str(row.source_video),
             "videoId": row.video_id, "cameraId": row.camera_id, "cameraAngle": row.camera_angle}
            for row in self._recordings_from_table()
        ]
        return fields

    def restore_setup(self, fields):
        restore_processing_fields(self, fields)
        restored_root = participant_output_root(
            self.output_edit.text().strip() or default_processed_root(),
            "0B",
            self.participant_edit.text(),
        )
        with QSignalBlocker(self.output_edit):
            self.output_edit.setText(str(restored_root))
        self._session_ids = {Path(folder["path"]): folder["session"] for folder in fields["folders"]}
        self._folders = list(self._session_ids)
        self._recordings = [
            BatchRecording(Path(row["folder"]), row["session"], Path(row["source"]), row["videoId"],
                           row["cameraId"], row["cameraAngle"])
            for row in fields["recordings"]
        ]
        self.refresh_folder_list()
        self.refresh_processed_inventory()

    def refresh_folder_list(self) -> None:
        self.refresh_recording_table()
        self.folder_list.clear()
        for folder in self._folders:
            count = sum(recording.folder == folder for recording in self._recordings)
            self.folder_list.addItem(f"{self._session_ids[folder]}  |  {folder}  |  {count} video(s)")
        self.status.setText(
            f"{len(self._folders)} session folder(s) selected; {len(self._recordings)} recording(s) found."
            if self._folders else "Add at least one session folder and provide the participant ID."
        )

    def browse_model(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select MediaPipe model", str(PROJECT_ROOT / "models"), "MediaPipe Task (*.task);;All Files (*)")
        if path:
            self.model_edit.setText(path)

    def browse_output(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select output root", self.output_edit.text())
        if path:
            self.output_edit.setText(str(participant_output_root(
                path, "0B", self.participant_edit.text()
            )))
            self._apply_output_layout(reset_sessions=True)

    def _apply_output_layout(self, *, reset_sessions: bool = False) -> None:
        root = participant_output_root(
            self.output_edit.text().strip() or default_processed_root(),
            "0B",
            self.participant_edit.text(),
        )
        if self.output_edit.text().strip() != str(root):
            self.output_edit.setText(str(root))
            reset_sessions = True
        if reset_sessions:
            self._session_ids.clear()
            self.refresh_folder_list()

    def refresh_processed_inventory(self) -> None:
        try:
            inventory = processed_inventory(self.output_edit.text().strip())
            self.processed_inventory_label.setText(
                f"{inventory['sessionCount']} session folder(s), "
                f"{inventory['recordingCount']} recording folder(s); "
                f"next available session: {inventory['nextSessionId']}"
            )
        except Exception as exc:
            self.processed_inventory_label.setText(f"Inventory unavailable: {type(exc).__name__}")

    def _build_recordings(self) -> list[BatchRecording]:
        recordings: list[BatchRecording] = []
        previous = {
            (recording.folder, recording.source_video): recording
            for recording in self._recordings_from_table()
        }
        default_camera_base = safe_identifier(self.camera_id_edit.text().strip(), "camera_01")
        output_root = Path(self.output_edit.text().strip())
        next_session_number = int(next_session_id(output_root)[1:])
        assigned_session_numbers = {
            int(match.group(1))
            for value in self._session_ids.values()
            if (match := re.fullmatch(r"S(\d+)", value, re.IGNORECASE))
        }
        for folder in self._folders:
            if folder not in self._session_ids:
                while next_session_number in assigned_session_numbers:
                    next_session_number += 1
                self._session_ids[folder] = f"S{next_session_number:04d}"
                assigned_session_numbers.add(next_session_number)
                next_session_number += 1
            session_id = self._session_ids[folder]
            sources = discover_session_videos(folder)
            used_ids = {
                previous[folder, source].video_id for source in sources if (folder, source) in previous
            }
            next_video_number = int(next_video_id(output_root / session_id)[1:])
            for recording_index, source in enumerate(sources, start=1):
                if (source.parent / "recording.json").is_file() and source.parent.parent.parent == output_root:
                    prior = previous.get((folder, source))
                    camera = default_camera_base if len(sources) == 1 else f"camera_{source.parent.name[1:].lstrip('0').zfill(2)}"
                    recordings.append(BatchRecording(folder, source.parent.parent.name, source,
                        prior.video_id if prior else source.parent.name, prior.camera_id if prior else camera,
                        prior.camera_angle if prior else str(self.camera_angle_combo.currentData() or "N/A")))
                    continue
                if (folder, source) in previous:
                    prior = previous[folder, source]
                    recordings.append(BatchRecording(
                        folder,
                        session_id,
                        source,
                        prior.video_id,
                        prior.camera_id,
                        prior.camera_angle,
                    ))
                    continue
                if len(sources) == 1:
                    camera_id = default_camera_base
                elif default_camera_base.casefold() == "camera_01":
                    camera_id = f"camera_{recording_index:02d}"
                else:
                    camera_id = f"{default_camera_base}_{recording_index:02d}"
                inferred_angle = infer_camera_angle(source.stem)
                if inferred_angle == "N/A":
                    inferred_angle = str(self.camera_angle_combo.currentData() or "N/A")
                recordings.append(BatchRecording(
                    folder,
                    session_id,
                    source,
                    unique_video_id(f"V{next_video_number:04d}", used_ids),
                    camera_id,
                    inferred_angle,
                ))
                next_video_number += 1
        return recordings

    def refresh_recording_table(self) -> None:
        """Rebuild the one-row-per-video table after folder selection changes."""
        if not hasattr(self, "recording_table"):
            return
        self._recordings = self._build_recordings()
        self.recording_table.setRowCount(0)
        for row, recording in enumerate(self._recordings):
            self.recording_table.insertRow(row)
            session_item = QTableWidgetItem(recording.session_id)
            session_item.setFlags(session_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.recording_table.setItem(row, 0, session_item)
            self.recording_table.setItem(row, 1, QTableWidgetItem(recording.video_id))
            source_item = QTableWidgetItem(str(recording.source_video))
            source_item.setFlags(source_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.recording_table.setItem(row, 2, source_item)
            self.recording_table.setItem(row, 3, QTableWidgetItem(recording.camera_id))
            angle_combo = QComboBox()
            for label, value in CAMERA_ANGLE_OPTIONS:
                angle_combo.addItem(label, value)
            angle_index = angle_combo.findData(recording.camera_angle)
            angle_combo.setCurrentIndex(angle_index if angle_index >= 0 else 0)
            self.recording_table.setCellWidget(row, 4, angle_combo)
        self.recording_table.resizeRowsToContents()

    def apply_camera_defaults(self) -> None:
        """Copy the shared camera defaults into every per-recording row."""
        camera_id = self.camera_id_edit.text().strip() or "camera_01"
        camera_angle = self.camera_angle_combo.currentData() or "N/A"
        for row in range(self.recording_table.rowCount()):
            item = self.recording_table.item(row, 3)
            if item is None:
                item = QTableWidgetItem()
                self.recording_table.setItem(row, 3, item)
            item.setText(camera_id)
            combo = self.recording_table.cellWidget(row, 4)
            if isinstance(combo, QComboBox):
                index = combo.findData(camera_angle)
                combo.setCurrentIndex(index if index >= 0 else 0)

    def _recordings_from_table(self) -> list[BatchRecording]:
        """Read editable per-recording identity fields before starting jobs."""
        recordings = list(self._recordings)
        for row, recording in enumerate(recordings):
            video_item = self.recording_table.item(row, 1)
            camera_item = self.recording_table.item(row, 3)
            recording.video_id = safe_identifier(video_item.text() if video_item else recording.video_id, recording.video_id)
            recording.camera_id = safe_identifier(camera_item.text() if camera_item else recording.camera_id, "camera_01")
            combo = self.recording_table.cellWidget(row, 4)
            if isinstance(combo, QComboBox):
                recording.camera_angle = str(combo.currentData() or "N/A")
        return recordings

    def _shared_metadata(self) -> dict[str, Any]:
        values = {
            "camera_name": self.camera_name_edit.text().strip() or None,
            "recording_date": self.recording_date_edit.text().strip() or None,
            "environment": self.environment_edit.text().strip() or None,
            "operator": self.operator_edit.text().strip() or None,
            "notes": self.notes_edit.toPlainText().strip() or None,
            "batch_source_folder_metadata": "shared across selected session folders",
        }
        return {key: value for key, value in values.items() if value is not None}

    def start_processing(self) -> None:
        self._apply_output_layout()
        participant_id = safe_identifier(self.participant_edit.text(), "participant")
        camera_id = safe_identifier(self.camera_id_edit.text(), "camera_01")
        model_path = Path(self.model_edit.text().strip())
        output_root = Path(self.output_edit.text().strip())
        if not self._folders:
            QMessageBox.warning(self, "No session folders", "Add at least one session folder.")
            return
        if not self.participant_edit.text().strip() or not self.camera_id_edit.text().strip():
            QMessageBox.warning(self, "Missing metadata", "Participant ID and Camera ID are required.")
            return
        if not model_path.is_file():
            QMessageBox.warning(self, "Missing MediaPipe model", "Select a valid .task model file.")
            return
        if not self.output_edit.text().strip() or (output_root.exists() and not output_root.is_dir()):
            QMessageBox.warning(self, "Missing output root", "Select an output root.")
            return

        try:
            cfg = load_config(self.config_path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Configuration error", str(exc))
            return
        profile_id = str(self.profile_combo.currentData() or "standard")
        effective_cfg = apply_processing_profile(cfg, profile_id)
        optional = self._shared_metadata()
        jobs: list[dict[str, Any]] = []
        frame_weights: list[float] = []
        conflicts: list[str] = []
        recordings = self._recordings_from_table()
        seen_outputs: set[tuple[str, str]] = set()
        for recording in recordings:
            job_name = f"{recording.session_id}/{recording.video_id}"
            output_key = (recording.session_id.casefold(), recording.video_id.casefold())
            if output_key in seen_outputs:
                conflicts.append(f"{job_name}: duplicate Video ID in the same session")
                continue
            seen_outputs.add(output_key)
            row_camera_id = safe_identifier(recording.camera_id, camera_id)
            identifiers = {
                "participant_id": participant_id,
                "session_id": recording.session_id,
                "video_id": recording.video_id,
                "camera_id": row_camera_id,
            }
            try:
                status = processing_job_status(
                    source_video=recording.source_video,
                    model_path=model_path,
                    cfg=effective_cfg,
                    output_root=output_root,
                    session_id=recording.session_id,
                    video_id=recording.video_id,
                    identifiers=identifiers,
                )
            except (OSError, ValueError) as exc:
                conflicts.append(f"{job_name}: {exc}")
                continue
            if (status["status"] == "existing_artifacts_without_state"
                    and recording.source_video.parent == output_root / recording.session_id / recording.video_id
                    and all((recording.source_video.parent / item).is_file() for item in
                            ("recording.json", "features.parquet", "landmarks.parquet", "metadata.json"))):
                continue  # Imported results have no processing checkpoint. Keep them intact.
            if status["status"] not in {"new", "resumable", "complete"}:
                conflicts.append(f"{job_name}: {status.get('message', status['status'])}")
                continue
            frame_weights.append(1.0)
            jobs.append({
                "source_video": recording.source_video,
                "model_path": model_path,
                "cfg": effective_cfg,
                "identifiers": identifiers,
                "optional_metadata": {
                    **optional,
                    "camera_angle": recording.camera_angle or "N/A",
                    "viewpoint": recording.camera_angle or "N/A",
                    "session_folder": str(recording.folder),
                },
                "output_root": output_root,
                "skeleton_line_color": self.preferences.values.skeleton_line,
                "skeleton_joint_color": self.preferences.values.skeleton_joint,
                "processing_profile_name": profile_id,
            })
        if conflicts:
            QMessageBox.critical(self, "Processing conflicts", "No files were started because these outputs conflict:\n\n" + "\n".join(conflicts[:12]))
            return
        if not jobs:
            QMessageBox.information(self, "Nothing to process", "No new or resumable video jobs were found.")
            return

        try:
            estimate = estimate_processing_resources(
                [job["source_video"] for job in jobs],
                output_root,
                profile=profile_id,
                feature_count=int(cfg.get("features", {}).get("estimated_feature_count", 450)),
                safety_margin_bytes=(
                    int(self.preferences.values.minimum_free_storage_gib * 1024 ** 3)
                    if self.preferences.values.minimum_free_storage_gib > 0 else None
                ),
                observed_processing_fps=observed_processing_fps(
                    output_root / ".aihumo" / "performance_history.json",
                    profile=profile_id,
                ),
            )
        except (OSError, RuntimeError, ValueError) as exc:
            QMessageBox.critical(self, "Preflight failed", str(exc))
            return
        if PreflightDialog(estimate, self).exec() != QDialog.DialogCode.Accepted:
            return
        work_by_source = {
            str(Path(video.path).resolve()).casefold(): video.work_units
            for video in estimate.videos
        }
        frame_weights = [
            max(1.0, float(work_by_source.get(str(Path(job["source_video"]).resolve()).casefold(), 1.0)))
            for job in jobs
        ]
        peak_by_source = {
            str(Path(video.path).resolve()).casefold(): estimate_video_peak_bytes(
                video, profile_id, int(cfg.get("features", {}).get("estimated_feature_count", 450)),
            )
            for video in estimate.videos
        }
        projected_peak_bytes = [
            int(peak_by_source.get(str(Path(job["source_video"]).resolve()).casefold(), 0))
            for job in jobs
        ]
        for job in jobs:
            job["disk_safety_margin_bytes"] = estimate.safety_margin_bytes
        try:
            batch_manifest = BatchManifest.create(
                output_root=output_root,
                jobs=jobs,
                profile=profile_id,
                estimate=estimate,
            )
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Batch manifest error", str(exc))
            return

        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.status.setText(
            f"Processing {len(jobs)} recording(s) sequentially. Compatible landmark work resumes; "
            "MP4 encoding restarts atomically when needed. Storage is checked before every video."
        )
        self.thread = QThread(self)
        self.current_progress_bar.setValue(0)
        self.stage_progress_bar.setValue(0)
        self.batch_progress_bar.setValue(0)
        self.progress_metrics.clear()
        self.worker = BatchProcessingWorker(
            jobs,
            frame_weights,
            manifest_path=batch_manifest.path,
            projected_peak_bytes=projected_peak_bytes,
        )
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.stage_progress.connect(self.on_stage_progress)
        self.worker.finished.connect(self.on_finished)
        self.worker.failed.connect(self.on_failed)
        self.worker.cancelled.connect(self.on_cancelled)
        self.worker.paused.connect(self.on_paused)
        self.worker.finished.connect(self.thread.quit)
        self.worker.failed.connect(self.thread.quit)
        self.worker.cancelled.connect(self.thread.quit)
        self.worker.paused.connect(self.thread.quit)
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.finished.connect(self._finish_success_after_thread)
        self.thread.start()

    def on_progress(self, overall_fraction: float, current_fraction: float, message: str) -> None:
        self.current_progress_bar.setValue(int(max(0.0, min(1.0, current_fraction)) * 1000))
        self.batch_progress_bar.setValue(int(max(0.0, min(1.0, overall_fraction)) * 1000))
        self.status.setText(message)

    def on_stage_progress(self, payload: dict[str, Any]) -> None:
        progress = payload["progress"]
        self.stage_progress_bar.setValue(
            int(max(0.0, min(1.0, progress.stage_fraction)) * 1000)
        )
        self.stage_progress_bar.setFormat(
            f"{progress.stage.replace('_', ' ').title()}: %p%"
        )
        eta = format_duration(progress.estimated_remaining_s)
        elapsed = format_duration(progress.elapsed_s)
        throughput = (
            f"{progress.throughput_fps:.1f} processing FPS"
            if progress.throughput_fps is not None else "calculating throughput"
        )
        storage = (
            format_bytes(progress.available_storage_bytes)
            if progress.available_storage_bytes is not None else "checking"
        )
        self.progress_metrics.setText(
            f"Video {payload['video_index']}/{payload['video_total']} · {payload['video_name']} · "
            f"Elapsed {elapsed} · Remaining {eta} · {throughput} · Available storage {storage}"
        )

    def on_finished(self, results: list[Any]) -> None:
        self.results = list(results)
        self._finish_after_thread_stops = True
        self.status.setText(f"Completed and validated {len(self.results)} recording(s).")
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        if self.thread is not None and self.thread.isRunning():
            self.thread.quit()
            return
        self._finish_success_after_thread()

    def _finish_success_after_thread(self) -> None:
        if not self._finish_after_thread_stops:
            return
        self._finish_after_thread_stops = False
        QMessageBox.information(self, "Batch processing complete", f"Processed {len(self.results)} recording(s).\nTheir features are stored in separate session/video Parquet artifacts.")
        self.accept()

    def on_failed(self, message: str) -> None:
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        self.status.setText("Batch processing failed. Completed jobs remain valid and recovery state was preserved.")
        QMessageBox.critical(self, "Batch processing error", message)

    def on_cancelled(self, message: str) -> None:
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        self.status.setText("Batch processing cancelled. Completed jobs remain valid.")
        QMessageBox.information(self, "Batch processing cancelled", message)

    def on_paused(self, message: str) -> None:
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        self.status.setText("Batch paused before the next video. Completed work and recovery state were saved.")
        QMessageBox.warning(self, "Batch paused for storage reserve", message)

    def cancel_or_close(self) -> None:
        if self.worker and self.thread and self.thread.isRunning():
            self.worker.cancel()
            self.status.setText("Cancellation requested. The current persisted checkpoint remains recoverable.")
            self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setEnabled(False)
            return
        self.reject()

    def closeEvent(self, event) -> None:
        if self.worker and self.thread and self.thread.isRunning():
            self.cancel_or_close()
            event.ignore()
            return
        event.accept()
