"""Export a reviewed two-camera session as native, timestamped training rows."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from .alignment import common_window, load_session, trim_frames


def exportTrainingTimeline(alignmentPath: Path, outputPath: Path, sessionId: str, *,
                           reviewed: bool = False) -> Path:
    """Reference the original files; retain all native frames in the shared trim."""
    if not isinstance(sessionId, str) or not sessionId.strip():
        raise ValueError("Provide a session ID shared by every view and frame-rate rendition.")
    alignmentPath, outputPath = Path(alignmentPath), Path(outputPath)
    if outputPath.suffix.lower() != ".parquet":
        raise ValueError("Use a new .parquet output path.")
    if outputPath.exists() or outputPath.is_symlink():
        raise FileExistsError(outputPath)
    recordings, maps, start, end = load_session(alignmentPath)
    if any(mapping.needs_review for mapping in maps) and not reviewed:
        raise ValueError("Review ambiguous sync in the viewer before exporting training data.")
    return exportSessionTimeline(recordings, maps, start, end, outputPath, sessionId, reviewed=reviewed)


def exportSessionTimeline(recordings, maps, start: float, end: float, outputPath: Path, sessionId: str,
                          reviewed: bool = False) -> Path:
    """Export the current viewer state without modifying the source alignment."""
    outputPath = Path(outputPath)
    if not isinstance(sessionId, str) or not sessionId.strip():
        raise ValueError("Provide a session ID shared by every view and frame-rate rendition.")
    if outputPath.suffix.lower() != ".parquet":
        raise ValueError("Use a new .parquet output path.")
    if outputPath.exists() or outputPath.is_symlink():
        raise FileExistsError(outputPath)
    if len(recordings) != len(maps):
        raise ValueError("Each camera must have a time mapping.")
    low, high = common_window(recordings, maps)
    if not low <= start < end <= high:
        raise ValueError("Trim times must be within the shared window.")
    if any(mapping.needs_review for mapping in maps) and not reviewed:
        raise ValueError("Review ambiguous sync in the viewer before exporting training data.")
    cameraStreams, tables = [], []
    for cameraId, (recording, mapping) in enumerate(zip(recordings, maps, strict=True)):
        first, last = trim_frames(recording, mapping, start, end)
        sourceSeconds = recording.times[first:last + 1]
        if not len(sourceSeconds):
            raise ValueError("A camera has no native frames in the shared trim.")
        cameraStreams.append({
            "cameraId": cameraId, "videoPath": str(recording.video),
            "featuresPath": str(recording.features), "nativeFpsEstimate": recording.fps,
            "offsetSeconds": mapping.offset, "clockRate": mapping.rate,
            "alignmentNeedsReview": mapping.needs_review,
        })
        tables.append(pa.table({
            "cameraId": np.full(len(sourceSeconds), cameraId, dtype=np.int32),
            "sourceFrameId": np.arange(first, last + 1, dtype=np.int64),
            "sourceSeconds": sourceSeconds,
            "sessionSeconds": mapping.session_time(sourceSeconds),
        }))
    metadata = {
        "version": 1, "sessionId": sessionId.strip(), "startSeconds": start,
        "endSeconds": end, "cameras": cameraStreams,
        "ambiguousAlignmentReviewed": reviewed and any(mapping.needs_review for mapping in maps),
    }
    table = pa.concat_tables(tables).replace_schema_metadata({
        b"aiHuMoTrainingTimeline": json.dumps(metadata, allow_nan=False).encode("utf-8")
    })
    # Publish a closed file atomically; link fails rather than overwriting existing work.
    with TemporaryDirectory(dir=outputPath.parent) as temporaryDir:
        staged = Path(temporaryDir) / "timeline.parquet"
        pq.write_table(table, staged)
        if os.name == "nt":
            os.rename(staged, outputPath)
        else:
            os.link(staged, outputPath)
    return outputPath


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("alignment", type=Path, help="Saved two-camera alignment.json")
    parser.add_argument("output", type=Path, help="Path for a new Parquet file")
    parser.add_argument("--sessionId", required=True, help="Group all views and rate variants in one dataset split")
    parser.add_argument("--reviewed", action="store_true", help="Confirm you visually checked and corrected ambiguous sync")
    args = parser.parse_args()
    try:
        outputPath = exportTrainingTimeline(args.alignment, args.output, args.sessionId, reviewed=args.reviewed)
    except (ValueError, OSError) as error:
        parser.exit(2, f"{error}\n")
    print(outputPath)


if __name__ == "__main__":
    main()
