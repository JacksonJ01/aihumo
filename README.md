# AIHMapps

AIHMapps is a collection of separate applications with one shared workspace
launcher and a small set of common preferences, path helpers, and contracts.
The applications have separate owners, tests, and runtime data.

## Applications

| Folder | Purpose | Entry point |
|---|---|---|
| `AIHM_Workspace/` | Application launcher and navigation | `main.py` |
| `AiHuMoPipeline/` | Human movement processing, annotation, alignment, and analysis | `main.py` |
| `Justice_Dance/` | Justice Dance application | `main.py` |
| `Cognitive_Games/` | Math, spelling, and cognitive learning games | `main.py` |
| `Space_Workspace/` | Space Explorer and simulation | `main.py` |
| `Historical_Map/` | Historical map and atlas | `main.py` |
| `Vide_Code/` | Codebase learning, templates, parsers, and reconstruction exercises | `main.py` |
| `shared/` | Shared preferences, paths, styles, and contracts | imported by app packages |
| `MainWebApp/` | Responsive web annotation studio | see its README and package scripts |

Planned standalone analysis pipeline: [HuMoAI design and roadmap](HuMoAI/README.md).

The desktop Hub opens each application from its own folder. Applications may
use `shared/` and published data contracts; they must not import another
application's private implementation. See [INTEGRATION_MAP.md](INTEGRATION_MAP.md)
for launch and data flow, [APPLICATION_MAP.md](APPLICATION_MAP.md) for the
living purpose-to-source map, and [MIGRATION_MAP.md](MIGRATION_MAP.md) for the
legacy retirement sequence.

## Run the desktop applications

Use a Python environment with the dependencies for the application you want.
From this folder:

```powershell
python AIHM_Workspace/main.py
python AiHuMoPipeline/main.py
python Justice_Dance/main.py
python Cognitive_Games/main.py
python Space_Workspace/main.py
python Historical_Map/main.py
python Vide_Code/main.py
```

Running `python main.py` from this folder is the convenience entry point for
AIHM Workspace. The repository `.vscode/launch.json` also exposes each desktop
application as a separate VS Code launch target.

The AIHuMo Pipeline uses its `requirements.txt` and rulebook. Other application
dependencies are documented in their folder. The pipeline's shared processed
data location is resolved by `shared/app_paths.py`; user data is deliberately
excluded from source control.

## Run tests

```powershell
python -m pytest AIHM_Workspace/tests Cognitive_Games/tests Historical_Map/tests Space_Workspace/tests Vide_Code/tests
python -m pytest AiHuMoPipeline/tests
```

See the application README files for focused setup, packaging, and testing
instructions. `MainWebApp/` is a separate Next.js application; run its own
commands from that folder. For Vercel, set its project root to `MainWebApp`.

## Personal data and GitHub

The repository excludes recordings, annotations, processed landmarks and
features, reports, local settings, recovery state, caches, and per-user
codebase scan results. Keep source manifests such as each app's `codebase.json`
free of private paths and user data before committing.
