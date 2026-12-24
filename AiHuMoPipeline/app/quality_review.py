"""Interactive, read-only quality review for one or more recordings."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
from PyQt6.QtWidgets import (
    QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QAbstractItemView, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout,
)

from aihumo.quality import build_quality_report


class QualityReviewDialog(QDialog):
    """Compare saved feature and annotation quality without changing sources."""

    def __init__(self, parent=None, *, parquet_path: str | Path | None = None,
                 parquet_paths: list[str | Path] | None = None):
        super().__init__(parent)
        self.setWindowTitle("AIHuMo — Quality Review")
        self.resize(1020, 720)
        selected = [Path(path) for path in (parquet_paths or [])]
        if parquet_path:
            selected.insert(0, Path(parquet_path))
        self.parquet_paths = list(dict.fromkeys(selected))
        self.parquet_path = self.parquet_paths[0] if self.parquet_paths else None
        self._reports: list[dict] = []
        layout = QVBoxLayout(self)
        intro = QLabel(
            "Compare timestamps, pose availability, feature missingness, tracking status, "
            "and matching annotation coverage. Source Parquets and annotations are never rewritten."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QFormLayout()
        path_row = QHBoxLayout()
        self.path_label = QLabel(self._selection_text())
        self.path_label.setTextInteractionFlags(self.path_label.textInteractionFlags())
        choose = QPushButton("Choose one or more…")
        choose.clicked.connect(self.choose_parquet)
        path_row.addWidget(self.path_label, 1)
        path_row.addWidget(choose)
        form.addRow("Recordings", path_row)
        layout.addLayout(form)
        self.summary = QTextBrowser()
        self.summary.setOpenExternalLinks(False)
        self.summary.setMaximumHeight(130)
        layout.addWidget(self.summary)
        self.comparison_table = QTableWidget(0, 7)
        self.comparison_table.setHorizontalHeaderLabels((
            "Recording", "Frames", "Duration", "Pose present", "Annotations", "Reps", "Mean missing",
        ))
        self.comparison_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.comparison_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.comparison_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.comparison_table.setAlternatingRowColors(True)
        self.comparison_table.horizontalHeader().setStretchLastSection(True)
        self.comparison_table.itemSelectionChanged.connect(self._show_selected_report)
        layout.addWidget(QLabel("Recording comparison"))
        layout.addWidget(self.comparison_table, 2)
        self.missing_table = QTableWidget(0, 2)
        self.missing_table.setHorizontalHeaderLabels(("Feature", "Missing fraction"))
        self.missing_table.setAlternatingRowColors(True)
        self.missing_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(QLabel("Most incomplete features in the selected recording"))
        layout.addWidget(self.missing_table, 1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        layout.addWidget(close)
        if self.parquet_paths:
            self.refresh()

    def _selection_text(self) -> str:
        if not self.parquet_paths:
            return "No feature data selected"
        if len(self.parquet_paths) == 1:
            return str(self.parquet_paths[0])
        return f"{len(self.parquet_paths)} recordings selected"

    def choose_parquet(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select one or more feature Parquets", "", "Parquet (*.parquet)"
        )
        if paths:
            self.parquet_paths = list(dict.fromkeys(Path(path) for path in paths))
            self.parquet_path = self.parquet_paths[0]
            self.path_label.setText(self._selection_text())
            self.refresh()

    @staticmethod
    def _annotation_summary(parquet_path: Path) -> dict[str, object]:
        annotation_dir = parquet_path.parent.parent / "annotations"
        preferred = annotation_dir / parquet_path.name.replace("_features.parquet", "_annotations.json")
        if parquet_path.name == "features.parquet":
            preferred = parquet_path.with_name("annotations.json")
            annotation_dir = parquet_path.parent
        candidates = [preferred] if preferred.is_file() else sorted(annotation_dir.glob("*_annotations.json"))
        if not candidates:
            return {"path": None, "count": 0, "reps": 0, "status": "missing"}
        if len(candidates) > 1:
            return {"path": None, "count": 0, "reps": 0, "status": "ambiguous"}
        try:
            document = json.loads(candidates[0].read_text(encoding="utf-8"))
            annotations = list(document.get("annotations", []))
            return {
                "path": str(candidates[0]),
                "count": len(annotations),
                "reps": sum(item.get("annotation_type") == "rep" for item in annotations),
                "status": str(document.get("status", "unknown")),
            }
        except (OSError, ValueError, TypeError):
            return {"path": str(candidates[0]), "count": 0, "reps": 0, "status": "unreadable"}

    def refresh(self) -> None:
        valid_paths = [path for path in self.parquet_paths if path.is_file()]
        if not valid_paths:
            self.summary.setText("Choose one or more existing feature Parquets to begin.")
            self.comparison_table.setRowCount(0)
            self.missing_table.setRowCount(0)
            return
        self._reports = []
        for path in valid_paths:
            try:
                names = pq.read_schema(path).names
                dataframe = pd.read_parquet(path, columns=names)
                report = build_quality_report(dataframe)
                report["source_path"] = str(path)
                report["annotation_summary"] = self._annotation_summary(path)
                fractions = list(report.get("feature_nan_fraction", {}).values())
                report["mean_missing_fraction"] = float(sum(fractions) / len(fractions)) if fractions else 0.0
            except Exception as exc:
                report = {"source_path": str(path), "error": f"{type(exc).__name__}: {exc}"}
            self._reports.append(report)
        successful = [report for report in self._reports if "error" not in report]
        total_frames = sum(int(report.get("frame_count", 0)) for report in successful)
        total_duration = sum(float(report.get("timestamp", {}).get("duration_s", 0.0)) for report in successful)
        weighted_pose = (
            sum(float(report.get("pose_present_fraction", 0.0)) * int(report.get("frame_count", 0))
                for report in successful) / total_frames
            if total_frames else 0.0
        )
        self.summary.setText(
            f"Recordings: {len(self._reports):,}\n"
            f"Readable: {len(successful):,} | Total frames: {total_frames:,} | "
            f"Combined duration: {total_duration:,.3f} s\n"
            f"Frame-weighted pose availability: {weighted_pose:.1%}"
        )
        self.comparison_table.setRowCount(len(self._reports))
        for row, report in enumerate(self._reports):
            annotation = report.get("annotation_summary", {})
            timestamp = report.get("timestamp", {})
            values = (
                Path(report["source_path"]).name,
                "Error" if "error" in report else f"{int(report.get('frame_count', 0)):,}",
                "—" if "error" in report else f"{float(timestamp.get('duration_s', 0.0)):,.3f} s",
                "—" if "error" in report else f"{float(report.get('pose_present_fraction', 0.0)):.1%}",
                "—" if "error" in report else str(annotation.get("count", 0)),
                "—" if "error" in report else str(annotation.get("reps", 0)),
                "—" if "error" in report else f"{float(report.get('mean_missing_fraction', 0.0)):.1%}",
            )
            for column, value in enumerate(values):
                self.comparison_table.setItem(row, column, QTableWidgetItem(value))
        self.comparison_table.resizeColumnsToContents()
        if self._reports:
            self.comparison_table.selectRow(0)
            self._show_report(0)

    def _show_selected_report(self) -> None:
        rows = self.comparison_table.selectionModel().selectedRows()
        if rows:
            self._show_report(rows[0].row())

    def _show_report(self, index: int) -> None:
        if not (0 <= index < len(self._reports)):
            return
        report = self._reports[index]
        if "error" in report:
            self.missing_table.setRowCount(0)
            return
        missing = report.get("highest_missing_features", [])
        self.missing_table.setRowCount(len(missing))
        for row, item in enumerate(missing):
            self.missing_table.setItem(row, 0, QTableWidgetItem(str(item["feature"])))
            self.missing_table.setItem(row, 1, QTableWidgetItem(f"{float(item['nan_fraction']):.1%}"))
