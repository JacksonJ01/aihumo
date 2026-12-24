import json

import numpy as np
import pytest

from aihumo import humoRules as rules


def fixtureSignals(kind="Curl", seconds=12):
    t = np.arange(seconds * 30 + 1) / 30
    wave = (1 - np.cos(2 * np.pi * t / 2)) / 2
    joints = {key: np.full(len(t), 160.0) for key in rules.JointTargets}
    for key in ("left_shoulder", "right_shoulder"):
        joints[key] = np.full(len(t), 25.0)
    if kind == "Squat":
        for key in ("left_knee", "right_knee"):
            joints[key] = 170 - 65 * wave
        for key in ("left_hip", "right_hip"):
            joints[key] = 170 - 45 * wave
    else:
        for key in ("left_elbow", "right_elbow"):
            joints[key] = 165 - 70 * wave
        if kind == "Extension":
            for key in ("left_shoulder", "right_shoulder"):
                joints[key] = np.full(len(t), 130.0)
    quality = {key: np.ones(len(t)) for key in joints}
    return t, joints, quality, np.zeros(len(t)), np.ones(len(t))


@pytest.mark.parametrize("kind", ["Curl", "Extension", "Squat"])
def testRulesRecognizeKnownSyntheticCycles(kind):
    t, joints, quality, tilt, stance = fixtureSignals(kind)
    label, evidence = rules.evaluateWindow(t[:91], {k: v[:91] for k, v in joints.items()},
        {k: v[:91] for k, v in quality.items()}, tilt[:91], stance[:91])
    assert label == kind and evidence[kind]["passed"]


def testMissingAndGapsAbstain():
    t, joints, quality, tilt, stance = fixtureSignals()
    quality = {k: np.zeros(len(t)) for k in quality}
    assert rules.evaluateWindow(t, joints, quality, tilt, stance)[0] is None
    assert rules.sampleTrace([0, .1, .5, .6], np.ones((4, 2)), np.ones((4, 2))) is None
    assert rules.sampleTrace([0, .1, .1, .2], np.ones((4, 2)), np.ones((4, 2))) is None


def testCalculusAndBoundedComparison():
    t, joints, quality, *_ = fixtureSignals()
    trace = rules.sampleTrace(t, joints["left_elbow"][:, None], quality["left_elbow"][:, None])
    assert trace["velocity"].shape == (31, 1)
    assert trace["acceleration"].shape == (30, 1)
    assert trace["travel"][0] > trace["ranges"][0]
    assert abs(trace["signed"][0]) < 1e-7
    assert rules.compareCycles([1, 2, 1], [1, 2, 1]) == 0
    with pytest.raises(ValueError):
        rules.compareCycles([1], [1, 2])


def testReviewOnlyTimelineAndFrameBounds(monkeypatch, tmp_path):
    t, joints, quality, tilt, stance = fixtureSignals()
    f = np.arange(len(t))
    monkeypatch.setattr(rules, "readObservations", lambda *args: (t, f, joints, quality, tilt, stance, np.ones(len(t), bool), "test"))
    dest = tmp_path / "proposals.json"
    rules.analyze("unused", 1280, 720, dest, "activity_state,set,rep,phase,form")
    document = json.loads(dest.read_text())
    rows = document["suggestions"]
    assert any(r["annotation_layer"] == "rep" for r in rows)
    assert any(r["annotation_layer"] == "phase" for r in rows)
    assert all(r["review_status"] == "pending" and r["confidence"] is None for r in rows)
    assert all(0 <= r["start_frame"] < r["end_frame"] <= f[-1] for r in rows)
    assert len({r["suggestion_id"] for r in rows}) == len(rows)


def testFormAndExerciseSelections(monkeypatch, tmp_path):
    t, joints, quality, tilt, stance = fixtureSignals("Squat")
    monkeypatch.setattr(rules, "readObservations", lambda *args: (
        t, np.arange(len(t)), joints, quality, tilt, stance, np.ones(len(t), bool), "test"))

    def analyze(options):
        dest = tmp_path / "proposals.json"
        rules.analyze("unused", 1280, 720, dest, options)
        return json.loads(dest.read_text())["suggestions"]

    assert not analyze("form")
    joints["right_knee"] -= 32
    flags = analyze("form")
    assert len(flags) == 4 and all(r["annotation_layer"] == "form_interval" for r in flags)
    rows = analyze("set,rep,phase")
    assert {r["annotation_layer"] for r in rows} == {"set", "rep", "phase"}
    assert all("exercise_hint" not in r for r in rows)
    assert next(r for r in rows if r["annotation_layer"] == "set")["suggested_label"] == "Set"
    assert analyze("exercise")[0]["exercise_hint"] == "Squat"
    quality["right_knee"][:] = 0
    assert not analyze("form")
