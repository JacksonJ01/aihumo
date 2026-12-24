"""Regression cases from the desktop walkthrough. Only temporary data is written."""
from pathlib import Path
from unittest.mock import patch
import json
import runpy
import shutil

import cv2
import numpy as np
import pandas as pd
import pytest

from aihumo.annotations import AnnotationState, annotation_to_frame_targets
from aihumo.annotation_suggestions import refreshProcessingSuggestions
from aihumo.movement_encoding import export_movement_encodings


@pytest.mark.parametrize("bounds", [(0, 339), (299, 302), (0, 300)])
def testActivityWinsAcrossOverlays(bounds):
    frames = pd.DataFrame({"frame_id": range(601)})
    explicit = [
        dict(annotation_type="activity_state", start_frame=0, end_frame=300, activity_state="active"),
        dict(annotation_type="activity_state", start_frame=301, end_frame=600, activity_state="idle"),
    ]
    other = dict(annotation_type="general", start_frame=bounds[0], end_frame=bounds[1], activity_state="transition")
    for rows in (explicit + [other], [other] + explicit[::-1]):
        before = json.dumps(rows)
        targets = annotation_to_frame_targets(frames, {"annotations": rows})
        assert targets.activity_state_label.tolist() == ["active"] * 301 + ["idle"] * 300
        assert json.dumps(rows) == before


def testTrainingRejectsDraftsAndPreservesLegacyManualRows():
    frames = pd.DataFrame({"frame_id": range(340)})
    setup = dict(annotation_type="general", start_frame=0, end_frame=339, activity_state="idle",
                 notes="Automatic setup interval: no pose detected in the first 340 frames.")
    for row in [setup, dict(setup, review_status="rejected"), dict(setup, review_status="pending", notes="")]:
        assert annotation_to_frame_targets(frames, {"annotations": [row]}).activity_state_label.eq("unknown").all()
    for row in [dict(setup, review_status="edited"), dict(setup, notes="Manually observed")]:
        assert annotation_to_frame_targets(frames, {"annotations": [row]}).activity_state_label.eq("idle").all()
    with pytest.raises(ValueError, match="predictions"):
        annotation_to_frame_targets(frames, {"suggestions": []})


def testRefreshPreservesReviewedAndOtherMethods():
    original = dict(suggestion_id="x", detection_method="grouped_activity_set_v1", review_status="pending")
    reviewed = dict(original, review_status="rejected")
    other = dict(original, detection_method="HuMoAI rules v1", suggestion_id="y")
    old = {"suggestions": [reviewed, other, dict(original, suggestion_id="removed")]}
    result = refreshProcessingSuggestions(old, {"suggestions": [original, dict(original, suggestion_id="new")]})
    assert [row["suggestion_id"] for row in result["suggestions"]] == ["x", "y", "new"]
    assert result["suggestions"][0] == reviewed


def testLibraryReplacesOnlyCurrentRecording(tmp_path):
    output = tmp_path / "atlas"
    def export(video, end=89, tracked=90, conflict=False):
        folder = tmp_path / video
        folder.mkdir(exist_ok=True)
        file = folder / "features.parquet"
        ann = folder / "annotations.json"
        x = np.linspace(0, 1, 90)
        pd.DataFrame(dict(frame_id=range(90), timestamp_s=x, angle_knee=x, pose_present=np.arange(90)<tracked)).to_parquet(file)
        state = AnnotationState.new(dict(participant_id="QA", session_id="S0001", video_id=video, camera_id="camera_01"))
        if end is not None:
            state.add(dict(annotation_id="A1", annotation_type="rep", start_frame=0, end_frame=end,
                           set_id=1, rep_id=1, exercise="bodyweight_squat"))
        document = state.to_document()
        if conflict:
            document["metadata"] = {"video_id": "wrong"}
        ann.write_text(json.dumps(document))
        result = export_movement_encodings(file, ann, output)
        return json.loads(Path(result["manifest_path"]).read_text()), result["excluded"]
    for count in (0, 3, 71, 72):
        # A long trailing gap remains unusable even at 80 percent coverage.
        data, excluded = export("V0001", tracked=count)
        assert not data["encodings"] and excluded
    export("V0001")
    export("V0002")
    data, _ = export("V0001", end=69)
    assert len(data["encodings"]) == 6
    assert {(r["session_id"], r["video_id"], r["end_frame"]) for r in data["encodings"]} == {
        ("S0001", "V0001", 69), ("S0001", "V0002", 89)}
    manifest = output / "movement_encoding_manifest.json"
    before = manifest.read_bytes()
    with pytest.raises(ValueError, match="Conflicting"):
        export("V0001", conflict=True)
    assert manifest.read_bytes() == before
    data, _ = export("V0001", end=None)
    assert len(data["encodings"]) == 3 and all(r["video_id"] == "V0002" for r in data["encodings"])
    data, _ = export("V0002", end=None)
    assert not data["encodings"] and not data["transforms"] and not data["recommended_feature_group"]
    assert list((output / "history").glob("*.json"))


def testSetupReviewAndFailedCompletion(qt_app, tmp_path, monkeypatch):
    from app import mode1_annotation as studio
    from PyQt6.QtWidgets import QMessageBox
    monkeypatch.setenv("AIHUMO_USER_DATA_DIR", str(tmp_path))
    movie = tmp_path / "skeleton.mp4"
    features = tmp_path / "features.parquet"
    ann = tmp_path / "annotations.json"
    writer = cv2.VideoWriter(str(movie), cv2.VideoWriter_fourcc(*"mp4v"), 24, (96, 64))
    assert writer.isOpened()
    for _ in range(48):
        writer.write(np.zeros((64, 96, 3), dtype=np.uint8))
    writer.release()
    pd.DataFrame(dict(frame_id=range(48), timestamp_s=np.arange(48)/24, pose_present=False)).to_parquet(features)
    window = studio.open_annotation_studio(video_path=movie, parquet_path=features, annotation_json_path=ann)
    try:
        window.generate_movement_encoding.setChecked(False)
        pending = json.loads((tmp_path / "predictions.json").read_text())["suggestions"][0]
        assert pending["review_status"] == "pending" and not json.loads(ann.read_text())["annotations"]
        assert window._accept_suggestion(pending)
        assert window._accept_suggestion(pending)
        assert len(window.annotations) == 1 and window.annotations[0]["activity_state"] == "idle"
        original = ann.read_bytes()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            with patch.object(QMessageBox, "critical") as error, patch.object(studio, "save_json_atomic", side_effect=OSError("full")):
                window.mark_session_complete()
                assert error.called and ann.read_bytes() == original
            assert window.annotation_state.status == "in_progress"
            assert window.save_annotations() and AnnotationState.load(ann).status == "in_progress"
            window.mark_session_complete()
            assert AnnotationState.load(ann).status == "completed"
    finally:
        window.close()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="Optional lossless FFmpeg encoder unavailable")
def testLosslessFrameRoundTrip(tmp_path):
    from app.live_capture import AtomicCameraRecorder
    generator = np.random.default_rng(42)
    images = generator.integers(0, 256, size=(6, 64, 96, 3), dtype=np.uint8)
    recorder = AtomicCameraRecorder()
    with patch.object(AtomicCameraRecorder, "camera_open", True), patch("app.live_capture.shutil.disk_usage") as disk:
        disk.return_value.free = 10_000_000_000
        recorder.start_recording(tmp_path / "capture.mp4", images[0], lossless=True)
        for frame in images[1:]:
            recorder.write(frame)
        output = recorder.finish_recording()
    cap = cv2.VideoCapture(str(output))
    try:
        for frame in images:
            ok, decoded = cap.read()
            assert ok and np.array_equal(frame, decoded)
        assert not cap.read()[0]
    finally:
        cap.release()


def testFullAssuranceCoversEveryOrdinaryTestFile():
    base = Path(__file__).resolve().parents[1]
    runner = runpy.run_path(str(base / "scripts/run_pipeline_assurance.py"))
    targets = set(runner["targets"](full=True))
    assert "tests/test_live_capture_real_video.py" not in targets
    assert {f.relative_to(base).as_posix() for f in (base/"tests").rglob("test_*.py")} <= set(runner["targets"](full=True, field=True))
