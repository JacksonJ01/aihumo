"""Run the tests tied to the AIHuMo Pipeline Rulebook.

The default run executes every unique evidence node named by a mandatory rule.
Use --full to add the broader pipeline regression files from the assurance
contract. This script intentionally delegates execution to pytest so its output
and exit status work in a terminal or continuous-integration job.
"""
from __future__ import annotations

import argparse
import ast
from collections import OrderedDict
import json
import os
from pathlib import Path
import subprocess
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = PROJECT_ROOT / "configs" / "pipeline_rulebook.json"
ISOLATED_CHUNK_FILES = {"tests/test_desktop_recovery.py": 6}


def _unique(items):
    return list(dict.fromkeys(items))


def targets(*, full: bool, field: bool = False) -> list[str]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    evidence = _unique(
        node
        for rule in contract["rules"]
        for node in rule["evidence"]
    )
    contract_test = "tests/test_pipeline_rulebook.py"
    if not full and not field:
        return [contract_test, *evidence]
    suites = [suite["path"] for suite in contract["supplemental_suites"]]
    fieldPaths = {suite["path"] for suite in contract.get("field_suites", [])}
    # A contract can lag new tests. Include every ordinary suite even when
    # the rulebook only names a single case from it.
    suites.extend(path.relative_to(PROJECT_ROOT).as_posix()
                  for path in sorted((PROJECT_ROOT / "tests").rglob("test*.py"))
                  if path.relative_to(PROJECT_ROOT).as_posix() not in fieldPaths)
    suite_paths = set(suites)
    uncovered_evidence = [node for node in evidence if node.split("::", 1)[0] not in suite_paths]
    selected = [contract_test, *suites, *uncovered_evidence]
    if field:
        selected.extend(suite["path"] for suite in contract.get("field_suites", []))
    return _unique(selected)


def shards(selected: list[str]) -> list[list[str]]:
    """Group targets by file so Qt teardown in one area cannot mask another.

    Passing a whole test file supersedes individual nodes from that file. Each
    resulting group runs in a fresh interpreter, which also prevents global Qt,
    OpenCV, and Matplotlib state from leaking between pipeline areas.
    """
    whole_files = {target for target in selected if "::" not in target}
    grouped: OrderedDict[str, list[str]] = OrderedDict()
    isolated: OrderedDict[str, list[str]] = OrderedDict()
    for target in selected:
        path = target.split("::", 1)[0]
        if path in ISOLATED_CHUNK_FILES:
            if target == path:
                tree = ast.parse((PROJECT_ROOT / path).read_text(encoding="utf-8"), filename=path)
                isolated[path] = [
                    f"{path}::{node.name}" for node in tree.body
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and node.name.startswith("test_")
                ]
            else:
                isolated.setdefault(path, []).append(target)
            continue
        if path in whole_files:
            grouped[path] = [path]
        else:
            grouped.setdefault(path, []).append(target)
    result = list(grouped.values())
    for path, nodes in isolated.items():
        size = ISOLATED_CHUNK_FILES[path]
        result.extend(nodes[index:index + size] for index in range(0, len(nodes), size))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AIHuMo pipeline rulebook assurance tests.")
    parser.add_argument("--full", action="store_true", help="Add broader beyond-rulebook regression suites.")
    parser.add_argument(
        "--field", action="store_true",
        help="Run full assurance plus configured real-video field validation.",
    )
    parser.add_argument("--list", action="store_true", help="Print selected pytest targets without running them.")
    args, pytest_args = parser.parse_known_args()
    selected = targets(full=args.full or args.field, field=args.field)
    if args.list:
        print("\n".join(selected))
        return 0
    groups = shards(selected)
    child_environment = os.environ.copy()
    if args.field:
        child_environment["AIHUMO_RUN_LIVE_VIDEO_QA"] = "1"
    for index, group in enumerate(groups, start=1):
        print(f"\n[AIHuMo assurance {index}/{len(groups)}] {group[0].split('::', 1)[0]}", flush=True)
        command = [sys.executable, "-m", "pytest", *group, *pytest_args]
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        result = subprocess.run(
            command, cwd=PROJECT_ROOT, check=False, creationflags=creationflags,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            env=child_environment,
        )
        if result.stdout:
            print(result.stdout, end="" if result.stdout.endswith("\n") else "\n")
        if result.returncode != 0:
            print(f"Assurance stopped: shard exited with code {result.returncode}.", file=sys.stderr)
            return result.returncode
    print(f"\nAIHuMo assurance passed all {len(groups)} isolated test shards.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

