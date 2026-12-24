# HuMoAI

**Human Movement AI** · Standalone, deterministic movement-analysis pipeline

**Status:** Experimental desktop integration, 23 December 2026. The opt-in rules adapter is available in Mode 1 Analyze Automatically. Independent validation, standalone packaging and live inference remain open.

## Purpose

HuMoAI will recognize and describe movements from pose landmarks over time using explicitly programmed rules, calculus, sampling and comparisons. It should examine a sliding window of observations, consider candidate exercises and explain the evidence behind each result. It should also be able to say that the available evidence is insufficient.

AIHuMo Pipeline owns movement processing, annotation, alignment and graphing. The experimental HuMoAI rules adapter runs inside its Mode 1 review workflow and consumes recording features. The learned model remains a separate selectable method. Rules require no model training.

## Intended workflow

1. Read a saved recording's timestamps, landmark coordinates, visibility and source identifiers, or accept an explicitly supported live stream later.
2. Validate units, coordinate space, frame identity and tracking quality. Preserve the original data.
3. Derive interpretable measurements from valid samples.
4. Examine overlapping windows in seconds. Compare evidence against exercise-specific rules and reference movement patterns.
5. Produce candidate exercise labels, phase boundaries and repetition proposals with reasons and quality flags.
6. Display proposals for human review in the existing annotation viewer. Accept, edit or reject them explicitly.
7. Evaluate against independently reviewed annotations before enabling any production behavior.

## Input and time contract

Keep session, video, camera, source frame ID, source timestamp in seconds, coordinate space, landmark IDs, visibility/presence and validity with each observation. Prefer source timestamps. Use frame / FPS only as a documented fallback when the source is demonstrably constant-rate. Record which clock was used.

Keep normalized image XY, pixel-scaled XY and estimated world XYZ separate. Image x and y normalized by different image dimensions need a common scale for meaningful 2D angles. MediaPipe world coordinates are estimates. Their units and reference frame must be recorded before interpreting distances or speeds.

Use monotonically increasing timestamps. Reject or flag duplicates and reversals. Missing joints break affected traces. Do not bridge long occlusions. Define a maximum acceptable gap in seconds and record coverage. Retain raw values alongside any filtered values and record filter parameters and delay.

## Calculus and measurements

### Geometry

For three joints A, B and C, let u = A − B and v = C − B. The interior angle at B is

    theta = atan2(||u × v||, u · v) × 180 / pi

For valid nonzero 3D vectors this agrees with arccos of the clamped normalized dot product. A straight elbow is approximately 180° under this convention. Flexion reduces the interior angle. Reject degenerate vectors and low-confidence landmarks. A three-joint angle does not measure rotation about a bone's long axis.

Useful features include elbow and knee angles, wrist height relative to the torso, shoulder displacement, segment length and left/right differences. Normalize distances using a documented body reference when comparing people. Keep absolute angles and ranges available for interpretation.

### Derivatives

For adjacent valid samples at times t[i−1] and t[i],

    velocity[i] = (position[i] − position[i−1]) / (t[i] − t[i−1])
    angularVelocity[i] = (angle[i] − angle[i−1]) / (t[i] − t[i−1])

Velocity has coordinate units per second. Angular velocity has degrees per second when angles are in degrees. Acceleration is the time derivative of velocity, with units per second squared. State the finite-difference convention and time assigned to each derivative. For uneven sampling, interval velocities naturally describe interval midpoints. Define how acceleration is mapped back to source frames.

First derivatives need two valid samples and second derivatives need enough consecutive valid samples. Mark unavailable values as missing. Reuse saved features when their version, units and clock match.

### Integrals and travel

Signed angular displacement is the integral of angular velocity. Total angular travel is the integral of its absolute value. A discrete piecewise-linear estimate sums absolute adjacent angle differences over valid intervals.

    180° → 45° → 180°
    signed change = 0°
    angular travel = 135° + 135° = 270°
    range = 180° − 45° = 135°

For vector positions, path length integrates speed, while displacement integrates velocity. Joint-angle travel, wrist path length and full segment orientation travel measure different things. Full orientation travel requires a consistent 3D orientation estimate. Missing intervals contribute unknown travel and must be reported with observed coverage.

Acceleration alone does not determine mechanical work. Work requires force along displacement and is outside the initial scope unless force measurements are available.

## Sliding-window recognition

Start with a small vocabulary of known exercises, such as biceps curl. Exercise names are examples pending the approved annotation vocabulary.

- Select windows by elapsed seconds and use a configurable stride. Retain native timestamps and frame IDs.
- Compare at multiple durations to accommodate fast and slow movement. Resample valid traces to a fixed number of checkpoints for comparison when appropriate. Reject long gaps.
- Compute range, signed direction, angular travel, time spent near endpoints, symmetry and relevant body-relative motion.
- Use explicit rules for each candidate. Record which conditions passed, failed or lacked evidence. Require sufficient coverage and reject implausible or ambiguous matches.
- Combine neighboring window evidence with hysteresis and minimum persistence. Avoid duplicate detections from overlapping windows.
- Return unknown or transition when evidence is weak. Retain competing candidates for review.

A first curl rule can look for extension, flexion and a return toward extension, with shoulder motion recorded separately. Thresholds, window lengths and confidence calibration remain experimental. Use complete return evidence to count a full rep. Distinguish a mid-rep pause from an endpoint and allow partial or unknown results.

## Comparisons and sampling

Begin with transparent rule checks and shared-scale feature distances. Compare confirmed repetitions before attempting automatic exercise classification. Bounded dynamic time warping can align movements performed at different speeds. Keep actual duration, range and form measurements alongside the alignment so timing differences and partial reps remain visible.

PCA is an optional experiment. Fit a shared basis on reference or training data only and freeze it for evaluation. Compare raw features and projected features on the same held-out clips. Avoid fitting a different basis to each clip when comparing coordinates. Keep raw interpretable checks available.

## Outputs and review

Proposed output records include source IDs, source frame bounds, time bounds, candidate exercise, phase or rep proposal, feature version, rule evidence, validity coverage and review status. Specify inclusive or exclusive frame boundaries explicitly. A single-frame form note is a point under the existing annotation contract.

Write proposals separately from accepted annotations. Preserve original recordings, landmarks and human labels. Provide review actions in the existing viewer when an adapter is approved. Do not silently alter the production rep counter or overwrite saved annotations.

## Existing code to consult

Paths are relative to the AIHMapps root. These are existing implementations and references. The desktop adapter lives in `AiHuMoPipeline/src/aihumo/humoRules.py`.

| Source | Relevant behavior |
| --- | --- |
| [geometry.py](../AiHuMoPipeline/src/aihumo/geometry.py) | Joint angles and distances |
| [features.py](../AiHuMoPipeline/src/aihumo/features.py) | Timestamp-based derivatives, review features and optional angular travel in the current local checkout |
| [motionTravel.py](../AiHuMoPipeline/src/aihumo/motionTravel.py) | Gap-aware angular travel in the current local checkout |
| [rep_detection.py](../AiHuMoPipeline/src/aihumo/rep_detection.py) | Existing candidate repetition detection |
| [annotation_suggestions.py](../AiHuMoPipeline/src/aihumo/annotation_suggestions.py) | Review-only proposals and abstention |
| [movement_encoding.py](../AiHuMoPipeline/src/aihumo/movement_encoding.py) | Confirmed-rep encoding and PCA baseline |
| [pose.ts](../MainWebApp/lib/pose.ts) | Browser 2D angle conventions |
| [annotation-studio.tsx](../MainWebApp/app/workouts/annotation/annotation-studio.tsx) | Browser annotation fields and frame/time handling |

The reviewed branch movement comparison and training timeline modules are integrated locally as `AiHuMoPipeline/src/aihumo/movementMatch.py` and `trainingTimeline.py`. HuMoAI uses bounded RMS angle error in degrees for cycle comparison. In Mode 1B, use **Training timeline…** to export native camera timestamps under a shared session ID. Ambiguous alignment requires explicit review. Exports never overwrite an existing file.

## Milestones

1. Define a versioned input adapter and deterministic window sampler. Test irregular timestamps, duplicate frames, missing joints and long gaps.
2. Build an opt-in offline curl experiment using confirmed rep ranges. Compare rules and bounded DTW. Save evidence and unknown results.
3. Add phase proposals and a read-only review export. Test complete reps, partials, pauses, shoulder swing and occlusions.
4. Compare raw features with a shared PCA basis. Split by participant or session before fitting and keep alternate camera/FPS renditions together.
5. Evaluate on independently labeled held-out clips. Report count error, matched-rep precision/recall, boundary timing error, abstention and failure examples.
6. Consider a live adapter only after measuring latency and filter delay. Keep an explicit switch and rollback path.

## Open decisions

- Which exercises and label vocabulary should be supported first?
- What window durations, stride, confidence gates and gap limits work across speeds and viewpoints?
- Which features distinguish similar exercises while tolerating camera changes?
- What evidence threshold should produce a suggestion, an unknown result or a request for review?
- How should live causal decisions differ from offline analysis with future context?
- Which independently labeled clips and paired 15/60 fps recordings are available for validation?

## Safety and verification

This is movement analysis, not medical diagnosis or a clinical assessment. Form suggestions require human review. Test against independently computed geometry and known synthetic trajectories before evaluating real recordings. Measure per-clip latency and missing data on the target hardware. Do not claim accuracy from a model-to-model comparison alone.

## Desktop integration

Open a processed recording in Mode 1, select **Analyze Automatically**, then choose **HuMoAI calculus rules (experimental)**. The worker uses 2, 3, 5 and 6 second centered windows, 32-point traces, degree-based derivatives and travel, visibility gates, bilateral checks, cycle return checks and bounded DTW comparisons. Hover over a proposal row to inspect rule evidence. The current vocabulary covers squat, curl, extension, pushup and jack candidates. Ambiguous or incomplete evidence abstains. Set, rep, phase and limited bilateral form-review proposals remain pending until a person accepts them. Rules do not assign probabilities. Press and dip remain available through the dense model.

The dense model uses `denseReview.py`, with bounded long-recording processing in `denseStream.py`. Legacy files without presence fields use visibility-only quality gating and retain missing presence as missing model inputs. This fallback is flagged in proposal parameters and needs independent validation. Sampled caches with mismatched source frames are rejected for Studio use.

Run focused checks from the workspace root with `.\.venv\Scripts\python.exe -m pytest AiHuMoPipeline/tests/test_humo_rules.py AiHuMoPipeline/tests/test_dense_stream.py`. The worker is `AiHuMoPipeline/scripts/analyzeMovement.py`; its optional final argument is `humo` or `dense`. Results are review proposals, never automatic edits to annotations.

Update this README as decisions and implementations are verified. Record the source revision, dataset scope, units, commands, tests and unresolved limitations with each milestone.
