# AIHMapps Integration Map

## Runtime boundaries

| Application | Starts from | May call | Must not own |
|---|---|---|---|
| AIHM Workspace | `AIHM_Workspace/main.py` | App entry points, shared preferences and paths | Pipeline internals or other app source |
| AIHuMo Pipeline | `AiHuMoPipeline/main.py` | Pipeline modules, `shared`, stable user-data root | Hub implementation or unrelated app source |
| Justice Dance | `Justice_Dance/main.py` | `shared`, published movement/game contracts | Pipeline UI or other app source |
| Space Workspace | `Space_Workspace/main.py` | `shared`, its Space Explorer and Simulation | Hub or pipeline UI |
| Historical Map | `Historical_Map/main.py` | `shared`, atlas/map data | Hub or pipeline UI |
| Cognitive Games | `Cognitive_Games/main.py` | `shared`, its games and educational content | Hub or pipeline UI |
| Vide Code | package modules / Hub route | `shared`, selected project files and manifests | Source ownership of analyzed projects |

## Launch flow

1. `AIHM_Workspace/main.py` starts the Hub and owns its application catalog.
2. Selecting AIHuMo Pipeline opens the canonical `AiHuMoPipeline` entry point
   while preserving the active Hub/controller so Back returns to that window.
3. Other app cards open the app's own entry point or dialog owned by that app.
4. Each app uses shared preferences, theme, path, and data-contract modules from
   `shared` instead of maintaining a local duplicate.

## Data flow

```text
Source video ──> AIHuMo Pipeline Mode 0 ──> canonical processing artifacts
                                             │
                                             ├──> Mode 1 annotations/alignment output
                                             ├──> Mode 2 graph-view state/output
                                             ├──> Mode 4 movement-intelligence output
                                             └──> Mode 5 capture/model output

AIHM Workspace ──> app launch/navigation only
Applications ──> shared settings and explicit contracts
Vide Code ──> reads selected project roots/manifests; does not rewrite source
```

Mode 1 can run the optional HuMoAI rules adapter or the dense model against
recording features. Both write pending review proposals. Human annotations
remain separate and authoritative. HuMoAI rules are experimental.

Mode 0 artifacts remain in Mode 0 after successful validation. Modes 1–5
reference those immutable inputs and save their own additions in their own mode
branches. No mode takes ownership by moving another mode's files.

The processing root must be resolved through the shared path/settings contract.
The established project-relative data directory remains the active default
when it exists so completed and paused Mode 0 output stays discoverable. Fresh
installations use the per-user data directory. This compatibility data path is
external to the canonical source tree; apps must not create a second processed-
data tree just because they were launched from a different source folder.

## Dependency rules

- Shared modules are low-level and must not import UI code from an application.
- App packages can depend on shared contracts; applications must not depend on
  one another's private modules.
- Cross-app behavior uses entry points or versioned data contracts.
- Build scripts, tests, and manifests resolve the canonical application folder,
  never a hard-coded legacy `mainApp` source path.
- Existing external user data can provide compatibility reads while saved paths
  are being migrated, without retaining duplicate source code in this repo.
