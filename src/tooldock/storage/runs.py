"""Remembers commands that were run. The logs themselves are files next to the settings."""

import json
import secrets
import shutil
import time
from pathlib import Path

from tooldock.storage.database import Database

SILENT_SECONDS = 20  # A run whose ToolDock has been quiet this long was interrupted.
KEEP_SECONDS = 7 * 24 * 3600


class RunStore:
    def __init__(self, database: Database):
        self.database = database

    def folder(self, run_id: str) -> Path:
        return self.database.path.parent / "runs" / run_id

    def add(self, run_id: str, connection_id: str, folder_id: str, command: str) -> None:
        with self.database.open() as db:
            db.execute(
                "INSERT INTO runs (id, connection_id, folder_id, command, status, started, updated) "
                "VALUES (?, ?, ?, ?, 'running', ?, ?)",
                (run_id, connection_id, folder_id, command, time.time(), time.time()),
            )

    def add_blocked(self, connection_id: str, folder_id: str, command: str) -> None:
        """Remember a command that did not run because the user turned commands off."""
        with self.database.open() as db:
            same = "connection_id = ? AND folder_id = ? AND command = ? AND status = 'blocked'"
            db.execute(f"DELETE FROM runs WHERE {same}", (connection_id, folder_id, command))
        self._add_finished(connection_id, folder_id, command, "blocked", None, {})

    def add_document(
        self, connection_id: str, folder_id: str, what: str, sent: int, full: int
    ) -> None:
        """Remember that a document was used, without its name."""
        self._add_finished(
            connection_id, folder_id, what, "document", sent, {"log_tokens": full} if full else {}
        )

    def _add_finished(self, connection_id, folder_id, text, status, sent, result) -> None:
        with self.database.open() as db:
            db.execute(
                "INSERT INTO runs (id, connection_id, folder_id, command, status, started, updated,"
                " sent_tokens, result) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    f"run-{secrets.token_hex(5)}",
                    connection_id,
                    folder_id,
                    text,
                    status,
                    time.time(),
                    time.time(),
                    sent,
                    json.dumps(result),
                ),
            )

    def add_sent(self, run_id: str, tokens: int) -> None:
        """Count what the AI was sent about a run."""
        with self.database.open() as db:
            db.execute(
                "UPDATE runs SET sent_tokens = COALESCE(sent_tokens, 0) + ? WHERE id = ?",
                (tokens, run_id),
            )

    def last_tests(self, run_id: str, place: str) -> str | None:
        """Return the newest earlier run of the same tests in the same folder, if it finished."""
        with self.database.open() as db:
            rows = db.execute(
                "SELECT before.id, before.result FROM runs AS before JOIN runs AS this "
                "ON before.connection_id = this.connection_id AND before.command = this.command "
                "AND before.folder_id = this.folder_id WHERE this.id = ? AND before.id != this.id "
                "AND before.status IN ('completed', 'failed') ORDER BY before.started DESC LIMIT 20",
                (run_id,),
            ).fetchall()
        for row in rows:
            result = json.loads(row["result"])
            outcome = (result.get("tests") or {}).get("outcome")
            if result.get("all_tests_in") == place and outcome in ("passed", "failed"):
                return row["id"]
        return None

    def newest_tests(
        self, connection_id: str, folder_id: str, command: str, place: str
    ) -> str | None:
        """Return the newest run of this command that knows which tests still fail."""
        with self.database.open() as db:
            rows = db.execute(
                "SELECT id, result FROM runs WHERE connection_id = ? AND folder_id = ? "
                "AND command = ? AND status != 'running' ORDER BY started DESC LIMIT 20",
                (connection_id, folder_id, command),
            ).fetchall()
        return next(
            (row["id"] for row in rows if json.loads(row["result"]).get("tests_in") == place), None
        )

    def still_running(self, run_id: str) -> bool:
        """Report that a run is alive. Returns False when someone asked to stop it."""
        with self.database.open() as db:
            db.execute("UPDATE runs SET updated = ? WHERE id = ?", (time.time(), run_id))
            row = db.execute("SELECT stop_requested FROM runs WHERE id = ?", (run_id,)).fetchone()
            return row is not None and not row["stop_requested"]

    def finish(self, run_id: str, status: str, result: dict) -> None:
        with self.database.open() as db:
            db.execute(
                "UPDATE runs SET status = ?, result = ?, updated = ? WHERE id = ?",
                (status, json.dumps(result, ensure_ascii=False), time.time(), run_id),
            )

    def request_stop(self, run_id: str) -> None:
        with self.database.open() as db:
            db.execute("UPDATE runs SET stop_requested = 1 WHERE id = ?", (run_id,))

    def get(self, run_id: str) -> dict | None:
        """Return a run. One that lost its ToolDock is marked as interrupted, never as finished."""
        with self.database.open() as db:
            db.execute(
                "UPDATE runs SET status = 'interrupted' WHERE id = ? AND status = 'running' "
                "AND updated < ?",
                (run_id, time.time() - SILENT_SECONDS),
            )
            row = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            return dict(row) | {"result": json.loads(row["result"])} if row else None

    def recent(self, limit: int = 20) -> list[dict]:
        with self.database.open() as db:
            rows = db.execute(
                "SELECT id FROM runs ORDER BY started DESC LIMIT ?", (limit,)
            ).fetchall()
        return [run for row in rows if (run := self.get(row["id"]))]

    def delete(self, *, everything: bool = False, only: str | None = None) -> int:
        """Delete finished runs: all, one, or those that are old or no longer allowed."""
        now = time.time()
        with self.database.open(changes=True) as db:
            if only is not None:
                chosen, values = "id = ?", (only,)
            elif everything:
                chosen, values = "1", ()
            else:
                chosen = (
                    "(updated < ? OR NOT EXISTS (SELECT 1 FROM grants AS allowed "
                    "WHERE allowed.connection_id = runs.connection_id "
                    "AND allowed.folder_id = runs.folder_id))"
                )
                values = (now - KEEP_SECONDS,)
            rows = db.execute(
                f"SELECT id FROM runs WHERE (status != 'running' OR updated < ?) AND {chosen}",
                (now - SILENT_SECONDS, *values),
            ).fetchall()
            db.executemany("DELETE FROM runs WHERE id = ?", [(row["id"],) for row in rows])
        for row in rows:
            shutil.rmtree(self.folder(row["id"]), ignore_errors=True)
        return len(rows)
