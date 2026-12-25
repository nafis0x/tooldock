"""Decides which folders each AI app can read, and opens files safely."""

import hashlib
import os
import re
import secrets
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

from tooldock.errors import (
    ACCESS_DENIED,
    INVALID_INPUT,
    RESOURCE_LIMIT,
    ToolDockError,
    access_denied,
    file_unavailable,
    workspace_unavailable,
)
from tooldock.permissions.blocked import is_blocked
from tooldock.storage.database import Database
from tooldock.system.paths import long_path, plain_path, real_path

MAX_FILE_BYTES = 100 * 1024 * 1024
WINDOWS = sys.platform == "win32"
WINDOWS_DEVICES = re.compile(
    r"^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$)(\..*)?$", re.IGNORECASE
)


@dataclass(frozen=True)
class Folder:
    """A folder that one AI app may read."""

    id: str
    path: Path

    @property
    def name(self) -> str:
        return self.path.name or str(self.path)


@dataclass(frozen=True)
class OpenedFile:
    """The exact contents that passed the permission check."""

    folder: Folder
    relative_path: str
    data: bytes
    revision: str


class FolderPermissions:
    """Manages and enforces folder access."""

    def __init__(self, database: Database):
        self.database = database

    def allow(self, connection_id: str, folder: str | Path) -> Folder:
        """Let an AI app read everything inside a folder until this is revoked."""
        try:
            path = real_path(Path(folder).expanduser())
        except (OSError, ValueError) as error:
            raise ToolDockError(INVALID_INPUT, f"Folder not found: {folder}") from error
        if not path.is_dir():
            raise ToolDockError(INVALID_INPUT, f"This is not a folder: {folder}")
        if is_blocked(path):
            raise ToolDockError(
                ACCESS_DENIED, "This folder usually holds secrets, so it is blocked."
            )
        slug = re.sub(r"[^a-z0-9]+", "-", path.name.lower()).strip("-")[:24] or "folder"
        folder_id = self.database.add_grant(
            connection_id, f"{slug}-{secrets.token_hex(3)}", str(path)
        )
        return Folder(folder_id, path)

    def revoke(self, connection_id: str, folder: str | Path) -> bool:
        """Remove access. Works even when the folder no longer exists."""
        folder_id = self.find_allowed(connection_id, folder)
        if folder_id is None:
            return False
        self.database.remove_grant(connection_id, folder_id)
        return True

    def find_allowed(self, connection_id: str, folder: str | Path) -> str | None:
        """Return the ID of an allowed folder from its path, even when it no longer exists."""
        wanted = {os.path.normcase(str(folder)), os.path.normcase(os.path.abspath(folder))}
        try:
            wanted.add(os.path.normcase(real_path(folder)))
        except (OSError, ValueError):
            pass
        for grant in self.database.grants(connection_id):
            if grant["id"] == str(folder) or os.path.normcase(grant["path"]) in wanted:
                return grant["id"]
        return None

    def folders(self, connection_id: str) -> list[Folder]:
        return [Folder(row["id"], Path(row["path"])) for row in self.database.grants(connection_id)]

    def find_folder(self, connection_id: str, workspace_id: str) -> Folder:
        """Return an allowed folder, checking that it is still the same real folder."""
        for folder in self.folders(connection_id):
            if folder.id == workspace_id:
                try:
                    real = real_path(folder.path)
                except OSError as error:
                    raise workspace_unavailable() from error
                if real != folder.path:
                    raise access_denied()
                return folder
        raise access_denied()

    def resolve_read(self, connection_id: str, workspace_id: str, relative_path: str) -> OpenedFile:
        """Open a file inside an allowed folder and return its contents and revision."""
        folder = self.find_folder(connection_id, workspace_id)
        parts = split_relative_path(relative_path)
        if not parts:
            raise access_denied()
        data = _read_inside(folder.path, parts)
        return OpenedFile(folder, "/".join(parts), data, hashlib.sha256(data).hexdigest())

    def resolve_subfolder(self, folder: Folder, relative_path: str) -> Path:
        """Check a folder inside an allowed folder before listing it."""
        target = folder.path.joinpath(*split_relative_path(relative_path))
        try:
            real = real_path(target)
        except (OSError, ValueError) as error:
            raise access_denied() from error
        if not real.is_relative_to(folder.path) or is_blocked(real) or not real.is_dir():
            raise access_denied()
        return real


def split_relative_path(path: str) -> list[str]:
    """Split a path from an AI into names, refusing anything that could leave the folder."""
    text = path.replace("\\", "/") if WINDOWS else path
    if text.startswith("/") or any(ord(character) < 32 for character in text):
        raise access_denied()
    parts = [part for part in text.split("/") if part not in ("", ".")]
    for part in parts:
        if part == "..":
            raise access_denied()
        if WINDOWS and (":" in part or part != part.rstrip(". ") or WINDOWS_DEVICES.match(part)):
            raise access_denied()
    return parts


def _read_inside(root: Path, parts: list[str]) -> bytes:
    target = root.joinpath(*parts)
    if is_blocked(target):
        raise access_denied()
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        descriptor = os.open(long_path(target), flags)
    except PermissionError as error:
        # A locked file inside the folder can be retried. Anything else looks like "not found".
        if _is_allowed_file(target, root):
            raise file_unavailable() from error
        raise access_denied() from error
    except (OSError, ValueError) as error:
        raise access_denied() from error
    if not stat.S_ISREG(os.fstat(descriptor).st_mode):
        os.close(descriptor)  # Linux and macOS also open folders.
        raise access_denied()
    with os.fdopen(descriptor, "rb") as file:
        # Check the file that was really opened, so a link swapped in later cannot matter.
        real = _real_path(file.fileno(), target)
        if not real.is_relative_to(root) or is_blocked(real):
            raise access_denied()
        return _read_stable(file)


def _is_allowed_file(target: Path, root: Path) -> bool:
    try:
        real = real_path(target)
        is_file = os.path.isfile(long_path(real))
    except (OSError, ValueError):
        return False
    return is_file and real.is_relative_to(root) and not is_blocked(real)


def _read_stable(file) -> bytes:
    """Read the whole file. If a program is saving it at the same time, try once more."""
    for _ in range(2):
        before = os.fstat(file.fileno())
        if before.st_size > MAX_FILE_BYTES:
            limit = MAX_FILE_BYTES // (1024 * 1024)
            raise ToolDockError(RESOURCE_LIMIT, f"The file is larger than the {limit} MB limit.")
        try:
            file.seek(0)
            data = file.read(MAX_FILE_BYTES + 1)
        except OSError as error:
            raise file_unavailable() from error
        after = os.fstat(file.fileno())
        if len(data) == after.st_size and before.st_mtime_ns == after.st_mtime_ns:
            return data
    raise file_unavailable()


def _real_path(descriptor: int, opened_as: Path) -> Path:
    """Ask the operating system where an open file really is."""
    try:
        if WINDOWS:
            return plain_path(_windows_real_path(descriptor))
        if sys.platform == "darwin":
            import fcntl

            raw = fcntl.fcntl(descriptor, fcntl.F_GETPATH, b"\0" * 1024)
            return Path(os.fsdecode(raw.rstrip(b"\0")))
        return Path(os.readlink(f"/proc/self/fd/{descriptor}"))
    except OSError:
        # Some systems cannot answer. Accept the path only if it still leads to the open file.
        try:
            real = real_path(opened_as)
            if os.path.samestat(os.stat(long_path(real)), os.fstat(descriptor)):
                return real
        except OSError:
            pass
        raise access_denied() from None


def _windows_real_path(descriptor: int) -> str:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    get_path = ctypes.WinDLL("kernel32", use_last_error=True).GetFinalPathNameByHandleW
    get_path.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    get_path.restype = wintypes.DWORD
    buffer = ctypes.create_unicode_buffer(32768)
    if not get_path(msvcrt.get_osfhandle(descriptor), buffer, len(buffer), 0):
        raise ctypes.WinError(ctypes.get_last_error())
    return buffer.value
