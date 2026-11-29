"""Test bootstrap for Space_Workspace."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

WorkspaceRoot = Path(__file__).resolve().parents[3]
PipelineSrc = WorkspaceRoot / "AIHMapps" / "AIHuMo_Pipeline" / "src"
for candidate in (WorkspaceRoot, PipelineSrc):
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


@pytest.fixture(scope="session")
def qt_app():
    from PyQt6.QtCore import QCoreApplication, QEvent
    from PyQt6.QtWidgets import QApplication

    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        app.setQuitOnLastWindowClosed(False)
        yield app
        app.closeAllWindows()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
