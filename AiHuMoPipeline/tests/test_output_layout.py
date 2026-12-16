from pathlib import Path

from app.output_layout import (
    MODE_FOLDERS,
    legacy_mode_output_root,
    mode_output_root,
    mode_output_candidates,
    participant_folder_name,
    participant_output_ancestor,
    participant_output_root,
    next_artifact_path,
    next_session_id,
    next_video_id,
    retainCompletedOutput,
    session_output_dir,
)


def test_each_mode_has_a_stable_processed_branch(tmp_path):
    for mode, folder in MODE_FOLDERS.items():
        assert mode_output_root(tmp_path, mode) == tmp_path / folder
        assert mode_output_root(tmp_path / folder, mode) == tmp_path / folder


def test_switching_modes_replaces_a_mode_branch_instead_of_nesting_it(tmp_path):
    assert mode_output_root(tmp_path / "Mode0A", "1B") == tmp_path / "Mode1" / "B"
    assert mode_output_root(tmp_path / "Mode0" / "A", "1B") == tmp_path / "Mode1" / "B"


def test_legacy_branches_remain_discoverable(tmp_path):
    assert legacy_mode_output_root(tmp_path, "1A") == tmp_path / "Mode1A"
    assert legacy_mode_output_root(tmp_path / "Mode1" / "A", "1A") == tmp_path / "Mode1A"
    assert mode_output_candidates(tmp_path, "1A") == (
        tmp_path / "Mode1" / "A", tmp_path / "Mode1A"
    )


def test_session_and_video_ids_increment_past_existing_gaps(tmp_path):
    mode = tmp_path / "Mode0" / "A"
    (mode / "S0001").mkdir(parents=True)
    (mode / "S0007").mkdir()
    (mode / "not-a-session").mkdir()
    assert next_session_id(mode) == "S0008"
    assert session_output_dir(tmp_path, "0A") == mode / "S0008"

    session = mode / "S0007"
    (session / "V0001").mkdir()
    (session / "V0012").mkdir()
    assert next_video_id(session) == "V0013"


def test_artifacts_increment_without_overwriting_existing_files(tmp_path):
    directory = tmp_path / "Mode1A" / "S0001" / "V0001" / "annotations"
    directory.mkdir(parents=True)
    (directory / "V0001_annotations_0001.json").write_text("{}", encoding="utf-8")
    (directory / "V0001_annotations_0004.json").write_text("{}", encoding="utf-8")
    expected = directory / "V0001_annotations_0005.json"
    assert next_artifact_path(directory, "V0001_annotations", ".json") == expected
    assert not expected.exists()


def test_participant_roots_are_safe_and_do_not_nest_mode_branches(tmp_path):
    expected = tmp_path / "Mode0" / "A" / "Sir_Jax"
    assert participant_folder_name(" Sir Jax ") == "Sir_Jax"
    assert participant_output_root(tmp_path, "0A", "Sir Jax") == expected
    assert participant_output_root(tmp_path / "Mode0" / "A", "0A", "Sir Jax") == expected
    assert participant_output_root(expected, "0A", "Alex") == tmp_path / "Mode0" / "A" / "Alex"


def test_participant_ancestor_and_session_allocation_are_scoped_per_person(tmp_path):
    participant = tmp_path / "Mode1" / "A" / "SirJax"
    artifact = participant / "S0002" / "V0001" / "annotations" / "record.json"
    assert participant_output_ancestor(artifact, "1A") == participant
    legacy_artifact = tmp_path / "Mode1" / "A" / "S0002" / "V0001" / "annotations" / "record.json"
    assert participant_output_ancestor(legacy_artifact, "1A") is None
    (participant / "S0003").mkdir(parents=True)
    assert session_output_dir(tmp_path, "1A", "SirJax") == participant / "S0004"


def test_completed_mode_zero_output_is_retained_without_mode_one_copy(tmp_path):
    output = tmp_path / "Mode0" / "A" / "SirJax" / "S0001" / "V0001"
    artifact = output / "parquet" / "V0001_features.parquet"
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b"features")

    assert retainCompletedOutput(output) == output
    assert artifact.read_bytes() == b"features"
    assert not (tmp_path / "Mode1").exists()


def test_completed_mode_zero_batch_output_is_retained(tmp_path):
    output = tmp_path / "Mode0" / "B" / "SirJax" / "S0002" / "V0003"
    output.mkdir(parents=True)
    assert retainCompletedOutput(output) == output
