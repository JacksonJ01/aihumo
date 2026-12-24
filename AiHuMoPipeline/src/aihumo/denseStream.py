"""Bounded dense-model inference over recording-native Parquet batches."""

import numpy as np
import pandas as pd
import pyarrow.parquet as pq


def streamDense(path, size, bundle, review, chunkSize=4096):
    """Build one batch at a time with context on both sides of each seam.

    Returns only timeline columns and window predictions. Window anchors retain
    the same global stride as the in-memory implementation.
    """
    parquet = pq.ParquetFile(path)
    columns = parquet.schema_arrow.names
    ready = columns == bundle["schema"]
    if ready:
        selected = columns
    else:
        required = set(review.base + [c for c in review.raw if not c.endswith("_presence")])
        missing = required - set(columns)
        if missing:
            raise ValueError(f"Missing required landmark fields: {sorted(missing)[:12]}")
        selected = [c for c in columns if c in required or c in review.raw or c in ("target_track_id", "sourceFrame")]
    visibilityOnly = not all(c in columns for c in review.raw if c.endswith("_presence"))
    batches = (batch.to_pandas().reset_index(drop=True)
               for batch in parquet.iter_batches(batch_size=chunkSize, columns=selected))
    previous = None
    current = next(batches, None)
    following = next(batches, None)
    offset = 0
    compactParts, infoParts = [], []
    lastFrame, lastTime, tracks = None, None, set()
    while current is not None:
        frames = current.frame_id.to_numpy(dtype=int)
        times = current.timestamp_s.to_numpy(dtype=float)
        if "sourceFrame" in current and not np.array_equal(current.sourceFrame, frames):
            raise ValueError("Sampled research caches require source-frame mapping before Studio use")
        if (not np.isfinite(times).all() or np.any(np.diff(frames) != 1)
                or np.any(np.diff(times) <= 0) or
                (lastFrame is not None and (frames[0] != lastFrame + 1 or times[0] <= lastTime))):
            raise ValueError("Continuous frame IDs and increasing timestamps required")
        lastFrame, lastTime = frames[-1], times[-1]
        if "target_track_id" in current:
            tracks.update(current.target_track_id.dropna().unique())
            if len(tracks) > 1:
                raise ValueError("Separate tracked subjects before analysis")
        left = current.iloc[:0]
        if previous is not None:
            n = int(np.searchsorted(previous.timestamp_s.to_numpy(), times[0] - 2.1))
            # Start at a global multiple of the five-frame inference stride.
            previousStart = offset - len(previous)
            n = max(0, n - ((previousStart + n) % 5))
            left = previous.iloc[n:]
        right = current.iloc[:0]
        if following is not None:
            n = int(np.searchsorted(following.timestamp_s.to_numpy(), times[-1] + 2.1, side="right"))
            right = following.iloc[:n]
        start = offset - len(left)
        if start % 5:
            raise ValueError("Dense batch size must be a multiple of five")
        block = pd.concat([left, current, right], ignore_index=True)
        if ready:
            d = block
        else:
            d = review.build(block.assign(sourceFrame=block.frame_id), size)
        # The initial two rows of an already-derived block retain their original
        # backward derivatives. Recompute validation on a fresh raw block only.
        if not ready:
            review.validateMotion(d)
        info, x = review.windows(d, visibilityOnly=visibilityOnly)
        lo, hi = len(left), len(left) + len(current)
        keep = (info["sample"] >= lo) & (info["sample"] < hi)
        if keep.any():
            info = info.loc[keep].copy()
            pred, vote = review.estimate(bundle, x[keep.to_numpy()])
            info["sample"] += start
            info["vote"] = vote
            info["suggestion"] = np.where((vote < 0.45) | (info.visibilityPresence < 0.45),
                                          "review", np.array(review.names)[pred])
            infoParts.append(info)
        compactParts.append(d[review.controls + review.angles].iloc[lo:hi].copy())
        offset += len(current)
        previous, current, following = current, following, next(batches, None)
    if not infoParts:
        raise ValueError("No valid three-second pose windows")
    return pd.concat(compactParts, ignore_index=True), pd.concat(infoParts, ignore_index=True), visibilityOnly
