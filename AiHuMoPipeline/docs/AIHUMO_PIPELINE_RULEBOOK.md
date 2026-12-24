# AIHuMo Pipeline Rulebook

Version: 1.0  
Applies to: AIHuMo 0.5.x desktop pipeline  
Assurance contract: `configs/pipeline_rulebook.json`

## Purpose

This is the operating and safety rulebook for processing, annotating, aligning,
reviewing, trimming, and preparing AIHuMo movement data. It is written for the
person using the application and for developers changing it.

The numbered **PIPE** rules are mandatory behavior. Every rule is connected to
automated evidence in the assurance contract. The rulebook test fails if a rule
loses its test mapping, references a missing test, or disappears from this
document.

AIHuMo is an analysis and annotation tool. It does not provide medical advice,
diagnose a condition, or convert an algorithmic suggestion into verified truth.

## The safe workflow at a glance

1. Keep the original recording unchanged and backed up.
2. Open **Mode 0** and choose New Video or Video Batch.
3. Confirm participant, session, video, camera, destination, pose model, and
   processing profile.
4. Read the preflight duration, storage, peak-space, and time ranges. Keep a
   free-space reserve.
5. Process. Cancellation, failure, and low-space pauses should retain completed
   work and recovery state.
6. Review the quality report, tracking warnings, skeleton video, and graphs.
7. Annotate in **Mode 1A**, or align exactly two recordings in **Mode 1B**.
8. Treat suggestions as provisional. Save reviewed human annotations.
9. Use **Mode 2** graphs to inspect measurements without changing labels.
10. Use **Mode 4** only after annotations and repetition boundaries have been
    reviewed. Build datasets only from validated, identity-matched artifacts.

## Before processing

- Confirm that the source is the intended recording and opens normally.
- Record the correct participant, session, video, and camera identifiers.
- Select the actual destination volume. Do not rely on the source drive's free
  space when output is going elsewhere.
- Choose a profile deliberately:
  - **Minimal:** features, landmarks, metadata, and suggestions; reduced visual
    outputs.
  - **Standard:** normal complete processing and the compatibility default.
  - **Research:** Standard plus detailed diagnostics and selected visual output.
- Keep the requested storage reserve available. The peak requirement includes
  final files, checkpoints, encoder staging, and atomic-write overlap.
- Use Lite, Full, or Heavy pose models only when their model file and version are
  known. Changing the model or processing configuration invalidates a resume.

## Mode 0 — processing

### Single video

1. Select the source video and destination.
2. Confirm all required identity fields.
3. Select the processing profile and pose model.
4. Review preflight warnings and estimates.
5. Start processing and leave the source video in place until completion.
6. Do not interpret 100% stage progress as completion until output validation
   succeeds.

### Batch processing

- A Mode 0 session folder may contain any number of videos.
- Batch progress is weighted by expected work, not simply video count.
- The storage reserve is checked again before every video.
- When a video fails, preserve completed jobs and retry the failed/recoverable
  job. Do not delete the batch manifest.
- Video-level recovery is guaranteed where compatible. Mid-video landmark
  checkpoints may resume, but MP4 encoding is not advertised as resumable in
  the middle of an encoded file.

### Recording storage

Open **Recordings** in the desktop studio. Choose a row by participant, session,
video ID and original name. Open folder shows the recording in Explorer.
Process runs Mode 0. After processing, Annotate and 2D or 3D graphs use the
same local files. A Yes in Labels or Predictions means the file exists. Check
review status and coverage before treating any labels as confirmed.

```text
data/
    recordingLibrary.json
    <participant>/S####/
        alignment.json
        sharedAnnotations.json
        V####/
            recording.json
            original.<extension>
            skeleton.mp4
            landmarks.parquet
            features.parquet
            metadata.json
            featureManifest.json
            quality.json
            performance.json
            annotations.json
            annotations.parquet
            repSummary.json
            predictions.json
            movementLibrary/
            history/
            exports/
            .processing/
```

Keep recordingLibrary.json at the library root. New empty desktop libraries
are initialized by the application controller. Unmarked external output
locations retain legacy behavior. Choose a library root, not an individual
recording folder, as the default output. Keep the entire folder together.

- Single video and batch use the same participant namespace. Mode 5 saves a
  camera original before analysis. recording.json preserves its original name.
- Only files produced for a particular profile and workflow will exist.
  The optional overlay is skeleton.mp4. The native frame index and timestamps
  in features.parquet are the alignment keys. Analysis proposals live in
  predictions.json. Manual annotations.json is authoritative. Never use predictions
  as verified labels. Derived summaries can be rebuilt from the annotation JSON.
- For two-camera work choose a session with exactly two processed recordings.
  alignment.json preserves their clock maps. A shared edit writes each camera's
  native labels and a shared ID index. More than two recordings may be batched.
- For imported results without checkpoints, choose Process from Recordings to
  offer a new video ID. Keep the original results and annotations. A compatible
  existing checkpoint resumes or reuses its saved results. Do not copy labels
  to a new video until you have verified frame mapping.
- Standard saves keep earlier annotation JSON, predictions and feature revisions
  under history. Keep independent backups. Linked files protect against replacement,
  not against in-place edits. No old mode folder is needed by the managed library.

## Recovery, cancellation, and failures

- A resume is compatible only when source identity, pose model, configuration,
  recording identity, and saved timing agree.
- If compatibility fails, start a new auto-incremented output. Never copy an old
  checkpoint into a new recording directory.
- Safe cancellation must preserve finalized outputs and recovery documents.
- On disk-full or save failure, stop creating new work, retain the last valid
  artifact, free space or choose a new destination, and retry.
- Never delete original recordings automatically.

## Quality review

Review before annotation:

- pose-present fraction and missing landmarks;
- lost, occluded, or reacquired target intervals;
- sudden coordinate, velocity, acceleration, confidence, or limb-length
  warnings;
- whether warnings reflect tracking trouble or genuine rapid motion;
- skeleton placement against the source recording;
- frame count, timestamps, FPS, and recording identity.

A tracking warning is not a form error. Original measurements remain unchanged;
quality observations are stored separately.

## Mode 1A — single-video annotation

The annotation JSON is authoritative. Feature Parquet contains measurements,
not accepted labels.

### Layer hierarchy

```text
Activity interval: idle, transition, or active
  └─ Set interval
      └─ Repetition interval
          └─ Phase interval
Form interval or single-frame form observation: review overlay
Other interval: setup, camera adjustment, unrelated activity, or reset
```

Rules:

- A set must be inside an activity interval.
- A repetition must be inside a set and active activity.
- A phase must be inside its repetition.
- Form and Other are overlays/siblings and may produce a cross-boundary warning.
- Single-frame boundaries are available only for form observations. Use them for
  a momentary mismatch; use a form interval when the observation persists.
- The table sorts chronologically, with deterministic hierarchy tie-breaking.
- Context is inherited from the annotations at the current frame. There is no
  manual session-default state, exercise, set, or last-repetition control.
- Review warnings before **Mark session complete**.

### Suggestions

Suggestions remain pending until a person accepts, edits, or rejects them. A
suggestion may be uncertain or absent. Do not convert tracking anomalies into
form labels without review.

- In Mode 1, manual rows and proposals you accept or edit live in
  `annotations.json`. The separate `predictions.json` retains original boundaries
  and review decisions. A draft is never a training label. Keep legacy manual
  rows without review fields. Explicit Activity takes priority over overlapping
  Other intervals when building targets. For Active 0–300 and Idle 301–600,
  Other 299–302 cannot change the 301 active frames.
- When fewer than 10% of the first 340 frames have pose detections, inspect the
  possible setup period in Review suggestions. For old sessions, edit and save
  a genuine setup row to confirm it. Untouched legacy auto-setup rows are
  excluded from training and remain visible for review.
- Under Analyze Automatically, Form review on the experimental rules path can
  propose a left/right difference for squats or push-ups. Confirm the camera
  angle and tracking before classifying form. With Exercise off, no new
  exercise hint is attached to those rules proposals.
- After a failed completion save, ordinary Save keeps the previous session
  status. Resolve the problem and choose Mark session complete again. A
  derived export error after a successful JSON save is a separate issue.

## Mode 1B — two-camera alignment and annotation

- Alignment accepts exactly two recordings.
- Both recordings should represent the same event and participant.
- Set or verify offset, drift, and shared trim window before annotation.
- Shared annotations are mapped by synchronized time to each recording's native
  frames and FPS.
- Choose vertical side-by-side, horizontal top/bottom, or maximize selected.
- A failed shared save must roll back safely and remain retryable.
- Mode 0 batch limits do not change: large folders can be processed, but only a
  selected pair can enter one alignment.

## Mode 2 — interactive graphs

- **Show All Graphs** is the default overview and scrolls rather than squeezing
  multiple panels together.
- Source **Show All** compares saved representations without filling timing
  gaps.
- Graphs are evidence viewers. They do not replace Annotation Studio as the
  place to save accepted labels.
- Preserve source selection, visible traces, cursor, frame, zoom, and native
  timestamps while navigating.

## Trimming

- Trimming creates new auto-incremented sessions; it does not rewrite the
  original recording.
- Video frames, feature rows, timestamps, and annotations must describe the same
  trimmed range.
- Review generated sessions before removing any external duplicate media.

## Mode 4 — Movement Intelligence

- Export only reviewed repetitions from completed or deliberately reviewed
  annotation sessions.
- Re-import the reviewed JSON after edits or deletions. Mode 4 refreshes
  the entries for that annotation source and recomputes the remaining PCA
  projections. Version history preserves the previous manifest. Check the
  recording IDs before comparing exercises.
- A usable rep has a complete frame range, at least 80% tracked frames when
  pose flags exist, and at least 80% of frames with finite measurements per
  group. Gaps over 0.2 seconds are excluded where a pose clock exists.
  Without a clock, allow at most two consecutive missing detections. Check
  the reported exclusions. These are conservative data-quality thresholds,
  not evidence that a rep or form label is correct.
- Preserve repetition duration, source references, feature selection, temporal
  normalization, and encoding parameters.
- PCA proximity and nearest neighbors are similarity evidence, not proof that
  two exercises are identical.

## Mode 5 capture format

Choose **Record & Analyze**. **Compact MP4** is the default for smaller files.
Lossy compression can change detected landmarks and their derivatives.
For derivative comparisons choose **Lossless RGB MP4** with FFmpeg and
libx264rgb installed. It retains the decoded pixels and needs a fast disk
with substantial space. New lossless captures require at least 5.5 GB free
and check space during recording. The file can be several GB for a short
clip. Run a short hardware check first. Camera timing, visibility and
the original video compression still affect results. Do not re-record
an existing source to improve quality. Process that source directly.

## Dataset and model preparation

- Pair video, features, and annotations by recording identity—not filename
  resemblance alone.
- Keep participants wholly within one train/validation/test partition.
- Preserve unknown labels and timing gaps; do not fabricate labels to fill a
  model window.
- Fit normalization and learned transforms using training data only.
- Record schema, feature, pose-model, and encoding versions.
- Report uncertainty and validation results; do not present provisional model
  output as accepted annotation.

## Mandatory pipeline rules

### PIPE-001 — Original recordings are immutable
Processing and trimming create new artifacts. Original media is never
overwritten or automatically deleted.

### PIPE-002 — Output identities and filenames never collide
Mode/session/video paths and artifacts auto-increment without overwriting work.

### PIPE-003 — Preflight separates source, final, and temporary storage
Preflight reports ranges for time, final output, peak temporary use, available
space, and expected remaining space.

### PIPE-004 — The user storage reserve is enforced at every batch boundary
The next video does not start if its projected peak crosses the reserve.

### PIPE-005 — Processing profiles change only declared outputs
Standard remains compatible; Minimal and Research change only explicit outputs.

### PIPE-006 — Writes are atomic and failed saves are retryable
A failed write cannot replace the last valid authoritative artifact.

### PIPE-007 — Recovery resumes only compatible work
Source, model, configuration, identity, timing, and outputs must match.

### PIPE-008 — Batch failures preserve completed videos and recovery state
Completed jobs remain valid when a later job fails, pauses, or is interrupted.

### PIPE-009 — Canonical artifacts must agree on identity, frames, and time
Corruption and ambiguity fail clearly instead of being guessed.

### PIPE-010 — Native timestamps govern motion and playback
Variable frame rates and gaps are preserved throughout the pipeline.

### PIPE-011 — Tracking never silently substitutes another person
Occlusion produces explicit loss, and reacquisition is recorded.

### PIPE-012 — Quality analysis preserves measurements and distinguishes fast movement
Warnings stay separate and corroborated rapid motion is not automatically a
tracking failure.

### PIPE-013 — Suggestions remain provisional and separate
Algorithms never overwrite accepted human annotations.

### PIPE-014 — Annotation JSON is the source of truth
Derived annotation tables can be regenerated from versioned JSON.

### PIPE-015 — Annotation hierarchy, ordering, and crossings are deterministic
Containment, ordering, and cross-boundary warnings are validated consistently.

### PIPE-016 — Boundary choices are layer-specific
Single-frame observations belong to form; other layers use intervals.

### PIPE-017 — Aligned annotation uses exactly two recordings
Mode 1B accepts one pair; Mode 0 batch remains unrestricted.

### PIPE-018 — Alignment preserves each camera's native frame mapping
Shared time maps to each recording without damaging existing intervals.

### PIPE-019 — Graph views are read-only measurement inspection
Graphs preserve timing, gaps, state, and source artifacts.

### PIPE-020 — Trimming preserves matching data and creates new sessions
Generated video, features, and annotations remain range-consistent.

### PIPE-021 — Movement Intelligence exports are versioned and deduplicated
Verified repetition encodings preserve provenance and never rewrite sources.

### PIPE-022 — Dataset construction prevents identity leakage
Artifacts pair by identity and participants do not cross data partitions.

### PIPE-023 — Live capture enters the canonical Mode 0 pipeline
Capture finalizes atomically and uses the same recoverable analysis path.

### PIPE-024 — Progress is bounded, weighted, and cannot finish early
Completion follows validation, and overall progress reflects expected work.

### PIPE-025 — Technical performance history stays local
Technical estimates remain separate from personal exercise annotations.

## Test policy

AIHuMo uses three assurance layers:

1. **Rulebook contract:** validates rule IDs, documentation, and exact test
   mappings.
2. **Rule evidence:** runs every test named by a mandatory PIPE rule.
3. **Beyond-rulebook suites:** runs broader feature mathematics, geometry,
   processing, recovery, annotation, alignment, graph, live-capture, trim,
   movement-intelligence, and dataset checks.

A fourth opt-in **field-validation tier** replays the configured 2:47 S0005
recording through atomic capture and canonical Mode 0, saves stage screenshots,
and compares generated landmarks and features with the existing reference. It
requires the local source video, reference Parquets, MediaPipe model, time, and
substantial temporary storage, so it is not part of routine regression runs.

In PowerShell, start in AIHMapps and run `Set-Location AiHuMoPipeline`.
The commands use the workspace environment one level up. The full option
discovers ordinary test files in addition to the contract. The field test
requires a completed reference. Set `AIHUMO_LIVE_QA_LOSSLESS=1` in the
environment for lossless QA with separate angular velocity and acceleration
checks. Leave it unset to exercise the standard compact writer.

Run the contract only:

```powershell
..\.venv\Scripts\python.exe -m pytest tests\test_pipeline_rulebook.py -q
```

Run every mandatory rule's evidence:

```powershell
..\.venv\Scripts\python.exe scripts\run_pipeline_assurance.py
```

Run rule evidence plus the broader regression suites:

```powershell
..\.venv\Scripts\python.exe scripts\run_pipeline_assurance.py --full
```

Run full assurance plus the configured real-video field validation:

```powershell
..\.venv\Scripts\python.exe scripts\run_pipeline_assurance.py --field
```

The JSON assurance contract is the machine-readable coverage matrix. Adding or
changing a mandatory rule requires updating the document, contract, and tests in
the same change. The assurance runner isolates test files in separate processes
so Qt, OpenCV, or Matplotlib teardown failures cannot be hidden by an otherwise
green combined test report.

## Completion checklist

- [ ] Correct participant/session/video/camera identity.
- [ ] Preflight reviewed; destination and storage reserve are safe.
- [ ] Processing completed validation; no unresolved failure state.
- [ ] Quality and tracking warnings reviewed.
- [ ] Skeleton and graph timing checked against the recording.
- [ ] Annotation hierarchy and cross-boundary warnings reviewed.
- [ ] Suggestions accepted only after human review.
- [ ] Annotation JSON saved and backed up.
- [ ] Two-camera offset/window verified when alignment is used.
- [ ] Generated trims or movement encodings checked against their sources.
- [ ] Dataset manifest and participant-safe splits reviewed before training.

