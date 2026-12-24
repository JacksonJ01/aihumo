"""Shared test bootstrap for the separately owned AIHM applications."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

AppsRoot = Path(__file__).resolve().parent
WorkspaceRoot = AppsRoot.parent
if str(AppsRoot) not in sys.path:
    sys.path.insert(0, str(AppsRoot))
from workspaceBootstrap import bindWorkspacePackage
bindWorkspacePackage()
PipelineSrc = AppsRoot / "AiHuMoPipeline" / "src"
for candidate in (WorkspaceRoot, PipelineSrc):
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


@pytest.fixture(scope="session")
def qt_app():
    """Provide one offscreen Qt application for app-owned interface tests."""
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

