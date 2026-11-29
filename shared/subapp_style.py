"""Shared visual language for AIHuMo pipeline and game sub-applications."""
from __future__ import annotations

from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication, QWidget


def fit_window_to_available_screen(
    widget: QWidget,
    *,
    preferred: tuple[int, int],
    minimum: tuple[int, int] = (720, 520),
    coverage: tuple[float, float] = (0.80, 0.80),
) -> None:
    """Size a movable window by screen percentage and center it initially.

    Qt reports the usable screen rectangle with the taskbar/dock removed.  By
    sizing against that rectangle instead of fixed pixels, the same margin is
    retained on small laptops, high-resolution monitors, and secondary screens.
    """
    parent = widget.parentWidget()
    screen = (parent.screen() if parent is not None else None) or widget.screen() or QApplication.primaryScreen()
    if screen is None:
        widget.resize(*preferred)
        return
    available = screen.availableGeometry()
    horizontal = min(0.96, max(0.40, float(coverage[0])))
    vertical = min(0.96, max(0.40, float(coverage[1])))
    width = min(available.width() - 16, max(480, int(available.width() * horizontal)))
    height = min(available.height() - 16, max(420, int(available.height() * vertical)))
    minimum_width = min(minimum[0], width)
    minimum_height = min(minimum[1], height)
    widget.setMinimumSize(minimum_width, minimum_height)
    widget.resize(width, height)
    frame = widget.frameGeometry()
    frame.moveCenter(available.center())
    widget.move(frame.topLeft())


def contrast_text(color: str) -> str:
    """Choose readable text for a user-selected accent color."""
    try:
        rgb = QColor(color)
        luminance = (0.2126 * rgb.redF() + 0.7152 * rgb.greenF() + 0.0722 * rgb.blueF())
        return "#07152f" if luminance > 0.62 else "#ffffff"
    except (TypeError, ValueError):
        return "#ffffff"


def subapp_stylesheet(theme: str, appearance: dict[str, str] | None = None) -> str:
    dark = theme in {"Dark", "High contrast"}
    if dark:
        colors = {
            "window": "#091426", "panel": "#101d33", "card": "#16263f",
            "text": "#f5f7ff", "muted": "#b7c2d8", "border": "#354967",
            "accent": "#36c9d8", "accent2": "#7867ef", "field": "#0c192c",
            "track": "#263957",
        }
    else:
        colors = {
            "window": "#f5f7fb", "panel": "#ffffff", "card": "#ffffff",
            "text": "#15213d", "muted": "#63708a", "border": "#d4ddea",
            "accent": "#22bdd1", "accent2": "#7563e7", "field": "#eef2f7",
            "track": "#dce4ef",
        }
    appearance = appearance or {}
    for key in ("primary", "secondary", "tertiary"):
        value = appearance.get(key)
        if isinstance(value, str) and len(value) == 7 and value.startswith("#"):
            colors[{"primary": "accent", "secondary": "accent2", "tertiary": "tertiary"}[key]] = value
    colors["accent_text"] = contrast_text(colors["accent"])
    colors["accent2_text"] = contrast_text(colors["accent2"])
    colors["tertiary_text"] = contrast_text(colors.get("tertiary", colors["accent"]))
    return f"""
        QDialog, QMainWindow {{ background: {colors['window']}; color: {colors['text']}; font-family: "Segoe UI"; }}
        QWidget#subAppBody {{ background: {colors['window']}; color: {colors['text']}; }}
        QWidget, QLabel, QCheckBox, QRadioButton, QGroupBox {{ color: {colors['text']}; }}
        QScrollArea {{ background: {colors['window']}; border: none; }}
        QScrollArea > QWidget > QWidget {{ background: {colors['window']}; }}
        QAbstractScrollArea::viewport {{ background: {colors['field']}; color: {colors['text']}; }}
        QFrame#subAppHeader {{ background: {colors['panel']}; border: 1px solid {colors['border']}; border-radius: 14px; }}
        QLabel#subAppTitle {{ font-size: 22px; font-weight: 800; color: {colors['text']}; }}
        QLabel#subAppDescription {{ color: {colors['muted']}; font-size: 13px; padding: 4px 2px 8px 2px; }}
        QLabel#statusPanel {{ background: {colors['panel']}; border: 1px solid {colors['border']}; border-radius: 11px; padding: 10px 12px; color: {colors['muted']}; }}
        QLabel#metricCard {{ background: {colors['card']}; border: 1px solid {colors['border']}; border-radius: 10px; padding: 8px 12px; font-weight: 700; min-width: 120px; }}
        QLabel#cognitivePrompt {{ background: {colors['card']}; border: 1px solid {colors['border']}; border-radius: 14px; padding: 16px; font-size: 20px; font-weight: 700; }}
        QGroupBox {{ background: {colors['panel']}; border: 1px solid {colors['border']}; border-radius: 12px; margin-top: 12px; padding: 14px 10px 10px 10px; font-weight: 700; }}
        QGroupBox::title {{ subcontrol-origin: margin; left: 13px; padding: 0 6px; color: {colors['accent']}; }}
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit, QListWidget, QTableWidget, QTableView {{ color: {colors['text']}; background: {colors['field']}; alternate-background-color: {colors['panel']}; gridline-color: {colors['border']}; border: 1px solid {colors['border']}; border-radius: 9px; padding: 7px 9px; selection-background-color: {colors['accent2']}; }}
        QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: {colors['muted']}; background: {colors['track']}; }}
        QComboBox QAbstractItemView {{ color: {colors['text']}; background: {colors['panel']}; border: 1px solid {colors['border']}; selection-background-color: {colors['accent2']}; }}
        QHeaderView::section {{ color: {colors['text']}; background: {colors['panel']}; border: none; border-right: 1px solid {colors['border']}; border-bottom: 1px solid {colors['border']}; padding: 7px 9px; font-weight: 700; }}
        QTableCornerButton::section {{ background: {colors['panel']}; border: 1px solid {colors['border']}; }}
        QPushButton {{ color: {colors['text']}; background: {colors['panel']}; border: 1px solid {colors['border']}; border-radius: 10px; padding: 8px 12px; font-weight: 650; }}
        QPushButton:hover {{ border-color: {colors['accent']}; background: {colors['card']}; }}
        QPushButton:disabled {{ color: {colors['muted']}; background: {colors['field']}; }}
        QPushButton#primaryAction {{ color: {colors['accent2_text']}; background: {colors['accent2']}; border: none; }}
        QPushButton#primaryAction:hover {{ color: {colors['accent_text']}; background: {colors['accent']}; }}
        QPushButton#backAction {{ background: transparent; }}
        QProgressBar {{ color: {colors['text']}; background: {colors['track']}; border: 1px solid {colors['border']}; border-radius: 7px; text-align: center; min-height: 13px; }}
        QProgressBar::chunk {{ background: {colors.get('tertiary', colors['accent'])}; border-radius: 6px; }}
        QSlider::groove:horizontal {{ background: {colors['track']}; height: 7px; border-radius: 3px; }}
        QSlider::handle:horizontal {{ background: {colors['accent2']}; border: 2px solid {colors['accent']}; width: 17px; margin: -6px 0; border-radius: 9px; }}
        QScrollBar:vertical {{ background: transparent; width: 11px; margin: 3px; }}
        QScrollBar::handle:vertical {{ background: {colors['border']}; min-height: 32px; border-radius: 5px; }}
        QScrollBar::handle:vertical:hover {{ background: {colors['accent']}; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QToolTip {{ color: {colors['text']}; background: {colors['card']}; border: 1px solid {colors['accent']}; padding: 5px; }}
    """
