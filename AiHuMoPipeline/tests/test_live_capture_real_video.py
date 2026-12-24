"""Opt-in full-video QA for Mode 5 prerecorded live capture.

Run explicitly with AIHUMO_RUN_LIVE_VIDEO_QA=1. The test writes a replayed
camera MP4, canonical Mode 0 outputs, stage screenshots, and a JSON comparison
report. It is skipped during the normal fast regression suite.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pytest
from PyQt6.QtWidgets import QApplication

from app.live_capture import LiveCaptureDialog, PrerecordedCaptureResult, record_prerecorded_video
from app.preferences import PreferenceStore
from aihumo.config import load_config
from aihumo.processing import process_video


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PIPELINE_DATA_ROOT = PROJECT_ROOT / "data"
VIDEO_ID = os.environ.get("AIHUMO_LIVE_QA_VIDEO_ID", "V0001")
DEFAULT_REFERENCE = PIPELINE_DATA_ROOT / os.environ.get("AIHUMO_LIVE_QA_PARTICIPANT", "QA") / "S0005" / "V0001"
DEFAULT_SOURCE = DEFAULT_REFERENCE / "original.mp4"

pytestmark = pytest.mark.skipif(
    os.environ.get("AIHUMO_RUN_LIVE_VIDEO_QA") != "1",
    reason="Set AIHUMO_RUN_LIVE_VIDEO_QA=1 to run the 2:47 real-video live-capture QA.",
)


def _save_dialog(dialog: LiveCaptureDialog, destination: Path) -> None:
    QApplication.processEvents()
    image = dialog.grab()
    if not image.save(str(destination)):
        raise RuntimeError(f"Could not save QA screenshot: {destination}")


def _show_source_frame(dialog: LiveCaptureDialog, source: Path, fraction: float = 0.0) -> None:
    capture = cv2.VideoCapture(str(source))
    try:
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if total and fraction:
            capture.set(cv2.CAP_PROP_POS_FRAMES, int((total - 1) * fraction))
        ok, frame = capture.read()
        if not ok:
            raise RuntimeError(f"Could not read preview frame from {source}")
        dialog.latest_frame = frame
        dialog._display_frame(frame)
    finally:
        capture.release()


def _column_correlations(reference: pd.DataFrame, candidate: pd.DataFrame, columns: list[str]) -> list[float]:
    correlations: list[float] = []
    rows = min(len(reference), len(candidate))
    for column in columns:
        left = pd.to_numeric(reference[column].iloc[:rows], errors="coerce").to_numpy(dtype=float)
        right = pd.to_numeric(candidate[column].iloc[:rows], errors="coerce").to_numpy(dtype=float)
        valid = np.isfinite(left) & np.isfinite(right)
        if int(valid.sum()) < 30:
            continue
        left = left[valid]
        right = right[valid]
        if float(np.std(left)) < 1e-8 or float(np.std(right)) < 1e-8:
            continue
        correlation = float(np.corrcoef(left, right)[0, 1])
        if np.isfinite(correlation):
            correlations.append(correlation)
    return correlations


def _comparison_report(
    reference_landmarks: Path,
    reference_features: Path,
    actual_landmarks: Path,
    actual_features: Path,
) -> dict:
    ref_landmarks = pd.read_parquet(reference_landmarks)
    new_landmarks = pd.read_parquet(actual_landmarks)
    ref_features = pd.read_parquet(reference_features)
    new_features = pd.read_parquet(actual_features)
    landmark_columns = sorted(
        column for column in set(ref_landmarks).intersection(new_landmarks)
        if column.endswith(("_x", "_y", "_z"))
        and pd.api.types.is_numeric_dtype(ref_landmarks[column])
    )
    angle_derived_columns = sorted(
        column for column in set(ref_features).intersection(new_features)
        if "angle" in column.casefold()
        and pd.api.types.is_numeric_dtype(ref_features[column])
    )
    base_angle_columns = [column for column in angle_derived_columns if column.startswith("angle_")]
    rows = min(len(ref_landmarks), len(new_landmarks))
    coordinate_errors = []
    for column in landmark_columns:
        left = pd.to_numeric(ref_landmarks[column].iloc[:rows], errors="coerce").to_numpy(dtype=float)
        right = pd.to_numeric(new_landmarks[column].iloc[:rows], errors="coerce").to_numpy(dtype=float)
        valid = np.isfinite(left) & np.isfinite(right)
        if valid.any():
            coordinate_errors.extend(np.abs(left[valid] - right[valid]).tolist())
    pose_agreement = float(
        np.mean(
            ref_landmarks["pose_present"].iloc[:rows].astype(bool).to_numpy()
            == new_landmarks["pose_present"].iloc[:rows].astype(bool).to_numpy()
        )
    )
    landmark_correlations = _column_correlations(ref_landmarks, new_landmarks, landmark_columns)
    base_angle_correlations = _column_correlations(ref_features, new_features, base_angle_columns)
    angle_derived_correlations = _column_correlations(
        ref_features, new_features, angle_derived_columns
    )
    for table in (ref_landmarks, new_landmarks, ref_features, new_features):
        np.testing.assert_array_equal(table["frame_id"], ref_features["frame_id"])
        assert np.all(np.diff(table["timestamp_s"]) > 0)
    for landmarks, features in ((ref_landmarks, ref_features), (new_landmarks, new_features)):
        np.testing.assert_allclose(landmarks["timestamp_s"], features["timestamp_s"], rtol=0, atol=1e-6)
    movement = {}
    for group, prefix in (("velocity", "review_omega_"), ("acceleration", "review_alpha_")):
        cols = [c for c in angle_derived_columns if c.startswith(prefix)]
        values = _column_correlations(ref_features, new_features, cols)
        assert values, f"No comparable {group} traces"
        movement[group + "MedianCorrelation"] = float(np.median(values))
    return {
        **movement,
        "maxClockDifferenceMs": float((ref_features.timestamp_s - new_features.timestamp_s).abs().max() * 1000),
        "reference_landmark_rows": int(len(ref_landmarks)),
        "actual_landmark_rows": int(len(new_landmarks)),
        "reference_feature_rows": int(len(ref_features)),
        "actual_feature_rows": int(len(new_features)),
        "shared_landmark_columns": int(len(set(ref_landmarks).intersection(new_landmarks))),
        "shared_feature_columns": int(len(set(ref_features).intersection(new_features))),
        "pose_present_agreement": pose_agreement,
        "landmark_coordinate_median_absolute_error": float(np.median(coordinate_errors)),
        "landmark_coordinate_p95_absolute_error": float(np.percentile(coordinate_errors, 95)),
        "landmark_dynamic_column_median_correlation": float(np.median(landmark_correlations)),
        "base_joint_angle_dynamic_column_median_correlation": float(
            np.median(base_angle_correlations)
        ),
        "base_joint_angle_columns_above_0_70_fraction": float(
            np.mean(np.asarray(base_angle_correlations) >= 0.70)
        ),
        "angle_derived_dynamic_column_median_correlation": float(
            np.median(angle_derived_correlations)
        ),
        "landmark_dynamic_columns_compared": len(landmark_correlations),
        "base_joint_angle_dynamic_columns_compared": len(base_angle_correlations),
        "angle_derived_dynamic_columns_compared": len(angle_derived_correlations),
    }


def test_s005_prerecorded_video_matches_live_recording_pipeline():
    qt_app = QApplication.instance() or QApplication([])
    qt_app.setQuitOnLastWindowClosed(False)
    source = Path(os.environ.get("AIHUMO_LIVE_QA_VIDEO", DEFAULT_SOURCE)).resolve(strict=True)
    reference_root = Path(os.environ.get("AIHUMO_LIVE_QA_REFERENCE", DEFAULT_REFERENCE)).resolve(strict=True)
    run_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    artifact_root = Path(
        os.environ.get("AIHUMO_LIVE_QA_OUTPUT", PROJECT_ROOT / "reports" / f"live_capture_s005_{run_stamp}")
    ).resolve()
    reuse = os.environ.get("AIHUMO_LIVE_QA_REUSE") == "1"
    artifact_root.mkdir(parents=True, exist_ok=reuse)
    screenshot_root = artifact_root / "screenshots"
    screenshot_root.mkdir(exist_ok=reuse)
    recording_path = artifact_root / f"{VIDEO_ID}_live_replay.mp4"
    output_root = artifact_root / "processed"

    store = PreferenceStore(artifact_root / "qa_settings.json")
    dialog = LiveCaptureDialog(preferences=store)
    dialog.resize(1400, 860)
    dialog.showNormal()
    dialog.output_edit.setText(str(recording_path))
    _show_source_frame(dialog, source)
    dialog.status.setText(f"QA source ready: {source.name} · replaying all frames through live capture")
    dialog.analysis_placeholder.setText("Stage 1 of 3 · prerecorded source loaded")
    _save_dialog(dialog, screenshot_root / "01_source_ready.png")

    midpoint_saved = False

    def capture_preview(frame, fraction: float) -> None:
        nonlocal midpoint_saved
        dialog._display_frame(frame)
        dialog.status.setText(f"Recording replay in progress · {fraction * 100:.1f}%")
        QApplication.processEvents()
        if fraction >= 0.5 and not midpoint_saved:
            dialog.analysis_placeholder.setText("Stage 1 of 3 · recording replay is halfway complete")
            _save_dialog(dialog, screenshot_root / "02_recording_midpoint.png")
            midpoint_saved = True

    if reuse and recording_path.is_file():
        capture = cv2.VideoCapture(str(recording_path))
        try:
            recorded_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            recorded_fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        finally:
            capture.release()
        capture_result = PrerecordedCaptureResult(
            source_path=source,
            recording_path=recording_path,
            frames_written=recorded_frames,
            expected_frames=recorded_frames,
            fps=recorded_fps,
        )
    else:
        capture_result = record_prerecorded_video(
            source,
            recording_path,
            preview_callback=capture_preview,
            preview_interval_frames=100,
            lossless=os.environ.get("AIHUMO_LIVE_QA_LOSSLESS") == "1",
        )
    dialog.status.setText(
        f"Recording finalized · {capture_result.frames_written:,} frames at {capture_result.fps:.3f} FPS"
    )
    dialog.analysis_placeholder.setText("Stage 1 complete · atomic MP4 finalized; Mode 0 analysis is next")
    _save_dialog(dialog, screenshot_root / "03_recording_finalized.png")

    pose_saved = False
    features_saved = False

    def processing_progress(fraction: float, message: str) -> None:
        nonlocal pose_saved, features_saved
        dialog.status.setText(f"Mode 0 · {fraction * 100:.1f}% · {message}")
        dialog.analysis_placeholder.setText(
            "Stage 2 of 3 · canonical landmark, feature, quality, and graph processing"
        )
        QApplication.processEvents()
        if fraction >= 0.08 and not pose_saved:
            _save_dialog(dialog, screenshot_root / "04_pose_extraction.png")
            pose_saved = True
        if fraction >= 0.63 and not features_saved:
            _save_dialog(dialog, screenshot_root / "05_feature_generation.png")
            features_saved = True

    config = load_config(PROJECT_ROOT / "configs" / "config.json")
    result = process_video(
        source_video=recording_path,
        model_path=PROJECT_ROOT / "full_model" / "pose_landmarker_full.task",
        cfg=config,
        identifiers={
            "participant_id": os.environ.get("AIHUMO_LIVE_QA_PARTICIPANT", "QA"),
            "session_id": "QA_LIVE_S005",
            "video_id": VIDEO_ID,
            "camera_id": "prerecorded_live_source",
        },
        optional_metadata={
            "camera_name": "prerecorded live-capture QA",
            "camera_angle": "Front",
            "qa_source_video": str(source),
        },
        output_root=output_root,
        progress_callback=processing_progress,
        processing_profile_name=os.environ.get("AIHUMO_LIVE_QA_PROFILE", "standard"),
    )

    reference_landmarks = reference_root / f"{VIDEO_ID}_landmarks.parquet"
    reference_features = reference_root / f"{VIDEO_ID}_features.parquet"
    if (reference_root / "features.parquet").is_file():
        reference_landmarks = reference_root / "landmarks.parquet"
        reference_features = reference_root / "features.parquet"
    if not reference_landmarks.exists() or not reference_features.exists():
        raise FileNotFoundError("Process the S0005 original in Mode 0 before running live comparison QA.")
    report = _comparison_report(
        reference_landmarks,
        reference_features,
        result.landmarks_path,
        result.features_path,
    )
    report.update({
        "source_video": str(source),
        "replayed_recording": str(recording_path),
        "reference_landmarks": str(reference_landmarks),
        "reference_features": str(reference_features),
        "actual_landmarks": str(result.landmarks_path),
        "actual_features": str(result.features_path),
        "frames_written": capture_result.frames_written,
        "expected_source_frames": capture_result.expected_frames,
        "processing_profile": result.processing_profile,
    })
    (artifact_root / "comparison_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    dialog.status.setText("QA complete · live replay, Mode 0 processing, and reference comparison passed")
    dialog.analysis_placeholder.setText(
        "Stage 3 complete\n"
        f"Rows: {report['actual_feature_rows']:,} · pose agreement: "
        f"{report['pose_present_agreement'] * 100:.2f}%\n"
        f"Median landmark error: {report['landmark_coordinate_median_absolute_error']:.5f} · "
        f"median base-angle correlation: "
        f"{report['base_joint_angle_dynamic_column_median_correlation']:.4f}"
    )
    _save_dialog(dialog, screenshot_root / "06_validation_complete.png")
    dialog.close()

    assert capture_result.frames_written == capture_result.expected_frames == 5021
    assert report["actual_landmark_rows"] == report["reference_landmark_rows"] == 5021
    assert report["actual_feature_rows"] == report["reference_feature_rows"] == 5021
    assert report["shared_landmark_columns"] >= 280
    assert report["shared_feature_columns"] >= 2200
    assert report["pose_present_agreement"] >= 0.95
    assert report["landmark_coordinate_median_absolute_error"] <= 0.04
    assert report["landmark_dynamic_column_median_correlation"] >= 0.90
    assert report["base_joint_angle_dynamic_column_median_correlation"] >= 0.80
    assert report["base_joint_angle_columns_above_0_70_fraction"] >= 0.70
    if os.environ.get("AIHUMO_LIVE_QA_LOSSLESS") == "1":
        assert report["velocityMedianCorrelation"] >= 0.95
        assert report["accelerationMedianCorrelation"] >= 0.95
        assert report["maxClockDifferenceMs"] < 1000 / capture_result.fps
