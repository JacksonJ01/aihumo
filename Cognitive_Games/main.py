"""Launch the standalone spelling bee or mathematics learning application."""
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
    from AIHMapps.shared.preferences import PreferenceStore
    from AIHMapps.shared.app_paths import user_data_dir
    from .cognitive_games import CognitiveGameDialog

    gameId = sys.argv[1] if len(sys.argv) > 1 else "spelling_bee"
    application = QApplication.instance() or QApplication(sys.argv)
    dialog = CognitiveGameDialog(gameId, preferences=PreferenceStore(user_data_dir() / "settings.json"))
    dialog.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
