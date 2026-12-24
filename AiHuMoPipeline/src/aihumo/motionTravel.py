"""Angular travel for unsigned anatomical joint angles in degrees."""
from __future__ import annotations

import numpy as np


def cumulativeAngularTravel(angles: np.ndarray, consecutive: np.ndarray) -> np.ndarray:
    """Sum absolute changes between adjacent valid samples, without bridging gaps.

    Inputs are degree-valued joint angles in [0, 180], shaped [frames] or
    [frames, joints]. Consecutive is a per-frame mask indicating whether the
    current frame follows its predecessor. Missing samples yield NaN; the next
    valid sample resumes the accumulated total without adding a gap distance.
    """
    values = np.asarray(angles, dtype=float)
    adjacent = np.asarray(consecutive, dtype=bool)
    if values.ndim not in (1, 2) or adjacent.shape != (len(values),):
        raise ValueError("Angles must be [frames] or [frames, joints] with one continuity flag per frame.")
    valid = np.isfinite(values)
    if np.any(valid & ((values < 0) | (values > 180))):
        raise ValueError("Unsigned joint angles must be in degrees between 0 and 180.")
    result = np.full_like(values, np.nan)
    totals = np.zeros(values.shape[1:], dtype=float)
    for index in range(len(values)):
        if index and adjacent[index]:
            connected = valid[index] & valid[index - 1]
            totals = totals + np.where(connected, np.abs(values[index] - values[index - 1]), 0.0)
        result[index] = np.where(valid[index], totals, np.nan)
    return result
