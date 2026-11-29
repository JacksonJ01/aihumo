import sys
from pathlib import Path

AppsRoot = Path(__file__).resolve().parents[2]
if str(AppsRoot) not in sys.path:
    sys.path.insert(0, str(AppsRoot))

from AIHMapps.Vide_Code.codebaseStudy import StudyStore, load_codebase_manifest, scan_python_codebase
from AIHMapps.Vide_Code.videCodeReconstruction import create_reconstruction_task, evaluate_reconstruction
from AIHMapps.Vide_Code.codebaseCatalog import enrich_manifest


def test_scan_indexes_symbols_syntax_and_search(tmp_path):
    source = tmp_path / "sample.py"
    source.write_text(
        "class Greeter:\n"
        "    def greet(self, name: str) -> str:\n"
        "        for _ in range(1):\n"
        "            return f'Hi {name}'\n"
        "\n"
        "def make_greeter():\n"
        "    return Greeter()\n",
        encoding="utf-8",
    )
    study = scan_python_codebase(tmp_path)
    assert study.counts["classes"] == 1
    assert study.counts["functions"] == 2
    assert study.counts["loops"] == 1
    assert study.counts["symbols"] >= 3
    assert study.search("Greeter", kind="class")[0]["line"] == 1
    assert any(item["name"] == "For" for item in study.search("for", kind="syntax"))
    function = next(symbol for symbol in study.files[0].symbols if symbol.name == "greet")
    assert function.inventory["data_structures"]["lists"] == 0
    assert function.inventory["loops"] == 1
    assert "name" in function.inventory["variables"]


def test_inventory_preserves_nested_data_types(tmp_path):
    source = tmp_path / "nested.py"
    source.write_text("def build():\n    value = ['text', 3, {'active': True}]\n    return value\n", encoding="utf-8")
    study = scan_python_codebase(tmp_path)
    function = next(symbol for symbol in study.files[0].symbols if symbol.name == "build")
    inventory = function.inventory
    assert inventory["data_structures"]["lists"] == 1
    assert inventory["data_structures"]["dictionaries"] == 1
    assert inventory["literal_types"]["strings"] == 1
    assert inventory["literal_types"]["integers"] == 1
    assert inventory["literal_types"]["booleans"] == 1
    assert inventory["structure_details"][0]["kind"] == "list"


def test_study_store_persists_and_searches_symbols(tmp_path):
    source = tmp_path / "sample.py"
    source.write_text("def calculate(value):\n    return value * 2\n", encoding="utf-8")
    study = scan_python_codebase(tmp_path)
    store = StudyStore(tmp_path / "study.sqlite3")
    store.save(study)
    rows = store.search(study.scan_id, "calculate", kind="function")
    assert rows[0]["path"] == "sample.py"
    assert rows[0]["line"] == 1


def test_manifest_limits_scan_to_selected_project_files(tmp_path):
    (tmp_path / "included.py").write_text("def included(): pass\n", encoding="utf-8")
    (tmp_path / "tests.py").write_text("def should_not_appear(): pass\n", encoding="utf-8")
    manifest = tmp_path / "codebase.json"
    manifest.write_text('{"files": ["included.py"]}', encoding="utf-8")
    selected = load_codebase_manifest(manifest)
    study = scan_python_codebase(tmp_path, include_files=selected)
    assert selected == ["included.py"]
    assert [item.path for item in study.files] == ["included.py"]


def test_manifest_enrichment_preserves_categories_and_adds_stats(tmp_path):
    source = tmp_path / "windowing.py"
    source.write_text("def infer_fps(value: int) -> int:\n    return value * 2\n", encoding="utf-8")
    manifest = tmp_path / "codebase.json"
    manifest.write_text('{"categories": {"movement": {"files": ["windowing.py"]}}}', encoding="utf-8")
    output = tmp_path / "analyzed.json"
    enriched = enrich_manifest(manifest, output_path=output)
    assert enriched["categories"]["movement"]["files"] == ["windowing.py"]
    assert enriched["analysis"]["files"]["windowing.py"]["functions"] == 1
    assert enriched["analysis"]["files"]["windowing.py"]["category"] == "movement"
    assert output.is_file()


def test_reconstruction_task_has_metadata_and_context_hint(tmp_path):
    source = tmp_path / "sample.py"
    text = "def double(value: int) -> int:\n    for _ in range(1):\n        return value * 2\n"
    source.write_text(text, encoding="utf-8")
    study = scan_python_codebase(tmp_path)
    file = study.files[0]
    symbol = next(item for item in file.symbols if item.name == "double")
    task = create_reconstruction_task(study, file, symbol, text)
    assert task.metadata_hint["parameters"] == [{"name": "value", "type": "int"}]
    assert task.metadata_hint["return_annotation"] == "int"
    assert "loop" in task.prompt.lower()
    assert "def double" in task.snippet_hint


def test_reconstruction_compares_original_and_learner(tmp_path):
    source = tmp_path / "sample.py"
    original = "def double(value):\n    return value * 2\n"
    source.write_text(original, encoding="utf-8")
    study = scan_python_codebase(tmp_path)
    file = study.files[0]
    symbol = next(item for item in file.symbols if item.name == "double")
    task = create_reconstruction_task(study, file, symbol, original)
    result = evaluate_reconstruction(task, "def double(value):\n    return value + value\n", [((2,), 4), ((-3,), -6)])
    assert result.original_passed == 2
    assert result.learner_passed == 2
    assert result.behavior_match
    assert result.learner_ms >= 0
