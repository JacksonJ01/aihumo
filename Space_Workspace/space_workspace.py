"""Three-mode Space workspace built around the supplied NASA explorer."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from AIHMapps.shared.app_paths import user_data_dir
from .space_explorer.storage import Workspace
from .space_explorer.ui import FitsPanel, SpaceVisualizationPage
from .space_simulation_widget import SpaceSimulationWidget


class SpaceSimulationPage(QWidget):
    """Mode 1 JAX Space Lab plus data-display surface for downloaded products."""

    def __init__(self, workspace: Workspace, parent=None):
        super().__init__(parent)
        self.workspace = workspace
        layout = QVBoxLayout(self)
        title = QLabel("JAX Space Lab", objectName="subAppTitle")
        subtitle = QLabel(
            "Learn by experimenting: run a two-body Newtonian orbit, change spacecraft assumptions, and inspect NASA products in the same workspace.",
            objectName="subAppDescription",
        )
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        self.status = QLabel("No local FITS product loaded yet.", objectName="statusPanel")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.tabs = QTabWidget()
        self.simulation = SpaceSimulationWidget()
        self.tabs.addTab(self.simulation, "Orbital Sandbox")
        data_page = QWidget()
        data_layout = QVBoxLayout(data_page)
        self.fits = FitsPanel()
        self.fits.PathOpened.connect(self._product_opened)
        data_layout.addWidget(self.fits)
        self.tabs.addTab(data_page, "NASA Product Viewer")
        layout.addWidget(self.tabs, 1)

    def _product_opened(self, path: str) -> None:
        self.status.setText(f"Loaded local product: {Path(path).name}")

    def open_path(self, path: str) -> None:
        self.fits.OpenPath(path)


class SpaceAnnotationPage(QWidget):
    """Mode 2 review surface for observation notes and future annotations."""

    def __init__(self, workspace: Workspace, parent=None):
        super().__init__(parent)
        self.workspace = workspace
        layout = QVBoxLayout(self)
        title = QLabel("Space annotations and analysis", objectName="subAppTitle")
        subtitle = QLabel(
            "Review saved observations, record research notes, and prepare annotations for cross-mission comparisons.",
            objectName="subAppDescription",
        )
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        actions = QHBoxLayout()
        self.refresh_button = QPushButton("Refresh saved observations")
        self.refresh_button.clicked.connect(self.refresh)
        actions.addWidget(self.refresh_button)
        actions.addStretch(1)
        layout.addLayout(actions)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(("Source", "Mission", "Target", "Observation", "Status"))
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Research notes, comparison questions, or annotation decisions…")
        self.notes.setMaximumHeight(130)
        layout.addWidget(QLabel("Notes"))
        layout.addWidget(self.notes)
        self.refresh()

    def refresh(self) -> None:
        observations = self.workspace.Observations()
        self.table.setRowCount(len(observations))
        for row, observation in enumerate(observations):
            values = (
                observation.Source,
                observation.Mission,
                observation.Target,
                observation.Identifier,
                "Saved in collection",
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(str(value or "—")))

    def add_product(self, path: str) -> None:
        self.notes.appendPlainText(f"Opened product: {Path(path).name}")


class SpaceWorkspaceDialog(QDialog):
    """The Space app: Mode 0 NASA lookup, Mode 1 display, Mode 2 review."""

    def __init__(self, parent=None, *, workspace: Workspace | None = None, workspace_root: Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("Space — NASA Data, Simulation, and Analysis")
        self.resize(1360, 860)
        self.setMinimumSize(980, 680)
        default_root = user_data_dir() / "space_explorer"
        self.workspace = workspace or Workspace(workspace_root or default_root)
        outer = QVBoxLayout(self)
        header = QHBoxLayout()
        back = QPushButton("← Back to AIHM Workspace")
        back.setObjectName("backAction")
        back.setToolTip("Close Space and return to the AIHM Workspace.")
        back.clicked.connect(self.reject)
        header.addWidget(back)
        title = QLabel("Space", objectName="subAppTitle")
        header.addWidget(title)
        header.addStretch(1)
        outer.addLayout(header)

        self.modes = QTabWidget()
        outer.addWidget(self.modes, 1)
        self.mode_zero = SpaceVisualizationPage(workspace=self.workspace)
        self.mode_one = SpaceSimulationPage(self.workspace)
        self.mode_two = SpaceAnnotationPage(self.workspace)
        self.mode_zero.ProductOpened.connect(self.mode_one.open_path)
        self.mode_zero.ProductOpened.connect(self.mode_two.add_product)
        self.modes.addTab(self.mode_zero, "Mode 0 · NASA Lookup")
        self.modes.addTab(self.mode_one, "Mode 1 · Space Simulation")
        self.modes.addTab(self.mode_two, "Mode 2 · Annotations")

        self.setStyleSheet(self._stylesheet())

    @staticmethod
    def _stylesheet() -> str:
        return """
            QDialog, QWidget { background: #f5f7fb; color: #15213d; font-family: \"Segoe UI\"; }
            QTabWidget::pane { border: 1px solid #d4ddea; border-radius: 12px; background: #ffffff; }
            QTabBar::tab { color: #63708a; background: #eef2f7; border: 1px solid #d4ddea; padding: 9px 15px; }
            QTabBar::tab:selected { color: #15213d; background: #ffffff; border-bottom: 2px solid #22bdd1; }
            QGroupBox { background: #ffffff; border: 1px solid #d4ddea; border-radius: 12px; margin-top: 12px; padding: 12px 8px 8px; }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #22aabd; }
            QPushButton { color: #15213d; background: #ffffff; border: 1px solid #d4ddea; border-radius: 10px; padding: 8px 12px; font-weight: 650; }
            QPushButton:hover { border-color: #22bdd1; }
            QPushButton#primary { color: white; background: #7563e7; border: none; }
            QPushButton#backAction { background: transparent; }
            QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit { color: #15213d; background: #eef2f7; border: 1px solid #d4ddea; border-radius: 9px; padding: 7px 9px; }
            QTableWidget { color: #15213d; background: #ffffff; alternate-background-color: #f1f5fa; border: 1px solid #d4ddea; gridline-color: #d4ddea; }
            QHeaderView::section { color: #15213d; background: #eef2f7; border: none; padding: 7px 9px; font-weight: 700; }
            QLabel#subAppTitle { font-size: 23px; font-weight: 800; }
            QLabel#subAppDescription { color: #63708a; font-size: 14px; }
            QLabel#statusPanel { background: #ffffff; border: 1px solid #d4ddea; border-radius: 11px; padding: 10px 12px; color: #63708a; }
        """


