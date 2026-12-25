"""Finds where ToolDock keeps its own files."""

import os
import sys
from pathlib import Path


def data_folder() -> Path:
    """Return ToolDock's private data folder, creating it if needed.

    On Windows it sits in the desktop app's data folder, which the uninstaller offers to delete.
    """
    custom = os.environ.get("TOOLDOCK_HOME")
    if custom:
        folder = Path(custom)
    elif sys.platform == "win32":
        folder = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        folder = folder / "dev.tooldock.desktop/data"
    elif sys.platform == "darwin":
        folder = Path.home() / "Library/Application Support/ToolDock"
    else:
        folder = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "tooldock"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder


def long_path(path: str | Path) -> str:
    """Return a form that Windows accepts beyond 260 characters. Unchanged elsewhere."""
    text = str(path)
    if sys.platform != "win32" or text.startswith("\\\\?\\"):
        return text
    if text.startswith("\\\\"):
        return "\\\\?\\UNC\\" + text[2:]
    return "\\\\?\\" + text


def plain_path(text: str) -> Path:
    """Undo long_path."""
    if text.startswith("\\\\?\\UNC\\"):
        return Path("\\\\" + text[8:])
    return Path(text.removeprefix("\\\\?\\"))


def real_path(path: str | Path) -> Path:
    """Follow every link and return where a path really leads. Fails if it does not exist."""
    real = os.path.realpath(long_path(os.path.abspath(path)), strict=True)
    if sys.platform == "darwin":
        real = _mac_exact_name(real)
    return plain_path(real)


def _mac_exact_name(path: str) -> str:
    """macOS ignores letter case, so ask it for the exact stored name."""
    import fcntl

    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    try:
        return os.fsdecode(fcntl.fcntl(descriptor, fcntl.F_GETPATH, b"\0" * 1024).rstrip(b"\0"))
    finally:
        os.close(descriptor)
