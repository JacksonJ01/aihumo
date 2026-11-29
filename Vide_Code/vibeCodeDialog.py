"""Vide Code learning and codebase exploration windows."""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QVBoxLayout, QWidget,
)

from AIHMapps.shared.preferences import DesktopPreferences, PreferenceStore, PreferencesDialog
from AIHMapps.shared.subapp_style import subapp_stylesheet
from AIHMapps.shared.app_paths import user_data_dir
from AIHMapps.Vide_Code.codebaseStudy import StudyStore, load_codebase_manifest, scan_python_codebase
from AIHMapps.Vide_Code.videCodeReconstruction import AttemptStore, create_reconstruction_task
from AIHMapps.Vide_Code.projectVibes import ProjectVibeStore


class LearningDialog(QDialog):
    """Small shared frame for learning dialogs owned by Vide Code."""

    def __init__(self, parent=None, *, preferences: DesktopPreferences | PreferenceStore | None = None):
        super().__init__(parent)
        self.preference_store = preferences if isinstance(preferences, PreferenceStore) else None
        self.preferences = self.preference_store.values if self.preference_store else (preferences or DesktopPreferences())
        self.setStyleSheet(subapp_stylesheet(
            self.preferences.theme, self.preferences.appearance_for("vide_code")
        ))

    def _make_header(self, title: str, subtitle: str) -> QVBoxLayout:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 20)
        layout.setSpacing(12)
        header = QGroupBox()
        heading = QHBoxLayout(header)
        titleLabel = QLabel(title)
        titleLabel.setObjectName("subAppTitle")
        heading.addWidget(titleLabel, 1)
        self.settings_button = QPushButton("Settings")
        self.settings_button.clicked.connect(self.open_settings)
        heading.addWidget(self.settings_button)
        self.back_button = QPushButton("Back to AIHM Workspace")
        self.back_button.setObjectName("backAction")
        self.back_button.clicked.connect(self.close)
        heading.addWidget(self.back_button)
        layout.addWidget(header)
        description = QLabel(subtitle)
        description.setObjectName("subAppDescription")
        description.setWordWrap(True)
        layout.addWidget(description)
        return layout

    def open_settings(self) -> None:
        if self.preference_store is None:
            return
        if PreferencesDialog(self.preference_store, self).exec() == QDialog.DialogCode.Accepted:
            self.preferences = self.preference_store.values
            self.setStyleSheet(subapp_stylesheet(
                self.preferences.theme, self.preferences.appearance_for("vide_code")
            ))


@dataclass(frozen=True)
class CodeChallenge:
    title: str
    level: str
    lesson: str
    prompt: str
    starter: str
    function_name: str
    examples: tuple[tuple[object, object], ...]

CODE_CHALLENGES = (
    CodeChallenge(
        "Function: double a value", "Easy",
        "A function is a named, reusable recipe. Parameters are the inputs between the parentheses; return sends a result back to the caller.",
        "Complete doubleValue so it returns two times the number it receives.",
        "def doubleValue(number):\n    # return the transformed value\n    pass",
        "doubleValue", ((2, 4), (7, 14), (-3, -6)),
    ),
    CodeChallenge(
        "Loop: count vowels", "Easy",
        "A loop repeats work. Here, for walks through each character so you can build a result one small step at a time.",
        "Return how many vowels (a, e, i, o, u) appear in the text. Treat uppercase letters like lowercase letters.",
        "def countVowels(text):\n    count = 0\n    # loop over text and update count\n    return count",
        "countVowels", (("AIHuMo", 4), ("rhythm", 0), ("Learning", 3)),
    ),
    CodeChallenge(
        "Data: find the maximum", "Medium",
        "Lists hold a sequence of values. A good algorithm describes the rule clearly: keep the best value seen so far, then compare each new value to it.",
        "Return the largest number in values without using max(). The list will contain at least one number.",
        "def findMax(values):\n    # choose a starting value\n    pass",
        "findMax", (((3, 1, 8, 2), 8), ((-4, -9, -1), -1), ((5,), 5)),
    ),
)

class VibeCodeDialog(LearningDialog):
    """A small test-first coding studio: learn, edit, run, reflect."""

    def __init__(self, parent=None, *, preferences=None):
        super().__init__(parent, preferences=preferences)
        self.setWindowTitle("AIHM Workspace — Vide Code")
        self.resize(1100, 760)
        self.challenge_index = 0
        self.challenge = CODE_CHALLENGES[0]
        layout = self._make_header(
            "Vide Code",
            "Build understanding one small task at a time. Each challenge gives you the lesson, the contract, and tests you can run against your own code.",
        )
        body = QHBoxLayout()
        left = QVBoxLayout()
        self.challenge_picker = QComboBox()
        self.challenge_picker.addItems([f"{c.level}  ·  {c.title}" for c in CODE_CHALLENGES])
        self.challenge_picker.currentIndexChanged.connect(self._select_challenge)
        left.addWidget(QLabel("Challenge path")); left.addWidget(self.challenge_picker)
        self.lesson = QLabel(); self.lesson.setWordWrap(True); self.lesson.setObjectName("statusPanel"); left.addWidget(self.lesson)
        self.prompt = QLabel(); self.prompt.setWordWrap(True); left.addWidget(self.prompt)
        tests = QGroupBox("Visible tests")
        test_layout = QVBoxLayout(tests)
        self.test_list = QLabel(); self.test_list.setWordWrap(True); test_layout.addWidget(self.test_list)
        left.addWidget(tests)
        left.addStretch(1)
        right = QVBoxLayout()
        right.addWidget(QLabel("Your code"))
        self.editor = QPlainTextEdit(); self.editor.setTabStopDistance(28); self.editor.setStyleSheet("font-family: Consolas, monospace; font-size: 14px;"); right.addWidget(self.editor, 1)
        actions = QHBoxLayout()
        self.run_button = QPushButton("Run tests  [W]"); self.run_button.setObjectName("primaryAction"); self.run_button.clicked.connect(self.run_tests)
        self.next_button = QPushButton("Next challenge  [S]"); self.next_button.clicked.connect(self.next_challenge); self.next_button.setEnabled(False)
        self.explorer_button = QPushButton("Explore my codebase")
        self.explorer_button.clicked.connect(self.open_explorer)
        actions.addWidget(self.run_button); actions.addWidget(self.next_button); actions.addWidget(self.explorer_button); right.addLayout(actions)
        self.feedback = QLabel(); self.feedback.setWordWrap(True); self.feedback.setObjectName("statusPanel"); right.addWidget(self.feedback)
        body.addLayout(left, 1); body.addLayout(right, 2); layout.addLayout(body, 1)
        self._select_challenge(0)

    def _select_challenge(self, index: int) -> None:
        self.challenge_index = index; self.challenge = CODE_CHALLENGES[index]
        self.lesson.setText(f"Lesson\n{self.challenge.lesson}")
        self.prompt.setText(f"Task\n{self.challenge.prompt}")
        self.test_list.setText("\n".join(f"{i + 1}. {args!r}  →  {expected!r}" for i, (args, expected) in enumerate(self.challenge.examples)))
        self.editor.setPlainText(self.challenge.starter); self.feedback.clear(); self.next_button.setEnabled(False)

    def run_tests(self) -> None:
        namespace = {"__builtins__": {"len": len, "range": range, "str": str, "int": int, "float": float, "enumerate": enumerate}}
        try:
            started = time.perf_counter(); exec(compile(self.editor.toPlainText(), "<vide-code>", "exec"), namespace)
            function = namespace.get(self.challenge.function_name)
            if not callable(function): raise ValueError(f"Define {self.challenge.function_name} before running tests.")
            for args, expected in self.challenge.examples:
                actual = function(args)
                if actual != expected: raise AssertionError(f"For {args!r}, expected {expected!r} but got {actual!r}.")
            elapsed = (time.perf_counter() - started) * 1000
        except Exception as exc:
            self.feedback.setText(f"Not quite yet — {type(exc).__name__}: {exc}\n\nTip: read the first failing example and make one small change, then run again.")
            return
        self.feedback.setText(f"All {len(self.challenge.examples)} tests passed in {elapsed:.2f} ms.\n\nYou met the behavior contract. Next step: explain your solution in your own words, then try the next challenge.")
        self.next_button.setEnabled(self.challenge_index < len(CODE_CHALLENGES) - 1)

    def next_challenge(self) -> None:
        if self.challenge_index < len(CODE_CHALLENGES) - 1:
            self.challenge_picker.setCurrentIndex(self.challenge_index + 1)

    def open_explorer(self) -> None:
        explorer = CodebaseExplorerDialog(self, preferences=self.preference_store or self.preferences)
        explorer.exec()

class CodebaseExplorerDialog(LearningDialog):
    """Project-aware inventory view for the Vide Code study workflow."""

    def __init__(self, parent=None, *, preferences=None):
        super().__init__(parent, preferences=preferences)
        self.setWindowTitle("AIHM Workspace — Vide Code Codebase Explorer")
        self.resize(1500, 950)
        self.showMaximized()
        self.study = None
        self.rows: list[dict[str, object]] = []
        self.visible_rows: list[dict[str, object]] = []
        self.current_task = None
        self.current_attempt = None
        self.state_path = user_data_dir() / "vibedev" / "workspace.json"
        self.manifest_path: Path | None = None
        self.manifest_files: list[str] | None = None
        self.vibe_store = ProjectVibeStore(user_data_dir() / "vibedev" / "projects.json")
        layout = self._make_header(
            "Vide Code · Codebase Explorer",
            "Inspect the codebase that you are learning from. Vide Code remembers the project path and file type, then rescans when the project changes.",
        )
        vibe_box = QGroupBox("Project vibe (saved profile)")
        vibe_controls = QHBoxLayout(vibe_box)
        self.vibe_picker = QComboBox(); self.vibe_picker.setMinimumWidth(180); self.vibe_picker.currentIndexChanged.connect(self.select_vibe)
        self.add_vibe_button = QPushButton("Add project vibe…"); self.add_vibe_button.clicked.connect(self.add_vibe)
        vibe_controls.addWidget(self.vibe_picker, 1); vibe_controls.addWidget(self.add_vibe_button)
        layout.addWidget(vibe_box)

        source_box = QGroupBox("Project source folder (required)")
        controls = QHBoxLayout(source_box)
        self.path_field = QLineEdit(); self.path_field.setPlaceholderText("Choose a project folder…")
        self.path_field.setReadOnly(True)
        self.browse_button = QPushButton("Choose folder…"); self.browse_button.clicked.connect(self.choose_folder)
        self.scan_button = QPushButton("Scan / refresh"); self.scan_button.setObjectName("primaryAction"); self.scan_button.clicked.connect(self.scan_project)
        controls.addWidget(self.path_field, 1); controls.addWidget(self.browse_button); controls.addWidget(self.scan_button)
        layout.addWidget(source_box)

        manifest_box = QGroupBox("Codebase scope JSON (optional, recommended)")
        manifest_controls = QHBoxLayout(manifest_box)
        self.manifest_field = QLineEdit(); self.manifest_field.setReadOnly(True); self.manifest_field.setPlaceholderText("No project-specific codebase.json selected — entire folder will be scanned")
        self.manifest_button = QPushButton("Choose codebase.json…"); self.manifest_button.clicked.connect(self.choose_manifest)
        self.clear_manifest_button = QPushButton("Clear scope"); self.clear_manifest_button.clicked.connect(self.clear_manifest)
        manifest_controls.addWidget(self.manifest_field, 1); manifest_controls.addWidget(self.manifest_button); manifest_controls.addWidget(self.clear_manifest_button)
        layout.addWidget(manifest_box)
        filters = QHBoxLayout()
        self.search_field = QLineEdit(); self.search_field.setPlaceholderText("Search names, paths, syntax, or details…"); self.search_field.textChanged.connect(self.refresh_table)
        self.type_filter = QComboBox(); self.type_filter.addItems(("Functions & classes", "Project symbols", "All types", "file", "class", "function", "method", "variable", "syntax")); self.type_filter.currentTextChanged.connect(self.refresh_table)
        self.sort_field = QComboBox(); self.sort_field.addItems(("Name", "Path", "Line", "Size / detail")); self.sort_field.currentTextChanged.connect(self.refresh_table)
        filters.addWidget(QLabel("Search by")); filters.addWidget(self.search_field, 2); filters.addWidget(QLabel("Type")); filters.addWidget(self.type_filter); filters.addWidget(QLabel("Sort by")); filters.addWidget(self.sort_field)
        layout.addLayout(filters)
        self.summary = QLabel("No codebase scanned yet."); self.summary.setObjectName("statusPanel"); self.summary.setWordWrap(True); layout.addWidget(self.summary)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(("Type", "Name", "File", "Line", "Scope", "Detail"))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSortingEnabled(False)
        self.table.setWordWrap(False)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.itemSelectionChanged.connect(self.show_selected_task)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        task_box = QGroupBox("Reconstruction task")
        task_layout = QVBoxLayout(task_box)
        self.task_prompt = QLabel("Select a function or method to generate a reconstruction task."); self.task_prompt.setWordWrap(True); task_layout.addWidget(self.task_prompt)
        self.metadata_hint = QLabel(); self.metadata_hint.setWordWrap(True); self.metadata_hint.setObjectName("statusPanel"); task_layout.addWidget(self.metadata_hint)
        self.snippet_hint = QPlainTextEdit(); self.snippet_hint.setReadOnly(True); self.snippet_hint.setPlaceholderText("A larger contextual code hint will appear here."); self.snippet_hint.setMaximumHeight(150); self.snippet_hint.setStyleSheet("font-family: Consolas, monospace; font-size: 12px;"); task_layout.addWidget(self.snippet_hint)
        self.response_editor = QPlainTextEdit(); self.response_editor.setPlaceholderText("Write your reconstruction here. The original implementation remains separate and is never overwritten."); self.response_editor.setStyleSheet("font-family: Consolas, monospace; font-size: 14px;"); self.response_editor.setMinimumHeight(130); task_layout.addWidget(self.response_editor)
        task_actions = QHBoxLayout()
        self.start_attempt_button = QPushButton("Start timed attempt"); self.start_attempt_button.clicked.connect(self.start_attempt)
        self.run_attempt_button = QPushButton("Run tests / compare"); self.run_attempt_button.clicked.connect(self.run_attempt); self.run_attempt_button.setEnabled(False)
        self.save_attempt_button = QPushButton("Submit attempt"); self.save_attempt_button.clicked.connect(self.save_attempt); self.save_attempt_button.setEnabled(False)
        task_actions.addWidget(self.start_attempt_button); task_actions.addWidget(self.run_attempt_button); task_actions.addWidget(self.save_attempt_button); task_layout.addLayout(task_actions)
        explorer_splitter = QSplitter(Qt.Orientation.Horizontal)
        explorer_splitter.addWidget(self.table)
        explorer_splitter.addWidget(task_box)
        explorer_splitter.setStretchFactor(0, 3)
        explorer_splitter.setStretchFactor(1, 2)
        explorer_splitter.setSizes((900, 520))
        layout.addWidget(explorer_splitter, 1)
        self.load_last_project()
        self.load_vibes()

    def load_vibes(self) -> None:
        self.vibe_picker.blockSignals(True); self.vibe_picker.clear()
        for vibe in self.vibe_store.list():
            self.vibe_picker.addItem(f"{vibe.name} · {', '.join(vibe.languages) or 'unknown'}", vibe.root)
        self.vibe_picker.blockSignals(False)

    def select_vibe(self, index: int) -> None:
        root = self.vibe_picker.itemData(index)
        if root:
            self.path_field.setText(str(root)); self.scan_project()

    def add_vibe(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Add project vibe")
        if not path:
            return
        vibe = self.vibe_store.add(Path(path).name, path)
        self.load_vibes()
        self.vibe_picker.setCurrentText(f"{vibe.name} · {', '.join(vibe.languages) or 'unknown'}")
        self.path_field.setText(vibe.root); self.scan_project()

    def load_last_project(self) -> None:
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
            path = str(state.get("path", ""))
            manifest = str(state.get("manifest", ""))
        except (OSError, ValueError):
            path = ""; manifest = ""
        if manifest and Path(manifest).is_file():
            try:
                self.manifest_path = Path(manifest)
                self.manifest_files = load_codebase_manifest(manifest)
                self.manifest_field.setText(str(self.manifest_path))
            except (OSError, ValueError, json.JSONDecodeError):
                self.manifest_path = None; self.manifest_files = None
        if path:
            self.path_field.setText(path)
            if Path(path).is_dir():
                self.scan_project()
            else:
                self.summary.setText("The previous project folder is unavailable. Choose a new folder to continue.")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not getattr(self, "_maximized_once", False):
            self._maximized_once = True
            self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

    def choose_manifest(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose codebase manifest JSON", "", "JSON files (*.json)")
        if not path:
            return
        try:
            files = load_codebase_manifest(path)
            self.manifest_path = Path(path)
            self.manifest_files = files
            self.manifest_field.setText(str(self.manifest_path))
            if not files and "template" in self.manifest_path.name.casefold():
                self.summary.setText("This is the reusable template, not a completed project manifest. Ask an AI to create codebase.json for this project, then select that file here.")
                return
            self.summary.setText(f"Manifest loaded: {len(files):,} selected project files. Imports and unlisted files will not be indexed.")
            self.scan_project()
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            self.summary.setText(f"Could not load codebase manifest: {exc}")

    def clear_manifest(self) -> None:
        self.manifest_path = None
        self.manifest_files = None
        self.manifest_field.clear()
        self.summary.setText("Scope cleared. The next scan will include every supported Python file in the project folder.")

    def choose_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Choose codebase folder")
        if path:
            self.path_field.setText(path)
            self.scan_project()

    def scan_project(self) -> None:
        root = Path(self.path_field.text().strip()).expanduser()
        if not root.is_dir():
            self.summary.setText("Choose an existing folder before scanning.")
            return
        if self.manifest_path is not None and not self.manifest_files:
            self.summary.setText("The selected scope JSON contains no files. Use a completed project codebase.json, or clear the scope to scan the folder.")
            return
        try:
            self.study = scan_python_codebase(root, include_files=self.manifest_files)
            self.rows = []
            for file in self.study.files:
                self.rows.append({"kind": "file", "name": file.path, "path": file.path, "line": 1, "scope": "", "detail": f"{file.lines} lines · {len(file.symbols)} symbols · {len(file.syntax)} syntax nodes"})
                for symbol in file.symbols:
                    inventory = symbol.inventory
                    structures = inventory.get("data_structures", {})
                    literals = inventory.get("literal_types", {})
                    breakdown = f"vars {len(inventory.get('variables', []))} · lists {structures.get('lists', 0)} · dicts {structures.get('dictionaries', 0)} · strings {literals.get('strings', 0)} · ints {literals.get('integers', 0)} · calls {inventory.get('calls', 0)}"
                    base_detail = f"bases: {', '.join(symbol.bases)}" if symbol.bases else ""
                    lead_detail = symbol.signature or symbol.docstring or base_detail
                    self.rows.append({"kind": symbol.kind, "name": symbol.qualified_name, "path": file.path, "line": symbol.line_start, "scope": symbol.scope, "detail": f"{lead_detail} | {breakdown}"})
                for node in file.syntax:
                    self.rows.append({"kind": "syntax", "name": node.node_type, "path": file.path, "line": node.line, "scope": node.scope, "detail": node.detail})
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(json.dumps({"path": str(root.resolve()), "file_type": "python", "manifest": str(self.manifest_path) if self.manifest_path else "", "scan_id": self.study.scan_id}, indent=2), encoding="utf-8")
            StudyStore(user_data_dir() / "vibedev" / "studies.sqlite3").save(self.study)
            self.summary.setText(" · ".join(f"{key}: {value}" for key, value in self.study.counts.items()) + f"\nScan {self.study.scan_id} · {len(self.rows):,} indexed rows")
            self.refresh_table()
        except (OSError, UnicodeError, ValueError) as exc:
            self.summary.setText(f"Scan failed: {exc}")

    def show_selected_task(self) -> None:
        if self.study is None or not self.table.selectedItems():
            return
        row = self.visible_rows[self.table.currentRow()]
        if row.get("kind") not in {"function", "method", "class"}:
            self.current_task = None
            self.task_prompt.setText("Select a function, method, or class to generate a reconstruction task.")
            self.metadata_hint.clear(); self.snippet_hint.clear()
            return
        file = next((item for item in self.study.files if item.path == row["path"]), None)
        symbol = next((item for item in file.symbols if item.qualified_name == row["name"]), None) if file else None
        if not file or not symbol:
            return
        try:
            source = (Path(self.study.root) / file.path).read_text(encoding="utf-8")
        except OSError:
            source = ""
        self.current_task = create_reconstruction_task(self.study, file, symbol, source)
        self.task_prompt.setText(self.current_task.prompt + "\n\nOriginal source is stored separately for comparison and is not placed in the response editor.")
        hint = self.current_task.metadata_hint
        inventory = hint.get("inventory", {})
        structures = inventory.get("data_structures", {})
        literals = inventory.get("literal_types", {})
        self.metadata_hint.setText(f"Metadata hint · parameters: {len(hint.get('parameters', []))} · return: {hint.get('return_annotation', 'unknown')} · loops: {inventory.get('loops', 0)} · conditionals: {inventory.get('conditionals', 0)} · lists: {structures.get('lists', 0)} · dicts: {structures.get('dictionaries', 0)} · strings: {literals.get('strings', 0)} · integers: {literals.get('integers', 0)}")
        self.snippet_hint.setPlainText(self.current_task.snippet_hint)
        self.response_editor.clear(); self.save_attempt_button.setEnabled(False)

    def start_attempt(self) -> None:
        if self.current_task is None:
            self.task_prompt.setText("Select a function, method, or class first.")
            return
        self.current_attempt = AttemptStore(user_data_dir() / "vibedev" / "attempts").begin(self.current_task)
        self.response_editor.setFocus(); self.run_attempt_button.setEnabled(True); self.save_attempt_button.setEnabled(True)
        self.task_prompt.setText(self.current_task.prompt + "\n\nAttempt started. Write your response, then save it for evaluation.")

    def save_attempt(self) -> None:
        if self.current_attempt is None:
            return
        started = datetime.fromisoformat(self.current_attempt.started_at)
        self.current_attempt.elapsed_ms = max(0.0, (datetime.now(timezone.utc) - started).total_seconds() * 1000)
        path = AttemptStore(user_data_dir() / "vibedev" / "attempts").finish(self.current_attempt, tests_passed=0, tests_total=0, response_code=self.response_editor.toPlainText(), feedback=["Saved for reconstruction evaluation."])
        self.task_prompt.setText(f"Response saved to {path.name}. The original source and your response remain separate.")
        self.save_attempt_button.setEnabled(False)

    def run_attempt(self) -> None:
        if self.current_task is None or self.current_attempt is None:
            self.task_prompt.setText("Start a timed attempt before running tests.")
            return
        try:
            import ast
            tree = ast.parse(self.response_editor.toPlainText(), filename="<vide-code-response>")
            names = {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
            expected = self.current_task.symbol_name.split(".")[-1]
            self.task_prompt.setText(f"Response parsed successfully. Definition found: {expected in names}.\n\nBehavior tests will run when this task has generated cases.")
        except SyntaxError as exc:
            self.task_prompt.setText(f"Response has a syntax error on line {exc.lineno}: {exc.msg}")

    def refresh_table(self) -> None:
        if self.study is None:
            return
        query = self.search_field.text().casefold().strip()
        selected = self.type_filter.currentText()
        primary_kinds = {"class", "function", "method"}
        project_kinds = {"file", "class", "function", "method", "variable"}
        allowed = {"All types": None, "Functions & classes": primary_kinds, "Project symbols": project_kinds}.get(selected, {selected})
        rows = [row for row in self.rows if (allowed is None or row["kind"] in allowed) and (not query or query in " ".join(str(row.get(key, "")) for key in ("kind", "name", "path", "scope", "detail")).casefold())]
        sort_text = self.sort_field.currentText()
        key = {"Name": "name", "Path": "path", "Line": "line", "Size / detail": "detail"}[sort_text]
        rows.sort(key=lambda row: (str(row.get(key, "")).casefold() if key != "line" else int(row.get(key, 0))))
        self.visible_rows = rows
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            values = (row["kind"], row["name"], row["path"], row["line"], row["scope"], row["detail"])
            for column, value in enumerate(values):
                self.table.setItem(index, column, QTableWidgetItem(str(value)))
