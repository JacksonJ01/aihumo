"""Generate a category-complete Vide Code manifest for any application folder."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def createManifest(root: str | Path, *, output: str | Path | None = None,
                   projectName: str | None = None, templatePath: str | Path | None = None) -> Path:
    projectRoot = Path(root).resolve()
    templateFile = Path(templatePath) if templatePath else Path(__file__).resolve().parent / "codebase_template.json"
    template = json.loads(templateFile.read_text(encoding="utf-8"))
    excluded = set(template["instructions"]["exclude_by_default"])
    ignored = {
        ".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache",
        ".ruff_cache", ".next", ".turbo", ".vercel", ".cache", "coverage",
        "playwright-report", "test-results", "dist", "build", "node_modules",
        "data", "reports", "full_model", "mainApp", "_archive", ".pytest-audit",
    }
    categories = {name: {"description": value["description"], "files": []} for name, value in template["categories"].items()}
    files: list[str] = []
    for directory, subdirectories, filenames in os.walk(projectRoot):
        subdirectories[:] = [name for name in subdirectories if name not in ignored]
        for filename in filenames:
            path = Path(directory) / filename
            if path.suffix.casefold() not in {".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".scss", ".json", ".toml", ".yaml", ".yml", ".md", ".txt"}:
                continue
            if any(part in ignored for part in path.relative_to(projectRoot).parts):
                continue
            files.append(path.relative_to(projectRoot).as_posix())
    files.sort()

    def categoryFor(pathText: str) -> str:
        path = Path(pathText)
        value = pathText.casefold()
        if "tests/" in value or path.name.startswith("test_"):
            return "testing"
        if path.name in {"main.py", "__main__.py"} or "launcher" in value:
            return "entry_points"
        if path.suffix.casefold() == ".md":
            return "documentation"
        if any(token in value for token in ("asset", "resource", "image", "icon", "font")):
            return "assets_resources"
        if any(token in value for token in ("security", "auth", "permission", "secret")):
            return "security"
        if any(token in value for token in ("cloud", "deploy", "docker", "terraform", "workflow")):
            return "cloud_deployment"
        if any(token in value for token in ("model", "train", "inference", "classifier", "machine_learning")):
            return "machine_learning"
        if any(token in value for token in ("graph", "plot", "render", "visual", "atlas", "artwork")):
            return "visualization"
        if any(token in value for token in ("math", "geometry", "angle", "feature", "encoding", "pca")):
            return "algorithms_math"
        if any(token in value for token in ("database", "repository", "migration", "sqlite", "storage")):
            return "data_storage"
        if any(token in value for token in ("processing", "pipeline", "dataset", "metadata", "export", "manifest")):
            return "data_processing"
        if any(token in value for token in ("api", "server", "backend", "route", "endpoint")):
            return "api_backend"
        if any(token in value for token in ("ui", "window", "dialog", "widget", "hub", "desktop")):
            return "ui_desktop"
        if any(token in value for token in ("web", "frontend", "component", "page", "route")):
            return "ui_web"
        if any(token in value for token in ("config", "setting", "schema", "pyproject", "requirement")):
            return "configuration"
        if path.suffix.casefold() in {".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".scss"}:
            return "core_domain"
        return "other"

    for pathText in files:
        categories[categoryFor(pathText)]["files"].append(pathText)
    entryPoints = categories["entry_points"]["files"]
    manifest = {
        "schema_version": template["schema_version"],
        "template": template["template_name"],
        "project": {"name": projectName or projectRoot.name, "root": ".", "learning_tool": "Vide Code"},
        "entry_points": entryPoints,
        "categories": categories,
        "exclusions": {"directories": sorted(ignored), "policy": "Generated outputs, dependencies, caches, and private data are excluded."},
        "review_notes": ["All template categories are retained, including categories with no project files.", "Paths are relative to this project folder."],
    }
    destination = Path(output) if output else projectRoot / "codebase.json"
    destination.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return destination


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python create_codebase_manifest.py PROJECT_FOLDER [OUTPUT_JSON]")
        return 2
    target = createManifest(sys.argv[1], output=sys.argv[2] if len(sys.argv) > 2 else None)
    print(f"Created {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

