"""Bind the workspace package to its checkout on case-sensitive importers."""
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


def bindWorkspacePackage():
    root = Path(__file__).resolve().parent
    if "AiHMapps" not in sys.modules:
        spec = spec_from_file_location("AiHMapps", root / "__init__.py",
                                       submodule_search_locations=[str(root)])
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot load workspace package at {root}")
        package = module_from_spec(spec)
        sys.modules["AiHMapps"] = package
        try:
            spec.loader.exec_module(package)
        except Exception:
            del sys.modules["AiHMapps"]
            raise
    return sys.modules["AiHMapps"]
