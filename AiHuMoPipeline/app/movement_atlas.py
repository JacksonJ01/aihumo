"""Mode 4 Movement Atlas: inspect versioned PCA encodings without training models."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from aihumo.movement_encoding import EncodingConfig, export_movement_encodings
from .quality_review import QualityReviewDialog
from AiHMapps.shared.output_layout import mode_output_root, next_session_id
from AiHMapps.shared.subapp_style import subapp_stylesheet


class MovementAtlasWindow(QMainWindow):
    """A compact 2D/3D view over the exported Movement Atlas manifest."""

    def __init__(self, processed_root: str | Path | None = None, parent=None, *,
                 output_root: str | Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("AIHuMo Movement Intelligence — Mode 4")
        self.resize(1100, 760)
        self.processed_root = Path(processed_root) if processed_root else None
        output_base = output_root or self.processed_root or Path.cwd()
        self.output_root = mode_output_root(output_base, "4A")
        self._output_session_dir: Path | None = None
        owner = parent
        while owner is not None and not hasattr(owner, "preferences"):
            owner = owner.parentWidget() if hasattr(owner, "parentWidget") else None
        self._preference_store = getattr(owner, "preferences", None)
        if self._preference_store is not None:
            self.setStyleSheet(subapp_stylesheet(
                self._preference_store.values.theme,
                self._preference_store.values.appearance_for("movement_atlas"),
            ))
        self.manifest_path: Path | None = None
        self.manifest: dict = {"encodings": [], "transforms": {}}
        self.figure = Figure(layout="constrained")
        self.canvas = FigureCanvas(self.figure)
        self.view = QComboBox(); self.view.addItems(["2D PCA", "3D PCA"])
        self.group = QComboBox(); self.group.addItems(["angles", "angles_distances", "angles_distances_motion"])
        self.family = QComboBox(); self.family.addItem("All families", "")
        self.exercise = QComboBox(); self.exercise.addItem("All exercises", "")
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Exercise", "Family", "Annotation", "Session", "Frames", "Duration (s)", "Source"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._build_ui()
        self._discover_manifest()

    def activate_review(self):
        """Match the shared review-window protocol used by other modes."""
        self.show(); self.raise_(); self.activateWindow()

    def _build_ui(self):
        central = QWidget(); layout = QVBoxLayout(central)
        heading = QHBoxLayout()
        heading.addWidget(QLabel("Movement family")); heading.addWidget(self.family)
        heading.addWidget(QLabel("Exercise")); heading.addWidget(self.exercise)
        heading.addWidget(QLabel("Encoding")); heading.addWidget(self.group)
        heading.addWidget(self.view)
        choose = QPushButton("Load manifest…", clicked=self._choose_manifest)
        add = QPushButton("Add data…", clicked=self.add_data)
        compare = QPushButton("Compare quality…", clicked=self.compare_quality)
        refresh = QPushButton("Refresh", clicked=self._reload)
        heading.addWidget(add); heading.addWidget(compare); heading.addWidget(choose); heading.addWidget(refresh)
        layout.addLayout(heading); layout.addWidget(self.canvas, 3); layout.addWidget(self.table, 2)
        self.setCentralWidget(central)
        self.group.currentTextChanged.connect(self._render)
        self.view.currentTextChanged.connect(self._render)
        self.family.currentIndexChanged.connect(self._render)
        self.exercise.currentIndexChanged.connect(self._render)
        self.table.cellDoubleClicked.connect(self._open_source)

    def _discover_manifest(self):
        if self.output_root.is_dir():
            paths = sorted(self.output_root.glob("S*/movement_library/movement_encoding_manifest.json"))
            paths += sorted(self.output_root.glob("*/S*/V*/movementLibrary/movement_encoding_manifest.json"))
            if paths:
                self.manifest_path = paths[-1]
                self._output_session_dir = self.manifest_path.parent.parent
        if self.manifest_path is None and self.processed_root and self.processed_root.is_dir():
            legacy = self.processed_root / "movement_library" / "movement_encoding_manifest.json"
            paths = ([legacy] if legacy.is_file() else
                     sorted(self.processed_root.glob("**/movement_atlas/movement_encoding_manifest.json")))
            if paths:
                self.manifest_path = paths[-1]
        self._reload()

    def _movement_library_output(self) -> Path:
        if self._output_session_dir is None:
            self._output_session_dir = self.output_root / next_session_id(self.output_root)
        return self._output_session_dir / "movement_library"

    @staticmethod
    def _matching_features(annotation_path: Path) -> Path | None:
        try:
            document = json.loads(annotation_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return None
        if annotation_path.name == "annotations.json" and annotation_path.with_name("features.parquet").is_file():
            return annotation_path.with_name("features.parquet")
        recorded_source = document.get("features_parquet") or document.get("metadata", {}).get("features_parquet")
        if recorded_source and (annotation_path.parent / recorded_source).is_file():
            return annotation_path.parent / recorded_source
        recording = annotation_path.parent.parent
        video_id = str(document.get("video_id") or document.get("metadata", {}).get("video_id") or "").strip()
        preferred = recording / "parquet" / f"{video_id}_features.parquet" if video_id else None
        if preferred and preferred.is_file():
            return preferred
        candidates = sorted((recording / "parquet").glob("*_features.parquet"))
        return candidates[0] if len(candidates) == 1 else None

    def add_data(self) -> Path | None:
        """Add confirmed repetitions from one or more annotated recordings."""
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Add completed annotation data",
            str(self.processed_root or Path.cwd()),
            "AIHuMo annotations (annotations.json *_annotations.json);;JSON (*.json)",
        )
        if not paths:
            return None
        output = self._movement_library_output()
        missing: list[str] = []
        failed: list[str] = []
        excluded = []
        exported = 0
        manifest_path: Path | None = None
        for value in paths:
            annotation = Path(value)
            features = self._matching_features(annotation)
            if features is None:
                missing.append(annotation.name)
                continue
            try:
                result = export_movement_encodings(
                    features,
                    annotation,
                    features.parent / "movementLibrary" if features.name == "features.parquet" else output,
                    config=EncodingConfig(sample_points=32, feature_group="angles_distances_motion"),
                )
                exported += len(result.get("exported", []))
                excluded.extend(f"{annotation.parent.name} {item['annotation_id']} — {item['reason']}"
                                for item in result.get("excluded", []))
                manifest_path = Path(result["manifest_path"])
            except Exception as exc:
                failed.append(f"{annotation.name}: {type(exc).__name__}: {exc}")
        if manifest_path is not None:
            self.manifest_path = manifest_path
            self._reload()
        details = [f"Added or refreshed {exported:,} encoding record(s)."]
        if excluded:
            details.append(f"Excluded {len(excluded)} rep or group entries. " + " | ".join(excluded[:8]))
        if missing:
            details.append("No uniquely matching feature Parquet: " + ", ".join(missing))
        if failed:
            details.append("Could not import:\n" + "\n".join(failed))
        QMessageBox.information(self, "Movement Intelligence data", "\n\n".join(details))
        return manifest_path

    def compare_quality(self) -> None:
        paths = list(dict.fromkeys(
            str(item.get("source_parquet"))
            for item in self._filtered()
            if item.get("source_parquet") and Path(str(item.get("source_parquet"))).is_file()
        ))
        QualityReviewDialog(self, parquet_paths=paths).exec()

    def _choose_manifest(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load Movement Atlas manifest", str(self.processed_root or Path.cwd()), "JSON (*.json)")
        if path:
            self.manifest_path = Path(path); self._reload()

    def _reload(self):
        if not self.manifest_path or not self.manifest_path.is_file():
            self.manifest = {"encodings": [], "transforms": {}}
        else:
            try:
                self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Movement Atlas", f"Could not load manifest: {exc}")
                self.manifest = {"encodings": [], "transforms": {}}
        families = sorted({str(item.get("family") or "") for item in self.manifest.get("encodings", []) if item.get("family")})
        exercises = sorted({str(item.get("exercise") or "") for item in self.manifest.get("encodings", []) if item.get("exercise")})
        self.family.blockSignals(True)
        self.family.clear()
        self.family.addItem("All families", "")
        for family in families:
            self.family.addItem(family, family)
        self.family.blockSignals(False)
        self.exercise.blockSignals(True)
        self.exercise.clear()
        self.exercise.addItem("All exercises", "")
        for exercise in exercises:
            self.exercise.addItem(exercise, exercise)
        self.exercise.blockSignals(False)
        self._render()

    def _filtered(self):
        family = self.family.currentData() or ""; exercise = self.exercise.currentData() or ""
        return [item for item in self.manifest.get("encodings", [])
                if (not family or str(item.get("family") or "") == family)
                and (not exercise or str(item.get("exercise") or "") == exercise)]

    def _render(self):
        group = self.group.currentText(); items = [item for item in self._filtered() if item.get("feature_group") == group]
        transform = self.manifest.get("transforms", {}).get(group, {})
        coordinates = np.asarray(transform.get("coordinates", []), dtype=float)
        self.figure.clear()
        axis = self.figure.add_subplot(111, projection="3d" if self.view.currentText().startswith("3D") else None)
        if len(coordinates):
            # Transform rows are in manifest order; filter by the matching rows.
            all_items = [item for item in self.manifest.get("encodings", []) if item.get("feature_group") == group]
            indices = [all_items.index(item) for item in items]
            points = coordinates[indices] if coordinates.ndim == 2 and len(coordinates) > max(indices, default=-1) else coordinates[:len(items)]
            labels = [str(item.get("exercise") or "unknown") for item in items]
            colors = np.arange(len(points))
            if points.shape[1] >= 3 and hasattr(axis, "scatter") and self.view.currentText().startswith("3D"):
                axis.scatter(points[:, 0], points[:, 1], points[:, 2], c=colors, cmap="viridis")
                axis.set_zlabel("PC3")
            elif points.shape[1] >= 2:
                axis.scatter(points[:, 0], points[:, 1], c=colors, cmap="viridis")
            elif points.shape[1] == 1:
                axis.scatter(points[:, 0], np.zeros(len(points)), c=colors, cmap="viridis")
            axis.set_xlabel("PC1"); axis.set_ylabel("PC2"); axis.set_title(f"Movement Atlas · {group}")
        else:
            if self.view.currentText().startswith("3D"):
                axis.text2D(
                    0.5, 0.5, "No confirmed encodings yet",
                    ha="center", va="center", transform=axis.transAxes,
                )
            else:
                axis.text(
                    0.5, 0.5, "No confirmed encodings yet",
                    ha="center", va="center", transform=axis.transAxes,
                )
            axis.set_title(f"Movement Atlas · {group}")
        self.canvas.draw_idle()
        self.table.setRowCount(len(items))
        for row, item in enumerate(items):
            values = [item.get("exercise") or "Unclassified", item.get("family") or "", item.get("annotation_id") or "", item.get("session_id") or "", f"{item.get('start_frame', '')}–{item.get('end_frame', '')}", f"{float(item.get('duration_s') or 0):.3f}", item.get("source_annotation") or ""]
            for column, value in enumerate(values): self.table.setItem(row, column, QTableWidgetItem(str(value)))
        self.table.resizeColumnsToContents()

    def _open_source(self, row: int, _column: int):
        items = [item for item in self._filtered() if item.get("feature_group") == self.group.currentText()]
        if not (0 <= row < len(items)):
            return
        source = items[row].get("source_annotation") or ""
        if source:
            QMessageBox.information(self, "Movement Atlas source", f"Source annotation:\n{source}\n\nFrames: {items[row].get('start_frame')}–{items[row].get('end_frame')}\n\nUse the annotation or graph viewer to inspect the original segment.")

