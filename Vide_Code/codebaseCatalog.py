"""Turn an AI-authored Vide Code manifest into an enriched learning catalog."""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

from .codebaseStudy import scan_python_codebase


def _category_for(path: str, imports: list[str], declared: dict[str, list[str]]) -> str:
    normalized = path.casefold().replace("\\", "/")
    for category, files in declared.items():
        if path in files or normalized in {item.casefold().replace("\\", "/") for item in files}:
            return category
    if "/test" in normalized or normalized.startswith("test"):
        return "testing"
    if any(token in normalized for token in ("qt", "ui", "dialog", "window", "widget", "hub")):
        return "ui_desktop"
    if any(token in normalized for token in ("pose", "movement", "motion", "tracking", "exercise", "gait")):
        return "movement"
    if any(token in normalized for token in ("graph", "plot", "render", "art", "visual")):
        return "visualization"
    if any(token in normalized for token in ("dataset", "storage", "processing", "pipeline", "metadata", "csv", "parquet")):
        return "data_processing"
    if any(token in normalized for token in ("geometry", "math", "angle", "scale", "feature")):
        return "math"
    if any(token in item.casefold() for item in imports for token in ("supabase", "aws", "azure", "gcp", "firebase")):
        return "cloud"
    if any(token in normalized for token in ("config", "settings", "schema", "pyproject", "requirements")):
        return "configuration"
    return "other"


def enrich_manifest(manifest_path: str | Path, *, output_path: str | Path | None = None) -> dict[str, object]:
    """Preserve the original manifest and append measured per-file analysis."""
    manifest_file = Path(manifest_path).resolve()
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    root = Path(manifest.get("project", {}).get("root") or manifest_file.parent).expanduser().resolve()
    categories = manifest.setdefault("categories", {})
    declared = {name: list(value.get("files", [])) for name, value in categories.items() if isinstance(value, dict)}
    files = [item for category in declared.values() for item in category]
    study = scan_python_codebase(root, include_files=files or None)
    enriched = copy.deepcopy(manifest)
    analysis = enriched.setdefault("analysis", {})
    analysis["generated_at"] = datetime.now(timezone.utc).isoformat()
    analysis["scan_id"] = study.scan_id
    analysis["files"] = {}
    stats: dict[str, dict[str, int]] = {}
    for file in study.files:
        imports = sorted({item for item in file.imports})
        category = _category_for(file.path, imports, declared)
        record = {
            "category": category,
            "lines": file.lines,
            "functions": file.functions,
            "classes": file.classes,
            "loops": file.loops,
            "conditionals": file.conditionals,
            "imports": imports,
            "syntax_errors": file.errors,
            "symbols": [{"name": item.qualified_name, "kind": item.kind, "line_start": item.line_start, "line_end": item.line_end, "scope": item.scope, "inventory": item.inventory} for item in file.symbols],
        }
        analysis["files"][file.path] = record
        bucket = stats.setdefault(category, {"files": 0, "lines": 0, "functions": 0, "classes": 0, "loops": 0})
        for key in bucket:
            bucket[key] += 1 if key == "files" else record[key]
    analysis["category_stats"] = stats
    destination = Path(output_path) if output_path else manifest_file.with_name(manifest_file.stem + ".analyzed.json")
    destination.write_text(json.dumps(enriched, indent=2), encoding="utf-8")
    return enriched
