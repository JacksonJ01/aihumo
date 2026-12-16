# AIHuMo Project Audit Synopsis

Status: Evidence-backed audit, follow-up verification completed
Date: 2026-12-04
Scope: Canonical `AiHMapps/AiHuMoPipeline` source tree compared with `The Hub: Project Documentation`

## Executive summary

AIHuMo is currently a desktop PyQt6 movement-processing and annotation system
with a real Mode 0 processing pipeline, human-reviewed annotation workspaces,
two-camera alignment, interactive graph and pose viewers, movement-encoding
foundations, and a live-capture handoff into Mode 0. The repository contains
substantial implementation and tests, but the Project Hub white paper describes
some future machine-learning and research capabilities as if they are already
operational. The paper should be revised to distinguish implemented systems,
experimental foundations, and planned research.

## Repository evidence reviewed

- Desktop entry point: `main.py` and `app/AIHuMoDataStudio.py`.
- Processing UI and orchestration: `app/mode0_process.py`, `app/mode0_batch.py`,
  `app/preflight.py`, and `app/processing_resume.py`.
- Processing core: `src/aihumo/processing.py`, `pose.py`, `features.py`,
  `geometry.py`, `tracking_quality.py`, `annotation_suggestions.py`,
  `processing_state.py`, and `batch_manifest.py`.
- Annotation and alignment: `src/aihumo/annotations.py`, `alignment.py`,
  `app/mode1_annotation.py`, and `app/mode2_alignment.py`.
- Graph and pose inspection: `src/aihumo/graphs.py`, `app/graph_viewer.py`,
  `app/pose_viewer.py`, and `app/aligned_graph_viewer.py`.
- Movement intelligence foundations: `movement_encoding.py`,
  `exercise_mapping.py`, `exercise_library.py`, `dataset_builder.py`,
  `model.py`, `dataset.py`, `evaluate.py`, and `splits.py`.
- Live capture: `app/live_capture.py` and live-capture tests.
- Validation: 28 AIHuMo test modules, configuration files, rulebook, output
  routing specification, and final upgrade audit documentation.

## Current capability assessment

### Implemented or substantially implemented

1. Video inspection, pose extraction, feature generation, skeleton rendering,
   metadata export, progress reporting, storage checks, cancellation state, and
   video-level recovery are represented in the Mode 0 application and core.
2. Raw landmark and derived feature preservation is part of the data model;
   generated outputs are separate from human annotations.
3. Activity, set, repetition, phase, form, and other annotation layers exist,
   with deterministic ordering and review-oriented suggestion support.
4. Single-video annotation and two-camera alignment are separate workflows.
5. Interactive graph and 2D/3D pose inspection are implemented as viewer
   workspaces, including synchronized context and scrollable graph behavior.
6. Tracking-quality and outlier-analysis foundations exist, including separate
   quality records rather than silently rewriting raw values.
7. Movement encoding, exercise mapping, dataset construction, model interfaces,
   evaluation scaffolding, and split logic exist as research foundations.
8. Live capture exists and is designed to hand the finalized recording through
   the canonical Mode 0 path rather than creating a competing pipeline.

### Experimental foundations, not yet a validated production model system

- Exercise recognition and similarity are represented by mapping, encoding,
  dataset, and model modules, but the repository does not establish a validated
  trained classifier with published accuracy, calibration, or participant-level
  generalization results.
- Temporal CNN and future multi-task model language in the paper should be
  presented as research direction unless a reproducible training run and model
  artifact are linked.
- Form analysis remains a review or quality-assistance goal. The paper should
  not imply that the system can make definitive form judgments.
- Real-time inference compatibility is an architectural target; it is not proof
  that every offline feature and annotation operation runs live at production
  latency.

## White-paper corrections recommended for Quill

| White-paper claim or section | Audit status | Recommended revision |
| --- | --- | --- |
| AIHuMo is a modular processing and annotation framework | Supported | Keep, but describe the desktop implementation and current mode structure. |
| The pipeline ends in machine-learning predictions and exercise analysis | Partially supported | Split the implemented extraction/annotation path from the planned model path. |
| A lightweight temporal CNN is the initial baseline | Unverified as an operational baseline | Mark as planned or experimental until a reproducible model artifact, training command, and metrics are documented. |
| AIHuMo recognizes exercise types, phases, and repetitions | Mixed | Repetitions and annotation assistance have implementation support; exercise and phase recognition should be described as suggestions or research foundations unless validated results exist. |
| AIHuMo will eventually analyze form | Planned | Keep as future work and explicitly distinguish tracking-quality warnings from form errors. |
| Multiple normalization strategies are available for research | Partially supported | Identify which strategies are implemented in code and which remain configuration or design goals. |
| Predictions are traceable to source recordings, features, annotations, and experiments | Architectural goal with partial support | State which manifests and metadata currently provide provenance and list missing model/schema provenance fields. |
| Future real-time inference is supported | Architectural compatibility only | Replace “supports” with “is being designed to support” unless the live path has matched offline outputs and latency evidence. |
| The final workflow includes validated feature Parquet, dataset configuration, baseline model, evaluation, and experiment comparison | Mixed | Present this as the target research workflow; identify the currently executable stages and the unavailable validation stages. |
| Code-quality and naming rules are already satisfied | Not fully verified | Correct remaining packaging and test configuration references before claiming a clean architecture. |

## Verified audit findings to resolve

1. Active launch, test, web, and workflow references to the retired `mainApp/`
   and `AIHuMo_Pipeline/` paths have been removed. Remaining matches are
   intentional compatibility tests, manifests, audit history, or the archived
   desktop build documentation.
2. Root `pytest.ini` now targets `AiHuMoPipeline/tests`.
3. The obsolete desktop GitHub Actions workflow was removed from the active
   tree and from GitHub `main`; the historical desktop tree remains on
   `archive/legacy-desktop-pipeline`.
4. Compilation of the canonical AIHuMo source passed with Python 3.14.3.
5. Pytest execution was not available in the current interpreter because the
   `pytest` package is not installed; no test pass is claimed from this run.
6. The canonical source tree has no active legacy `mainApp` application tree;
   local compatibility fixtures and manifests still name the old path where
   needed to test migration or document history. Existing user data is under
   the canonical Mode0–Mode5 structure.

## Quill handoff requirements

Quill should revise the white paper using this distinction:

- **Implemented now:** desktop pipeline, extraction, feature engineering,
  annotation, alignment, graph/pose inspection, recovery foundations, and live
  capture handoff.
- **Implemented as research foundations:** movement encoding, exercise mapping,
  dataset construction, model interfaces, and evaluation scaffolding.
- **Not yet validated:** production exercise recognition, phase recognition,
  form classification, calibrated prediction, cross-participant performance,
  and demonstrated real-time equivalence.

The revised paper should include a “Current implementation versus research
roadmap” table, exact runnable commands for claims that are executable, and
metrics only when a real test or benchmark has produced them.

## Remaining audit work

- Inspect each paper section against its matching module and test evidence.
- Install or activate the declared test environment and run the full suite.
- Check packaging entry points and model assets after the path migration.
- Add the final synopsis link to Helper Notes after the report and checks are
  verified.
