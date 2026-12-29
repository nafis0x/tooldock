"""Gets a document ready for reading: reuses the saved copy or converts it in the background."""

import json
import os
import queue
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from tooldock.documents.outline import build_sections, split_text
from tooldock.documents.parts import Part
from tooldock.errors import (
    FILE_UNAVAILABLE,
    INTERNAL_ERROR,
    RESOURCE_LIMIT,
    UNSUPPORTED_FORMAT,
    ToolDockError,
)
from tooldock.permissions.folders import OpenedFile
from tooldock.storage.cache import DocumentCache
from tooldock.system.log import log_error
from tooldock.system.paths import long_path
from tooldock.system.processes import LimitedProcess
from tooldock.system.program import own_command

WAIT_SECONDS = 45  # AI apps give up on slow calls, so answer before they do.
MAX_CONVERT_SECONDS = 900
MAX_MEMORY_MB = 2000
MAX_OUTPUT_BYTES = 200 * 1024 * 1024
EXCERPT_LENGTH = 700
PREPARED_AT_ONCE = 3  # One more than can be converted at a time, so there is no pause.
# Windows sets these when a file is only in OneDrive or a similar service.
ONLY_ONLINE = 0x1000 | 0x400000


@dataclass
class Document:
    """A converted document that is ready to read."""

    id: int
    revision: str
    ending: str
    info: dict


class StillConverting(Exception):
    """The document needs more time. Conversion continues in the background."""

    def __init__(self, done: int, total: int):
        super().__init__()
        self.done = done
        self.total = total


@dataclass
class ManyDocuments:
    """The documents of a folder, by their path."""

    ready: dict[str, Document] = field(default_factory=dict)
    failed: dict[str, str] = field(default_factory=dict)  # Why each one cannot be read.
    waiting: int = 0


class DocumentIndex:
    """Shared by all calls from one AI app."""

    def __init__(self, cache: DocumentCache, wait_seconds: float = WAIT_SECONDS):
        self.cache = cache
        self.wait_seconds = wait_seconds
        self._owner = f"{os.getpid()}-{secrets.token_hex(4)}"
        self._slots = threading.BoundedSemaphore(2)
        self._revisions: dict[tuple[str, str], tuple] = {}  # So a file is not read each time.

    def get(self, folder_id: str, data: bytes, revision: str, ending: str) -> Document:
        """Return a ready document, or raise StillConverting after the waiting time."""
        deadline = time.monotonic() + self.wait_seconds
        pause = 0.05
        while True:
            row = self._claim(folder_id, data, revision, ending)
            if row["status"] == "ready":
                return Document(row["id"], revision, ending, row["info"])
            elif row["status"] == "failed":
                raise ToolDockError(**row["info"])
            if time.monotonic() >= deadline:
                raise StillConverting(row["done_parts"], row["total_parts"])
            time.sleep(pause)
            pause = min(pause * 1.5, 0.5)

    def get_many(
        self,
        folder_id: str,
        root: Path,
        paths: list[str],
        read: Callable[[str], OpenedFile],
        deadline: float,
    ) -> ManyDocuments:
        """Return the documents that are ready before the deadline, and prepare the others."""
        found = ManyDocuments()
        missing: list[tuple[int, str]] = []
        for path in paths:
            if time.monotonic() > deadline:
                found.waiting += 1
                continue
            try:
                size, revision = self._revision(folder_id, root, path, read)
            except ToolDockError as error:
                found.failed[path] = error.message
                continue
            row = self.cache.ready(folder_id, revision, _ending(path))
            if row is None:
                missing.append((size, path))
            else:
                found.ready[path] = Document(row["id"], revision, _ending(path), row["info"])
        # Small files first, so that most of the folder is ready soon.
        missing.sort(reverse=True)
        active: dict[str, OpenedFile] = {}
        while (missing or active) and time.monotonic() < deadline:
            while missing and len(active) < PREPARED_AT_ONCE:
                _, path = missing.pop()
                try:
                    active[path] = read(path)
                except ToolDockError as error:
                    found.failed[path] = error.message
            for path, file in list(active.items()):
                row = self._claim(folder_id, file.data, file.revision, _ending(path))
                if row["status"] == "ready":
                    found.ready[path] = Document(
                        row["id"], file.revision, _ending(path), row["info"]
                    )
                elif row["status"] == "failed":
                    found.failed[path] = row["info"]["message"]
                else:
                    continue
                del active[path]
            if active:
                time.sleep(0.1)
        found.waiting += len(missing) + len(active)
        return found

    def _revision(
        self, folder_id: str, root: Path, path: str, read: Callable[[str], OpenedFile]
    ) -> tuple[int, str]:
        """Return the size and revision of a file, reading it only when it changed."""
        try:
            about = os.stat(long_path(root / path))
        except OSError:
            about = None  # Reading it gives the right error.
        if about is not None and getattr(about, "st_file_attributes", 0) & ONLY_ONLINE:
            raise ToolDockError(
                FILE_UNAVAILABLE, "This file is only online. Search it alone to download it."
            )
        state = (about.st_size, about.st_mtime_ns) if about else None
        known = self._revisions.get((folder_id, path))
        if known is None or state is None or known[0] != state:
            file = read(path)
            known = (state, len(file.data), file.revision)
            self._revisions[(folder_id, path)] = known
        return known[1], known[2]

    def _claim(self, folder_id: str, data: bytes, revision: str, ending: str) -> dict:
        """Return the state of a document. Start converting it if nobody has."""
        row = self.cache.claim(folder_id, revision, ending, self._owner)
        if row["claimed"]:
            threading.Thread(
                target=self._convert, args=(row["id"], data, ending), daemon=True
            ).start()
        return row

    def _convert(self, document_id: int, data: bytes, ending: str) -> None:
        """Convert in the background and save the result, or save why it failed."""
        try:
            while not self._slots.acquire(timeout=5):
                self.cache.report_progress(document_id, 0, 0)
            try:
                parts, bookmarks = self._run_worker(document_id, data, ending)
            finally:
                self._slots.release()
            sections, warnings = build_sections(ending, parts, bookmarks)
            excerpts = _excerpts(ending, sections)
            info = {
                "parts": len(parts),
                "unreadable": [part.number for part in parts if part.state == "unreadable"],
                "warnings": list(
                    dict.fromkeys(warnings + [w for part in parts for w in part.warnings])
                ),
                "tokens": sum(section.tokens for section in sections),
            }
            self.cache.save(document_id, info, sections, excerpts)
        except Exception as error:  # noqa: BLE001 - this thread must always leave a result
            if not isinstance(error, ToolDockError):
                log_error("convert", error)
                error = ToolDockError(INTERNAL_ERROR, "The document could not be converted.")
            try:
                self.cache.fail(document_id, error.as_dict())
            except ToolDockError as problem:
                log_error("save failure", problem)

    def _run_worker(self, document_id: int, data: bytes, ending: str) -> tuple[list[Part], list]:
        environment = {"PYTHONUTF8": "1", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
        command = own_command("convert-worker", ending)
        worker = LimitedProcess(command, memory_mb=MAX_MEMORY_MB, environment=environment)
        messages: queue.Queue = queue.Queue(maxsize=100)
        stopped = threading.Event()
        try:
            threading.Thread(target=_feed, args=(worker, data), daemon=True).start()
            threading.Thread(target=_listen, args=(worker, messages, stopped), daemon=True).start()
            return self._collect(document_id, messages)
        finally:
            stopped.set()
            worker.stop()

    def _collect(self, document_id: int, messages: queue.Queue) -> tuple[list[Part], list]:
        parts: list[Part] = []
        bookmarks: list = []
        total = size = 0
        deadline = time.monotonic() + MAX_CONVERT_SECONDS
        reported = time.monotonic()
        while True:
            if time.monotonic() > deadline:
                raise ToolDockError(RESOURCE_LIMIT, "The document takes too long to convert.")
            if time.monotonic() - reported > 1:
                self.cache.report_progress(document_id, len(parts), total)
                reported = time.monotonic()
            try:
                line = messages.get(timeout=1)
            except queue.Empty:
                continue
            if line is None:
                raise ToolDockError(
                    RESOURCE_LIMIT,
                    "The converter stopped. The document may be damaged or too large.",
                )
            size += len(line)
            if size > MAX_OUTPUT_BYTES:
                raise ToolDockError(RESOURCE_LIMIT, "The document has too much text.")
            kind, value = json.loads(line)
            if kind == "part":
                parts.append(Part(**value))
            elif kind == "total":
                total = value
            elif kind == "bookmarks":
                bookmarks = value
            elif kind == "error":
                raise ToolDockError(**value)
            elif kind == "done":
                if len(parts) < total:
                    raise ToolDockError(UNSUPPORTED_FORMAT, "The document is damaged.")
                return parts, bookmarks


def _ending(path: str) -> str:
    return PurePosixPath(path).suffix.lower()


def _feed(worker: LimitedProcess, data: bytes) -> None:
    try:
        with worker.process.stdin as pipe:
            pipe.write(data)
    except OSError:
        pass  # The worker stopped early. Its last message explains why.


def _listen(worker: LimitedProcess, messages: queue.Queue, stopped: threading.Event) -> None:
    """Pass the worker's messages on, then None when it ends."""

    def put(item) -> bool:
        while not stopped.is_set():
            try:
                messages.put(item, timeout=0.5)
                return True
            except queue.Full:
                continue
        return False

    with worker.process.stdout as pipe:
        for line in pipe:
            if not put(line):
                return
    put(None)


def _excerpts(ending: str, sections: list) -> list[tuple[int, int, str]]:
    """Cut sections into short searchable pieces as (section, page, text)."""
    found = []
    for number, section in enumerate(sections, 1):
        for part, text in section.pieces:
            # Repeat a table's column names, so the values still make sense.
            header = text.split("\n", 1)[0] + "\n" if ending in (".xlsx", ".csv") else ""
            for at, piece in enumerate(split_text(text, EXCERPT_LENGTH)):
                if piece.strip():
                    found.append((number, part, (header if at else "") + piece.strip("\n")))
    return found
