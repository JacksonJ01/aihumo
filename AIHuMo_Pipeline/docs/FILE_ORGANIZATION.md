# AIM and AIHuMo file organization

The AIHM Workspace is the overall application hub. AIHuMo is the movement
processing and annotation pipeline inside that workspace. Generated pipeline
artifacts are kept separate from source code and grouped by participant:

- Hub and settings preview images: `docs/previews/hub/`
- Single-video processing: `data/processed/Mode0/A/<participant>/S####/V####/`
- Batch processing: `data/processed/Mode0/B/<participant>/S####/V####/`
- Single-video annotation: `data/processed/Mode1/A/<participant>/S####/V####/`
- Two-camera alignment and annotation: `data/processed/Mode1/B/<participant>/S####/`
- Reversible cleanup archive: `_archive/cleanup-2026-11-26/`

Mode 0 is the canonical processing record. Its checkpoints, manifests, source
identity, Parquet files, metadata, and rendered video remain in place so an
interrupted job can resume safely. Starting Mode 1 does not move or rename that
record. Mode 1 writes versioned annotation or alignment artifacts into its own
participant branch and references the Mode 0 files.

Session and video numbers auto-increment independently for each participant.
Changing the participant in Mode 0 changes the managed output branch before a
job starts. Existing artifacts are never overwritten merely because another
participant uses the same session or video number.

The cleanup archive contains the retired nested `data/processed` output tree, its
legacy resume/settings records, and old pytest/test-run artifacts. Flat `Mode0A`
and `Mode1A` names remain supported for older installations, but new output uses
the grouped participant layout. The source checkout folder itself is not renamed
automatically; moving a development checkout is separate from application data
organization and could invalidate local shortcuts or build scripts.
