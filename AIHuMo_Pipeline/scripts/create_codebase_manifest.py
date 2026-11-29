"""Create the human-authored Vide Code file-selection manifest."""
from __future__ import annotations

import json
import os
from pathlib import Path


Root = Path(__file__).resolve().parents[1]
Output = Root / "codebase.json"
Template = Root / "docs" / "vide_code_codebase_template.json"

ExcludedParts = {
    ".git", ".venv", "venv", "__pycache__", ".pytest_cache", "dist", "build",
    "data", "models", "_archive", "node_modules",
}
Extensions = {".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".json", ".toml", ".yaml", ".yml", ".md"}


def include(path: Path) -> bool:
    return path.suffix.casefold() in Extensions and not any(part in ExcludedParts for part in path.parts)


def category(path: Path) -> str:
    value = path.as_posix().casefold()
    name = path.name.casefold()
    if "/tests/" in f"/{value}/" or name.startswith("test_"):
        return "testing"
    if any(token in value for token in ("asset", "resource", "icon", "font", "template")):
        return "assets_resources"
    if any(token in value for token in ("database", "repository", "migration", "sqlite", "storage")):
        return "data_storage"
    if any(token in value for token in ("integration", "device", "camera", "sdk", "adapter")):
        return "integrations"
    if any(token in value for token in ("qt", "ui", "dialog", "window", "widget", "hub")):
        return "ui_desktop"
    if any(token in value for token in ("pose", "movement", "motion", "tracking", "exercise", "gait", "alignment")):
        return "core_domain"
    if any(token in value for token in ("graph", "plot", "render", "art", "visual", "atlas")):
        return "visualization"
    if any(token in value for token in ("dataset", "storage", "processing", "pipeline", "metadata", "csv", "parquet", "database")):
        return "data_processing"
    if any(token in value for token in ("geometry", "math", "angle", "scale", "feature", "pca", "encoding")):
        return "algorithms_math"
    if any(token in value for token in ("security", "auth", "permission", "secret")):
        return "security"
    if any(token in value for token in ("cloud", "deploy", "docker", "aws", "azure", "gcp", "firebase")):
        return "cloud_deployment"
    if any(token in value for token in ("config", "settings", "schema", "pyproject", "requirements")):
        return "configuration"
    if path.suffix.casefold() == ".md":
        return "documentation"
    return "other"


def main() -> None:
    files = []
    for directory, directories, names in os.walk(Root):
        directories[:] = [name for name in directories if name not in ExcludedParts]
        for name in names:
            path = Path(directory) / name
            if include(path):
                files.append(path.relative_to(Root).as_posix())
    files.sort()
    template = json.loads(Template.read_text(encoding="utf-8"))
    categories = {
        name: {"description": value["description"], "files": []}
        for name, value in template["categories"].items()
    }
    for file in files:
        bucket = category(Path(file))
        categories[bucket]["files"].append(file)

    entry_points = [file for file in files if Path(file).name.casefold() in {"aih umodatastudio.py", "aih umodatastudio.py", "main.py", "__main__.py"}]
    entry_points.extend(file for file in files if "launch" in Path(file).name.casefold() or "run_" in Path(file).name.casefold())
    categories["entry_points"]["files"] = sorted(set(entry_points))

    manifest = {
        "schema_version": template["schema_version"],
        "template": template["template_name"],
        "project": {
            "name": "AIHuMo Pipeline",
            "root": ".",
            "learning_tool": "Vide Code",
            "description": "AI Human Movement processing, annotation, alignment, visualization, and movement intelligence pipeline.",
        },
        "entry_points": sorted(set(entry_points)),
        "categories": categories,
        "exclusions": {
            "policy": "Only source, configuration, documentation, and test files are listed; generated and third-party material is excluded.",
            "excluded_directories": sorted(ExcludedParts),
            "excluded_file_types": ["media", "databases", "compiled artifacts", "downloaded installers"],
        },
        "review_notes": [
            "Paths are relative to the selected project root.",
            "Testing remains listed for reference but should not be used as a primary learning target unless explicitly selected.",
            "The generated analysis file should be written as codebase.analyzed.json and must not replace this source manifest.",
            "Review the entry points and the other category before beginning a study.",
        ],
    }
    Output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {Output} with {len(files)} files")


if __name__ == "__main__":
    main()
