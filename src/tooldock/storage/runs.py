"""Remembers commands that were run. The logs themselves are files next to the settings."""

import json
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
        with self.database.open() as db:
            if only is not None:
                chosen, values = "id = ?", (only,)
            elif everything:
                chosen, values = "1", ()
            else:
                chosen = (
                    "(updated < ? OR NOT EXISTS (SELECT 1 FROM command_folders AS allowed "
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
