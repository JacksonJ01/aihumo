# AIHuMo motion feature review

Run from the repository root with the pipeline Python environment and a new
local output directory for each run. The first two commands use synthetic
points, without a camera, private recording or trained model.

```sh
python AiHuMoPipeline/scripts/featureAudit/MotionControls.py
python AiHuMoPipeline/scripts/featureAudit/TimingChecks.py
```

Inspect ControlResults.json and TimingResults.json under
AiHuMoPipeline/reports/featureAudit or set AIHUMO_AUDIT_OUTPUT to a private
directory. Rerunning in the same directory replaces the generated summaries.
Keep all recording-derived outputs local.

The uneven-time case uses p(t) = 1 + t² with samples at 0, 40, 120, 160 and
240 ms. Expected acceleration is 2. Compare signed errors and mean absolute
error against the midpoint reference. A zero average signed error can hide
opposing errors. The desktop validator checks the current convention.
This audit does not change that convention or shift labels.

For local data checks, substitute a managed recording directory for RECORDING
below. Use a desktop export with original.mp4, features.parquet,
featureManifest.json and metadata.json. The optional dense window check
requires the current presence fields. SignalStudy needs 91 consecutive
high-visibility samples. Clock checks use FFprobe and Report uses Node.js.

```sh
python AiHuMoPipeline/scripts/featureAudit/MotionControls.py RECORDING/features.parquet
python AiHuMoPipeline/scripts/featureAudit/TimingChecks.py RECORDING/original.mp4
python AiHuMoPipeline/scripts/featureAudit/AuditFeatures.py RECORDING/features.parquet
python AiHuMoPipeline/scripts/featureAudit/SignalStudy.py RECORDING
python AiHuMoPipeline/scripts/featureAudit/Report.py
```

The HTML chart shows one local interval. File-level consistency, synthetic
motion error and exercise recognition accuracy are separate questions. The
last requires independent labels and held-out evaluation.
