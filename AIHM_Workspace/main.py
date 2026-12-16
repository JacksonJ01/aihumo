"""Launch the AIHM Workspace application catalog."""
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
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication
    from AiHMapps.shared.preferences import PreferenceStore
    from AiHMapps.shared.app_paths import user_data_dir
    from AiHMapps.shared.branding import (
        STARTUP_SPLASH_MS, application_icon, configure_process_identity,
        create_startup_splash,
    )
    from AiHMapps.AIHM_Workspace.main_hub import MainHubDialog

    if "--smoke-test" in sys.argv:
        return 0

    configure_process_identity()
    application = QApplication.instance() or QApplication(sys.argv)
    application.setApplicationName("AIHM Workspace")
    application.setApplicationDisplayName("AIHM Workspace")
    application.setOrganizationName("AIHM")
    application.setWindowIcon(application_icon())
    splash = create_startup_splash(
        titleText="AIHM Workspace", messageText="Loading AIHM Workspace..."
    )
    if splash is not None:
        splash.showMaximized()
        splash.raise_()
        application.processEvents()
    dialog = MainHubDialog(preferences=PreferenceStore(user_data_dir() / "settings.json"))

    def finishStartup() -> None:
        if splash is not None:
            splash.hide()
        dialog.showMaximized()
        dialog.raise_()
        dialog.activateWindow()
        if splash is not None:
            splash.close()

    QTimer.singleShot(STARTUP_SPLASH_MS if splash is not None else 0, finishStartup)
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
