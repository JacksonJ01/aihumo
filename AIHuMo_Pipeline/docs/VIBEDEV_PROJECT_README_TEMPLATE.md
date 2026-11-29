# Project Name

> A short sentence describing what this application does.

## Purpose

Explain the problem this application solves and who uses it.

## How to use this project with Vide Code

1. Ask an AI assistant to review the project structure.
2. Copy the codebase template JSON into the project.
3. Fill in the project name, entry points, categories, and file lists.
4. Open the JSON manifest in Vide Code.
5. Use the generated analysis JSON to select a category, file, function, or class.

## AI preparation instructions

Before opening this project in Vide Code, give the project folder,
the codebase template JSON, and
`VIBEDEV_AI_PROJECT_ANALYSIS_GUIDE.md` to an AI assistant. Ask it to produce
three files without changing the source code:

- `codebase.json` — the original categorized file-selection manifest
- `PROJECT_README.md` — this project’s human-readable explanation
- `analysis-notes.md` — the AI’s categorization decisions and uncertainties

Vide Code then reads `codebase.json` and creates the measured analysis file.

## Category map

| Category | What belongs here |
| --- | --- |
| Frontend | Browser UI, templates, client-side behavior |
| Desktop UI | Windows, dialogs, widgets, presentation logic |
| Backend | Services, orchestration, application workflows |
| Domain | Application-specific concepts and rules |
| Movement | Pose, tracking, motion, exercise analysis |
| Math | Geometry, statistics, algorithms, measurements |
| Data processing | Files, parsing, datasets, transformations |
| Visualization | Charts, graphs, renderers, overlays |
| Testing | Tests, fixtures, QA helpers |
| Security | Validation, auth, safe execution, secrets |
| Cloud | Hosting, remote APIs, deployment, storage |
| Configuration | Settings, schemas, build metadata |
| Documentation | Guides, examples, Markdown |

## Entry points

- `path/to/main.py` — explain what starts here.

## Development notes

- Supported runtimes:
- Required dependencies:
- Test command:
- Known limitations:
