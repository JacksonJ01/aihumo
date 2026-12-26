from pathlib import Path
import pytest
from aihumo.recordings import companions, prepareOriginal
from aihumo.storage import save_json_atomic, load_json, annotation_json_for_features
from aihumo.processing import _artifact_paths
from AiHMapps.shared.output_layout import participant_output_root, next_session_id, next_video_id


def testRecordingLibrary(tmp_path):
    save_json_atomic({"version":1}, tmp_path / "recordingLibrary.json")
    root = tmp_path / "Jax"
    for mode in ("0A","0B","1A","1B","5A"):
        assert participant_output_root(tmp_path,mode,"Jax") == root
        assert participant_output_root(root,mode,"Other") == tmp_path / "Other"
    folder = root / "S0001/V0001"
    source = tmp_path / "test.mov"
    source.write_bytes(b"test")
    ids = dict(participant_id="Jax",session_id="S0001",video_id="V0001")
    saved = prepareOriginal(source,folder,ids)
    assert next_session_id(root)=="S0002"
    assert next_video_id(folder.parent)=="V0002"
    assert saved.read_bytes()==b"test"
    with pytest.raises(ValueError):
        companions(saved)
    paths = _artifact_paths(root,"S0001","V0001")
    assert paths["features_path"] == folder / "features.parquet"
    for name in ["features.parquet","metadata.json","skeleton.mp4","landmarks.parquet"]:
        (folder / name).touch()
    for child in folder.iterdir():
        assert companions(child)==(folder/"skeleton.mp4",folder/"features.parquet",folder/"metadata.json",folder/"annotations.json")
    assert annotation_json_for_features(folder/"features.parquet")==folder/"annotations.json"
    source.write_bytes(b"changed")
    with pytest.raises(FileExistsError):
        prepareOriginal(source,folder,ids)
    assert saved.read_bytes()==b"test"
    with pytest.raises(ValueError):
        _artifact_paths(root,"../bad","V0001")


def testReviewHistory(tmp_path):
    labels = tmp_path/"annotations.json"
    save_json_atomic({"manual":1},labels)
    save_json_atomic({"manual":2},labels)
    save_json_atomic({"auto":3},tmp_path/"predictions.json")
    assert load_json(labels)=={"manual":2}
    assert load_json(tmp_path/"history/annotations0001.json")=={"manual":1}


def testMissingOriginalWithAnnotations(tmp_path):
    folder = tmp_path / "Jax" / "S0001" / "V0001"
    folder.mkdir(parents=True)
    ids = dict(participant_id="Jax", session_id="S0001", video_id="V0001")
    record = folder / "recording.json"
    labels = folder / "annotations.json"
    save_json_atomic({"original": "original.mp4", "originalName": "prior.mp4"}, record)
    save_json_atomic({"annotations": [{"start_frame": 1, "end_frame": 3}]}, labels)
    before = (record.read_bytes(), labels.read_bytes())
    other = tmp_path / "different.mp4"
    other.write_bytes(b"different recording")

    with pytest.raises(FileExistsError, match="original is missing"):
        prepareOriginal(other, folder, ids)
    assert not list(folder.glob("original.*"))
    assert (record.read_bytes(), labels.read_bytes()) == before

    newFolder = folder.with_name("V0002")
    saved = prepareOriginal(other, newFolder, dict(ids, video_id="V0002"))
    assert saved.read_bytes() == other.read_bytes()
    assert not (newFolder / "annotations.json").exists()
    assert (record.read_bytes(), labels.read_bytes()) == before
