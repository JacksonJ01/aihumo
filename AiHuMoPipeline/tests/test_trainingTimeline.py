import json
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from aihumo.alignment import frame_at, process_session, save_session
from aihumo.trainingTimeline import exportTrainingTimeline


def writeCamera(root, name, fps, duration, start):
    videoDir = root / name / "video"
    featuresDir = root / name / "parquet"
    for directory in (videoDir, featuresDir):
        directory.mkdir(parents=True)
    video = videoDir / f"{name}_skeleton.mp4"
    features = featuresDir / f"{name}_features.parquet"
    frameIds = np.arange(round(fps * duration) + 1)
    seconds = frameIds / fps
    physicalTime = seconds + start
    angles = np.full(len(seconds), 165.0)
    for center, width, size in ((1.37, .24, 27), (3.16, .58, 107), (6.28, .34, 74), (8.19, .22, 54)):
        angles -= size * np.exp(-((physicalTime - center) / width) ** 2)
    angles = angles * (1 if fps == 60 else .92) + (0 if fps == 60 else 11)
    pq.write_table(pa.table({"frame_id": frameIds, "timeElapsedS": seconds, "angle_3d_left_elbow": angles}), features)
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), fps, (40, 32))
    assert writer.isOpened()
    try:
        for frameId in frameIds:
            writer.write(np.full((32, 40, 3), frameId % 180, dtype=np.uint8))
    finally:
        writer.release()
    return video, features


@pytest.fixture
def mixedSession(tmp_path):
    slowVideo, slow = writeCamera(tmp_path, "slow", 15, 12, -2)
    fastVideo, fast = writeCamera(tmp_path, "fast", 60, 9, 0)
    alignment = tmp_path / "alignment.json"
    recordings, maps, start, end = process_session([slow, fast])
    save_session(alignment, recordings, maps, start, end)
    return alignment, recordings, maps, [slowVideo, fastVideo, slow, fast]


def test_nativeMixedRateFramesReachTrainingExport(mixedSession, tmp_path):
    alignment, recordings, maps, sources = mixedSession
    assert not any(mapping.needs_review for mapping in maps)
    assert maps[0].offset == pytest.approx(-2, abs=1/15)
    assert maps[1].offset == 0
    assert frame_at(recordings[0], maps[0], 4.2, 0, 180) == 93
    assert frame_at(recordings[1], maps[1], 4.2, 0, 540) == 252
    before = [source.read_bytes() for source in sources]
    output = tmp_path / "mixed.parquet"
    sourceRoot = Path(__file__).resolve().parents[1] / "src"
    result = subprocess.run([sys.executable, "-m", "aihumo.trainingTimeline", str(alignment),
                             str(output), "--sessionId", "sameWorkout"], cwd=sourceRoot,
                            capture_output=True, text=True, timeout=30, check=True)
    assert str(output) in result.stdout
    table = pq.read_table(output)
    for cameraId, fps, first, last in ((0,15,30,165),(1,60,0,540)):
        group = table.filter(pa.compute.equal(table["cameraId"], cameraId))
        ids = np.arange(first,last+1)
        np.testing.assert_array_equal(group["sourceFrameId"].to_numpy(), ids)
        np.testing.assert_allclose(group["sourceSeconds"].to_numpy(), ids/fps)
        np.testing.assert_allclose(group["sessionSeconds"].to_numpy(), (ids-first)/fps, atol=1e-10)
    metadata = json.loads(table.schema.metadata[b"aiHuMoTrainingTimeline"])
    assert metadata["sessionId"] == "sameWorkout"
    assert [entry["nativeFpsEstimate"] for entry in metadata["cameras"]] == [15,60]
    assert [source.read_bytes() for source in sources] == before
    with pytest.raises(FileExistsError):
        exportTrainingTimeline(alignment, output, "sameWorkout")


def test_ambiguousAlignmentRequiresManualReview(mixedSession, tmp_path):
    alignment = mixedSession[0]
    saved = json.loads(alignment.read_text())
    saved["cameras"][0]["needsReview"] = True
    alignment.write_text(json.dumps(saved))
    output = tmp_path / "reviewed.parquet"
    with pytest.raises(ValueError, match="Review ambiguous sync"):
        exportTrainingTimeline(alignment, output, "sameWorkout")
    assert not output.exists()
    exportTrainingTimeline(alignment, output, "sameWorkout", reviewed=True)
    assert json.loads(pq.read_schema(output).metadata[b"aiHuMoTrainingTimeline"])["ambiguousAlignmentReviewed"]


def test_duplicateSourceTimesAreRejected(tmp_path):
    from aihumo.alignment import load_recording

    video, features = writeCamera(tmp_path, "duplicate", 15, 3, 0)
    table = pq.read_table(features)
    times = table["timeElapsedS"].to_numpy().copy()
    times[4] = times[3]
    table = table.set_column(table.schema.get_field_index("timeElapsedS"), "timeElapsedS", pa.array(times))
    pq.write_table(table, features)
    with pytest.raises(ValueError, match="increasing source time"):
        load_recording(features, video)


def test_desktopExportsCurrentTimeline(mixedSession, tmp_path, monkeypatch, qt_app):
    from app.mode2_alignment import SessionAlignmentWindow, QInputDialog, QFileDialog, QMessageBox
    from aihumo.alignment import common_window

    _, recordings, maps, _ = mixedSession
    viewer = SessionAlignmentWindow(None, tmp_path)
    viewer.recordings, viewer.maps = recordings, maps
    viewer.review_window = common_window(recordings, maps)
    output = tmp_path / "desktopTimeline.parquet"
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("sharedSession", True))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (str(output), ""))
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: None)
    def runJob(message, work, done, *args):
        done(work(*args))
    monkeypatch.setattr(viewer, "_run_job", runJob)
    try:
        viewer._refresh_controls()
        assert viewer.timeline_button.isEnabled()
        viewer.timeline_button.click()
        metadata = json.loads(pq.read_schema(output).metadata[b"aiHuMoTrainingTimeline"])
        assert metadata["sessionId"] == "sharedSession"
        assert len(metadata["cameras"]) == 2
    finally:
        viewer.executor.shutdown(wait=True)
        viewer.close()
