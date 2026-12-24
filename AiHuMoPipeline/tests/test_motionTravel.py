import numpy as np
import pytest

from aihumo.motionTravel import cumulativeAngularTravel


def test_angularTravelAccumulatesReversalsAndBreaks():
    angles = np.array([20, 50, 30, np.nan, 70, 80, 100], dtype=float)
    adjacent = np.array([False, True, True, True, True, True, False])
    actual = cumulativeAngularTravel(angles, adjacent)
    np.testing.assert_allclose(actual, [0, 30, 50, np.nan, 50, 60, 60], equal_nan=True)


def test_angularTravelKeepsJointsIndependent():
    angles = np.array([[10, 20], [15, np.nan], [12, 25], [12, 30]])
    actual = cumulativeAngularTravel(angles, [False, True, True, True])
    np.testing.assert_allclose(actual, [[0, 0], [5, np.nan], [8, 0], [8, 5]], equal_nan=True)


def test_angularTravelRejectsInvalidInputs():
    with pytest.raises(ValueError):
        cumulativeAngularTravel([0, 181], [False, True])
    with pytest.raises(ValueError):
        cumulativeAngularTravel([0, 10], [True])


def test_angularTravelFeatureIsOptIn():
    from aihumo.features import FeatureEngine
    import pandas as pd

    frames = pd.DataFrame({
        "frame_id": np.arange(4), "timestamp_s": np.arange(4) / 30,
        "lm11_x": [0, 0, 0, 0], "lm11_y": [0, 0, 0, 0], "lm11_z": [0, 0, 0, 0],
        "lm13_x": [1, 1, 1, 1], "lm13_y": [0, 0, 0, 0], "lm13_z": [0, 0, 0, 0],
        "lm15_x": [1, 2, 1, 0], "lm15_y": [1, 1, 1, 0], "lm15_z": [0, 0, 0, 0],
    })
    config = {"features": {"use_angles": True}, "angles": {"targets": {"left_elbow": [11, 13, 15]}}}
    baseline = FeatureEngine(config).build(frames)
    assert not any(name.startswith("angularTravel") for name in baseline.dataframe)
    config["features"]["angularTravel"] = {"enabled": True}
    result = FeatureEngine(config).build(frames)
    column = "angularTravelAngleLeftElbow"
    assert column in result.dataframe
    assert result.dataframe[column].iloc[0] == 0
    assert (result.dataframe[column].dropna().diff().dropna() >= 0).all()
