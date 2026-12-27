"""Changes one entry in another app's settings file without disturbing the rest."""

import json
import os
import shutil
from pathlib import Path


class ManualStepNeeded(Exception):
    """The file cannot be changed safely, so the user has to add the entry."""


def read_json(path: Path) -> dict:
    """Read a settings file. A missing or empty file counts as empty settings."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError) as error:
        raise ManualStepNeeded(f"{path} could not be read.") from error
    if not text.strip():
        return {}
    try:
        settings = json.loads(text)
    except ValueError as error:
        raise ManualStepNeeded(
            f"{path} has comments or is not valid, so it was not changed."
        ) from error
    if not isinstance(settings, dict):
        raise ManualStepNeeded(f"{path} has an unexpected layout, so it was not changed.")
    return settings


def get_entry(path: Path, section: str, name: str) -> dict | None:
    entries = read_json(path).get(section)
    entry = entries.get(name) if isinstance(entries, dict) else None
    return entry if isinstance(entry, dict) else None


def set_entry(path: Path, section: str, name: str, entry: dict | None) -> None:
    """Add, replace or (with None) remove one entry, keeping a backup of the file."""
    settings = read_json(path)
    entries = settings.setdefault(section, {})
    if not isinstance(entries, dict):
        raise ManualStepNeeded(f"{path} has an unexpected layout, so it was not changed.")
    if entry is None:
        entries.pop(name, None)
    else:
        entries[name] = entry
    write_text(path, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")


def write_text(path: Path, text: str) -> None:
    """Replace a file in one step after backing it up."""
    path = Path(os.path.realpath(path))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            shutil.copy2(path, path.with_name(path.name + ".tooldock-backup"))
        temporary = path.with_name(path.name + ".tooldock-new")
        temporary.write_text(text, encoding="utf-8", newline="\n")
        os.replace(temporary, path)
    except OSError as error:
        raise ManualStepNeeded(f"{path} could not be written.") from error
