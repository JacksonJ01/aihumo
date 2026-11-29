"""Language parser registry for Vide Code project vibes.

Python uses the standard AST. Other languages use conservative structural
adapters until a full grammar backend is installed; they still provide useful
file, symbol, structure, and syntax metadata without executing project code.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


LANGUAGE_EXTENSIONS = {
    ".py": "python", ".pyi": "python",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".ts": "typescript", ".tsx": "typescript",
    ".html": "html", ".htm": "html", ".css": "css", ".scss": "css",
    ".java": "java", ".c": "cpp", ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp", ".h": "cpp", ".hpp": "cpp",
}


@dataclass
class ParsedSymbol:
    name: str
    kind: str
    line: int
    line_end: int = 0
    detail: str = ""
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass
class ParsedFile:
    path: str
    language: str
    lines: int
    symbols: list[ParsedSymbol] = field(default_factory=list)
    structures: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def detect_language(path: str | Path) -> str | None:
    return LANGUAGE_EXTENSIONS.get(Path(path).suffix.casefold())


def _regex_parse(path: str, language: str, text: str) -> ParsedFile:
    result = ParsedFile(path, language, len(text.splitlines()))
    patterns = {
        "javascript": [("class", r"\bclass\s+([A-Za-z_$][\w$]*)"), ("function", r"\bfunction\s+([A-Za-z_$][\w$]*)"), ("function", r"\b([A-Za-z_$][\w$]*)\s*=\s*\([^)]*\)\s*=>")],
        "typescript": [("class", r"\bclass\s+([A-Za-z_$][\w$]*)"), ("function", r"\bfunction\s+([A-Za-z_$][\w$]*)"), ("interface", r"\binterface\s+([A-Za-z_$][\w$]*)")],
        "java": [("class", r"\bclass\s+([A-Za-z_$][\w$]*)"), ("method", r"\b(?:public|private|protected|static|final|synchronized|\s)+[A-Za-z_$][\w$<>\[\]]*\s+([A-Za-z_$][\w$]*)\s*\(")],
        "cpp": [("class", r"\bclass\s+([A-Za-z_$][\w$]*)"), ("struct", r"\bstruct\s+([A-Za-z_$][\w$]*)"), ("function", r"\b[A-Za-z_:][\w:<>*&\s]+\s+([A-Za-z_$][\w$]*)\s*\([^;\n]*\)\s*\{")],
        "html": [("element", r"<([A-Za-z][\w:-]*)\b")],
        "css": [("selector", r"(^|\})\s*([^@{}][^{}]*)\{")],
    }
    for kind, pattern in patterns.get(language, []):
        for match in re.finditer(pattern, text, re.MULTILINE):
            name = match.group(1 if language != "css" else 2).strip()
            result.symbols.append(ParsedSymbol(name, kind, text.count("\n", 0, match.start()) + 1))
    result.structures = {
        "strings": len(re.findall(r"(['\"]).*?\1", text)),
        "comments": len(re.findall(r"//.*|#.*|/\*.*?\*/", text, re.DOTALL)),
        "blocks": text.count("{") if language != "html" else len(re.findall(r"<([A-Za-z][\w:-]*)\b", text)),
    }
    return result


def parse_file(path: str | Path, *, language: str | None = None) -> ParsedFile:
    file = Path(path)
    language = language or detect_language(file)
    if not language:
        raise ValueError(f"Unsupported file type: {file.suffix}")
    text = file.read_text(encoding="utf-8", errors="replace")
    if language == "python":
        result = ParsedFile(file.as_posix(), language, len(text.splitlines()))
        try:
            tree = ast.parse(text, filename=str(file))
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    result.symbols.append(ParsedSymbol(node.name, "function" if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else "class", node.lineno, getattr(node, "end_lineno", node.lineno), ast.unparse(node.args) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and hasattr(ast, "unparse") else ""))
            result.structures = {"loops": sum(isinstance(n, (ast.For, ast.While, ast.AsyncFor)) for n in ast.walk(tree)), "conditionals": sum(isinstance(n, (ast.If, ast.Match)) for n in ast.walk(tree)), "lists": sum(isinstance(n, ast.List) for n in ast.walk(tree)), "dictionaries": sum(isinstance(n, ast.Dict) for n in ast.walk(tree))}
        except SyntaxError as exc:
            result.errors.append(str(exc))
        return result
    return _regex_parse(file.as_posix(), language, text)
