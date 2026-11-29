from __future__ import annotations

import ast
import json
import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = PROJECT_ROOT / "configs" / "pipeline_rulebook.json"
RULEBOOK_PATH = PROJECT_ROOT / "docs" / "AIHUMO_PIPELINE_RULEBOOK.md"
NODE_PATTERN = re.compile(r"^(tests/[^:]+\.py)::(test_[A-Za-z0-9_]+)$")


def _contract() -> dict:
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


def _test_functions(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        node.name for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")
    }


def test_rulebook_contract_is_complete_and_documented():
    contract = _contract()
    rules = contract["rules"]
    document = RULEBOOK_PATH.read_text(encoding="utf-8")

    assert contract["schema_version"] == "1.0"
    assert len(rules) >= 20
    ids = [rule["id"] for rule in rules]
    assert len(ids) == len(set(ids))
    assert ids == [f"PIPE-{index:03d}" for index in range(1, len(ids) + 1)]

    for rule in rules:
        assert rule["severity"] in {"critical", "high", "moderate"}
        assert rule["title"].strip()
        assert rule["statement"].strip()
        assert rule["operator_action"].strip()
        assert len(rule["evidence"]) >= (2 if rule["severity"] == "critical" else 1)
        assert f"### {rule['id']} — {rule['title']}" in document


def test_every_rule_evidence_node_exists():
    missing = []
    for rule in _contract()["rules"]:
        for node_id in rule["evidence"]:
            match = NODE_PATTERN.fullmatch(node_id)
            if match is None:
                missing.append(f"{rule['id']}: invalid node id {node_id}")
                continue
            relative_path, function_name = match.groups()
            path = PROJECT_ROOT / relative_path
            if not path.is_file():
                missing.append(f"{rule['id']}: missing file {relative_path}")
            elif function_name not in _test_functions(path):
                missing.append(f"{rule['id']}: missing test {node_id}")
    assert not missing, "\n".join(missing)


def test_supplemental_assurance_spans_the_complete_pipeline():
    suites = _contract()["supplemental_suites"]
    areas = {suite["area"] for suite in suites}
    required_areas = {
        "feature mathematics", "geometry", "pose inspection", "annotation validation",
        "repetition analysis", "tracking quality", "recovery and resources",
        "resource estimation", "batch recovery", "output integrity", "alignment",
        "timeline and viewer", "live capture", "trim operations", "dataset integrity",
        "split integrity", "movement intelligence", "desktop integration",
    }
    assert required_areas <= areas
    assert len(areas) == len(suites)
    for suite in suites:
        path = PROJECT_ROOT / suite["path"]
        assert path.is_file(), suite
        assert suite["reason"].strip()

    field_suites = _contract()["field_suites"]
    assert {suite["area"] for suite in field_suites} == {"real-video live capture and Mode 0"}
    for suite in field_suites:
        assert (PROJECT_ROOT / suite["path"]).is_file(), suite
        assert suite["requirement"].strip()
        assert suite["reason"].strip()


def test_rulebook_contains_commands_and_operator_checklist():
    document = RULEBOOK_PATH.read_text(encoding="utf-8")
    assert "scripts\\run_pipeline_assurance.py --full" in document
    assert "scripts\\run_pipeline_assurance.py --field" in document
    assert "## Completion checklist" in document
    assert document.count("- [ ]") >= 10

