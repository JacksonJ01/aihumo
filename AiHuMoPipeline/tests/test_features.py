import numpy as np
import pandas as pd

from aihumo.features import FeatureEngine


def make_frame_data(n=4):
    rows = []
    for frame in range(n):
        row = {"session_id": "S1", "video_id": "V1", "participant_id": "P1", "camera_id": "C1", "frame_id": frame, "timestamp_s": frame / 30.0, "fps": 30.0, "pose_present": 1}
        for i in range(33):
            row[f"lm{i}_x"] = 0.1 * i + frame * 0.01
            row[f"lm{i}_y"] = 0.2 * i
            row[f"lm{i}_z"] = 0.01 * i
            row[f"lm{i}_visibility"] = 1.0
            row[f"lm{i}_presence"] = 1.0
            row[f"world{i}_x"] = row[f"lm{i}_x"]
            row[f"world{i}_y"] = row[f"lm{i}_y"]
            row[f"world{i}_z"] = row[f"lm{i}_z"]
        # Make shoulders distinct and stable.
        row["lm11_x"] = 0.0
        row["lm12_x"] = 1.0
        row["lm11_y"] = row["lm12_y"] = 0.0
        row["lm11_z"] = row["lm12_z"] = 0.0
        rows.append(row)
    return pd.DataFrame(rows)


def test_feature_engine_single_pass_result(detail):
    cfg = {
        "features": {"use_raw_xyz": True, "use_world_xyz": True, "normalize_landmarks": True, "normalization_center": "shoulders", "normalization_scale": "shoulder_width", "use_angles": True, "use_distances": True, "distance_space": "normalized", "use_velocity": True, "use_acceleration": True},
        "angles": {"targets": {"left_elbow": [11, 13, 15]}},
        "distances": {"targets": {"shoulders": [11, 12]}},
    }
    frames = make_frame_data()
    detail(input=f"{len(frames)} frames at 30 FPS; 33 landmarks per frame",
           expected="4 output rows, first derivatives missing, elbow angle and shoulder distance present")
    result = FeatureEngine(cfg).build(frames)
    output = result.dataframe
    detail(observed=f"{len(output)} rows, {len(result.feature_columns)} model features; "
           f"frame 0 velocity={output['n0_vx'].iloc[0]}, acceleration={output['n0_ax'].iloc[0]}; "
           f"angle={output['angle_left_elbow'].iloc[0]:.2f} degrees; "
           f"normalized shoulder distance={output['distance_shoulders'].iloc[0]:.3f}")
    assert len(result.dataframe) == 4
    assert result.dataframe["n0_vx"].isna().iloc[0]
    assert result.dataframe["n0_ax"].isna().iloc[0]
    assert "angle_left_elbow" in result.dataframe
    assert "distance_shoulders" in result.dataframe
    assert len(result.feature_columns) > 0


def test_timestamp_derivative_matches_linear_motion():
    times = np.array([0.0, 0.1, 0.35, 0.8, 1.0])
    velocity = np.array([2.0, -3.0, 0.5])
    positions = np.array([1.0, 4.0, -2.0]) + times[:, None] * velocity
    actual = FeatureEngine._derivative(positions, times)
    assert np.isnan(actual[0]).all()
    np.testing.assert_allclose(actual[1:], np.broadcast_to(velocity, actual[1:].shape))


def test_timestamp_derivatives_match_uniform_quadratic_motion():
    times = np.arange(5, dtype=float) * 0.25
    positions = 3.0 * times**2 + 2.0 * times + 1.0
    velocity = FeatureEngine._derivative(positions, times)
    acceleration = FeatureEngine._derivative(velocity, times)
    assert np.isnan(velocity[0])
    assert np.isnan(acceleration[:2]).all()
    np.testing.assert_allclose(velocity[1:], 6.0 * (times[1:] - 0.125) + 2.0)
    np.testing.assert_allclose(acceleration[2:], 6.0)


def test_timestamp_derivative_rejects_nonpositive_intervals():
    times = np.array([0.0, 0.2, 0.2, 0.1, 0.4])
    positions = np.array([0.0, 0.4, 0.5, 0.6, 1.2])
    velocity = FeatureEngine._derivative(positions, times)
    assert np.isnan(velocity[[0, 2, 3]]).all()
    np.testing.assert_allclose(velocity[[1, 4]], [2.0, 2.0])