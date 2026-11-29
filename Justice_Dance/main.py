"""Launch the Justice Dance workspace through the AIHuMo movement runtime."""
from __future__ import annotations

import sys
from pathlib import Path

AppsRoot = Path(__file__).resolve().parents[1]
WorkspaceRoot = AppsRoot.parent
PipelineRoot = AppsRoot / "AIHuMo_Pipeline"
for candidate in (WorkspaceRoot, PipelineRoot / "src"):
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


def main() -> int:
    from AIHMapps.Justice_Dance.movementGames import MovementGameDialog, load_game_definitions
    from AIHMapps.shared.preferences import PreferenceStore
    from AIHMapps.shared.app_paths import user_data_dir
    from PyQt6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication(sys.argv)
    definition = next(item for item in load_game_definitions() if item.id == "just_dance")
    dialog = MovementGameDialog(definition, preferences=PreferenceStore(user_data_dir() / "settings.json"))
    dialog.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
