"""Generate reconstruction prompts and persist learner attempts.

This module intentionally generates a behavioral contract, not a solution.
The learner reconstructs the selected symbol in a separate response buffer.
"""
from __future__ import annotations

import json
import ast
import time
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .codebaseStudy import SymbolStudy


@dataclass
class ReconstructionTask:
    task_id: str
    project_root: str
    source_path: str
    symbol_name: str
    symbol_kind: str
    parameters: list[dict[str, str]] = field(default_factory=list)
    return_type: str = "unknown"
    requirements: list[str] = field(default_factory=list)
    input_examples: list[str] = field(default_factory=list)
    output_description: str = "the required result"
    source_snapshot: str = ""
    metadata_hint: dict[str, object] = field(default_factory=dict)
    snippet_hint: str = ""

    @property
    def prompt(self) -> str:
        parameters = ", ".join(f"{item['name']}: {item['type']}" for item in self.parameters) or "no parameters"
        requirements = " ".join(self.requirements) or "Reproduce the observable behavior of the selected symbol."
        return (
            f"Task: write a {self.symbol_kind} named {self.symbol_name} that receives {parameters}, "
            f"and outputs {self.output_description} (declared/inferred type: {self.return_type}). "
            f"{requirements}"
        )


@dataclass
class TestComparison:
    original_passed: int
    learner_passed: int
    total: int
    original_ms: float
    learner_ms: float
    learner_concept_checks: dict[str, bool] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)

    @property
    def behavior_match(self) -> bool:
        return self.original_passed == self.total and self.learner_passed == self.total


@dataclass
class ReconstructionAttempt:
    attempt_id: str
    task_id: str
    project_root: str
    source_path: str
    symbol_name: str
    started_at: str
    completed_at: str = ""
    elapsed_ms: float = 0.0
    original_source: str = ""
    response_code: str = ""
    tests_passed: int = 0
    tests_total: int = 0
    concept_checks: dict[str, bool] = field(default_factory=dict)
    feedback: list[str] = field(default_factory=list)


def _type_from_annotation(annotation) -> str:
    if annotation is None:
        return "unknown"
    try:
        import ast
        return ast.unparse(annotation)
    except (AttributeError, TypeError):
        return "unknown"


def create_reconstruction_task(study, file, symbol: SymbolStudy, source: str) -> ReconstructionTask:
    """Create a task from one indexed symbol and its recursive inventory."""
    parameters: list[dict[str, str]] = []
    signature = symbol.signature
    if signature:
        # Signature is generated from ast.arguments; preserve names while
        # remaining tolerant of positional-only, defaults, and *args syntax.
        for token in signature.replace("(", ",").replace(")", ",").split(","):
            token = token.strip().lstrip("*")
            if not token or token in {"/", "*"}:
                continue
            name, _, annotation = token.partition(":")
            name = name.split("=")[0].strip()
            if name and name != "self":
                parameters.append({"name": name, "type": annotation.strip() or "unknown"})
    inventory = symbol.inventory
    structures = inventory.get("data_structures", {})
    requirements: list[str] = []
    if inventory.get("loops", 0):
        requirements.append(f"Iterate over a value using {inventory['loops']} loop construct(s).")
    if inventory.get("conditionals", 0):
        requirements.append(f"Make decisions using {inventory['conditionals']} conditional construct(s).")
    if inventory.get("try_blocks", 0):
        requirements.append(f"Handle errors with {inventory['try_blocks']} try/except block(s).")
    for label, count in structures.items():
        if count:
            requirements.append(f"Use or produce {count} {label.rstrip('s')}(s).")
    if inventory.get("calls", 0):
        requirements.append(f"Recreate the behavior of {inventory['calls']} call(s) without copying the original implementation.")
    metadata_hint = {
        "kind": symbol.kind,
        "qualified_name": symbol.qualified_name,
        "parameters": parameters,
        "return_annotation": symbol.return_annotation or "unknown",
        "inventory": inventory,
    }
    snippet_hint = _symbol_snippet(source, symbol)
    return ReconstructionTask(
        task_id=uuid.uuid4().hex,
        project_root=study.root,
        source_path=file.path,
        symbol_name=symbol.qualified_name,
        symbol_kind=symbol.kind,
        parameters=parameters,
        return_type=symbol.return_annotation or "inferred from the original behavior",
        requirements=requirements,
        input_examples=[],
        output_description=f"the result produced by {symbol.name}",
        source_snapshot=source,
        metadata_hint=metadata_hint,
        snippet_hint=snippet_hint,
    )


def _symbol_snippet(source: str, symbol: SymbolStudy, context_lines: int = 2) -> str:
    """Return a larger contextual hint without exposing the whole file."""
    lines = source.splitlines()
    start = max(0, symbol.line_start - 1 - context_lines)
    end = min(len(lines), symbol.line_end + context_lines)
    return "\n".join(f"{index + 1:>4} | {lines[index]}" for index in range(start, end))


def _load_function(source: str, function_name: str) -> object:
    namespace = {"__builtins__": {"len": len, "range": range, "str": str, "int": int, "float": float, "bool": bool, "list": list, "dict": dict, "tuple": tuple, "set": set, "enumerate": enumerate, "sum": sum, "min": min, "max": max}}
    tree = ast.parse(source, filename="<reconstruction>")
    exec(compile(tree, "<reconstruction>", "exec"), namespace)
    function = namespace.get(function_name.split(".")[-1])
    if not callable(function):
        raise ValueError(f"Could not find callable {function_name!r}.")
    return function


def _run_cases(source: str, function_name: str, cases: list[tuple[tuple[object, ...], object]]) -> tuple[int, float, list[str]]:
    function = _load_function(source, function_name)
    passed = 0
    failures: list[str] = []
    started = time.perf_counter()
    for args, expected in cases:
        try:
            actual = function(*args)
            if actual == expected:
                passed += 1
            else:
                failures.append(f"{args!r}: expected {expected!r}, got {actual!r}")
        except Exception as exc:
            failures.append(f"{args!r}: {type(exc).__name__}: {exc}")
    return passed, (time.perf_counter() - started) * 1000, failures


def evaluate_reconstruction(task: ReconstructionTask, response_source: str, cases: list[tuple[tuple[object, ...], object]]) -> TestComparison:
    """Run identical cases against the original and learner code."""
    original_passed, original_ms, original_failures = _run_cases(task.source_snapshot, task.symbol_name, cases)
    learner_passed, learner_ms, learner_failures = _run_cases(response_source, task.symbol_name, cases)
    tree = ast.parse(response_source, filename="<learner>")
    node_types = {type(node).__name__ for node in ast.walk(tree)}
    required = task.metadata_hint.get("inventory", {})
    checks = {
        "function_defined": task.symbol_name.split(".")[-1] in {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))},
        "uses_loop_when_required": not required.get("loops", 0) or bool({"For", "AsyncFor", "While"} & node_types),
        "uses_conditionals_when_required": not required.get("conditionals", 0) or bool({"If", "Match"} & node_types),
        "uses_error_handling_when_required": not required.get("try_blocks", 0) or "Try" in node_types,
    }
    return TestComparison(original_passed, learner_passed, len(cases), original_ms, learner_ms, checks, original_failures + learner_failures)


class AttemptStore:
    """Save immutable original/response pairs for later comparison."""

    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def begin(self, task: ReconstructionTask, response_code: str = "") -> ReconstructionAttempt:
        return ReconstructionAttempt(uuid.uuid4().hex, task.task_id, task.project_root, task.source_path, task.symbol_name, datetime.now(timezone.utc).isoformat(), original_source=task.source_snapshot, response_code=response_code)

    def finish(self, attempt: ReconstructionAttempt, *, tests_passed: int, tests_total: int, response_code: str, concept_checks: dict[str, bool] | None = None, feedback: list[str] | None = None) -> Path:
        attempt.completed_at = datetime.now(timezone.utc).isoformat()
        attempt.elapsed_ms = max(attempt.elapsed_ms, 0.0)
        attempt.tests_passed = tests_passed
        attempt.tests_total = tests_total
        attempt.response_code = response_code
        attempt.concept_checks = concept_checks or {}
        attempt.feedback = feedback or []
        destination = self.root / f"{attempt.attempt_id}.json"
        destination.write_text(json.dumps(asdict(attempt), indent=2), encoding="utf-8")
        return destination
