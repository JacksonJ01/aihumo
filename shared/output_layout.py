"""Canonical, collision-safe output paths for AIHuMo Pipeline workflows.

Mode 0 and Mode 1 have workflow variants under ``A`` and ``B``. Modes 2–5
have one direct folder. Older releases used additional variant folders and
flat names; readers can still resolve those legacy branches.
"""
from __future__ import annotations

from pathlib import Path
import re


MODE_FOLDERS = {
    "0A": "Mode0/A",
    "0B": "Mode0/B",
    "1A": "Mode1/A",
    "1B": "Mode1/B",
    "2A": "Mode2",
    "2B": "Mode2",
    "3": "Mode3",
    "4A": "Mode4",
    "4B": "Mode4",
    "5A": "Mode5",
    "5B": "Mode5",
}
LEGACY_MODE_FOLDERS = {
    "0A": "Mode0A", "0B": "Mode0B", "1A": "Mode1A", "1B": "Mode1B",
    "2A": "Mode2A", "2B": "Mode2B", "3": "Mode3",
    "4A": "Mode4A", "4B": "Mode4B", "5A": "Mode5A", "5B": "Mode5B",
}
MODE_GROUPS = {str(mode): f"Mode{mode}" for mode in range(6)}


def _normalise_mode(mode: str) -> str:
    value = str(mode).strip().upper().replace("MODE", "")
    if value in {"0", "1", "2", "4", "5"}:
        value = f"{value}A"
    if value not in MODE_FOLDERS:
        raise KeyError(f"Unknown AIHuMo mode variant: {mode!r}")
    return value


def mode_output_root(base: str | Path, mode: str) -> Path:
    """Return the canonical grouped branch for a mode variant.

    If ``base`` is an existing legacy branch (for example ``Mode1A``), it is
    kept when the same mode is requested so old workspaces remain readable.
    New calls rooted at the processed-data directory resolve to ``Mode1/A``.
    """
    code = _normalise_mode(mode)
    root = Path(base).expanduser()
    if (root / "recordingLibrary.json").is_file():
        return root
    group = MODE_GROUPS[code[0]]
    variant = code[1:] if code[0] in {"0", "1"} else ""
    canonical = Path(group) / variant if variant else Path(group)

    name = root.name.casefold()
    if name == group.casefold():
        return root / variant if variant else root
    if variant and name == variant.casefold() and root.parent.name.casefold() == group.casefold():
        return root
    legacy_name = LEGACY_MODE_FOLDERS[code].casefold()
    if name == legacy_name:
        return root
    all_legacy_names = {value.casefold() for value in LEGACY_MODE_FOLDERS.values()}
    if name in all_legacy_names:
        return root.parent / canonical
    all_group_names = {value.casefold() for value in MODE_GROUPS.values()}
    if name in all_group_names:
        return root / variant if variant else root
    if root.parent.name.casefold() in all_group_names and name in {"a", "b"}:
        return root.parent.parent / canonical
    return root / canonical


def legacy_mode_output_root(base: str | Path, mode: str) -> Path:
    """Return the pre-grouped branch name used by older AIHuMo releases."""
    code = _normalise_mode(mode)
    root = Path(base).expanduser()
    legacy = Path(LEGACY_MODE_FOLDERS[code])
    if root.name.casefold() == legacy.name.casefold():
        return root
    if root.name.casefold() in {"a", "b"} and root.parent.name.casefold() in {
        value.casefold() for value in MODE_GROUPS.values()
    }:
        return root.parent.parent / legacy
    if root.name.casefold() in {value.casefold() for value in MODE_GROUPS.values()}:
        return root.parent / legacy
    return root / legacy


def mode_output_candidates(base: str | Path, mode: str) -> tuple[Path, ...]:
    """Return canonical and legacy branches, without duplicate paths."""
    canonical = mode_output_root(base, mode)
    legacy = legacy_mode_output_root(base, mode)
    return (canonical,) if canonical == legacy else (canonical, legacy)


def is_mode_output_root(path: str | Path, mode: str | None = None) -> bool:
    """Identify a grouped or legacy mode branch by its path components."""
    candidate = Path(path)
    names = {name.casefold() for name in MODE_GROUPS.values()}
    if candidate.name.casefold() in {value.casefold() for value in LEGACY_MODE_FOLDERS.values()}:
        return mode is None or candidate.name.casefold() == LEGACY_MODE_FOLDERS[_normalise_mode(mode)].casefold()
    if candidate.parent.name.casefold() in names and candidate.name.casefold() in {"a", "b"}:
        if mode is None:
            return True
        code = _normalise_mode(mode)
        return candidate.parent.name.casefold() == MODE_GROUPS[code[0]].casefold() and candidate.name.casefold() == code[1:].casefold()
    return candidate.name.casefold() in names and (mode is None or candidate.name.casefold() == MODE_GROUPS[_normalise_mode(mode)[0]].casefold())


def participant_folder_name(participant_id: object) -> str:
    """Return a readable, filesystem-safe participant folder name."""
    value = re.sub(r"[^A-Za-z0-9_-]+", "_", str(participant_id or "").strip())
    value = value.strip("._-")
    return value or "participant"


def participant_output_root(base: str | Path, mode: str, participant_id: object) -> Path:
    """Return ``Mode#/variant/participant`` without nesting mode branches.

    ``base`` may be the processed-data root, a mode branch, or an existing
    participant branch.  Supplying a different participant while an existing
    participant branch is displayed switches to its sibling.
    """
    candidate = Path(base).expanduser()
    for location in (candidate, *candidate.parents):
        if (location / "recordingLibrary.json").is_file():
            return location / participant_folder_name(participant_id)
    if is_mode_output_root(candidate, mode):
        branch = candidate
    elif is_mode_output_root(candidate.parent, mode):
        branch = candidate.parent
    else:
        branch = mode_output_root(candidate, mode)
    return branch / participant_folder_name(participant_id)


def participant_output_ancestor(path: str | Path, mode: str) -> Path | None:
    """Find the participant branch containing ``path`` for ``mode``."""
    candidate = Path(path).expanduser()
    for parent in (candidate, *candidate.parents):
        if (parent.parent / "recordingLibrary.json").is_file():
            return parent
        if (not is_mode_output_root(parent, mode)
                and is_mode_output_root(parent.parent, mode)
                and re.fullmatch(r"S\d+", parent.name, re.IGNORECASE) is None):
            return parent
    return None


def next_numbered_id(root: str | Path, prefix: str, *, width: int = 4) -> str:
    """Find the next immediate child ID (for example S0001 or V0001)."""
    directory = Path(root)
    pattern = re.compile(rf"{re.escape(prefix)}(\d+)", re.IGNORECASE)
    values: list[int] = []
    if directory.is_dir():
        for child in directory.iterdir():
            match = pattern.fullmatch(child.name)
            if match:
                values.append(int(match.group(1)))
    return f"{prefix.upper()}{max(values, default=0) + 1:0{width}d}"


def next_session_id(root: str | Path) -> str:
    return next_numbered_id(root, "S", width=4)


def next_video_id(session_root: str | Path) -> str:
    return next_numbered_id(session_root, "V", width=4)


def next_artifact_path(directory: str | Path, stem: str, suffix: str) -> Path:
    """Return an incremented file path without overwriting an earlier artifact."""
    root = Path(directory)
    suffix = suffix if suffix.startswith(".") else f".{suffix}"
    pattern = re.compile(rf"{re.escape(stem)}_(\d{{4}}){re.escape(suffix)}", re.IGNORECASE)
    values: list[int] = []
    if root.is_dir():
        for child in root.iterdir():
            match = pattern.fullmatch(child.name)
            if match and child.is_file():
                values.append(int(match.group(1)))
    return root / f"{stem}_{max(values, default=0) + 1:04d}{suffix}"


def session_output_dir(base: str | Path, mode: str, participant_id: object | None = None) -> Path:
    """Reserve the next session folder name; creation remains the writer's job."""
    root = (participant_output_root(base, mode, participant_id)
            if participant_id is not None else mode_output_root(base, mode))
    return root / next_session_id(root)


def retainCompletedOutput(outputDir: str | Path) -> Path:
    """Validate and retain a completed Mode 0 recording in its original branch.

    Mode 0 owns source processing, landmarks, features, skeleton video, quality
    reports, and processing metadata. Later modes reference those artifacts and
    write their own additional data beneath their respective mode branches.
    """
    source = Path(outputDir).expanduser()
    if not source.is_dir():
        raise FileNotFoundError(f"Completed Mode 0 output does not exist: {source}")

    if (source / "recording.json").is_file():
        return source
    modeBranch = next(
        (
            parent
            for parent in (source, *source.parents)
            if (
                (parent.name.casefold() in {"a", "b"} and parent.parent.name.casefold() == "mode0")
                or parent.name.casefold() in {"mode0a", "mode0b"}
            )
        ),
        None,
    )
    if modeBranch is None:
        raise ValueError(f"Completed output is not inside a Mode 0 branch: {source}")
    return source


def promote_completed_output(output_dir: str | Path, **compatibilityOptions) -> Path:
    """Compatibility alias that now retains Mode 0 output instead of moving it."""
    return retainCompletedOutput(output_dir)
