# AI Human Movement Output Routing Specification

Status: design specification — implementation changes should follow this document.

## Purpose

AI Human Movement processing has two different responsibilities:

- **Mode 0** processes source video and must remain crash-safe and resumable.
- **Mode 1** is the canonical inspection and annotation workspace. Successful
  processing results belong here so the user can immediately inspect them.

Mode 0 is therefore not the permanent home of successful output. Its folders
exist only to support recovery from interrupted, paused, or corrupted jobs.

## Default output profile

The default output profile must be **Research**.

New processing sessions should open with:

```text
Output profile: Research
```

Users may choose another profile explicitly, but a fresh session must not
default to a different profile because profile choice affects generated output,
storage estimates, and downstream Mode 1 availability.

## Canonical folder layout

The output root should use the following structure:

```text
<output-root>/
├── Mode0/
│   ├── A/                 # crash-safe/recovery workspace
│   └── B/                 # batch recovery workspace
└── Mode1/
    ├── A/                 # canonical single-camera/session output
    └── B/                 # canonical aligned multi-camera output
```

### Mode 0 A

Mode 0 A is the recovery workspace for ordinary single-video processing.

```text
Mode0/A/<session-id>/
```

It may contain checkpoints, temporary outputs, manifests, and partial results
while processing is active or recoverable. Once processing succeeds, the
canonical result is written to:

```text
Mode1/A/<same-session-id>/
```

### Mode 0 B

Mode 0 B is the recovery workspace for batch processing.

```text
Mode0/B/<batch-id>/<session-id>/
```

Each successful session produced by the batch is written to the canonical
single-camera location:

```text
Mode1/A/<same-session-id>/
```

Batch processing does not create Mode 1 B output. Mode 1 B is reserved for
alignment.

### Mode 1 A

Mode 1 A contains the canonical information for a processed single-camera
session, regardless of whether it came from Mode 0 A or Mode 0 B.

```text
Mode1/A/<session-id>/
```

This is the location Mode 1 should search first for processed inventory,
features, annotations, suggestions, quality metadata, and visualizations.

### Mode 1 B

Mode 1 B is created only when an alignment operation combines two camera views
from the same session.

```text
Mode1/B/<same-session-id>/
```

The session identifier must be inherited from the source Mode 1 A session. The
alignment process must never invent a new session number for the same recording.

For example:

```text
Mode1/A/S0007/
Mode1/B/S0007/
```

This prevents duplicate identities such as `S0001` referring to unrelated
recordings or an aligned session becoming disconnected from its source.

## Session identity rules

1. Allocate the session ID once when the source recording first enters the
   processing system.
2. Persist that ID in every recovery manifest and canonical output manifest.
3. Mode 0 recovery resumes the existing ID.
4. Mode 0 A success promotes into Mode 1 A with the same ID.
5. Mode 0 B success promotes into Mode 1 A with the same ID.
6. Mode 1 alignment creates Mode 1 B with the same ID.
7. A new session ID is allowed only for genuinely new source recordings.

## Promotion behavior

Successful processing should use an atomic promotion pattern:

```text
write to Mode0 recovery folder
    ↓
validate required artifacts
    ↓
write completion manifest
    ↓
promote/copy into Mode1/A/<session-id>
    ↓
mark Mode0 job complete
```

If the process stops before validation, Mode 0 remains available for recovery.
If promotion succeeds, Mode 1 becomes the user-facing source of truth.

## Required manifest fields

Every Mode 0 and Mode 1 session manifest should include:

```json
{
  "session_id": "S0007",
  "source_mode": "Mode0/A",
  "canonical_mode": "Mode1/A",
  "output_profile": "Research",
  "status": "complete",
  "source_recording": "...",
  "created_at": "...",
  "updated_at": "...",
  "recovery": {
    "resumable": false,
    "checkpoint": null
  }
}
```

An aligned session should additionally include:

```json
{
  "alignment": {
    "source_session_id": "S0007",
    "camera_count": 2,
    "canonical_mode": "Mode1/B"
  }
}
```

## UI requirements

The process dialog should make the distinction visible:

- Output profile defaults to **Research**.
- Output root should display the canonical root, not a hidden temporary path.
- A recovery indicator should show whether Mode 0 A or Mode 0 B is being used.
- The next-step text should say that successful output will appear in Mode 1 A.
- Alignment should explicitly say that it will create Mode 1 B using the same
  session ID.

## Acceptance criteria

- A new processing dialog defaults to Research.
- Mode 0 A never becomes the permanent browsing location for successful output.
- Mode 0 B batch output promotes to Mode 1 A.
- Mode 1 B is created only by alignment.
- A session keeps the same ID across recovery, promotion, and alignment.
- An interrupted job remains recoverable in Mode 0.
- Mode 1 can discover all successful processing results from one canonical root.
