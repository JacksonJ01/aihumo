"""Compare two confirmed reps; independent of camera sync and model training."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class MovementMatch:
    distance: float
    samplePath: tuple[tuple[int, int], ...]
    referenceDuration: float
    candidateDuration: float


def sampleMovement(timestamps, features, *, maxGapSeconds: float, sampleCount: int = 32):
    """Interpolate onto relative time without inventing motion across long gaps."""
    times = np.asarray(timestamps, dtype=float)
    values = np.asarray(features, dtype=float)
    if (times.ndim != 1 or len(times) < 2 or not np.isfinite(times).all()
            or np.any(np.diff(times) <= 0)):
        raise ValueError("Use strictly increasing finite timestamps for a confirmed rep.")
    if values.ndim != 2 or values.shape[0] != len(times) or not values.shape[1]:
        raise ValueError("Features must have one row per timestamp and at least one column.")
    if not np.isfinite(maxGapSeconds) or maxGapSeconds <= 0:
        raise ValueError("Use a positive, finite gap limit in seconds.")
    if type(sampleCount) is not int or sampleCount not in (32, 64):
        raise ValueError("Choose 32 or 64 samples.")
    grid = np.linspace(times[0], times[-1], sampleCount)
    output = np.empty((sampleCount, values.shape[1]))
    for index, column in enumerate(values.T):
        valid = np.isfinite(column)
        if not valid[0] or not valid[-1] or np.any(np.diff(times[valid]) > maxGapSeconds):
            raise ValueError("Cannot compare a rep with unsupported endpoints or a long tracking gap.")
        output[:, index] = np.interp(grid, times[valid], column[valid])
    return output, float(times[-1] - times[0])


def compareMovements(referenceTimes, referenceFeatures, candidateTimes, candidateFeatures, *,
                     featureScales, maxGapSeconds: float, sampleCount: int = 32,
                     warpFraction: float = 0.125) -> MovementMatch:
    """Use the same per-feature scales for both reps and limit local time warping."""
    if not np.isfinite(warpFraction) or not 0 <= warpFraction <= 0.25:
        raise ValueError("Warp band must be between zero and a quarter of the rep.")
    reference, referenceDuration = sampleMovement(referenceTimes, referenceFeatures,
                                                   maxGapSeconds=maxGapSeconds, sampleCount=sampleCount)
    candidate, candidateDuration = sampleMovement(candidateTimes, candidateFeatures,
                                                   maxGapSeconds=maxGapSeconds, sampleCount=sampleCount)
    scales = np.asarray(featureScales, dtype=float)
    if (reference.shape != candidate.shape or scales.shape != (reference.shape[1],)
            or not np.isfinite(scales).all() or np.any(scales <= 0)):
        raise ValueError("Match feature order and use positive common feature scales.")
    band = int(warpFraction * sampleCount)
    costs = np.full((sampleCount + 1, sampleCount + 1), np.inf)
    costs[0, 0] = 0
    previous = {}
    for row in range(1, sampleCount + 1):
        for col in range(max(1, row - band), min(sampleCount, row + band) + 1):
            prior = min(((row - 1, col - 1), (row - 1, col), (row, col - 1)),
                        key=lambda position: costs[position])
            difference = (reference[row - 1] - candidate[col - 1]) / scales
            costs[row, col] = costs[prior] + float(np.mean(difference * difference))
            previous[row, col] = prior
    position = sampleCount, sampleCount
    path = []
    while position != (0, 0):
        path.append((position[0] - 1, position[1] - 1))
        position = previous[position]
    path.reverse()
    return MovementMatch(float(np.sqrt(costs[-1, -1] / len(path))), tuple(path),
                         referenceDuration, candidateDuration)
