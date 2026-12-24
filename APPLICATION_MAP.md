# AIHM Workspace Living Application Map

This document explains what every application in AIHM Workspace is intended to
do, which source files make that behavior happen, which manifest inventories
the files, and where its tests live. It is the human-readable companion to the
machine-readable `codebase.json` files.

The product distinction is deliberate:

- **AIHM Workspace** means **AI Human** and is the overall application hub.
- **AIHuMo Pipeline** means **AI Human Movement** and is the movement-processing
  and annotation application inside the Workspace.

## How to use this map

Start with the application's `main.py`, then follow the owner files listed in
its section. Use that application's `codebase.json` when a complete categorized
inventory is needed. Shared helpers may be imported from `shared/`, but one app
must not depend on another app's private implementation.

Whenever ownership changes, update all four items together:

1. The owning application's purpose and workflow in this document.
2. Its entry point and owner-file list here.
3. Its local `codebase.json` and the root `codebase.json`.
4. Its focused tests and any affected integration tests.

## Current migration rule

The migration is now a clean cutover. `AiHMapps/` is the only application
workspace and the only active source tree. Do not create or retain a `legacy/`
archive, an `AiHuMo_apps/` container, or duplicate application/data trees.
All user-owned files that are still needed must be placed in their canonical
application location before the old location is removed. After verification,
empty migration directories are removed.

The desktop recording library lives in `AiHuMoPipeline/data/<participant>/S####/V####/`.
Open **Recordings** in AiHuMo Data Studio to find an original, launch processing,
annotate, open graphs or browse the recording folder. Modes share the same files.
Session alignment remains one level above the individual camera folders.
See [recording storage](AiHuMoPipeline/docs/AIHUMO_PIPELINE_RULEBOOK.md#recording-storage).

## AIHM Workspace

**Purpose:** AIHM Workspace is the desktop front door. It presents the app
catalog, focused Movement, Simulations, and Education views, search, recent
work, the carousel, shared appearance settings, app guides, and routes into the
independent applications. It does not own movement processing, game scoring,
historical records, or simulation algorithms.

**Launch:** `AIHM_Workspace/main.py`, or the repository convenience launcher
`main.py`.

**Primary files:**

- `AIHM_Workspace/main.py` creates the desktop application, shows the startup
  artwork as the only initial window, and then opens the Workspace.
- `AIHM_Workspace/main_hub.py` owns the catalog, navigation, search, carousel,
  recent-app cards, background presentation, settings actions, and app launch
  routing.
- `AIHM_Workspace/app_guides.py`, `how_to_dialog.py`, and `hub_about.py` provide
  application guidance and Workspace information.
- `AIHM_Workspace/assets/` contains Workspace artwork and presentation assets.
- `AIHM_Workspace/tests/` verifies catalog, navigation, carousel, startup, and
  launch behavior.

**Manifest:** `AIHM_Workspace/codebase.json`.

## AIHuMo Pipeline

**Purpose:** AIHuMo Pipeline turns source recordings into recoverable movement
data, supports human annotation and two-camera alignment, visualizes movement
signals and poses, curates verified movement examples, and provides live
capture and future model execution. Mode 0 remains the canonical owner of its
processed outputs; later modes read those artifacts and write only their own
additional records.

**Launch:** `AiHuMoPipeline/main.py`.

**Application shell:**

- `AiHuMoPipeline/app/AIHuMoDataStudio.py` owns the mode-selection window,
  submode selection, recent work, resume behavior, and transitions among Modes
  0–5.
- `AiHuMoPipeline/app/preferences.py`, `branding.py`, `subapp_style.py`, and
  repository `shared/` modules keep settings, naming, paths, and visual behavior
  consistent.

### Mode 0 — Processing

Mode 0 processes one recording or batches of session folders. It performs
preflight inspection, pose estimation, feature extraction, skeleton rendering,
quality analysis, review-only annotation suggestions, export, recovery, and
resource/progress reporting.

- Desktop workflow: `app/mode0_process.py`, `app/mode0_batch.py`,
  `app/preflight.py`, `app/processing_resume.py`.
- Optional angular travel: `src/aihumo/motionTravel.py` accumulates absolute
  anatomical angle changes in degrees without bridging missing frames.
- Processing core: `src/aihumo/processing.py`, `pose.py`, `features.py`,
  `geometry.py`, `tracking.py`, `tracking_quality.py`, `quality.py`, and
  `annotation_suggestions.py`.
- Reliability and estimates: `src/aihumo/processing_state.py`,
  `batch_manifest.py`, `resource_estimation.py`, `performance.py`, `storage.py`,
  and `validation.py`.
- Output ownership and collision-free paths: repository
  `shared/output_layout.py` and `shared/app_paths.py`.

Completed Mode 0 data stays in its Mode 0 branch. Opening Mode 1 after
processing is a navigation action, not a file move.

### Mode 1 — Annotation and two-camera alignment

Mode 1A annotates one processed recording. Mode 1B aligns and annotates exactly
two cameras from the same participant/session. Human annotations remain
authoritative. The managed library keeps generated proposals and decisions
in `predictions.json` and human rows in `annotations.json`. Only explicit
acceptance or editing promotes a proposal. Other intervals cannot overwrite
an explicit Activity target. Regression cases live in
`AiHuMoPipeline/tests/test_reviewIntegrity.py` and `tests/test_humo_rules.py`.

- `app/mode1_annotation.py` owns single-video annotation, bounded playback,
  annotation editing, deterministic hierarchy display, and session completion.
- `app/mode2_alignment.py` is the historical module name for the current Mode
  1B two-camera alignment workspace.
- `app/playback.py`, `trim_subvideos.py`, `suggestion_review.py`, and
  `aligned_graph_viewer.py` support playback, trimming, review, and aligned
  graph navigation.
- `src/aihumo/annotations.py`, `alignment.py`, `reps.py`, and `rep_detection.py`
  provide annotation, timing, and repetition logic.
- **Analyze Automatically** selects the learned `denseReview.py` model or the
  experimental `humoRules.py` calculus rules. `scripts/analyzeMovement.py` runs
  the worker, `denseStream.py` bounds long recordings, and
  `app/suggestion_review.py` presents pending proposals. See `HuMoAI/README.md`
  for scope and validation limits.

### Mode 2 — Interactive Graph Viewer

Mode 2 presents one viewer with 2D and 3D choices. It synchronizes video,
annotations, time-series values, selected joint angles, and pose views while
preserving readable scrollable Show All layouts.

- 2D: `app/graph_viewer.py`, `joint_graph.py`, and `graph_navigation.py`.
- 3D: `app/pose_viewer.py` and `orientation_cube.py`.
- Shared graph calculations: `src/aihumo/graphs.py`, `scaling.py`, and
  `windowing.py`.

### Mode 3 — Available Workspace

Mode 3 is intentionally reserved until its replacement is approved. Its tile
and explanatory behavior live in `app/AIHuMoDataStudio.py`; it must not silently
be repurposed.

### Mode 4 — Movement Intelligence

Mode 4 curates verified movement encodings and supports comparison and quality
review. It is the bridge from reviewed annotations to later recognition and
model research.

- `app/movement_atlas.py` presents movement examples and encoding details.
- `app/exercise_mapping_review.py` and `app/quality_review.py` support mapping,
  comparison, and tracking-quality investigation.
- `src/aihumo/movement_encoding.py`, `exercise_mapping.py`,
  `exercise_library.py`, and `dataset_builder.py` create and organize versioned
  numerical representations. Re-exporting reconciles edits and removals for
  each source and reports untracked or unusable repetitions.

### Mode 5 — Record & Analyze and Run Model

Mode 5 records a camera source and hands the finalized recording to canonical
Mode 0 processing. Run Model currently shows an informational dialog.
Capture supports Compact MP4 and optional lossless RGB recording through
FFmpeg. Both use the same feature pipeline.

- `app/live_capture.py` owns preview, recording, finalization, and the handoff
  to Mode 0.
- `src/aihumo/model.py`, `dataset.py`, `evaluate.py`, and `splits.py` provide
  modular training and evaluation foundations.

**Configuration and contracts:** `AiHuMoPipeline/configs/` contains versioned
processing, schema, exercise, game, rulebook, and model configuration. Existing
JSON keys and Parquet columns are compatibility contracts and are not renamed
without migration support.

**Tests:** `AiHuMoPipeline/tests/` contains focused unit, UI-state, recovery,
resource, annotation, graph, live-capture, and end-to-end contract tests.

**Manifest:** `AiHuMoPipeline/codebase.json`.

## Justice Dance

**Purpose:** Justice Dance uses already processed AIHuMo features for rhythm,
coordination, dance, and partner-sync challenges. It does not rerun pose
estimation.

**Launch:** `Justice_Dance/main.py`.

**Primary files:**

- `Justice_Dance/movementGames.py` loads feature recordings, constructs the
  game window and shared canvas, and routes configured game variants through
  the scoring backend.
- `Justice_Dance/movement_games.json` is the data-driven game catalog; adding or
  changing a registered mode begins here rather than hardcoding another tile.
- The reusable scoring core is `AiHuMoPipeline/src/aihumo/game_engine.py`.
- `Justice_Dance/tests/` verifies catalog loading, feature pairing, and game
  behavior.

**Manifest:** `Justice_Dance/codebase.json`.

## Cognitive Games — Spelling Bee and Math Challenge

**Purpose:** Cognitive Games provides standalone education activities that do
not require a movement recording or camera.

**Launch:** `Cognitive_Games/main.py`.

**Primary files:**

- `Cognitive_Games/cognitive_games.py` contains the shared game window,
  `SpellingBeeDialog`, `MathGameDialog`, keyboard-safe answer handling,
  difficulty behavior, scoring, and game selection.
- `Cognitive_Games/data/dictionary.json` supplies the Spelling Bee vocabulary
  and definitions.
- `Cognitive_Games/tests/` verifies dictionary loading, question generation,
  answer submission, and navigation behavior.

**Manifest:** `Cognitive_Games/codebase.json`.

## Space Workspace — Space Explorer and Simulation

**Purpose:** Space Workspace combines NASA/archive lookup, a deterministic
orbital simulation sandbox, and an annotation/review area for selected space
products.

**Launch:** `Space_Workspace/main.py`.

**Primary files:**

- `Space_Workspace/space_workspace.py` builds the three tabs: NASA Lookup,
  Space Simulation, and Annotations, and passes selected products between them.
- `Space_Workspace/space_simulation.py` contains the deterministic two-body
  orbital and finite-thrust model.
- `Space_Workspace/space_simulation_widget.py` renders the simulation and owns
  its interactive controls.
- `Space_Workspace/space_explorer/` contains catalog, FITS, MAST, other archive,
  overlap, visualization, and UI components for research data.
- `Space_Workspace/tests/` verifies simulation math and workspace integration.

Downloaded observations and experiment outputs are runtime data, not source.

**Manifest:** `Space_Workspace/codebase.json`.

## Historical Map

**Purpose:** Historical Map is an interactive United States historical atlas
with timeline, map, and dual views. It can import source-aware records and keep
them in a local research store.

**Launch:** `Historical_Map/main.py`.

**Primary files:**

- `Historical_Map/historical_atlas.py` owns the SQLite store, storage limits,
  import engine, Wikidata/Library of Congress/Macrostrat/World Historical
  Gazetteer connectors, timeline canvas, map canvas, and atlas dialog.
- `Historical_Map/tests/` verifies parsing, storage, imports, and presentation
  state without treating downloaded research data as repository source.

**Manifest:** `Historical_Map/codebase.json`.

## Vide Code

**Purpose:** Vide Code helps a learner explore a selected codebase, filter and
study symbols, and reconstruct small functions against behavior tests. It
indexes source structure; it does not replace or silently rewrite the selected
project.

**Launch:** `Vide_Code/main.py`.

**Primary files:**

- `Vide_Code/vibeCodeDialog.py` owns the learning and codebase explorer dialogs.
- `Vide_Code/codebaseStudy.py` and `codebaseCatalog.py` build and query the
  learning index.
- `Vide_Code/videCodeParsers.py` selects source parsers and Python AST indexing.
- `Vide_Code/videCodeReconstruction.py` and `projectVibes.py` support guided
  reconstruction and project study state.
- `Vide_Code/createCodebaseManifest.py` creates categorized manifests using
  `codebase_template.json`.
- `Vide_Code/tests/` verifies indexing, parsing, and study behavior.

**Manifest:** `Vide_Code/codebase.json`.

## Main Web App

**Purpose:** `MainWebApp/` is the separate Next.js browser application for
account-oriented pages, workouts, camera/pose interaction, and a responsive web
annotation experience. It is not launched by the PyQt desktop entry points.

**Launch:** From `MainWebApp/`, use the scripts defined in `package.json`, such
as `npm run dev`. Deployment configuration and browser dependencies remain
owned by this folder.

**Primary files:** `MainWebApp/app/` owns routes and pages;
`MainWebApp/components/` owns reusable UI; `MainWebApp/bodyCam/` and
`components/pose/` own browser camera/pose behavior; `MainWebApp/lib/` owns
schemas, taxonomy, detections, and service helpers.

**Manifest:** The root `codebase.json` categorizes Main Web App files until a
dedicated local manifest is introduced.

## Shared foundation

`shared/` is the only cross-application implementation layer. It stays small
and dependency-light:

- `shared/preferences.py` owns cross-app preference persistence.
- `shared/app_paths.py` resolves source and user-data locations.
- `shared/branding.py` owns shared icons, startup artwork, and window identity.
- `shared/output_layout.py` owns safe mode/participant/session/video output
  allocation and Mode 0 retention validation.
- `shared/common.py`, `subapp_style.py`, and `timeline_layers.py` provide common
  interface and timeline behavior.

Applications may import these published helpers. App-specific domain logic
must remain in the app that owns it.

## Data ownership summary

- Source recordings and completed Mode 0 products are never moved merely to
  enter another mode.
- Mode 1 owns human annotations and two-camera alignment state.
- Mode 2 reads synchronized media and features for visualization.
- Mode 4 owns derived movement encodings, comparisons, and review records.
- Mode 5 recordings enter Mode 0 for canonical processing; model outputs remain
  versioned Mode 5 records.
- Games, simulations, historical research, and Vide Code learning state remain
  in their own runtime locations and must not be mixed into pipeline source.

New pipeline output follows the logical pattern
`data/{participant}/S####/V####`, with
collision-free identifiers and legacy discovery retained.

### AiHuMo desktop automatic review
The local AIHM Workspace launcher is main.py using .venv/Scripts/python.exe.
AIHM_Workspace/main_hub.py opens AiHuMoPipeline/app/AIHuMoDataStudio.py,
then app/mode1_annotation.py runs scripts/analyzeMovement.py in a worker process.
AiHuMoPipeline/src/aihumo/denseReview.py handles inference with the local
assets/denseReview model and schema. Tests live in AiHuMoPipeline/tests/test_dense_review.py
and test_motion_audit.py. The external research directory is optional for archival
experiments. The desktop path does not load code or weights from it.

### Web and mobile automatic review

MainWebApp/app/workouts/annotation/annotation-studio.tsx owns accepted intervals.
MainWebApp/components/pose/studio-review.tsx and lib/studio-proposals.ts provide local motion proposals and desktop JSON import. The optional loopback-only app/api/studio/dense/route.ts invokes AiHuMoPipeline/scripts/browserReview.py. Test references are MainWebApp/tests/studio-proposals.test.mjs and studio-review-webkit.mjs.
