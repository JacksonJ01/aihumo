"""Export Vide Code AST study files for the AIHM Workspace pipelines."""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
import sys


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("projects", nargs="+", type=Path)
    args = parser.parse_args()
    apps_root = Path(__file__).resolve().parents[2]
    if str(apps_root) not in sys.path:
        sys.path.insert(0, str(apps_root))
    from AIHMapps.Vide_Code.codebaseStudy import StudyStore, scan_python_codebase

    args.output.mkdir(parents=True, exist_ok=True)
    manifest_path = args.output / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {"workspace": "AIHM Workspace", "tool": "Vide Code", "projects": []}
    for project in args.projects:
        root = project.resolve()
        study = scan_python_codebase(root)
        name = "vibedev" if root.name.casefold() == "app" else root.name.casefold().replace(" ", "-")
        json_path = args.output / f"{name}-study.json"
        sqlite_path = args.output / f"{name}-study.sqlite3"
        json_path.write_text(study.to_json(), encoding="utf-8")
        StudyStore(sqlite_path).save(study)
        entry = {"name": "Vide Code source" if name == "vibedev" else root.name, "root": str(root), "scan_id": study.scan_id, "json": json_path.name, "sqlite": sqlite_path.name, "counts": study.counts, "gaps": study.gaps}
        manifest["projects"] = [item for item in manifest.get("projects", []) if item.get("root") != str(root)]
        manifest["projects"].append(entry)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
