"""Shared desktop branding assets and startup splash construction."""
from __future__ import annotations

from pathlib import Path
import sys

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QLabel, QMainWindow, QProgressBar, QVBoxLayout, QWidget


BRANDING_DIR = Path(__file__).resolve().parents[1] / "AIHM_Workspace" / "assets" / "app_branding"
APP_LOGO_PNG = BRANDING_DIR / "aihumo_logo_v5.png"
APP_LOGO_ICO = BRANDING_DIR / "aihumo_logo_v5.ico"
APP_LOGO_ICNS = BRANDING_DIR / "aihumo_logo_v5.icns"
APP_SPLASH_PNG = BRANDING_DIR / "aihumo_splash_v1.png"
WINDOWS_APP_USER_MODEL_ID = "AIHuMo.DataStudio.Desktop"
STARTUP_SPLASH_MS = 3000
STARTUP_TITLE = "AIHuMo Data Studio"
STARTUP_MESSAGE = "Loading AIHuMo..."


def configure_process_identity() -> bool:
    """Give Windows launches their own taskbar identity instead of Python's.

    This must run before QApplication is constructed.  The packaged EXE also
    embeds the ICO, while this explicit identity covers development launches
    from VS Code or a terminal where the process executable is python.exe.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        result = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            WINDOWS_APP_USER_MODEL_ID
        )
    except (AttributeError, OSError):
        return False
    return result == 0


def application_icon() -> QIcon:
    """Return the canonical logo icon, or an empty icon if packaging is incomplete."""
    return QIcon(str(APP_LOGO_PNG)) if APP_LOGO_PNG.is_file() else QIcon()


class StartupLogoWindow(QMainWindow):
    """A real startup window that keeps the not-yet-visible Hub out of view."""

    def __init__(self, artwork: QPixmap, *, titleText: str = STARTUP_TITLE,
                 messageText: str = STARTUP_MESSAGE):
        super().__init__()
        self._artwork = artwork
        self.setObjectName("aihumoStartupSplash")
        self.setWindowTitle(f"{titleText} — Loading")
        self.setWindowIcon(application_icon())
        self.setMinimumSize(720, 540)
        self.resize(1100, 760)

        surface = QWidget()
        surface.setObjectName("startupSurface")
        layout = QVBoxLayout(surface)
        layout.setContentsMargins(56, 44, 56, 44)
        layout.setSpacing(16)
        layout.addStretch(1)

        artwork_label = QLabel()
        artwork_label.setObjectName("startupArtwork")
        artwork_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        artwork_label.setPixmap(artwork)
        layout.addWidget(artwork_label, 0, Qt.AlignmentFlag.AlignCenter)

        title = QLabel(titleText)
        title.setObjectName("startupTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        message = QLabel(messageText)
        message.setObjectName("startupMessage")
        message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(message)

        progress = QProgressBar()
        progress.setObjectName("startupProgress")
        progress.setRange(0, 0)
        progress.setTextVisible(False)
        progress.setFixedWidth(max(280, min(artwork.width(), 520)))
        progress.setFixedHeight(7)
        layout.addWidget(progress, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
        self.setCentralWidget(surface)
        self.setStyleSheet(
            "QWidget#startupSurface { background: #07172d; }"
            "QLabel#startupTitle { color: #f7f9ff; font-size: 28px; font-weight: 750; }"
            "QLabel#startupMessage { color: #a9bdd9; font-size: 15px; }"
            "QProgressBar { border: 0; border-radius: 3px; background: #1b3452; }"
            "QProgressBar::chunk { border-radius: 3px; background: #35c9d8; }"
        )
        self.setProperty("startupTitle", titleText)
        self.setProperty("startupMessage", messageText)

    def pixmap(self) -> QPixmap:
        """Retain the old splash inspection API for packaging checks."""
        return self._artwork

    def finish(self, _window=None) -> None:
        """Compatibility helper; startup visibility is orchestrated explicitly."""
        self.hide()
        self.close()


def create_startup_splash(size: int = 500, *, titleText: str = STARTUP_TITLE,
                          messageText: str = STARTUP_MESSAGE) -> StartupLogoWindow | None:
    """Create the logo inside a normal window instead of a floating overlay."""
    source = QPixmap(str(APP_SPLASH_PNG))
    if source.isNull():
        return None
    canvas = source.scaled(
        size,
        round(size * source.height() / source.width()),
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )

    return StartupLogoWindow(canvas, titleText=titleText, messageText=messageText)
