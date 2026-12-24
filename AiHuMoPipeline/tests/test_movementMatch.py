import numpy as np
import pytest

from aihumo.movementMatch import compareMovements, sampleMovement


def test_durationIsSeparateFromShape():
    fast = np.linspace(0, 2, 121)
    slow = np.linspace(0, 4, 61)
    angles = lambda progress: (150 - 100 * np.sin(np.pi * progress))[:, None]
    report = compareMovements(fast, angles(fast/2), slow, angles(slow/4),
                              featureScales=[100], maxGapSeconds=.25)
    assert report.distance < .001
    assert report.referenceDuration == 2
    assert report.candidateDuration == 4
    assert report.samplePath[0] == (0,0)
    assert report.samplePath[-1] == (31,31)


def test_boundedWarpHandlesShiftsWithoutErasingPartialCurl():
    timestamps = np.linspace(0, 2, 101)
    full = lambda top: np.interp(timestamps, [0, top, 2], [160,50,160])[:, None]
    baseline = full(.9)
    shifted = full(1.10)
    partial = np.interp(timestamps, [0,1.1,2], [160,105,160])[:, None]
    match = lambda candidate, band=.125: compareMovements(
        timestamps, baseline, timestamps, candidate, featureScales=[90],
        maxGapSeconds=.25, warpFraction=band)
    improved = match(shifted)
    assert improved.distance < match(shifted, 0).distance
    assert improved.distance < match(partial).distance
    assert any(row != col for row,col in improved.samplePath)
    assert max(abs(row-col) for row,col in improved.samplePath) <= 4


def test_resamplingUsesActualTimeAndRejectsUnseenMotion():
    times = np.array([0, .07, .26, .6, 1.0])
    sampled, duration = sampleMovement(times, (10+30*times)[:,None], maxGapSeconds=.5)
    np.testing.assert_allclose(sampled[:,0], np.linspace(10,40,32))
    assert duration == 1
    with pytest.raises(ValueError, match="tracking gap"):
        sampleMovement(times, (10+30*times)[:,None], maxGapSeconds=.25)
