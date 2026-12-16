"""Launch the standalone spelling bee or mathematics learning application."""
from __future__ import annotations

import sys
from pathlib import Path

AppsRoot = Path(__file__).resolve().parents[1]
WorkspaceRoot = AppsRoot.parent
PipelineRoot = AppsRoot / "AiHuMoPipeline"
for candidate in (WorkspaceRoot, PipelineRoot / "src"):
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

def main() -> int:
    from PyQt6.QtWidgets import QApplication
    from AiHMapps.shared.preferences import PreferenceStore
    from AiHMapps.shared.app_paths import user_data_dir
    from AiHMapps.Cognitive_Games.cognitive_games import CognitiveGameDialog

    if "--smoke-test" in sys.argv:
        return 0

    gameId = sys.argv[1] if len(sys.argv) > 1 else "spelling_bee"
    application = QApplication.instance() or QApplication(sys.argv)
    dialog = CognitiveGameDialog(gameId, preferences=PreferenceStore(user_data_dir() / "settings.json"))
    dialog.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
