import sys
from pathlib import Path

AppsRoot = Path(__file__).resolve().parents[2]
if str(AppsRoot) not in sys.path:
    sys.path.insert(0, str(AppsRoot))

from AIHMapps.Vide_Code.projectVibes import ProjectVibeStore
from AIHMapps.Vide_Code.videCodeParsers import detect_language, parse_file


def test_parser_registry_detects_common_languages(tmp_path):
    assert detect_language("main.py") == "python"
    assert detect_language("app.ts") == "typescript"
    assert detect_language("index.html") == "html"
    assert detect_language("styles.css") == "css"
    assert detect_language("main.cpp") == "cpp"

    path = tmp_path / "app.js"
    path.write_text("class App {}\nfunction greet(name) { return name; }\n", encoding="utf-8")
    result = parse_file(path)
    assert result.language == "javascript"
    assert {symbol.name for symbol in result.symbols} >= {"App", "greet"}


def test_project_vibes_store_tracks_languages(tmp_path):
    (tmp_path / "main.py").write_text("def run(): pass\n", encoding="utf-8")
    (tmp_path / "index.html").write_text("<main></main>\n", encoding="utf-8")
    store = ProjectVibeStore(tmp_path / "vibes.json")
    vibe = store.add("Mixed project", tmp_path)
    assert set(vibe.languages) == {"python", "html"}
    assert store.list()[0].root == str(tmp_path.resolve())
