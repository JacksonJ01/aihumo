# AIHuMo web Annotation Studio overhaul

## Baseline and scope

Desktop source: `AiHuMoPipeline/`. Web source: `MainWebApp/` (Next.js/React).
The staged web tree is an archive of the local baseline, excluding untracked
desktop work and private data. Record the exact commits before promoting changes.
The Vercel project is linked to JacksonJ01/aihumo; verify its deployment source
and root directory before publishing. A successful local build does not deploy it.

## Desktop inventory and web gap

| Mode | Desktop source and behavior | Web baseline / required work |
| --- | --- | --- |
| 0 | `app/mode0_process.py`, `mode0_batch.py`, `src/aihumo/processing.py`: single/batch, identity, preflight, checkpoints, quality, feature Parquet and recovery | Local video and JSON import exist. Add batch jobs, validation, durable artifacts and resumable processing with explicit resource limits. |
| 1A/B | `app/mode1_annotation.py`, `mode2_alignment.py`, `src/aihumo/annotations.py`, `alignment.py`: layered labels, single/two-camera alignment, review and save | Web editor has labels, timeline and JSON export. Add strict hierarchy/boundary validation, conflict-safe saves, multi-camera synchronization and two-view layouts. |
| 2 | `app/graph_viewer.py`, `pose_viewer.py`, `src/aihumo/graphs.py`: linked 2D measurements and 3D pose inspection | No equivalent dedicated viewer in the annotation page. Add synchronized plots, channel selection, missing-data handling, 3D world coordinates and accessible controls. |
| 3 | Available workspace | Keep reserved until functionality is defined. |
| 4 | `app/movement_atlas.py`, `quality_review.py`, `src/aihumo/movement_encoding.py`, `quality.py`: verified data, comparison and quality review | Add reviewed encoding, comparison and provenance checks. |
| 5 | `app/live_capture.py`, `src/aihumo/model.py`, `dataset_builder.py`, `evaluate.py`: record/analyze and model workflows | Existing web workout camera and MediaPipe hook provide a starting point. Add same-page recording and handoff; trained inference needs a validated model contract. |

## Data and execution contract

Preserve source video, participant/session/video/camera identity, source timing,
pose confidence and missing samples. Use half-open frame intervals and retain
actual timestamps for variable-rate recordings. Keep annotations separate from
measurements. Never represent estimated depth as calibrated 3D. Browser capture
requires permission and a secure context. Stop camera tracks when leaving.
Browser inference and recording stay on-device until explicit upload.

Vercel functions have ephemeral filesystems and execution limits. Do not store
durable videos or Parquet on their local disk. Use private object storage with
authenticated, scoped uploads and database ownership checks. Separate long
processing jobs from request handlers; use versioned job manifests, idempotency,
quotas, cancellation, validation and recovery. Do not expose service credentials
to the client. Existing filesystem dataset routes require a security review.

## Delivery stages and acceptance

1. Inventory and freeze contracts. Compare current desktop and web schemas,
   record source paths, establish representative fixtures and identify feature gaps.
2. Implement same-page live capture using the existing pose engine. Require
   explicit camera consent, MIME detection, stop/cleanup, local download and
   transfer into the existing annotation player. Verify failure and permission paths.
3. Add synchronized interactive graphs. Preserve missing values, timestamps and
   source units; test seek and long recordings. Add 3D only when world landmarks
   are available, with explicit coordinate conventions.
4. Harden annotation hierarchy and multi-camera alignment. Test mixed frame
   rates, identity mismatches, cross-boundary warnings and concurrent edits.
5. Add authenticated durable upload and background processing. Verify ownership,
   quotas, retries, cancellation, artifact hashes and canonical exports.
6. Implement Mode 4 review and Mode 5 inference after model and feature contracts
   are validated. Compare against desktop fixtures with documented tolerances.
7. Run type checking, lint, production build, unit and browser tests; profile
   representative long videos and low-power devices. Test camera denial,
   unsupported codecs, network loss, storage exhaustion and recovery. Stage a
   Vercel preview and review before production promotion.

## Implementation status

This document is the plan. Each stage requires implementation and verification
before parity is claimed. Browser and desktop numerical parity must be measured
against shared fixtures; matching labels alone is insufficient. Keep the prior
deployment and schema versions available for rollback.

## First implementation

- Same-page camera capture uses the existing MediaPipe pose hook and browser
  MediaRecorder. It offers local video download and explicit import into the
  annotation studio. Capture is limited to ten minutes or 250 MB.
- Local source-video analysis samples a 15 Hz time grid using the same pose
  engine, computes angles and angular derivatives, and supports cancellation.
  It is limited to ten minutes and leaves the source on the device.
- The studio has selectable 2D measurement traces, a draggable estimated 3D pose
  view when world landmarks exist, a playback skeleton overlay, and draft hierarchy warnings.
- Two-camera review supports local source selection, offset and clock-drift
  correction, side-by-side or stacked views, and shared-time annotation checks.
  Alignment settings export in session JSON. Reopen both source files to resume.
  Native frame mapping and per-camera annotation exports remain to be verified.
- Mode 4 includes an exploratory within-session repetition comparison. It
  reports joint-angle RMS distance and shared-data coverage. It does not
  implement the desktop movement atlas, reviewed encoding, PCA or model training.
- Private video/session upload and retrieval are implemented using Supabase
  Storage. Apply `MainWebApp/supabase/studio-storage.sql` to the intended project
  only after reviewing existing storage policies. The limit is 50 MB per file.
  Configure the existing Supabase public environment variables and sign in.
  No upload occurs automatically. The migration has not been applied remotely.
- Browser camera pose samples have monotonic timestamps and sample indices. These are
  approximate video alignment, not verified native video-frame indices. Missing
  detections leave time gaps. Desktop Parquet parity, mixed-rate two-camera
  alignment export, batch recovery, full quality review and model inference remain open.
- Test with `node --test tests/studio-*.test.mjs`, `npx tsc --noEmit` and
  `npm run build` from `MainWebApp`. Check camera permissions, actual recording,
  video seeking and storage ownership in a browser against a configured preview.
- `node tests/studio-browser-smoke.mjs` exercises the production page with
  headless Chrome's simulated camera, generated two-camera clips, local
  video analysis and a synthetic graph fixture. Set
  `CHROME_PATH` and `STUDIO_URL` for other installations. Start the server
  on port 3077 for the default URL.
- The review branch is `novaStudioWebOverhaul`. Its Vercel preview was ready
  after commit `833648b`; production main was left unchanged.
- Rollback by reverting the web changes. Keep uploaded private objects until
  their owners choose to remove them. Review storage policies before removing
  the bucket or migration.
