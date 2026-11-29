# Vide Code Project Analysis Guide

This document is for the person who owns a codebase and the AI assistant they
ask to prepare it for Vide Code.

The goal is to create a focused learning map without changing the application.
The AI must analyze the project, preserve the original source, and produce a
JSON manifest that identifies which files belong to which part of the system.

## Instructions for the project owner

Give your AI assistant:

1. The root folder of the application.
2. `vide_code_codebase_template.json`, the general codebase category template.
3. This guide.
4. Any special preferences, such as naming style, preferred framework, or
   files that should never be included.

Tell the AI:

> Analyze this project for Vide Code. Do not modify source files. Identify the
> application entry points, major subsystems, and files that belong to each
> category in the template. Exclude tests, generated artifacts, vendored
> libraries, caches, and dependencies unless I explicitly include them. Return
> a completed `codebase.json` and explain every category decision.

## Instructions for the analyzing AI

### Preserve the project

- Do not edit, rename, move, or delete project files.
- Do not execute application code unless the owner explicitly asks for it.
- Do not include secrets, credentials, tokens, or private data in the manifest.
- Use project-relative paths only.
- Keep the category names from the template unchanged. A category may have an
  empty file list when the project does not contain that aspect.

### Inspect the project structure

Identify:

- Main entry points
- Application launchers
- User-interface files
- Backend or orchestration files
- Domain-specific logic
- Math and algorithm files
- Data-processing and storage files
- Visualization and rendering files
- Configuration files
- Security-related files
- Cloud and deployment files
- Documentation
- Tests and fixtures
- Generated or temporary output

### Categorize files by purpose

Use the file's name, path, imports, classes, functions, and documentation. A
file may appear in more than one category when it genuinely serves multiple
roles, but explain why.

Prefer the narrowest useful category. For example:

- A PyQt window belongs in `ui_desktop`.
- Pose estimation belongs in `movement`.
- Geometry and angle calculations belong in `math`.
- Parquet or CSV transformations belong in `data_processing`.
- Graph rendering belongs in `visualization`.
- Tests belong in `testing`, not in the primary application categories.

### Exclude by default

Do not place these in application learning categories unless requested:

- `tests/`
- `__pycache__/`
- `.pytest_cache/`
- `.venv/` and `venv/`
- `node_modules/`
- `dist/` and `build/`
- Generated reports
- Downloaded installers
- Copied third-party libraries
- Temporary files
- Database files
- Large media files

## Required output

Return these files:

### `codebase.json`

The original, human/AI-authored file-selection manifest. It must include:

- Project metadata
- Entry points
- Category descriptions
- Project-relative file lists
- Notes about exclusions

### `PROJECT_README.md`

A visually organized explanation containing:

- What the application does
- How it starts
- What each category means
- Which files are most important
- How to use the project with Vide Code
- Known gaps or uncertain classifications

### `analysis-notes.md`

A short audit explaining:

- How the files were categorized
- Which files were excluded and why
- Which categories are empty
- Which files may need human review
- Any inferred relationships between subsystems

## Quality checklist

Before returning the files, verify:

- Every listed file exists.
- Every path is relative to the project root.
- No absolute user paths appear in `codebase.json`.
- Tests are separated from production files.
- Generated artifacts are excluded.
- Entry points are identified.
- Empty categories remain present.
- Categories that do not apply are represented explicitly with empty lists.
- Uncertain decisions are documented rather than hidden.
- The JSON is valid and formatted with indentation.

## Vide Code follow-up

After the owner opens `codebase.json` in Vide Code, Vide Code creates an enriched
analysis file. That file adds measured counts for each selected file, such as:

- Functions
- Classes
- Methods
- Variables
- Loops
- Conditionals
- Imports
- Data structures
- Literal types
- Syntax errors
- Nested symbol inventories

The original `codebase.json` remains the source-of-truth selection document.
The enriched analysis is generated data and can be recreated after the project
changes.
