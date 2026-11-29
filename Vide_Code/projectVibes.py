"""Persistent multi-project profiles for Vide Code."""
from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .videCodeParsers import LANGUAGE_EXTENSIONS


@dataclass
class ProjectVibe:
    vibe_id: str
    name: str
    root: str
    languages: list[str] = field(default_factory=list)
    parser_preferences: dict[str, str] = field(default_factory=dict)
    last_scan_id: str = ""
    created_at: str = ""
    updated_at: str = ""


class ProjectVibeStore:
    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def list(self) -> list[ProjectVibe]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [ProjectVibe(**item) for item in payload]

    def save(self, vibes: list[ProjectVibe]) -> None:
        self.path.write_text(json.dumps([asdict(vibe) for vibe in vibes], indent=2), encoding="utf-8")

    def add(self, name: str, root: str | Path) -> ProjectVibe:
        folder = Path(root).expanduser().resolve()
        if not folder.is_dir():
            raise NotADirectoryError(folder)
        languages = sorted({LANGUAGE_EXTENSIONS[path.suffix.casefold()] for path in folder.rglob("*") if path.is_file() and path.suffix.casefold() in LANGUAGE_EXTENSIONS})
        now = datetime.now(timezone.utc).isoformat()
        vibe = ProjectVibe(uuid.uuid4().hex, name.strip() or folder.name, str(folder), languages, {}, "", now, now)
        vibes = [item for item in self.list() if item.root != vibe.root]
        vibes.append(vibe)
        self.save(vibes)
        return vibe
