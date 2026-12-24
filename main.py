"""Launch the canonical AIHM Workspace from one convenient entry point."""
from __future__ import annotations

import sys
from pathlib import Path

WorkspaceRoot = Path(__file__).resolve().parent.parent
if str(WorkspaceRoot) not in sys.path:
    sys.path.insert(0, str(WorkspaceRoot))

if __package__:
    from .workspaceBootstrap import bindWorkspacePackage
else:
    from workspaceBootstrap import bindWorkspacePackage

bindWorkspacePackage()

from AiHMapps.AIHM_Workspace.main import main


if __name__ == "__main__":
    raise SystemExit(main())

