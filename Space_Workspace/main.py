"""Launch the Space Workspace application."""
from __future__ import annotations

import sys
from pathlib import Path

WorkspaceRoot = Path(__file__).resolve().parents[2]
PipelineRoot = WorkspaceRoot / "AIHMapps" / "AIHuMo_Pipeline"
for candidate in (WorkspaceRoot, PipelineRoot / "src"):
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


def main() -> int:
    from PyQt6.QtWidgets import QApplication
    from .space_workspace import SpaceWorkspaceDialog

    application = QApplication.instance() or QApplication(sys.argv)
    dialog = SpaceWorkspaceDialog()
    dialog.showMaximized()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
