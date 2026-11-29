import sys
from pathlib import Path

AppsRoot = Path(__file__).resolve().parents[2]
if str(AppsRoot) not in sys.path:
    sys.path.insert(0, str(AppsRoot))

from AIHMapps.AIHM_Workspace.main_hub import MainHubDialog, SIMULATION_WORKSPACES
from AIHMapps.Space_Workspace.space_explorer.storage import Workspace
from AIHMapps.Space_Workspace.space_workspace import SpaceWorkspaceDialog


def test_space_workspace_exposes_three_modes(qt_app, tmp_path):
    dialog = SpaceWorkspaceDialog(workspace=Workspace(tmp_path / "space"))
    try:
        assert [dialog.modes.tabText(index) for index in range(dialog.modes.count())] == [
            "Mode 0 · NASA Lookup",
            "Mode 1 · Space Simulation",
            "Mode 2 · Annotations",
        ]
        assert dialog.mode_zero.Tabs.count() == 5
        assert dialog.mode_two.table.columnCount() == 5
    finally:
        dialog.close()


def test_simulations_workspace_starts_with_one_space_application(qt_app):
    assert len(SIMULATION_WORKSPACES) == 1
    assert SIMULATION_WORKSPACES[0].title == "Space"
    hub = MainHubDialog()
    try:
        assert any(button.text() == "Open Space" for button in hub.findChildren(type(hub.nav_buttons[0])))
    finally:
        hub.close()
