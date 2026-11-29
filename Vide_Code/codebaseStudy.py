"""Modular codebase indexing primitives for Vide Code.

The scanner is deliberately AST-based: it records what is present without
executing the learner's project.  UI, lesson generation, and test execution
can consume the resulting snapshot independently.
"""
from __future__ import annotations

import ast
import json
import sqlite3
import hashlib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable


@dataclass
class FileStudy:
    path: str
    lines: int = 0
    functions: int = 0
    classes: int = 0
    loops: int = 0
    conditionals: int = 0
    imports: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    symbols: list["SymbolStudy"] = field(default_factory=list)
    syntax: list["SyntaxStudy"] = field(default_factory=list)
    inventory: dict[str, object] = field(default_factory=dict)


@dataclass
class SymbolStudy:
    name: str
    kind: str
    qualified_name: str
    line_start: int
    line_end: int
    scope: str = "module"
    parent: str = ""
    docstring: str = ""
    signature: str = ""
    return_annotation: str = ""
    bases: list[str] = field(default_factory=list)
    decorators: list[str] = field(default_factory=list)
    inventory: dict[str, object] = field(default_factory=dict)


@dataclass
class SyntaxStudy:
    node_type: str
    line: int
    column: int
    scope: str = "module"
    depth: int = 0
    detail: str = ""


def _contained_inventory(node: ast.AST) -> dict[str, object]:
    """Build a recursive, non-executing inventory for one AST region."""
    counts = {
        "functions": 0, "classes": 0, "loops": 0, "conditionals": 0,
        "try_blocks": 0, "with_blocks": 0, "calls": 0, "assignments": 0,
        "data_structures": {"lists": 0, "dictionaries": 0, "tuples": 0, "sets": 0, "comprehensions": 0},
        "literal_types": {"strings": 0, "integers": 0, "floats": 0, "booleans": 0, "none": 0, "bytes": 0},
        "variables": [], "calls_seen": [], "nested_symbols": [], "structure_details": [],
    }
    parent_map = {
        child: parent
        for parent in ast.walk(node)
        for child in ast.iter_child_nodes(parent)
    }
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        arguments = (*getattr(node.args, "posonlyargs", ()), *node.args.args, *node.args.kwonlyargs)
        counts["variables"].extend(argument.arg for argument in arguments)
        if node.args.vararg:
            counts["variables"].append(node.args.vararg.arg)
        if node.args.kwarg:
            counts["variables"].append(node.args.kwarg.arg)
    for child in ast.walk(node):
        if child is node:
            continue
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            counts["functions"] += 1
            counts["nested_symbols"].append({"kind": "function", "name": child.name, "line": child.lineno})
        elif isinstance(child, ast.ClassDef):
            counts["classes"] += 1
            counts["nested_symbols"].append({"kind": "class", "name": child.name, "line": child.lineno})
        elif isinstance(child, (ast.For, ast.AsyncFor, ast.While)):
            counts["loops"] += 1
        elif isinstance(child, ast.If) or isinstance(child, ast.Match):
            counts["conditionals"] += 1
        elif isinstance(child, ast.Try):
            counts["try_blocks"] += 1
        elif isinstance(child, (ast.With, ast.AsyncWith)):
            counts["with_blocks"] += 1
        elif isinstance(child, ast.Call):
            counts["calls"] += 1
            if hasattr(ast, "unparse"):
                counts["calls_seen"].append(ast.unparse(child.func))
        elif isinstance(child, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
            counts["assignments"] += 1
            targets = getattr(child, "targets", [getattr(child, "target", None)])
            for target in targets:
                if isinstance(target, ast.Name):
                    counts["variables"].append(target.id)
        elif isinstance(child, ast.List):
            counts["data_structures"]["lists"] += 1
            counts["structure_details"].append({"kind": "list", "line": child.lineno, "elements": len(child.elts)})
        elif isinstance(child, ast.Dict):
            counts["data_structures"]["dictionaries"] += 1
            counts["structure_details"].append({"kind": "dictionary", "line": child.lineno, "entries": len(child.keys)})
        elif isinstance(child, ast.Tuple):
            counts["data_structures"]["tuples"] += 1
        elif isinstance(child, ast.Set):
            counts["data_structures"]["sets"] += 1
        elif isinstance(child, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            counts["data_structures"]["comprehensions"] += 1
        elif isinstance(child, ast.Constant):
            if isinstance(parent_map.get(child), ast.Dict) and child in parent_map[child].keys:
                continue
            value = child.value
            if isinstance(value, bool): counts["literal_types"]["booleans"] += 1
            elif value is None: counts["literal_types"]["none"] += 1
            elif isinstance(value, str): counts["literal_types"]["strings"] += 1
            elif isinstance(value, bytes): counts["literal_types"]["bytes"] += 1
            elif isinstance(value, int): counts["literal_types"]["integers"] += 1
            elif isinstance(value, float): counts["literal_types"]["floats"] += 1
    counts["variables"] = sorted(set(counts["variables"]))
    counts["calls_seen"] = sorted(set(counts["calls_seen"]))
    return counts


@dataclass
class CodebaseStudy:
    root: str
    files: list[FileStudy] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    gaps: list[str] = field(default_factory=list)
    scan_id: str = ""

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    def search(self, query: str, *, kind: str | None = None) -> list[dict[str, object]]:
        """Search indexed files, symbols, and syntax without executing code."""
        needle = query.casefold().strip()
        results: list[dict[str, object]] = []
        for file in self.files:
            if needle in file.path.casefold() and (kind is None or kind == "file"):
                results.append({"kind": "file", "path": file.path, "line": 1, "name": file.path})
            for symbol in file.symbols:
                if needle in symbol.name.casefold() or needle in symbol.qualified_name.casefold():
                    if kind is None or kind == symbol.kind:
                        results.append({"kind": symbol.kind, "path": file.path, "line": symbol.line_start, "name": symbol.qualified_name})
            for node in file.syntax:
                if needle in node.node_type.casefold() or needle in node.detail.casefold():
                    if kind is None or kind == "syntax":
                        results.append({"kind": "syntax", "path": file.path, "line": node.line, "name": node.node_type, "detail": node.detail})
        return results


class _InventoryVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.functions = 0
        self.classes = 0
        self.loops = 0
        self.conditionals = 0
        self.imports: list[str] = []
        self.symbols: list[SymbolStudy] = []
        self.syntax: list[SyntaxStudy] = []
        self.scope: list[str] = []
        self.depth = 0

    def visit(self, node: ast.AST):
        if hasattr(node, "lineno"):
            self.syntax.append(SyntaxStudy(type(node).__name__, node.lineno, getattr(node, "col_offset", 0), ".".join(self.scope) or "module", self.depth))
        self.depth += 1
        result = super().visit(node)
        self.depth -= 1
        return result

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.functions += 1
        parent = ".".join(self.scope)
        signature = ast.unparse(node.args) if hasattr(ast, "unparse") else ""
        return_annotation = ast.unparse(node.returns) if getattr(node, "returns", None) is not None and hasattr(ast, "unparse") else ""
        self.symbols.append(SymbolStudy(node.name, "method" if self.scope and self.symbols and self.symbols[-1].kind == "class" else "function", ".".join((*self.scope, node.name)), node.lineno, getattr(node, "end_lineno", node.lineno), ".".join(self.scope) or "module", parent, ast.get_docstring(node) or "", signature, return_annotation, [], [ast.unparse(d) for d in node.decorator_list] if hasattr(ast, "unparse") else [], _contained_inventory(node)))
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.classes += 1
        bases = [ast.unparse(base) for base in node.bases] if hasattr(ast, "unparse") else []
        self.symbols.append(SymbolStudy(node.name, "class", ".".join((*self.scope, node.name)), node.lineno, getattr(node, "end_lineno", node.lineno), ".".join(self.scope) or "module", ".".join(self.scope), ast.get_docstring(node) or "", "", "", bases, [ast.unparse(d) for d in node.decorator_list] if hasattr(ast, "unparse") else [], _contained_inventory(node)))
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_For(self, node: ast.For) -> None:
        self.loops += 1
        self.generic_visit(node)

    visit_AsyncFor = visit_For

    def visit_While(self, node: ast.While) -> None:
        self.loops += 1
        self.generic_visit(node)

    def visit_If(self, node: ast.If) -> None:
        self.conditionals += 1
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        self.imports.extend(alias.name for alias in node.names)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        self.imports.append((node.module or ".") + ".*")

    def generic_visit(self, node: ast.AST) -> None:
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = getattr(node, "targets", [getattr(node, "target", None)])
            for target in targets:
                if isinstance(target, ast.Name):
                    self.symbols.append(SymbolStudy(target.id, "variable", ".".join((*self.scope, target.id)), getattr(node, "lineno", 0), getattr(node, "end_lineno", getattr(node, "lineno", 0)), ".".join(self.scope) or "module", ".".join(self.scope), inventory={"assigned_in": ".".join(self.scope) or "module"}))
        super().generic_visit(node)


def scan_python_codebase(root: str | Path, *, ignored: tuple[str, ...] = (".git", ".venv", "node_modules"), include_files: Iterable[str | Path] | None = None) -> CodebaseStudy:
    """Scan every Python file under *root* without importing or running it."""
    base = Path(root).expanduser().resolve()
    study = CodebaseStudy(str(base))
    if not base.is_dir():
        raise NotADirectoryError(base)
    selected = None if include_files is None else {Path(item).as_posix().lstrip("./") for item in include_files}
    candidates = base.rglob("*.py") if selected is None else (base / item for item in selected)
    for path in sorted(candidates):
        if not path.is_file() or path.suffix.casefold() != ".py":
            continue
        if any(part in ignored for part in path.parts):
            continue
        relative = path.relative_to(base).as_posix()
        record = FileStudy(relative, lines=len(path.read_text(encoding="utf-8", errors="replace").splitlines()))
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=relative)
            visitor = _InventoryVisitor(); visitor.visit(tree)
            record.functions = visitor.functions
            record.classes = visitor.classes
            record.loops = visitor.loops
            record.conditionals = visitor.conditionals
            record.imports = sorted(set(visitor.imports))
            record.symbols = visitor.symbols
            record.syntax = visitor.syntax
            record.inventory = _contained_inventory(tree)
        except (OSError, SyntaxError, UnicodeError) as exc:
            record.errors.append(str(exc))
        study.files.append(record)

    study.counts = {
        "files": len(study.files),
        "lines": sum(item.lines for item in study.files),
        "functions": sum(item.functions for item in study.files),
        "classes": sum(item.classes for item in study.files),
        "loops": sum(item.loops for item in study.files),
        "conditionals": sum(item.conditionals for item in study.files),
        "syntax_errors": sum(bool(item.errors) for item in study.files),
        "symbols": sum(len(item.symbols) for item in study.files),
        "syntax_nodes": sum(len(item.syntax) for item in study.files),
    }
    digest = hashlib.sha256(study.to_json().encode("utf-8")).hexdigest()
    study.scan_id = digest[:16]
    if study.counts["syntax_errors"]:
        study.gaps.append("syntax-error-review")
    if not any(item.imports for item in study.files):
        study.gaps.append("module-boundaries-and-imports")
    if not any(item.functions for item in study.files):
        study.gaps.append("functions-and-reuse")
    return study


def load_codebase_manifest(path: str | Path) -> list[str]:
    """Load a user-authored file allowlist from JSON.

    Accepted shapes are {"files": ["app/main.py"]} and a plain JSON list.
    Paths are treated as project-relative and imports are never expanded.
    """
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    values = document.get("files", []) if isinstance(document, dict) else document
    if not isinstance(values, list) or not all(isinstance(item, str) for item in values):
        raise ValueError("Codebase manifest must contain a JSON list or a files list of relative paths.")
    return [Path(item).as_posix().lstrip("./") for item in values if item.strip()]


class StudyStore:
    """SQLite persistence for project scans and queryable index rows."""

    def __init__(self, path: str | Path):
        self.path = str(Path(path))
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS scans (scan_id TEXT PRIMARY KEY, root TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS symbols (scan_id TEXT, path TEXT, name TEXT, kind TEXT, qualified_name TEXT, line INTEGER, line_end INTEGER, scope TEXT, docstring TEXT, metadata TEXT);
                CREATE TABLE IF NOT EXISTS syntax_nodes (scan_id TEXT, path TEXT, node_type TEXT, line INTEGER, column_number INTEGER, scope TEXT, depth INTEGER, detail TEXT);
                CREATE INDEX IF NOT EXISTS idx_symbols_name ON symbols(name);
                CREATE INDEX IF NOT EXISTS idx_symbols_kind ON symbols(kind);
                CREATE INDEX IF NOT EXISTS idx_syntax_type ON syntax_nodes(node_type);
            """)

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def save(self, study: CodebaseStudy) -> None:
        payload = study.to_json()
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO scans(scan_id, root, payload) VALUES (?, ?, ?)", (study.scan_id, study.root, payload))
            db.execute("DELETE FROM symbols WHERE scan_id = ?", (study.scan_id,))
            db.execute("DELETE FROM syntax_nodes WHERE scan_id = ?", (study.scan_id,))
            for file in study.files:
                for symbol in file.symbols:
                    db.execute("INSERT INTO symbols VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (study.scan_id, file.path, symbol.name, symbol.kind, symbol.qualified_name, symbol.line_start, symbol.line_end, symbol.scope, symbol.docstring, json.dumps(asdict(symbol))))
                for node in file.syntax:
                    db.execute("INSERT INTO syntax_nodes VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (study.scan_id, file.path, node.node_type, node.line, node.column, node.scope, node.depth, node.detail))

    def search(self, scan_id: str, query: str, *, kind: str | None = None) -> list[dict[str, object]]:
        pattern = f"%{query}%"
        with self.connect() as db:
            if kind:
                rows = db.execute("SELECT path, name, kind, line, line_end, scope FROM symbols WHERE scan_id = ? AND kind = ? AND (name LIKE ? OR qualified_name LIKE ?) ORDER BY path, line", (scan_id, kind, pattern, pattern)).fetchall()
            else:
                rows = db.execute("SELECT path, name, kind, line, line_end, scope FROM symbols WHERE scan_id = ? AND (name LIKE ? OR qualified_name LIKE ?) ORDER BY path, line", (scan_id, pattern, pattern)).fetchall()
        return [dict(zip(("path", "name", "kind", "line", "line_end", "scope"), row)) for row in rows]
