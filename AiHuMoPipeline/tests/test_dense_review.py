from pathlib import Path
import hashlib
import json
import joblib
import numpy as np

def testLocalModel():
    from aihumo import denseReview as review
    model = review.out / "denseModel.joblib"
    if not model.is_file():
        import pytest
        pytest.skip("Private dense model unavailable. See assets/denseReview/README.md.")
    assert hashlib.sha256(model.read_bytes()).hexdigest() == review.ModelDigest
    bundle = joblib.load(model)
    assert bundle["schema"] == json.loads((review.out / "schema.json").read_text())
    assert bundle["names"] == review.names
    assert len(bundle["fill"]) == bundle["forest"].n_features_in_ == 11785
    labels,votes = review.estimate(bundle,np.array([bundle["fill"]]))
    assert 0 <= labels[0] < len(review.names)
    assert 0 <= votes[0] <= 1

def testDesktopWorkerPath():
    pipeline = Path(__file__).resolve().parents[1]
    worker = pipeline / "scripts/analyzeMovement.py"
    studio = (pipeline / "app/mode1_annotation.py").read_text(encoding="utf8")
    assert worker.is_file() and "scripts/analyzeMovement.py" in studio
    for text in (studio,worker.read_text(),(pipeline/"src/aihumo/denseReview.py").read_text()):
        assert "AiHuMoPoseReview" not in text
        assert "aihmTestDependencies" not in text
