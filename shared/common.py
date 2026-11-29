from __future__ import annotations

import numpy as np
import pandas as pd
from PyQt6.QtCore import QAbstractTableModel, QEvent, QModelIndex, QSize, Qt
from PyQt6.QtWidgets import QApplication, QFrame, QMainWindow, QScrollArea, QSizePolicy, QTableView, QVBoxLayout, QWidget


class ReviewWindow(QMainWindow):
    """Keep a workspace's state while another mode owns playback."""

    review_suspended = False

    def suspend_review(self):
        self.review_suspended = True
        self._pause_review()

    def resume_review(self):
        self.review_suspended = False
        self._resume_review()

    def activate_review(self):
        suspend_other_reviews(self)
        self.resume_review()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isWindow() and self.isActiveWindow():
            self.activate_review()


def suspend_other_reviews(target=None):
    for window in QApplication.topLevelWidgets():
        if isinstance(window, ReviewWindow) and window is not target and window.isVisible():
            window.suspend_review()


def close_and_return(window: QWidget, target: QWidget | None = None) -> None:
    """Return to the window that opened this one after an accepted close."""
    parent = target if target is not None else window.parentWidget()
    if not window.close() or parent is None:
        return
    if parent.isMinimized():
        parent.setWindowState(parent.windowState() & ~Qt.WindowState.WindowMinimized)
    if isinstance(parent, ReviewWindow):
        parent.activate_review()
    parent.show()
    parent.raise_()
    parent.activateWindow()


class BoundedMediaViewport(QFrame):
    """Keep video content inside a stable, screen-relative playback area."""

    def __init__(self, content: QWidget, parent=None, *, height_fraction: float = 0.56):
        super().__init__(parent)
        self.content = content
        self.height_fraction = max(0.35, min(0.75, float(height_fraction)))
        self.setObjectName("mediaViewport")
        self.setMinimumSize(0, 0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        content.setMinimumSize(0, 0)
        content.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(content)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, 160)

    def _update_height_limit(self) -> None:
        window = self.window()
        if window is None:
            return
        limit = max(180, int(window.height() * self.height_fraction))
        if self.maximumHeight() != limit:
            self.setMaximumHeight(limit)
            self.updateGeometry()

    def showEvent(self, event):
        super().showEvent(event)
        self._update_height_limit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_height_limit()


class HorizontalWheelScrollArea(QScrollArea):
    """Compact horizontal control strip that scrolls with the mouse wheel.

    Dense desktop toolbars should remain usable at laptop widths instead of
    shrinking buttons until their labels are clipped.  The strip hides its
    horizontal scrollbar and maps vertical wheel motion to left/right motion
    while the pointer is over the strip or one of its controls.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._fill_width = False
        self._resizing_content = False
        self.setObjectName("horizontalControlStrip")
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setWidgetResizable(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setWidget(self._make_content())

    def _make_content(self) -> QWidget:
        content = QWidget()
        content.setObjectName("horizontalControlContent")
        content.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        content.installEventFilter(self)
        from PyQt6.QtWidgets import QHBoxLayout

        self.content_layout = QHBoxLayout(content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(6)
        self._content = content
        return content

    def addWidget(self, widget: QWidget, stretch: int = 0) -> None:
        widget.installEventFilter(self)
        self.content_layout.addWidget(widget, stretch)
        self._resize_content()

    def insertWidget(self, index: int, widget: QWidget, stretch: int = 0) -> None:
        """Insert a control while preserving the toolbar's scroll behavior."""
        widget.installEventFilter(self)
        self.content_layout.insertWidget(index, widget, stretch)
        self._resize_content()

    def count(self) -> int:
        """Expose the contained control count like a toolbar layout."""
        return self.content_layout.count()

    def addStretch(self, stretch: int = 0) -> None:
        self.content_layout.addStretch(stretch)
        self._resize_content()

    def setFillWidth(self, enabled: bool) -> None:
        """Let short strips use the full viewport instead of bunching left."""
        self._fill_width = bool(enabled)
        self._resize_content()

    def _resize_content(self) -> None:
        if self._resizing_content:
            return
        self._resizing_content = True
        try:
            self._content.setMinimumWidth(self.viewport().width() if self._fill_width else 0)
            self._content.adjustSize()
        finally:
            self._resizing_content = False
        # QScrollArea's default hint is much taller than a toolbar. Without a
        # matching maximum, layouts reserve a large blank viewport and squeeze
        # the actual workspace below it.
        height = max(1, self._content.sizeHint().height())
        if self.minimumHeight() != height or self.maximumHeight() != height:
            self.setMinimumHeight(height)
            self.setMaximumHeight(height)
            self.updateGeometry()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._resize_content()

    def _scroll_horizontally(self, event) -> bool:
        delta = event.pixelDelta().y() or event.angleDelta().y()
        if not delta:
            delta = event.pixelDelta().x() or event.angleDelta().x()
        bar = self.horizontalScrollBar()
        if not delta or bar.maximum() <= 0:
            return False
        bar.setValue(bar.value() - delta)
        event.accept()
        return True

    def wheelEvent(self, event) -> None:
        if not self._scroll_horizontally(event):
            event.ignore()

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Wheel and self._scroll_horizontally(event):
            return True
        return super().eventFilter(watched, event)


class PanTableView(QTableView):
    """Table view with smooth trackpad scrolling and middle-click pan mode."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHorizontalScrollMode(QTableView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QTableView.ScrollMode.ScrollPerPixel)
        self._pan_mode = False
        self._pan_dragging = False
        self._last_pan_position = None
        self.setToolTip("Scroll with the trackpad. Middle-click to activate pan mode.")

    def _set_pan_mode(self, enabled: bool) -> None:
        self._pan_mode = enabled
        self._pan_dragging = False
        self._last_pan_position = None
        if enabled:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.setToolTip("Pan mode active: drag with the left or middle mouse button. Middle-click again to exit.")
        else:
            self.unsetCursor()
            self.setToolTip("Scroll with the trackpad. Middle-click to activate pan mode.")

    def wheelEvent(self, event) -> None:
        pixel = event.pixelDelta()
        angle = event.angleDelta()
        horizontal = pixel.x() or angle.x()
        vertical = pixel.y() or angle.y()
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier and not horizontal:
            horizontal, vertical = vertical, 0
        if horizontal:
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - horizontal)
        if vertical:
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - vertical)
        if horizontal or vertical:
            event.accept()
            return
        super().wheelEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.MiddleButton:
            self._set_pan_mode(not self._pan_mode)
            if self._pan_mode:
                self._pan_dragging = True
                self._last_pan_position = event.position().toPoint()
            event.accept()
            return
        if self._pan_mode and event.button() == Qt.MouseButton.LeftButton:
            self._pan_dragging = True
            self._last_pan_position = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._pan_mode and self._pan_dragging and self._last_pan_position is not None:
            position = event.position().toPoint()
            delta = position - self._last_pan_position
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            self._last_pan_position = position
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._pan_mode and event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._pan_dragging = False
            self._last_pan_position = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class DataFrameModel(QAbstractTableModel):
    """Small read-only Qt model for displaying pandas DataFrames."""

    def __init__(self, dataframe: pd.DataFrame | None = None, parent=None):
        super().__init__(parent)
        self._dataframe = dataframe if dataframe is not None else pd.DataFrame()

    def set_dataframe(self, dataframe: pd.DataFrame) -> None:
        self.beginResetModel()
        self._dataframe = dataframe
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._dataframe)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._dataframe.columns)

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role != Qt.ItemDataRole.DisplayRole:
            return None
        value = self._dataframe.iloc[index.row(), index.column()]
        if pd.isna(value):
            return ""
        if isinstance(value, (float, np.floating)):
            return f"{float(value):.5f}"
        return str(value)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return str(self._dataframe.columns[section])
        return str(self._dataframe.index[section])
