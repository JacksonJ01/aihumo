"""Run the local annotation worker using the workspace Python environment."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
if __name__ == "__main__":
    arguments = sys.argv[1:]
    method = arguments.pop() if len(arguments) == 6 else "dense"
    if method == "humo":
        from aihumo.humoRules import analyze
    elif method == "dense":
        from aihumo.denseReview import analyze
    else:
        raise ValueError(f"Unknown analysis method: {method}")
    analyze(*arguments)
