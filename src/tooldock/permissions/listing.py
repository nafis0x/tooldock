"""Lists the files inside an allowed folder, one page at a time."""

import fnmatch
import os
import time
from collections.abc import Iterator
from pathlib import Path

from tooldock.permissions.blocked import is_blocked
from tooldock.permissions.folders import Folder
from tooldock.system.paths import long_path, plain_path, real_path

SKIPPED_FOLDERS = {
    "node_modules",
    "__pycache__",
    "$recycle.bin",
    "system volume information",
}
MAX_SECONDS = 10


def list_files(
    folder: Folder, start: Path, *, pattern: str, endings: tuple[str, ...], after: str, limit: int
) -> tuple[dict[str, int], str | None]:
    """Return a page of files with their sizes, and the position to continue from.

    Folders with a name like .cache are left out, unless the AI asks for one by name.
    """
    prefix = start.relative_to(folder.path).parts
    after_key = [_sort_key(part) for part in after.split("/")] if after else []
    deadline = time.monotonic() + MAX_SECONDS
    found: dict[str, int] = {}
    for parts, entry in _walk(start, prefix, after_key):
        relative = "/".join(parts)
        if entry is not None and _matches(relative, pattern, endings):
            size = _size_if_allowed(entry, folder)
            if size is not None:
                found[relative] = size
        if len(found) >= limit or time.monotonic() > deadline:
            return found, relative
    return found, None


def _walk(directory: Path, prefix: tuple[str, ...], after: list) -> Iterator[tuple]:
    """Visit files in a fixed order, skipping everything up to the continue position."""
    try:
        with os.scandir(long_path(directory)) as scan:
            entries = sorted(scan, key=lambda entry: _sort_key(entry.name))
    except OSError:
        return  # A folder Windows will not open is treated as empty.
    depth = len(prefix)
    for entry in entries:
        parts = (*prefix, entry.name)
        key = _sort_key(entry.name)
        inside = after[depth] if len(after) > depth else None
        if inside is not None and key < inside:
            continue
        is_folder = entry.is_dir(follow_symlinks=False) and not entry.is_junction()
        if is_folder:
            hidden = entry.name.startswith(".") or entry.name.casefold() in SKIPPED_FOLDERS
            if hidden or is_blocked(plain_path(entry.path)):
                continue
            yield parts, None
            yield from _walk(plain_path(entry.path), parts, after if key == inside else [])
        elif not (key == inside and len(after) == depth + 1):
            yield parts, entry


def _sort_key(name: str) -> tuple[str, str]:
    return name.casefold(), name


def _matches(relative: str, pattern: str, endings: tuple[str, ...]) -> bool:
    lowered = relative.casefold()
    if endings and not lowered.endswith(endings):
        return False
    wanted = pattern.casefold()
    return fnmatch.fnmatchcase(lowered, wanted) or fnmatch.fnmatchcase(
        lowered.rsplit("/")[-1], wanted
    )


def _size_if_allowed(entry: os.DirEntry, folder: Folder) -> int | None:
    try:
        if entry.is_symlink() or entry.is_junction():
            real = real_path(plain_path(entry.path))
            if (
                not real.is_relative_to(folder.path)
                or is_blocked(real)
                or not os.path.isfile(long_path(real))
            ):
                return None
            return os.stat(long_path(real)).st_size
        if not entry.is_file() or is_blocked(plain_path(entry.path)):
            return None
        return entry.stat().st_size
    except OSError:
        return None
