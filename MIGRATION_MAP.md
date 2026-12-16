# AIHMapps Migration and Integration Map

**Status:** Canonical split complete; legacy source retired from this repository  
**Baseline:** The repository root `AIHMapps/` is the only canonical application source tree.  
**Legacy source:** The tracked `mainApp/` source tree is retired. Existing user data remains in its established external location and is not included in this repository.

## 1. Canonical ownership

| Canonical folder | Owns | Entry point |
|---|---|---|
| `AIHM_Workspace/` | Hub, app catalog, navigation, artwork, and app guides | `AIHM_Workspace/main.py` |
| `AiHuMoPipeline/` | Modes 0–5, movement processing, annotation, models, and pipeline tests | `AiHuMoPipeline/main.py` |
| `Justice_Dance/` | Justice Dance experience and its assets | `Justice_Dance/main.py` |
| `Space_Workspace/` | Space Explorer and Space Simulation | `Space_Workspace/main.py` |
| `Historical_Map/` | Historical atlas and map experience | `Historical_Map/main.py` |
| `Cognitive_Games/` | Math, spelling, memory, and other cognitive games | `Cognitive_Games/main.py` |
| `Vide_Code/` | Codebase templates, parsers, catalog, and reconstruction study | `Vide_Code/` modules |
| `shared/` | Deliberately shared preferences, paths, visual styles, and versioned contracts | Imported by app packages |

An app may depend on `shared` and on published data contracts. It must not copy another app's implementation into its own source folder. The Hub launches app entry points; it does not own app internals.

## 2. Integration routes

```text
AIHM_Workspace
  ├── launches AiHuMoPipeline
  ├── launches Space_Workspace
  ├── launches Historical_Map
  ├── launches Cognitive_Games
  ├── launches Justice_Dance
  └── opens Vide_Code

AiHuMoPipeline ──> shared preferences, paths, style, and contracts
Other applications ──> shared interfaces only
AiHuMoPipeline outputs ──> stable processed-data root ──> Mode 1 annotations / Mode 4 movement intelligence
```

The canonical pipeline data location is `AiHuMoPipeline/data`. It contains
`Mode0` through `Mode5`, with A/B branches only under Modes 0 and 1. Existing
completed outputs and recovery state were migrated there, and saved metadata
references were updated to the new location. Successful Mode 0 artifacts remain
in Mode 0; later modes reference them and save mode-specific additions
separately.

## 3. Migration sequence and safeguards

1. **Baseline and inventory:** record owners, entry points, import edges, persisted data, runtime assets, generated outputs, and packaging inputs. Preserve both existing templates and per-app `codebase.json` files.
2. **Integration:** route the Hub through the canonical app entry points; route common settings and paths through `shared`; keep Mode 0 recovery/output behavior intact.
3. **Split duplicate source:** retain one implementation per owner. Move or remove duplicate app modules from the Pipeline only after imports and tests point to the owning application.
4. **Separate test ownership:** pipeline tests stay with the pipeline; app-specific tests stay beside their app. Shared contracts get focused cross-app tests.
5. **Retire legacy code:** completed for the repository source tree after canonical import checks and regression tests. Existing external user data remains at its established location so completed and paused work stays discoverable.
6. **Refresh manifests:** each app's `codebase.json` is generated from the general template; every listed path was checked against its app folder.
7. **Closeout:** canonical import checks and the current regression suite pass. Personal runtime data, local settings, reports, recordings, and recovery state remain excluded from Git.

## 4. What must not be discarded during retirement

- Completed annotations, recordings, raw landmarks, processed outputs, and recovery records.
- User-authored settings, local datasets, models, or configuration not represented in the canonical tree.
- The only copy of research/course material or generated reports until ownership and reuse are established.
- A build artifact that is still the only runnable release for a user workflow.

Generated caches and exact, verified copies may be cleaned after a successful canonical launch/test check. User data is not treated as a duplicate just because it lives beside old source code.

## 5. Retirement acceptance criteria

- The Hub opens every listed application through its canonical entry point.
- The Pipeline opens from both its own launcher and the Hub, and returns to the same Hub window.
- No active canonical launcher requires `mainApp` source modules.
- Shared utilities have one authoritative implementation.
- Every application manifest validates against the actual folder contents.
- Legacy saved data remains discoverable, and no output is overwritten or silently relocated.
- No `mainApp/` source files remain in the canonical GitHub tree.
