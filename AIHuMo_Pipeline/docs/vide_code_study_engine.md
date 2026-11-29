# Vide Code study engine

Vide Code should treat a selected project as a study, not as a hard-coded game.
The project folder is the source of truth. A scan creates a read-only snapshot;
the learner can then study concepts, complete generated exercises, and compare
changes against the snapshot.

## Modular pipeline

1. **Workspace selector** — register multiple folders with a name, language,
   scan date, and current snapshot.
2. **Parser adapters** — use Python `ast` first; add JavaScript/TypeScript,
   PHP, and other adapters behind the same `CodebaseStudy` interface.
3. **Inventory** — files, lines, functions, classes, loops, conditionals,
   imports, data structures, literals, docstrings, tests, and syntax errors.
4. **Reference graph** — connect imports, calls, inheritance, and definitions
   so lessons can point back to the user's own files.
5. **Gap detector** — identify missing or weak signals: no tests, missing
   docstrings, broad exception handling, dead code candidates, long functions,
   duplicated logic, and unreferenced modules.
6. **Lesson catalog** — a versioned writing document covering data types,
   control flow, functions, collections, classes/inheritance, modules, errors,
   testing, complexity, security, readability, and documentation.
7. **Challenge generator** — create small tasks from real symbols in the
   selected project. Every task has a behavior contract, visible examples,
   hidden tests, hints, and a difficulty tag.
8. **State store** — persist workspace, snapshot hash, completed concepts,
   attempts, test results, and learner notes. Rescan marks stale exercises when
   the source project changes.

## Guardrails

The scanner never imports or executes the selected code. Test execution should
run in a disposable, time-limited subprocess with a restricted working tree.
Before writing changes back to a project, show a patch preview and require an
explicit save action. The learning assistant should cite the exact file and
symbol it is discussing instead of inventing project context.

## Suggested first release

Support Python projects, folder registration, scan summaries, function/class/
loop/import inventory, syntax-error review, and three challenge types: fill in
a function, repair a failing test, and improve an intentionally slow algorithm.
Add other languages only after the adapter boundary is stable.

## Current implementation status

The current prototype now includes the first durable slice of that design:

- `app/codebase_study.py` scans Python without importing or executing it.
- File records include symbols and syntax nodes in addition to summary counts.
- Functions, methods, classes, variables, imports, and source locations are indexed.
- `CodebaseStudy.search()` supports in-memory symbol and syntax filtering.
- `StudyStore` persists scans and searchable symbol rows in SQLite.
- JSON export remains available for interchange, debugging, and future migrations.

The next UI slice should consume these APIs: a project picker and scan summary,
then a two-pane explorer where selecting a file or symbol filters the related
definitions, syntax uses, and future reference-graph rows.

The first explorer slice is now available from Vide Code through **Explore my
codebase**. It remembers the last folder in the AIHuMo user-data directory,
records that the project is Python, warns when the previous location is gone,
rescans the selected folder, and displays indexed rows with search, type
filtering, and sorting by name, path, line, or detail. It persists the scan in
the SQLite study store while retaining the JSON workspace pointer for startup
validation.

## Reconstruction workflow

Selecting a function, method, or class now creates a task from that symbol's
recursive inventory. The prompt names the symbol, parameters and their
annotations when available, return annotation when available, and observed
requirements such as loops, conditionals, error handling, calls, lists, or
dictionaries. The task deliberately omits the solution.

The response editor is a separate buffer. Every saved attempt records the task
ID, project root, source path, original source snapshot, learner response,
start/completion timestamps, elapsed time, test totals, concept checks, and
feedback in `AIHuMo/vibedev/attempts/`. This keeps the original implementation
immutable and makes later comparison, grading, and progress history possible.

The reconstruction task also provides two hint levels:

1. A compact metadata hint: parameters, annotations, return type, loop count,
   conditionals, structures, and literal types.
2. A larger contextual snippet around the selected symbol, without replacing
   the learner's response buffer with the original implementation.

`evaluate_reconstruction()` can run the same cases against the original and
learner implementation, returning pass counts, elapsed times, failures, and
AST concept checks. This is the basis for the AIHuMo-inception loop: Vide Code
can study AIHuMo functions while comparing a learner reconstruction against
the original behavior.

## Codebase manifests

Vide Code can accept an optional JSON allowlist so a large project does not
automatically become the learning curriculum. Accepted formats are either:

```json
{"files": ["src/windowing.py", "src/infer_fps.py"]}
```

or a plain list of project-relative paths. When a manifest is loaded, only
those files are parsed; imports are not expanded and tests, vendored libraries,
or unrelated files remain out of the study unless explicitly listed. The
manifest path is remembered with the project so the same scope is restored on
the next launch.

## Project vibes and parser adapters

Vide Code now supports saved **project vibes**: named project profiles with a
root folder, detected languages, parser preferences, and last scan ID. The
explorer can switch between these profiles or add a new one.

The parser registry recognizes Python, JavaScript, TypeScript, HTML, CSS,
Java, and C/C++. Python uses the standard AST. The other adapters currently
provide conservative structural parsing for symbols and common structures;
they do not execute source code. Each adapter has the same `parse_file()` shape
so grammar-backed parsers such as tree-sitter can replace them later without
changing the explorer or study database.
