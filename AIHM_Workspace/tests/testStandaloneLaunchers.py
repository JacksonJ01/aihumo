"""Verify every canonical desktop entry point can start from its own file."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


AppsRoot = Path(__file__).resolve().parents[2]
Launchers = (
    "main.py",
    "AIHM_Workspace/main.py",
    "AiHuMoPipeline/main.py",
    "Justice_Dance/main.py",
    "Cognitive_Games/main.py",
    "Space_Workspace/main.py",
    "Historical_Map/main.py",
    "Vide_Code/main.py",
)


def testStandaloneLaunchers() -> None:
    for launcher in Launchers:
        completed = subprocess.run(
            [sys.executable, str(AppsRoot / launcher), "--smoke-test"],
            cwd=AppsRoot.parent,
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        assert completed.returncode == 0, (
            f"{launcher} failed its standalone smoke test.\n"
            f"stdout:\n{completed.stdout}\n"
            f"stderr:\n{completed.stderr}"
        )
