from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_all


bundle_dir = Path(SPECPATH)
project_root = bundle_dir.parent
workspace_root = project_root.parent

datas = [
    (str(project_root / "configs" / "config.json"), "configs"),
    (str(workspace_root / "AIHM_Workspace" / "assets" / "app_branding"), "AIHM_Workspace/assets/app_branding"),
    (str(workspace_root / "AIHM_Workspace" / "assets" / "hub_backgrounds"), "AIHM_Workspace/assets/hub_backgrounds"),
    (str(workspace_root / "AIHM_Workspace" / "assets" / "hub_cards_v2"), "AIHM_Workspace/assets/hub_cards_v2"),
    (str(workspace_root / "Justice_Dance" / "movement_games.json"), "Justice_Dance"),
    (str(workspace_root / "Justice_Dance" / "just_dance.jpg"), "Justice_Dance"),
    (str(project_root / "full_model" / "pose_landmarker_full.task"), "full_model"),
]
binaries = []
hiddenimports = [
    "scripts.prepare_viewer_features",
    "pyarrow.parquet",
]

# MediaPipe ships native libraries and task-support assets that must be copied
# in addition to its importable Python modules.
media_datas, media_binaries, media_hiddenimports = collect_all("mediapipe")
media_datas = [
    item for item in media_datas
    if "/test/" not in item[0].replace("\\", "/")
    and "/benchmark/" not in item[0].replace("\\", "/")
]
media_hiddenimports = [
    module for module in media_hiddenimports
    if ".test" not in module and ".benchmark" not in module
]
datas += media_datas
binaries += media_binaries
hiddenimports += media_hiddenimports

a = Analysis(
    [str(project_root / "main.py")],
    pathex=[str(project_root), str(project_root / "src"), str(workspace_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "torch", "torchvision"],
    noarchive=False,
    optimize=1,
)
# Some third-party hooks include their own test fixtures as data files. They
# are not needed at runtime and can include sample Parquet/media artifacts.
a.datas = [
    item for item in a.datas
    if not item[0].replace("\\", "/").startswith((
        "pyarrow/tests/",
        "mediapipe/tasks/python/test/",
        "mediapipe/tasks/python/benchmark/",
    ))
]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AIHuMo Data Studio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project_root / "assets" / "app_branding" / "aihumo_logo_v5.ico"),
    contents_directory=".",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="AIHuMo Data Studio",
)

# macOS users expect an application bundle. Windows and Linux keep the regular
# one-folder COLLECT output.
if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="AIHuMo Data Studio.app",
        icon=str(project_root / "assets" / "app_branding" / "aihumo_logo_v5.icns"),
        bundle_identifier="org.aihumo.datastudio",
        info_plist={
            "CFBundleDisplayName": "AIHuMo Data Studio",
            "CFBundleName": "AIHuMo Data Studio",
            "NSHighResolutionCapable": True,
        },
    )
