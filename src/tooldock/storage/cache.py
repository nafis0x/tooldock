"""Saves converted documents, so each version is converted only once.

Everything here can be rebuilt, so a damaged file is simply replaced.
"""

import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tooldock.errors import SETTINGS_BUSY, ToolDockError
from tooldock.system.paths import data_folder

VERSION = 3  # Raise this when conversion changes, so old results are rebuilt.
SILENT_SECONDS = 60  # Another process that is quiet for this long has stopped.
REMEMBER_FAILURE_SECONDS = 600
KEEP_UNUSED_SECONDS = 30 * 24 * 3600
WORDS = "tokenize = \"porter unicode61 remove_diacritics 2 categories 'L* N* Co Mn Mc'\""
NAME_WEIGHT = 1.0  # How much a word in a file name counts, compared with one in the text.
SCHEMA = f"""
CREATE TABLE documents (
    id INTEGER PRIMARY KEY,
    folder_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    ending TEXT NOT NULL,
    status TEXT NOT NULL,
    owner TEXT NOT NULL,
    updated REAL NOT NULL,
    done_parts INTEGER NOT NULL DEFAULT 0,
    total_parts INTEGER NOT NULL DEFAULT 0,
    info TEXT NOT NULL DEFAULT '{{}}',
    UNIQUE (folder_id, revision, ending)
);
CREATE TABLE sections (
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    number INTEGER NOT NULL,
    title TEXT NOT NULL,
    level INTEGER NOT NULL,
    first INTEGER NOT NULL,
    last INTEGER NOT NULL,
    tokens INTEGER NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (document_id, number)
);
CREATE VIRTUAL TABLE excerpts USING fts5(
    text, document_id UNINDEXED, section UNINDEXED, part UNINDEXED,
    {WORDS}
);
"""


class DocumentCache:
    """The index file, shared by every AI app on this computer."""

    def __init__(self, path: Path | None = None):
        self.path = path or data_folder() / "cache.db"

    @contextmanager
    def _open(self, *, writes: bool = True) -> Iterator[sqlite3.Connection]:
        db = None
        try:
            db = self._connect()
            # A search may take a second. Others can still read during that time.
            db.execute("BEGIN IMMEDIATE" if writes else "BEGIN")
            yield db
            db.execute("COMMIT")
        except sqlite3.Error as error:
            raise ToolDockError(
                SETTINGS_BUSY,
                "The document index is busy or the disk is full. Try again.",
                retryable=True,
            ) from error
        finally:
            if db is not None:
                db.close()

    def _connect(self) -> sqlite3.Connection:
        for last_try in (False, True):
            db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
            try:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys = ON")
                if db.execute("PRAGMA user_version").fetchone()[0] != VERSION:
                    self._create(db)
                return db
            except sqlite3.DatabaseError as error:
                db.close()
                if last_try or isinstance(error, sqlite3.OperationalError):
                    raise
                try:
                    self.path.unlink(missing_ok=True)  # Only rebuildable data is lost.
                except OSError:
                    raise error from None
        raise AssertionError("unreachable")

    def _create(self, db: sqlite3.Connection) -> None:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone()[0] != VERSION:
            for table in ("excerpts", "sections", "documents"):
                db.execute(f"DROP TABLE IF EXISTS {table}")
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    db.execute(statement)
            db.execute(f"PRAGMA user_version = {VERSION}")
        db.execute("COMMIT")

    # Converting

    def claim(self, folder_id: str, revision: str, ending: str, owner: str) -> dict:
        """Return the saved document. If nobody is converting it, this owner now is."""
        with self._open() as db:
            row = self._find(db, folder_id, revision, ending)
            if row is not None:
                age = time.time() - row["updated"]
                working = row["status"] == "working" and age < SILENT_SECONDS
                failed = row["status"] == "failed" and age < REMEMBER_FAILURE_SECONDS
                if row["status"] == "ready" or working or failed:
                    return _document(row)
                self._delete(db, row["id"])
            db.execute(
                "INSERT INTO documents (folder_id, revision, ending, status, owner, updated) "
                "VALUES (?, ?, ?, 'working', ?, ?)",
                (folder_id, revision, ending, owner, time.time()),
            )
            return _document(self._find(db, folder_id, revision, ending)) | {"claimed": True}

    def report_progress(self, document_id: int, done: int, total: int) -> None:
        with self._open() as db:
            db.execute(
                "UPDATE documents SET updated = ?, done_parts = ?, total_parts = ? WHERE id = ?",
                (time.time(), done, total, document_id),
            )

    def save(self, document_id: int, info: dict, sections: list, excerpts: list) -> None:
        """Save a finished document in one step, so a half-finished one is never visible."""
        with self._open() as db:
            if (
                db.execute("SELECT 1 FROM documents WHERE id = ?", (document_id,)).fetchone()
                is None
            ):
                return  # The folder was revoked while this was converting.
            db.executemany(
                "INSERT INTO sections VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (document_id, at, s.title, s.level, s.first, s.last, s.tokens, s.text)
                    for at, s in enumerate(sections, 1)
                ],
            )
            db.executemany(
                "INSERT INTO excerpts (text, document_id, section, part) VALUES (?, ?, ?, ?)",
                [(text, document_id, section, part) for section, part, text in excerpts],
            )
            db.execute(
                "UPDATE documents SET status = 'ready', info = ?, updated = ? WHERE id = ?",
                (json.dumps(info), time.time(), document_id),
            )

    def fail(self, document_id: int, error: dict) -> None:
        with self._open() as db:
            db.execute(
                "UPDATE documents SET status = 'failed', info = ?, updated = ? WHERE id = ?",
                (json.dumps(error), time.time(), document_id),
            )

    # Reading

    def sections(self, document_id: int) -> list[dict]:
        """Return every section without its text."""
        with self._open() as db:
            db.execute("UPDATE documents SET updated = ? WHERE id = ?", (time.time(), document_id))
            rows = db.execute(
                "SELECT number, title, level, first, last, tokens FROM sections "
                "WHERE document_id = ? ORDER BY number",
                (document_id,),
            )
            return [dict(row) for row in rows]

    def section(self, document_id: int, number: int) -> dict | None:
        with self._open() as db:
            db.execute("UPDATE documents SET updated = ? WHERE id = ?", (time.time(), document_id))
            row = db.execute(
                "SELECT * FROM sections WHERE document_id = ? AND number = ?", (document_id, number)
            ).fetchone()
            return dict(row) if row else None

    def full_text(self, document_id: int) -> str:
        with self._open() as db:
            rows = db.execute(
                "SELECT text FROM sections WHERE document_id = ? ORDER BY number", (document_id,)
            )
            return "\n\n".join(row["text"] for row in rows)

    def ready(self, folder_id: str, revision: str, ending: str) -> dict | None:
        """Return a finished document, without starting any work."""
        with self._open() as db:
            row = self._find(db, folder_id, revision, ending)
            return _document(row) if row is not None and row["status"] == "ready" else None

    def match_words(
        self, names: dict[int, str], queries: list[str]
    ) -> tuple[list[tuple[int, int]], int | None]:
        """Search documents with the first full-text query that finds anything.

        names has the ID of each document and words that also count as its text, such as its file
        name. Returns (excerpt, document) IDs, best first, and the place of that query in the list.
        """
        with self._open(writes=False) as db:
            # How rare a word is decides the order. Only these documents may count for that,
            # so they get their own small index in memory.
            self._choose(db, names)
            db.execute(
                f"CREATE VIRTUAL TABLE temp.words USING fts5(text, name, content='', {WORDS})"
            )
            db.execute(
                "INSERT INTO temp.words (rowid, text, name) SELECT excerpts.rowid, text, name "
                "FROM excerpts JOIN temp.chosen ON chosen.id = excerpts.document_id"
            )
            db.execute(
                "INSERT INTO temp.words (words, rank) VALUES ('rank', ?)",
                (f"bm25(1.0, {NAME_WEIGHT})",),
            )
            for at, query in enumerate(queries):
                found = db.execute(
                    "SELECT words.rowid, excerpts.document_id FROM temp.words "
                    "JOIN excerpts ON excerpts.rowid = words.rowid WHERE words MATCH ? "
                    "ORDER BY words.rank, words.rowid",
                    (query,),
                ).fetchall()
                if found:
                    return [tuple(row) for row in found], at
        return [], None

    def match_letters(self, names: dict[int, str], query: str) -> list[tuple[int, int]]:
        """Find excerpts that contain the exact letters, for languages without spaces."""
        safe = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        with self._open(writes=False) as db:
            self._choose(db, names)
            rows = db.execute(
                "SELECT excerpts.rowid, document_id FROM excerpts "
                "JOIN temp.chosen ON chosen.id = document_id "
                "WHERE text LIKE ? ESCAPE '\\' ORDER BY excerpts.rowid",
                (f"%{safe}%",),
            )
            return [tuple(row) for row in rows]

    def excerpts(self, found: list[tuple[int, int]]) -> list[dict]:
        """Return the text and the place of some search results, in the same order."""
        with self._open(writes=False) as db:
            rows = [
                db.execute(
                    "SELECT excerpts.document_id, excerpts.text, section, part, title FROM excerpts "
                    "JOIN sections ON sections.document_id = excerpts.document_id "
                    "AND sections.number = excerpts.section "
                    "WHERE excerpts.rowid = ? AND excerpts.document_id = ?",
                    ids,
                ).fetchone()
                for ids in found
            ]
        return [dict(row) for row in rows if row is not None]

    def _choose(self, db: sqlite3.Connection, names: dict[int, str]) -> None:
        db.execute("PRAGMA temp_store = MEMORY")
        db.execute("CREATE TABLE temp.chosen (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
        db.executemany("INSERT INTO temp.chosen VALUES (?, ?)", names.items())

    # Cleaning up

    def keep_only(self, folder_ids: set[str]) -> None:
        """Delete documents from folders that nobody may read any more."""
        with self._open() as db:
            for row in db.execute("SELECT id, folder_id FROM documents").fetchall():
                if row["folder_id"] not in folder_ids:
                    self._delete(db, row["id"])

    def delete_old(self) -> None:
        """Delete documents that nobody has used for a month."""
        with self._open() as db:
            oldest = time.time() - KEEP_UNUSED_SECONDS
            for row in db.execute(
                "SELECT id FROM documents WHERE updated < ?", (oldest,)
            ).fetchall():
                self._delete(db, row["id"])

    def _find(self, db, folder_id: str, revision: str, ending: str) -> sqlite3.Row | None:
        return db.execute(
            "SELECT * FROM documents WHERE folder_id = ? AND revision = ? AND ending = ?",
            (folder_id, revision, ending),
        ).fetchone()

    def _delete(self, db: sqlite3.Connection, document_id: int) -> None:
        db.execute("DELETE FROM excerpts WHERE document_id = ?", (document_id,))
        db.execute("DELETE FROM documents WHERE id = ?", (document_id,))


def _document(row: sqlite3.Row) -> dict:
    return dict(row) | {"info": json.loads(row["info"]), "claimed": False}
