from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import QProcess, QTimer, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QDialog, QFileDialog, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QSizePolicy, QStackedWidget, QStyle, QToolButton,
    QScrollArea, QVBoxLayout, QWidget,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT.parent))
from workspaceBootstrap import bindWorkspacePackage
bindWorkspacePackage()
APPS_ROOT = PROJECT_ROOT.parent.parent
if str(APPS_ROOT) not in sys.path:
    sys.path.insert(0, str(APPS_ROOT))
if __name__ == "__main__" and not __package__:
    # Give direct script launches the same package context as the launcher.
    sys.path.insert(0, str(PROJECT_ROOT))
    __package__ = "app"

SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from .mode0_process import ProcessVideoDialog
from .mode0_batch import BatchSessionDialog
from .mode1_annotation import open_annotation_studio
from .mode2_alignment import SessionAlignmentWindow
from .graph_viewer import open_graph_viewer
from AiHMapps.shared.common import suspend_other_reviews
from .pose_viewer import PoseGraphViewer
from AiHMapps.shared.preferences import (
    PreferencesDialog, PreferenceStore, apply_installer_bootstrap,
)
from AiHMapps.shared.app_paths import default_processed_root, user_data_dir
from AiHMapps.shared.output_layout import mode_output_candidates, mode_output_root
from .quality_review import QualityReviewDialog
from .movement_atlas import MovementAtlasWindow
from .live_capture import LiveCaptureDialog
from .processing_resume import processing_fields
from AiHMapps.AIHM_Workspace.main_hub import MainHubDialog
from AiHMapps.shared.branding import (
    STARTUP_SPLASH_MS,
    application_icon,
    configure_process_identity,
    create_startup_splash,
)
from AiHMapps.shared.subapp_style import subapp_stylesheet
from aihumo.recent_work import RecentWorkStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
LOGGER = logging.getLogger("AIHuMoDataStudio")

MODE_NAMES = (
    "Processing", "Annotation", "Interactive Graph Viewer",
    "Available Workspace", "Movement Intelligence", "Live Capture & Models",
)


class ModeTile(QPushButton):
    """Select on click and open on double-click or Enter."""

    open_requested = pyqtSignal()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            self.click()
            self.open_requested.emit()
        else:
            super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()
            if not event.isAutoRepeat():
                self.click()
                self.open_requested.emit()
        else:
            super().keyPressEvent(event)


class ProcessingCard(QStackedWidget):
    """One Mode 0 tile with two actions on hover or keyboard activation."""

    def __init__(self, choose_mode, choose_submode):
        super().__init__()
        self.selected_button = None
        self.face = QPushButton("Process New Video\nMode 0")
        self.face.setToolTip("Choose a single video or a video batch.")
        self.face.clicked.connect(lambda: self._reveal(choose_mode))
        self.addWidget(self.face)
        options = QWidget()
        layout = QHBoxLayout(options)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.single = ModeTile("New Video\nMode 0")
        self.batch = ModeTile("Video Batch\nMode 0")
        for key, button in (("single", self.single), ("batch", self.batch)):
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            button.setCheckable(True)
            button.clicked.connect(
                lambda _checked=False, key=key, button=button:
                choose_submode(0, key, button, self)
            )
            layout.addWidget(button, 1)
        self.addWidget(options)

    def _reveal(self, choose_mode):
        choose_mode(0)
        self.setCurrentIndex(1)
        self.single.setFocus()

    def enterEvent(self, event):
        self.setCurrentIndex(1)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setCurrentIndex(1 if self.selected_button is not None else 0)
        super().leaveEvent(event)

    def select_button(self, button: ModeTile) -> None:
        for option in (self.single, self.batch):
            option.setChecked(option is button)
        self.selected_button = button
        self.setCurrentIndex(1)

    def clear_selection(self) -> None:
        for option in (self.single, self.batch):
            option.setChecked(False)
        self.selected_button = None
        if not self.underMouse():
            self.setCurrentIndex(0)


class SplitModeCard(QStackedWidget):
    """One numbered mode tile that reveals two related workflows."""

    def __init__(self, face_text: str, first_text: str, second_text: str,
                 choose_mode: Callable[[int], None], choose_submode, mode: int,
                 first_key: str, second_key: str):
        super().__init__()
        self.mode = int(mode)
        self.selected_button = None
        self.face = QPushButton(face_text)
        self.face.clicked.connect(lambda: self._reveal(choose_mode))
        self.addWidget(self.face)
        options = QWidget()
        layout = QHBoxLayout(options)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.first = ModeTile(first_text)
        self.second = ModeTile(second_text)
        for key, button in ((first_key, self.first), (second_key, self.second)):
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            button.setCheckable(True)
            button.clicked.connect(
                lambda _checked=False, key=key, button=button:
                choose_submode(self.mode, key, button, self)
            )
            layout.addWidget(button, 1)
        self.addWidget(options)

    def _reveal(self, choose_mode: Callable[[int], None]) -> None:
        choose_mode(self.mode)
        self.setCurrentIndex(1)
        self.first.setFocus()

    def enterEvent(self, event):
        self.setCurrentIndex(1)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setCurrentIndex(1 if self.selected_button is not None else 0)
        super().leaveEvent(event)

    def select_button(self, button: ModeTile) -> None:
        for option in (self.first, self.second):
            option.setChecked(option is button)
        self.selected_button = button
        self.setCurrentIndex(1)

    def clear_selection(self) -> None:
        for option in (self.first, self.second):
            option.setChecked(False)
        self.selected_button = None
        if not self.underMouse():
            self.setCurrentIndex(0)


class HomeWindow(QMainWindow):
    """Launcher for the Data Studio workspaces."""

    def __init__(
        self,
        *,
        state_dir: Path | None = None,
        processed_root: Path | None = None,
        return_to_hub: Callable[[], None] | None = None,
        preferences: PreferenceStore | None = None,
    ):
        super().__init__()
        self._return_to_hub_callback = return_to_hub
        self.setWindowTitle("AIHuMo Data Studio")
        self.resize(960, 690)
        self.annotation_window = None
        self.graph_window = None
        self._graph_variant = "2d"
        self.alignment_window = None
        self.atlas_window = None
        self._using_default_state = state_dir is None
        self.processed_root = processed_root if processed_root is not None else default_processed_root()
        state_dir = state_dir if state_dir is not None else user_data_dir()
        self.recent_work = RecentWorkStore(state_dir / "recent_work.json")
        self.recent_graphs = RecentWorkStore(state_dir / "recent_graphs.json")
        self.recent_poses = RecentWorkStore(state_dir / "recent_poses.json")
        self.recent_alignments = RecentWorkStore(state_dir / "recent_alignments.json", identity_keys=("alignmentJson",))
        self.recent_processing = RecentWorkStore(state_dir / "recent_processing.json",
                                                 identity_keys=("sourceVideo", "batchFolders", "outputRoot", "jobId"))
        self.recent_atlas = RecentWorkStore(state_dir / "recent_atlas.json", identity_keys=("manifest",))
        self.resume_stores = {
            0: self.recent_processing,
            1: self.recent_work,
            2: self.recent_graphs,
            4: self.recent_atlas,
        }
        self._selected_mode = 1
        self._selected_submode = None
        self.preferences = preferences or PreferenceStore(state_dir / "settings.json")
        self.setStyleSheet(subapp_stylesheet(
            self.preferences.values.theme, self.preferences.values.appearance_for("pipeline")
        ))

        central = QWidget()
        central.setObjectName("subAppBody")
        layout = QVBoxLayout(central)
        layout.setContentsMargins(50, 45, 50, 45)

        title = QLabel("AIHuMo Data Studio")
        title.setObjectName("subAppTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header = QHBoxLayout()
        self.back_to_hub_button = QPushButton("← Back to AIHM Workspace")
        self.back_to_hub_button.setToolTip("Return to the AIHM Workspace.")
        self.back_to_hub_button.clicked.connect(self.return_to_hub)
        self.settings_button = QPushButton("⚙ Settings")
        self.settings_button.setToolTip("Edit pipeline setup, folders, participant defaults, and application preferences.")
        self.settings_button.clicked.connect(self.open_settings)
        header.addWidget(self.back_to_hub_button)
        header.addWidget(title, 1)
        header.addWidget(self.settings_button)
        layout.addLayout(header)

        subtitle = QLabel("Click a mode to see recent work. Double-click it to open a new workspace.")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        layout.addSpacing(25)

        buttons = QGridLayout()
        buttons.setHorizontalSpacing(12)
        buttons.setVerticalSpacing(12)
        for column in range(3):
            buttons.setColumnStretch(column, 1)
        self.processing_card = ProcessingCard(self._select_mode, self._select_submode)
        self.process_button = self.processing_card.single
        self.batch_button = self.processing_card.batch
        self.annotation_card = SplitModeCard(
            "Annotate Existing Data\nMode 1",
            "Single Video\nMode 1",
            "Multi-Camera\nMode 1",
            self._select_mode,
            self._select_submode,
            1,
            "single",
            "multi",
        )
        self.annotate_button = self.annotation_card.face
        self.single_annotation_button = self.annotation_card.first
        self.multi_annotation_button = self.annotation_card.second
        # Compatibility alias for integrations that opened the former Mode 2 tile.
        self.alignment_button = self.multi_annotation_button
        self.annotate_button.setToolTip("Mode 1 annotation: choose one recording or an aligned multi-camera session.")
        self.graph_card = SplitModeCard(
            "Interactive Graph Viewer\nMode 2",
            "2D Graphs",
            "3D Graphs",
            self._select_mode,
            self._select_submode,
            2,
            "2d",
            "3d",
        )
        self.viewer_button = self.graph_card.face
        self.graph_2d_button = self.graph_card.first
        self.graph_3d_button = self.graph_card.second
        # Compatibility alias for callers that used the former Mode 3 tile.
        self.pose_button = self.graph_3d_button
        self.available_button = ModeTile("Available Workspace\nMode 3")
        self.intelligence_card = SplitModeCard(
            "Movement Intelligence\nMode 4",
            "Add Data\nMode 4",
            "Compare / Quality Review\nMode 4",
            self._select_mode,
            self._select_submode,
            4,
            "add",
            "quality",
        )
        self.intelligence_button = self.intelligence_card.face
        self.add_intelligence_data_button = self.intelligence_card.first
        self.compare_intelligence_data_button = self.intelligence_card.second
        self.model_card = SplitModeCard(
            "Live Capture & Models\nMode 5",
            "Record & Analyze\nMode 5",
            "Run Model\nMode 5",
            self._select_mode,
            self._select_submode,
            5,
            "capture",
            "model",
        )
        self.model_button = self.model_card.face
        self.live_capture_button = self.model_card.first
        self.run_model_button = self.model_card.second
        self._submode_cards = (
            self.processing_card, self.annotation_card, self.graph_card,
            self.intelligence_card, self.model_card,
        )
        self._submode_labels = {
            (0, "single"): "New Video", (0, "batch"): "Video Batch",
            (1, "single"): "Single Video", (1, "multi"): "Multi-Camera",
            (2, "2d"): "2D Graphs", (2, "3d"): "3D Graphs",
            (4, "add"): "Add Data", (4, "quality"): "Compare / Quality Review",
            (5, "capture"): "Record & Analyze", (5, "model"): "Run Model",
        }
        self.workflows = QButtonGroup(self)
        self.workflows.setExclusive(True)
        for mode, button in enumerate((self.processing_card.face, self.annotate_button,
                                       self.viewer_button, self.available_button,
                                       self.intelligence_button, self.model_button)):
            button.setMinimumHeight(95)
            button.setCheckable(True)
            self.workflows.addButton(button, mode)
        self._apply_launcher_accent()
        self.process_button.open_requested.connect(self.open_process)
        self.batch_button.open_requested.connect(self.open_batch)
        self.single_annotation_button.open_requested.connect(self.open_annotation)
        self.multi_annotation_button.open_requested.connect(self.open_session_alignment)
        self.graph_2d_button.open_requested.connect(self.open_interactive_viewer)
        self.graph_3d_button.open_requested.connect(self.open_pose_viewer)
        self.add_intelligence_data_button.open_requested.connect(self.open_movement_intelligence_add)
        self.compare_intelligence_data_button.open_requested.connect(self.open_quality_review)
        self.live_capture_button.open_requested.connect(self.open_live_capture)
        self.run_model_button.open_requested.connect(self.open_model_suite)
        for button in (
            self.process_button, self.batch_button,
            self.single_annotation_button, self.multi_annotation_button,
            self.graph_2d_button, self.graph_3d_button,
            self.add_intelligence_data_button, self.compare_intelligence_data_button,
            self.live_capture_button, self.run_model_button,
        ):
            button.setToolTip(
                "Click once to select this mode and browse Resume items. "
                "Double-click or press Enter to open a new workspace."
            )
        self.graph_2d_button.setToolTip("Open the Mode 2 time-series graph viewer.")
        self.graph_3d_button.setToolTip("Open the Mode 2 interactive 3D graph viewer.")
        self.compare_intelligence_data_button.setToolTip(
            "Compare recordings and review tracking quality within Movement Intelligence Mode 4."
        )
        for mode, button, open_workspace in ((3, self.available_button, self.open_available_workspace),):
            button.setToolTip("Click to update Resume. Double-click or press Enter to open.")
            button.clicked.connect(lambda _checked, mode=mode: self._select_mode(mode))
            button.open_requested.connect(open_workspace)
        buttons.addWidget(self.processing_card, 0, 0)
        buttons.addWidget(self.annotation_card, 0, 1)
        buttons.addWidget(self.graph_card, 0, 2)
        buttons.addWidget(self.available_button, 1, 0)
        buttons.addWidget(self.intelligence_card, 1, 1)
        buttons.addWidget(self.model_card, 1, 2)
        self.prepare_button = QPushButton("Prepare existing recording…")
        self.prepare_button.setObjectName("prepareExistingRecordingButton")
        self.prepare_button.setToolTip("Save review measurements from existing landmarks without rerunning pose detection.")
        self.prepare_button.clicked.connect(self.prepare_existing_recording)
        buttons.addWidget(self.prepare_button, 2, 0)
        self._prepare_process = None
        layout.addLayout(buttons)
        layout.addSpacing(20)

        self.resume_group, self.resume_combo, self.resume_button, self.resume_remove_button = self._resume_controls()
        layout.addWidget(self.resume_group)
        self._select_mode(self._selected_mode)
        workflow = QLabel(
            "Mode 0 — Process a new video or a batch of session folders.\n"
            "Mode 1 — Annotate one recording or align and annotate multiple cameras.\n"
            "Mode 2 — Open 2D time-series graphs or interactive 3D pose graphs.\n"
            "Mode 3 — Available for the next analysis workspace.\n"
            "Mode 4 — Add verified movement data, compare recordings, and review quality.\n"
            "Mode 5 — Record a camera source for canonical analysis, or run a compatible trained model."
        )
        workflow.setWordWrap(True)
        layout.addWidget(workflow)
        layout.addStretch(1)
        self.setCentralWidget(central)

    def openRecordingLibrary(self):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
        from PyQt6.QtWidgets import QTreeWidget, QTreeWidgetItem, QVBoxLayout, QHeaderView
        from aihumo.recordings import companions
        import json
        dialog = QDialog(self)
        dialog.setWindowTitle("AiHuMo recordings")
        screen = self.screen().availableGeometry()
        dialog.resize(int(screen.width() * .8), int(screen.height() * .8))
        layout = QVBoxLayout(dialog)
        table = QTreeWidget()
        table.setRootIsDecorated(False)
        table.setHeaderLabels(["Participant", "Session", "Video", "Original", "Skeleton", "Features", "Labels", "Predictions"])
        table.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(table)
        folders = []
        for record in sorted(self.processed_root.glob("*/*/*/recording.json")):
            folder = record.parent
            try:
                info = json.loads(record.read_text(encoding="utf8"))
                name = str(info["originalName"])
            except (KeyError, ValueError, OSError, TypeError):
                name = "Check recording.json"
            flags = ["Yes" if (folder / key).is_file() else "—" for key in
                     ("skeleton.mp4", "features.parquet", "annotations.json", "predictions.json")]
            item = QTreeWidgetItem([*folder.parts[-3:], name, *flags])
            item.setToolTip(3, str(folder))
            table.addTopLevelItem(item)
            folders.append(folder)
        layout.addWidget(QLabel(f"{len(folders)} recordings   ·   Labels and predictions show file availability."))
        controls = QHBoxLayout()
        layout.addLayout(controls)
        def run(action):
            i = table.indexOfTopLevelItem(table.currentItem())
            if i < 0:
                return
            folder = folders[i]
            if action == "Open folder":
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
                return
            if action == "Process":
                original = next(folder.glob("original.*"), None)
                if original is None:
                    QMessageBox.warning(dialog, "Missing original", str(folder))
                    return
                videoId = folder.name
                if (folder / "features.parquet").exists() and not (folder / ".processing/processing_state.json").exists():
                    from AiHMapps.shared.output_layout import next_video_id
                    videoId = next_video_id(folder.parent)
                    if QMessageBox.question(dialog, "Reprocess imported recording",
                            f"Keep the existing results and labels intact and process a new copy as {videoId}?") != QMessageBox.StandardButton.Yes:
                        return
                dialog.accept()
                self.open_process(setup={"files":{"sourceVideo":str(original)}, "identifiers":{
                    "participant":folder.parent.parent.name,"session":folder.parent.name,
                    "video_id":videoId,"output":str(folder.parent.parent)}})
                return
            try:
                video, features, _, _ = companions(folder)
            except ValueError as error:
                QMessageBox.warning(dialog, "Recording unavailable", str(error))
                return
            dialog.accept()
            if action == "Annotate":
                self.open_starter_video(str(video))
            else:
                self._show_graph_viewer(variant=action[:2],video_path=video,parquet_path=features)
        for label in ("Open folder", "Process", "Annotate", "2D graphs", "3D graphs"):
            button = QPushButton(label)
            button.setEnabled(bool(folders))
            button.clicked.connect(lambda checked=False, action=label: run(action))
            controls.addWidget(button)
        if folders:
            table.setCurrentItem(table.topLevelItem(0))
        dialog.exec()

    def _resume_controls(self):
        group = QGroupBox()
        layout = QHBoxLayout(group)
        combo = QComboBox()
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(16)
        button = QPushButton("Resume")
        button.clicked.connect(self.resume_current_work)
        remove = QToolButton()
        remove.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TrashIcon))
        remove.setAccessibleName("Remove from recent work")
        remove.setToolTip("Remove the selected entry from Resume history. Its files stay on disk.")
        remove.clicked.connect(self.remove_recent_work)
        library = QPushButton("Recordings")
        library.clicked.connect(self.openRecordingLibrary)
        layout.addWidget(library)
        layout.addWidget(combo, 1)
        layout.addWidget(button)
        layout.addWidget(remove)
        return group, combo, button, remove

    def _apply_launcher_accent(self):
        color = self.preferences.values.launcher_accent
        dark = self.preferences.values.theme == "Dark"
        background = "#16263f" if dark else "#ffffff"
        hover = "#101d33" if dark else "#eef2f7"
        text = "#f5f7ff" if dark else "#15213d"
        border = "#354967" if dark else "#d4ddea"
        option_buttons = (
            self.process_button, self.batch_button,
            self.single_annotation_button, self.multi_annotation_button,
            self.graph_2d_button, self.graph_3d_button,
            self.add_intelligence_data_button, self.compare_intelligence_data_button,
            self.live_capture_button, self.run_model_button,
        )
        for button in (*self.workflows.buttons(), *option_buttons):
            button.setStyleSheet(
                f"QPushButton {{ border: 1px solid {border}; border-radius: 12px;"
                f" background: {background}; color: {text}; padding: 10px; font-weight: 650; }}"
                f"QPushButton:hover {{ background: {hover}; border-color: #36c9d8; }}"
                f"QPushButton:checked {{ border: 3px solid {color}; }}"
            )

    def _clear_submode_selection(self) -> None:
        for card in self._submode_cards:
            card.clear_selection()
        self._selected_submode = None

    def _select_submode(self, mode, key, button, card) -> None:
        for other in self._submode_cards:
            if other is not card:
                other.clear_selection()
        card.select_button(button)
        self._selected_submode = (int(mode), str(key))
        if mode == 2 and key in {"2d", "3d"}:
            self._graph_variant = key
        self._select_mode(mode, preserve_submode=True)

    def _select_mode(self, mode, *, preserve_submode=False):
        changed = self._selected_mode != mode
        if changed and not preserve_submode:
            self._clear_submode_selection()
        self._selected_mode = mode
        self.workflows.button(mode).setChecked(True)
        self._refresh_resume(keep_selection=not changed)

    def _refresh_resume(self, *, keep_selection=True):
        mode = self._selected_mode
        previous = self.resume_combo.currentData()
        selected_files = previous.get("files") if keep_selection and isinstance(previous, dict) else None
        selected_graph_variant = self._graph_variant if mode == 2 else None
        title = f"Resume Mode {mode} · {MODE_NAMES[mode]}"
        if self._selected_submode is not None and self._selected_submode[0] == mode:
            title += f" · {self._submode_labels[self._selected_submode]}"
        self.resume_group.setTitle(title)
        self.resume_combo.clear()
        store = self.resume_stores.get(mode)
        items = list(store.items) if store is not None else []
        if mode == 1:
            annotation_items = [dict(item, _resume_kind="annotation") for item in self.recent_work.items]
            alignment_items = [dict(item, _resume_kind="alignment") for item in self.recent_alignments.items]
            known = {item.get("files", {}).get("alignmentJson") for item in alignment_items}
            discovered = set(self.processed_root.glob("*/alignment.json"))
            discovered.update(self.processed_root.glob("*/*_alignment.json"))
            discovered.update(self.processed_root.glob("*/S*/alignment.json"))
            for branch in mode_output_candidates(self.processed_root, "1B"):
                # Current layout: Mode1/B/<participant>/S####/alignment_####.json.
                discovered.update(branch.glob("*/S*/alignment_*.json"))
                # Compatibility with pre-participant Mode 1B workspaces.
                discovered.update(branch.glob("S*/alignment_*.json"))
            for path in sorted(discovered):
                files = {"alignmentJson": str(path.resolve())}
                if (files["alignmentJson"] not in known
                        and not self.recent_alignments.is_dismissed(files)):
                    alignment_items.append({
                        "name": f"{path.parent.name} / {path.stem}",
                        "files": files,
                        "_resume_kind": "alignment",
                    })
            selected_submode = self._selected_submode if self._selected_submode and self._selected_submode[0] == 1 else None
            if selected_submode == (1, "single"):
                items = annotation_items
            elif selected_submode == (1, "multi"):
                items = alignment_items
            else:
                items = annotation_items + alignment_items
        elif mode == 2:
            items = [dict(item, _graph_variant="2d") for item in self.recent_graphs.items]
            items.extend(dict(item, _graph_variant="3d") for item in self.recent_poses.items)
        if not items:
            if mode == 1 and self._selected_submode == (1, "multi"):
                empty_text = "No saved Mode 1B multi-camera alignments"
            elif mode == 1 and self._selected_submode == (1, "single"):
                empty_text = "No recent Mode 1A single-video annotations"
            else:
                empty_text = "No recent items for this mode"
            self.resume_combo.addItem(empty_text)
        for item in items:
            name = item.get("name", "Unnamed workspace")
            if mode == 1:
                prefix = ("Mode 1B · Multi-Camera" if item.get("_resume_kind") == "alignment"
                          else "Mode 1A · Single Video")
                name = f"{prefix} · {name}"
            if mode == 2:
                prefix = "3D Graphs" if item.get("_graph_variant") == "3d" else "2D Graphs"
                name = f"{prefix} · {name}"
                name += f" (frame {item.get('lastFrame', 0)})"
            self.resume_combo.addItem(name, item)
            if (item.get("files") == selected_files
                    and (mode != 2 or item.get("_graph_variant") == selected_graph_variant)):
                self.resume_combo.setCurrentIndex(self.resume_combo.count() - 1)
        self.resume_button.setEnabled(bool(items))
        self.resume_remove_button.setEnabled(bool(items))

    def remove_recent_work(self):
        mode = self._selected_mode
        item = self.resume_combo.currentData()
        if not isinstance(item, dict):
            return
        try:
            if mode == 1:
                alignment = item.get("_resume_kind") == "alignment"
                target_store = self.recent_alignments if alignment else self.recent_work
                target_store.remove(item["files"], hide_discovered=alignment)
            elif mode == 2:
                target_store = self.recent_poses if item.get("_graph_variant") == "3d" else self.recent_graphs
                target_store.remove(item["files"])
            else:
                store = self.resume_stores.get(mode)
                if store is None:
                    return
                store.remove(item["files"])
        except OSError as exc:
            LOGGER.exception("Could not remove the recent workspace")
            QMessageBox.warning(self, "Could Not Remove Recent Work", str(exc))
            return
        self._refresh_resume()

    def _activate_review(self, target):
        target.activate_review()
        target.raise_()
        target.activateWindow()

    def _remember_processing(self, name, fields, **files):
        try:
            self.recent_processing.add(name=name, files={**files, "outputRoot": fields.get("output")},
                                       identifiers=fields)
            if self._selected_mode == 0:
                self._refresh_resume()
        except OSError:
            LOGGER.exception("Could not save the processing setup")

    def open_settings(self):
        if PreferencesDialog(self.preferences, self, include_pipeline_setup=True).exec() == QDialog.DialogCode.Accepted:
            self.apply_preferences()

    def apply_preferences(self):
        """Refresh the pipeline and every child dialog from shared settings."""
        self.setStyleSheet(subapp_stylesheet(
            self.preferences.values.theme, self.preferences.values.appearance_for("pipeline")
        ))
        self._apply_launcher_accent()

    def open_main_hub(self):
        if self._return_to_hub_callback is not None:
            self.return_to_hub()
            return
        dialog = MainHubDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.raise_()
            self.activateWindow()

    def return_to_hub(self):
        if self._return_to_hub_callback is None:
            self.open_main_hub()
            return
        self.hide()
        self._return_to_hub_callback()

    def open_startup_setup(self):
        """Compatibility entry point: setup now lives inside Data Studio Settings."""
        self.open_settings()

    def open_starter_setup(self, setup: dict) -> None:
        """Open an installer/onboarding recording bundle without another picker."""
        features = Path(setup.get("features", "")).expanduser()
        skeleton = Path(setup.get("skeleton", "")).expanduser()
        annotations = Path(setup.get("annotations", "")).expanduser()
        if features.is_file() and skeleton.is_file():
            try:
                self._select_mode(1)
                self.annotation_window = open_annotation_studio(
                    self,
                    video_path=skeleton,
                    parquet_path=features,
                    annotation_json_path=str(annotations) if annotations.is_file() else None,
                    frame_jump=self.preferences.values.default_frame_jump,
                    preferences=self.preferences,
                    output_root=self.processed_root,
                )
                if self.annotation_window is not None:
                    self.remember_window(self.annotation_window)
                    self._activate_review(self.annotation_window)
            except Exception as exc:
                LOGGER.exception("Could not open starter recording bundle")
                QMessageBox.critical(self, "Could Not Open Starter Recording", f"{type(exc).__name__}: {exc}")
            return
        self.open_starter_video(setup.get("video", ""))

    @staticmethod
    def _starter_artifacts(video: Path) -> tuple[Path | None, Path | None]:
        """Find the processed-video/feature pair associated with a starter video."""
        from aihumo.recordings import companions
        if (video.parent / 'features.parquet').exists():
            pair = companions(video)
            if pair:
                return pair[:2]
        stem = video.stem.removesuffix("_skeleton")
        candidates = (
            (video, video.parent.parent / "features" / f"{stem}_features.parquet"),
            (video, video.with_name(f"{stem}_features.parquet")),
            (video, video.parent / f"{stem}_features.parquet"),
        )
        for processed_video, parquet in candidates:
            if processed_video.is_file() and parquet.is_file():
                return processed_video, parquet
        return video, None

    def open_starter_video(self, raw_path: str):
        video, parquet = self._starter_artifacts(Path(raw_path).expanduser())
        if video is None or not video.is_file():
            QMessageBox.warning(self, "Starter video unavailable", "The saved starter video no longer exists.")
            return
        if parquet is not None:
            # A processed starter recording is a resume point for annotation,
            # not a second file-selection workflow.  The graph viewer remains
            # available from Mode 1 and from its own launcher button.
            try:
                self._select_mode(1)
                self.annotation_window = open_annotation_studio(
                    self,
                    video_path=video,
                    parquet_path=parquet,
                    frame_jump=self.preferences.values.default_frame_jump,
                    preferences=self.preferences,
                    output_root=self.processed_root,
                )
                if self.annotation_window is not None:
                    self.remember_window(self.annotation_window)
                    self._activate_review(self.annotation_window)
            except Exception as exc:
                LOGGER.exception("Could not open processed starter recording")
                QMessageBox.critical(self, "Could Not Open Starter Recording", f"{type(exc).__name__}: {exc}")
            return
        # A raw video is not processed silently: open Mode 0 with it prefilled
        # so the user can review the participant/output choices before running.
        self.open_process(setup={
            "files": {"sourceVideo": str(video)},
            "identifiers": {"participant": self.preferences.values.default_participant},
        })

    def open_process(self, *, setup=None, auto_start=False, post_process_graph=None,
                     output_mode="0A"):
        self._select_mode(0)
        dialog = ProcessVideoDialog(
            self, preferences=self.preferences, output_root=self.processed_root,
            output_mode=output_mode,
        )
        if setup is not None:
            dialog.restore_setup(setup["files"]["sourceVideo"], setup["identifiers"])
        if auto_start:
            QTimer.singleShot(0, dialog.start_processing)
        suspend_other_reviews()
        dialog.exec()
        video = Path(dialog.video_edit.text().strip())
        if video.is_file():
            fields = processing_fields(dialog)
            self._remember_processing(f"New Video · {video.name}", fields,
                                      sourceVideo=str(video.resolve()), jobId=f"{fields['session']}/{fields['video_id']}")
        if dialog.result is not None and post_process_graph in {"2d", "3d"}:
            self._show_graph_viewer(
                variant=post_process_graph,
                video_path=dialog.result.processed_video_path,
                parquet_path=dialog.result.features_path,
            )
        elif dialog.result is not None and dialog.open_mode1_check.isChecked():
            try:
                self.annotation_window = open_annotation_studio(
                    self,
                    video_path=dialog.result.processed_video_path,
                    parquet_path=dialog.result.features_path,
                    metadata_path=dialog.result.metadata_path,
                    frame_jump=self.preferences.values.default_frame_jump,
                    preferences=self.preferences,
                    output_root=self.processed_root,
                )
                if self.annotation_window is not None:
                    self.remember_window(self.annotation_window, dialog.result)
                    self._activate_review(self.annotation_window)
            except Exception as exc:
                LOGGER.exception("Could not open Mode 1 after Mode 0")
                from PyQt6.QtWidgets import QMessageBox
                QMessageBox.critical(self, "Could Not Open Annotation Studio", f"{type(exc).__name__}: {exc}")

    def prepare_existing_recording(self):
        features, _ = QFileDialog.getOpenFileName(
            self,
            "Choose the existing feature Parquet",
            self.preferences.values.default_features_directory or "",
            "Features (features.parquet *_features.parquet)",
        )
        if not features:
            return
        path = Path(features)
        suggested = path.parent.parent / "video" / f"{path.stem.removesuffix('_features')}_skeleton.mp4"
        skeleton_start = self.preferences.values.default_skeleton_directory or str(suggested)
        from aihumo.recordings import companions
        pair = companions(path)
        if pair:
            video = str(pair[0])
        else:
            video, _ = QFileDialog.getOpenFileName(
                self, "Choose the matching skeleton video", skeleton_start, "Video (*.mp4 *.mov *.mkv *.avi)"
            )
        if not video:
            return
        process = QProcess(self)
        self._prepare_process = process
        self.prepare_button.setEnabled(False)
        self.prepare_button.setText("Preparing recording…")

        def finished(success, message):
            if self._prepare_process is not process:
                return
            self._prepare_process = None
            self.prepare_button.setEnabled(True)
            self.prepare_button.setText("Prepare existing recording…")
            process.deleteLater()
            if success:
                QMessageBox.information(self, "Recording prepared", message)
            else:
                QMessageBox.warning(self, "Could not prepare recording", message)

        process.finished.connect(lambda code, status: finished(
            code == 0 and status == QProcess.ExitStatus.NormalExit,
            bytes(process.readAllStandardOutput() if code == 0 else process.readAllStandardError()).decode(errors="replace").strip()[-2000:]
            or "The preparation process stopped unexpectedly.",
        ))
        process.errorOccurred.connect(lambda error: finished(False, process.errorString())
                                      if error == QProcess.ProcessError.FailedToStart else None)
        arguments = ["--features", features, "--video", video]
        if getattr(sys, "frozen", False):
            arguments.insert(0, "--prepare-viewer-features")
        else:
            arguments.insert(0, str(PROJECT_ROOT / "scripts" / "prepare_viewer_features.py"))
        process.start(sys.executable, arguments)

    def open_batch(self, *, setup=None):
        self._select_mode(0)
        dialog = BatchSessionDialog(self, preferences=self.preferences, output_root=self.processed_root)
        if setup is not None:
            dialog.restore_setup(setup["identifiers"])
        suspend_other_reviews()
        dialog.exec()
        fields = dialog.resume_setup()
        if fields["folders"]:
            folders = [folder["path"] for folder in fields["folders"]]
            name = Path(folders[0]).name
            if len(folders) > 1:
                name += f" + {len(folders) - 1} more"
            self._remember_processing(f"Video Batch · {name}", fields, batchFolders="|".join(folders))
        if not dialog.results or not dialog.open_mode1_check.isChecked():
            return
        first = dialog.results[0]
        try:
            self.annotation_window = open_annotation_studio(
                self,
                video_path=first.processed_video_path,
                parquet_path=first.features_path,
                metadata_path=first.metadata_path,
                frame_jump=self.preferences.values.default_frame_jump,
                preferences=self.preferences,
                output_root=self.processed_root,
            )
            if self.annotation_window is not None:
                self.remember_window(self.annotation_window, first)
                self._activate_review(self.annotation_window)
        except Exception as exc:
            LOGGER.exception("Could not open first batch result in Mode 1")
            QMessageBox.critical(self, "Could Not Open Annotation Studio", f"{type(exc).__name__}: {exc}")

    def open_annotation(self):
        self._select_mode(1)
        try:
            self.annotation_window = open_annotation_studio(
                self,
                frame_jump=self.preferences.values.default_frame_jump,
                preferences=self.preferences,
                output_root=self.processed_root,
            )

            if self.annotation_window is None:
                return
            self.remember_window(self.annotation_window)
            self._activate_review(self.annotation_window)

        except Exception as exc:
            LOGGER.exception("Could not open Annotation Studio")
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.critical(
                self,
                "Could Not Open Annotation Studio",
                f"{type(exc).__name__}: {exc}",
            )

    def open_interactive_viewer(self):
        self._show_graph_viewer(variant="2d")

    def open_pose_viewer(self):
        self._show_graph_viewer(variant="3d")

    def _show_graph_viewer(self, *, variant="2d", **workspace):
        variant = "3d" if str(variant).casefold() == "3d" else "2d"
        self._select_mode(2)
        if variant == "3d":
            workspace["viewer_class"] = PoseGraphViewer
        try:
            viewer = open_graph_viewer(
                self,
                frame_jump=self.preferences.values.default_frame_jump, **workspace,
            )
        except Exception as exc:
            LOGGER.exception("Could not open Interactive Graph Viewer")
            QMessageBox.critical(self, "Could Not Open Interactive Graph Viewer", f"{type(exc).__name__}: {exc}")
            return
        if viewer is None:
            return
        if self.graph_window is not None:
            self.graph_window.close()
        self.graph_window = viewer
        self._graph_variant = variant
        viewer.closed.connect(self._clear_graph_window)
        viewer.annotation_requested.connect(self._open_graph_annotations)
        viewer.view_mode_requested.connect(
            lambda requested, source=viewer: self._switch_graph_variant(source, requested)
        )
        video, parquet = str(viewer.video_path.resolve()), str(viewer.parquet_path.resolve())
        try:
            store = self.recent_poses if variant == "3d" else self.recent_graphs
            store.add(
                name=" / ".join(viewer.video_path.parent.parts[-3:]) if viewer.parquet_path.name == "features.parquet" else viewer.video_path.stem.removesuffix("_skeleton"),
                files={"processedVideo": video, "featuresParquet": parquet},
                last_frame=viewer.current_frame,
                state={
                    "mode": 2,
                    "graphVariant": variant,
                    "currentFrame": viewer.current_frame,
                    "graphSource": getattr(getattr(viewer, "graph", None), "source_mode", ""),
                },
            )
            self._refresh_resume()
        except OSError as exc:
            LOGGER.exception("Could not save the graph workspace")
            QMessageBox.warning(self, "Graph resume unavailable", str(exc))
        viewer.position_checkpoint.connect(
            lambda frame: self._save_graph_position(variant, video, parquet, frame)
        )
        self._activate_review(viewer)

    def _switch_graph_variant(self, source, variant: str) -> None:
        """Reopen one validated recording in the alternate graph layout."""
        if source is not self.graph_window:
            return
        workspace = {
            "video_path": source.video_path,
            "parquet_path": source.parquet_path,
            "frame": source.current_frame,
            "annotation_json_path": getattr(source, "_annotation_path_override", None),
        }
        source.close()
        self._show_graph_viewer(variant=variant, **workspace)

    def _open_graph_annotations(self):
        viewer = self.sender()
        if viewer is not self.graph_window or viewer is None:
            return
        video, parquet = viewer.video_path.resolve(), viewer.parquet_path.resolve()
        window = self.annotation_window
        try:
            if window is not None and window.parquet_path.resolve() != parquet:
                if not window.close():
                    return
                window = None
            if window is None:
                files = next((item["files"] for item in self.recent_work.items
                              if item.get("files", {}).get("featuresParquet")
                              and Path(item["files"]["featuresParquet"]).resolve() == parquet), {})
                metadata = files.get("metadataJson")
                window = open_annotation_studio(
                    self, video_path=video, parquet_path=parquet,
                    metadata_path=metadata if metadata and Path(metadata).is_file() else None,
                    annotation_json_path=files.get("annotationJson") or None,
                    frame_jump=viewer.jump_spin.value(),
                    preferences=self.preferences,
                    output_root=self.processed_root,
                )
                self.annotation_window = window
                self.remember_window(window)
            if not window.goto_frame(viewer.current_frame):
                raise ValueError(f"Could not show graph frame {viewer.current_frame} in Annotation Studio.")
            window.link_graph_viewer(viewer)
            self._select_mode(1)
            self._activate_review(window)
        except Exception as exc:
            LOGGER.exception("Could not open the graph recording in Annotation Studio")
            QMessageBox.critical(self, "Could Not Open Annotation Studio", str(exc))

    def _clear_graph_window(self):
        if self.graph_window is self.sender():
            self.graph_window = None

    def _save_graph_position(self, variant: str, video: str, parquet: str, frame: int):
        try:
            store = self.recent_poses if variant == "3d" else self.recent_graphs
            if store.save_frame(video=video, parquet=parquet, frame=frame) and self._selected_mode == 2:
                self._refresh_resume()
        except OSError:
            LOGGER.exception("Could not save the last graph frame")

    def open_session_alignment(self):
        self._select_mode(1)
        if self.alignment_window is None:
            self.alignment_window = SessionAlignmentWindow(
                self, self.processed_root,
                frame_jump=self.preferences.values.default_frame_jump,
                output_root=self.processed_root,
            )
            self.alignment_window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self.alignment_window.closed.connect(self._clear_alignment_window)
            self.alignment_window.saved_alignment_opened.connect(self._remember_alignment)
        self.alignment_window.showMaximized()
        self._activate_review(self.alignment_window)

    def _clear_alignment_window(self):
        self.alignment_window = None

    def _clear_atlas_window(self, *_args):
        self.atlas_window = None

    def _remember_alignment(self, path):
        try:
            self.recent_alignments.add(name=f"{path.parent.name} / {path.stem}",
                                       files={"alignmentJson": str(path.resolve())})
            if self._selected_mode == 1:
                self._refresh_resume()
        except OSError:
            LOGGER.exception("Could not save the alignment bookmark")

    def open_movement_intelligence(self):
        """Open the interpretable Movement Atlas and comparison workspace."""
        self._select_mode(4)
        if self.atlas_window is None:
            self.atlas_window = MovementAtlasWindow(
                self.processed_root, self, output_root=mode_output_root(self.processed_root, "4A")
            )
            self.atlas_window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self.atlas_window.destroyed.connect(self._clear_atlas_window)
            manifest = getattr(self.atlas_window, "manifest_path", None)
            if manifest:
                try:
                    self.recent_atlas.add(name=f"Movement Atlas / {manifest.parent.parent.name}", files={"manifest": str(manifest.resolve())})
                    self._refresh_resume()
                except OSError:
                    LOGGER.exception("Could not save the Movement Atlas bookmark")
        self.atlas_window.showMaximized()
        self._activate_review(self.atlas_window)

    def open_movement_intelligence_add(self):
        self.open_movement_intelligence()
        if self.atlas_window is not None:
            manifest = self.atlas_window.add_data()
            if manifest:
                try:
                    self.recent_atlas.add(
                        name="Movement Intelligence Library",
                        files={"manifest": str(manifest.resolve())},
                    )
                    self._refresh_resume()
                except OSError:
                    LOGGER.exception("Could not save the Movement Intelligence bookmark")

    def open_available_workspace(self):
        """Keep Mode 3 open for the next approved bridge workspace."""
        self._select_mode(3)
        QMessageBox.information(
            self,
            "Mode 3 — Available Workspace",
            "Mode 3 is available for the next analysis workspace.\n\n"
            "Proposed direction: a Dataset Builder and Repetition Comparison Lab "
            "that aligns verified repetitions, compares tempo, range of motion, "
            "and symmetry, and curates examples before Mode 4 Movement Intelligence.",
        )

    def open_model_suite(self):
        """Explain the validated-model requirement without simulating inference."""
        self._select_mode(5)
        QMessageBox.information(
            self,
            "Model Suite — Mode 5",
            "Run Model will become available when a compatible, versioned AIHuMo model is installed.\n\n"
            "Until then, Record & Analyze creates the same validated features used by the rest of "
            "the pipeline. Use Mode 4 Movement Intelligence to add verified repetitions, compare "
            "recordings, and prepare training data without presenting an untrained prediction as fact.",
        )

    def open_live_capture(self):
        """Record a camera source, then process it through canonical Mode 0."""
        self._select_mode(5)
        dialog = LiveCaptureDialog(
            self, preferences=self.preferences,
            output_root=mode_output_root(self.processed_root, "5A"),
        )
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.recorded_path is None:
            return
        recording = dialog.recorded_path
        setup = {
            "files": {"sourceVideo": str(recording)},
            "identifiers": {
                "participant": self.preferences.values.default_participant,
                "session": getattr(dialog, "output_session_id", "S0001"),
                "video_id": "V0001",
                "camera_id": self.preferences.values.default_camera_name or "camera_01",
                "camera_name": self.preferences.values.default_camera_name,
                "cameraAngle": self.preferences.values.default_camera_angle,
                "output": str(self.processed_root),
                "openAnnotation": False,
            },
        }
        self.open_process(
            setup=setup,
            auto_start=True,
            post_process_graph=dialog.graph_variant,
            output_mode="5A",
        )

    def open_quality_review(self):
        dialog = QualityReviewDialog(self)
        dialog.exec()

    def remember_window(self, window, result=None):
        window.closed.connect(self._clear_annotation_window)
        video_path = Path(result.processed_video_path) if result is not None else Path(window.video_path)
        parquet_path = Path(result.features_path) if result is not None else Path(window.parquet_path)
        metadata_path = Path(result.metadata_path) if result is not None else Path(window.metadata_path)
        annotation_json = window.annotation_json_path
        self.recent_work.add(
            name=f"{window.metadata.get('participant_id', '')} / {window.metadata.get('video_id', parquet_path.stem)}",
            files={
                "processedVideo": str(video_path),
                "featuresParquet": str(parquet_path),
                "metadataJson": str(metadata_path),
                "annotationJson": str(annotation_json),
            },
            identifiers={key: window.metadata.get(key) for key in ("participant_id", "session_id", "video_id", "camera_id")},
            last_frame=int(getattr(window, "current_frame", 0)),
            state={
                "mode": 1,
                "currentFrame": int(getattr(window, "current_frame", 0)),
                "unsavedChanges": bool(getattr(window, "_annotation_save_failed", False)),
            },
        )
        self._select_mode(1)

    def _clear_annotation_window(self):
        if self.annotation_window is self.sender():
            self.annotation_window = None

    def _saved_workspace(self):
        item = self.resume_combo.currentData()
        if not isinstance(item, dict):
            return
        files = item.get("files", {})
        video = Path(files.get("processedVideo", ""))
        parquet = Path(files.get("featuresParquet", ""))
        if not video.is_file() or not parquet.is_file():
            QMessageBox.warning(self, "Workspace unavailable", "The saved video or feature Parquet path no longer exists.")
            return
        return item, video, parquet

    def resume_current_work(self):
        mode = self._selected_mode
        item = self.resume_combo.currentData()
        if not isinstance(item, dict):
            return
        if mode == 2:
            self.resume_graph_work()
        elif mode == 1:
            if item.get("_resume_kind") == "alignment":
                path = Path(item["files"]["alignmentJson"])
                if path.is_file():
                    self.open_session_alignment()
                    self.alignment_window.resume_alignment(path)
                else:
                    QMessageBox.warning(self, "Alignment unavailable", "The saved alignment file no longer exists.")
            else:
                self.resume_selected_work()
        elif mode == 0:
            video = item["files"].get("sourceVideo")
            if video and Path(video).is_file():
                self.open_process(setup=item)
            elif not video and all(Path(folder["path"]).is_dir() for folder in item["identifiers"]["folders"]):
                self.open_batch(setup=item)
            else:
                QMessageBox.warning(self, "Processing setup unavailable", "The saved source video or session folder no longer exists.")
        elif mode == 4:
            manifest = Path(item.get("files", {}).get("manifest", ""))
            if not manifest.is_file():
                QMessageBox.warning(self, "Movement Atlas unavailable", "The saved Movement Atlas manifest no longer exists.")
                return
            if self.atlas_window is None:
                self.atlas_window = MovementAtlasWindow(
                    self.processed_root, self, output_root=mode_output_root(self.processed_root, "4A")
                )
            self.atlas_window.manifest_path = manifest
            self.atlas_window._reload()
            self.atlas_window.showMaximized()
            self._activate_review(self.atlas_window)

    def resume_graph_work(self):
        self._select_mode(2)
        workspace = self._saved_workspace()
        if workspace is None:
            return
        item, video, parquet = workspace
        viewer = self.graph_window
        variant = item.get("_graph_variant") or item.get("state", {}).get("graphVariant", "2d")
        variant = "3d" if variant == "3d" else "2d"
        if (viewer is not None and viewer.isVisible() and self._graph_variant == variant
                and viewer.video_path.resolve() == video.resolve()
                and viewer.parquet_path.resolve() == parquet.resolve()):
            self._activate_review(viewer)
            return
        frame = item.get("lastFrame")
        self._show_graph_viewer(
            variant=variant, video_path=video, parquet_path=parquet,
            frame=frame if isinstance(frame, int) else 0,
        )

    def resume_selected_work(self):
        self._select_mode(1)
        workspace = self._saved_workspace()
        if workspace is None:
            return
        item, video, parquet = workspace
        files = item["files"]
        metadata = files.get("metadataJson")
        try:
            self.annotation_window = open_annotation_studio(
                self, video_path=video, parquet_path=parquet,
                metadata_path=metadata if metadata and Path(metadata).is_file() else None,
                annotation_json_path=files.get("annotationJson") or None,
                frame_jump=self.preferences.values.default_frame_jump,
                preferences=self.preferences,
                output_root=self.processed_root,
            )
            if self.annotation_window is not None:
                self.remember_window(self.annotation_window)
                self._activate_review(self.annotation_window)
        except Exception as exc:
            LOGGER.exception("Could not resume workspace")
            QMessageBox.critical(self, "Could Not Resume Mode 1 Annotation", f"{type(exc).__name__}: {exc}")

    def closeEvent(self, event):
        if self._prepare_process is not None:
            QMessageBox.information(self, "Recording preparation", "Wait for the current recording to finish preparing.")
            event.ignore()
            return
        if self.alignment_window is not None and not self.alignment_window.close():
            event.ignore()
            return
        if self.annotation_window is not None and not self.annotation_window.close():
            event.ignore()
            return
        if self.graph_window is not None:
            self.graph_window.close()
        super().closeEvent(event)

        if event.isAccepted() and self._return_to_hub_callback is not None:
            QTimer.singleShot(0, self._return_to_hub_callback)


class DesktopApplicationController:
    """Own the primary Hub and lazily-created AIHuMo pipeline window."""

    def __init__(self, *, state_dir: Path | None = None, processed_root: Path | None = None):
        self.state_dir = state_dir if state_dir is not None else user_data_dir()
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.pipeline_window: HomeWindow | None = None
        self.preferences = PreferenceStore(self.state_dir / "settings.json")
        try:
            apply_installer_bootstrap(self.preferences)
        except (OSError, ValueError):
            LOGGER.exception("Could not import the installer setup plan")
        configured_output = self.preferences.values.default_output_directory.strip()
        self.processed_root = (
            processed_root if processed_root is not None
            else Path(configured_output).expanduser() if configured_output
            else default_processed_root()
        )
        self.processed_root.mkdir(parents=True, exist_ok=True)
        if not any(self.processed_root.iterdir()):
            (self.processed_root / "recordingLibrary.json").write_text('{"version":1}', encoding="utf8")
        self.hub_window = MainHubDialog(
            open_pipeline=self.show_pipeline,
            open_pipeline_mode=self.show_pipeline_mode,
            resume_mode=self.resume_mode,
            state_dir=self.state_dir,
            preferences=self.preferences,
        )

    def show_hub(self) -> None:
        if self.pipeline_window is not None:
            self.pipeline_window.hide()
        self.preferences.reload()
        self.hub_window._apply_preferences()
        self.hub_window.showMaximized()
        self.hub_window.raise_()
        self.hub_window.activateWindow()

    def show_pipeline(self) -> None:
        if self.pipeline_window is None:
            self.pipeline_window = HomeWindow(
                state_dir=self.state_dir,
                processed_root=self.processed_root,
                return_to_hub=self.show_hub,
                preferences=self.preferences,
            )
        self.preferences.reload()
        self.pipeline_window.apply_preferences()
        self.hub_window.hide()
        self.pipeline_window.showMaximized()
        self.pipeline_window.raise_()
        self.pipeline_window.activateWindow()

    def show_pipeline_mode(self, mode: int) -> None:
        """Open the pipeline with the requested workspace selected."""
        self.show_pipeline()
        if self.pipeline_window is not None:
            self.pipeline_window._select_mode(mode)

    def resume_mode(self, mode: int) -> None:
        """Resume the newest workspace for a Hub recent-work card."""
        self.show_pipeline_mode(mode)
        if self.pipeline_window is not None:
            QTimer.singleShot(0, self.pipeline_window.resume_current_work)

    def start_first_run_setup(self) -> None:
        """Compatibility hook retained without interrupting Workspace startup."""
        self.show_hub()

def main():
    configure_process_identity()
    app = QApplication(sys.argv)
    app.setApplicationName("AIHuMo Data Studio")
    app.setApplicationDisplayName("AIHuMo Data Studio")
    app.setOrganizationName("AIHuMo")
    app.setDesktopFileName("AIHuMo.DataStudio")
    app.setWindowIcon(application_icon())
    splash = create_startup_splash()
    if splash is not None:
        # This is the only visible application window during initialization.
        # The Hub is constructed below but remains hidden until startup ends.
        splash.showMaximized()
        splash.raise_()
        splash.activateWindow()
        app.processEvents()
    controller = DesktopApplicationController()

    def finish_startup() -> None:
        # Hide the logo before showing the Hub so the Hub is never visible
        # underneath the startup artwork.
        if splash is not None:
            splash.hide()
        controller.show_hub()
        if splash is not None:
            splash.close()

    QTimer.singleShot(STARTUP_SPLASH_MS if splash is not None else 0, finish_startup)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())


