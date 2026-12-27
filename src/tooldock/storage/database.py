"""Saves AI app connections, folder permissions, settings and usage counts."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from tooldock.errors import SETTINGS_BUSY, SETTINGS_DAMAGED, ToolDockError
from tooldock.system.paths import data_folder

# Each entry upgrades the settings by one version. Add new entries, never change old ones.
UPGRADES = (
    """
CREATE TABLE connections (
    id TEXT PRIMARY KEY,
    app TEXT NOT NULL,
    created_at TEXT NOT NULL,
    removed_at TEXT
);
CREATE TABLE folders (
    id TEXT PRIMARY KEY,
    path TEXT NOT NULL UNIQUE
);
CREATE TABLE grants (
    connection_id TEXT NOT NULL REFERENCES connections(id),
    folder_id TEXT NOT NULL REFERENCES folders(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    PRIMARY KEY (connection_id, folder_id)
);
CREATE TABLE settings (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE usage (
    local_date TEXT NOT NULL,
    app TEXT NOT NULL,
    tool TEXT NOT NULL,
    calls INTEGER NOT NULL,
    sent_tokens INTEGER NOT NULL,
    full_tokens INTEGER NOT NULL,
    PRIMARY KEY (local_date, app, tool)
);
""",
    """
CREATE TABLE command_folders (
    connection_id TEXT NOT NULL,
    folder_id TEXT NOT NULL,
    PRIMARY KEY (connection_id, folder_id),
    FOREIGN KEY (connection_id, folder_id) REFERENCES grants(connection_id, folder_id)
        ON DELETE CASCADE
);
CREATE TABLE approvals (
    id INTEGER PRIMARY KEY,
    connection_id TEXT NOT NULL,
    folder_id TEXT NOT NULL,
    request TEXT NOT NULL,
    answer TEXT NOT NULL,
    updated REAL NOT NULL,
    UNIQUE (connection_id, folder_id, request),
    FOREIGN KEY (connection_id, folder_id) REFERENCES command_folders(connection_id, folder_id)
        ON DELETE CASCADE
);
CREATE TABLE runs (
    id TEXT PRIMARY KEY,
    connection_id TEXT NOT NULL,
    folder_id TEXT NOT NULL,
    command TEXT NOT NULL,
    status TEXT NOT NULL,
    started REAL NOT NULL,
    updated REAL NOT NULL,
    stop_requested INTEGER NOT NULL DEFAULT 0,
    result TEXT NOT NULL DEFAULT '{}'
);
""",
    """
ALTER TABLE connections ADD COLUMN website INTEGER NOT NULL DEFAULT 0;
CREATE TABLE website_clients (
    id TEXT PRIMARY KEY,
    info TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE website_tokens (
    hash TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    connection_id TEXT NOT NULL REFERENCES connections(id),
    client_id TEXT NOT NULL REFERENCES website_clients(id) ON DELETE CASCADE,
    resource TEXT NOT NULL,
    expires REAL NOT NULL,
    used REAL
);
""",
    # Commands need one yes for each app and folder. Older versions asked about every command,
    # so an old "on" was not a yes to everything. It is turned off, and the app asks again.
    """
DROP TABLE approvals;
DELETE FROM command_folders;
CREATE TABLE command_requests (
    id INTEGER PRIMARY KEY,
    connection_id TEXT NOT NULL,
    folder_id TEXT NOT NULL,
    subfolder TEXT NOT NULL,
    command TEXT NOT NULL,
    answer TEXT NOT NULL,
    asked REAL NOT NULL,
    UNIQUE (connection_id, folder_id),
    FOREIGN KEY (connection_id, folder_id) REFERENCES grants(connection_id, folder_id)
        ON DELETE CASCADE
);
ALTER TABLE runs ADD COLUMN sent_tokens INTEGER;
ALTER TABLE usage ADD COLUMN seconds REAL NOT NULL DEFAULT 0;
DELETE FROM usage WHERE tool = 'tool_instructions' AND NOT EXISTS (
    SELECT 1 FROM usage AS used WHERE used.local_date = usage.local_date
    AND used.app = usage.app AND used.tool != 'tool_instructions'
);
INSERT INTO usage
    SELECT date(runs.started, 'unixepoch', 'localtime'), connections.app, 'command_finished',
        COUNT(*), 0, 0, SUM(COALESCE(json_extract(runs.result, '$.seconds'), 0))
    FROM runs JOIN connections ON connections.id = runs.connection_id
    WHERE runs.status != 'running' GROUP BY 1, 2;
ALTER TABLE connections ADD COLUMN opened_at TEXT;
UPDATE connections SET opened_at = created_at WHERE app IN (SELECT app FROM usage);
""",
    # An update closes ToolDock. Until an app has started the new version, it needs a restart.
    "ALTER TABLE connections ADD COLUMN opened_version TEXT;",
)
SCHEMA_VERSION = len(UPGRADES)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Database:
    """The settings file. Several AI apps can use it at the same time."""

    def __init__(self, path: Path | None = None):
        self.path = path or data_folder() / "settings.db"

    @contextmanager
    def open(self, *, changes: bool = False) -> Iterator[sqlite3.Connection]:
        """Use the settings. Say changes=True when reading first and then changing something.

        Two apps that both read and then both want to change would block each other. With
        changes=True the second one waits for its turn instead.
        """
        connection = None
        try:
            connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            if connection.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                self._upgrade(connection)
            connection.execute("BEGIN IMMEDIATE" if changes else "BEGIN")
            yield connection
            connection.execute("COMMIT")
        except sqlite3.OperationalError as error:
            raise ToolDockError(
                SETTINGS_BUSY, "ToolDock settings could not be opened. Try again.", retryable=True
            ) from error
        except sqlite3.DatabaseError as error:
            raise ToolDockError(
                SETTINGS_DAMAGED,
                "ToolDock settings are damaged, so access is off. Run: tooldock doctor",
            ) from error
        finally:
            if connection is not None:
                connection.close()

    def _upgrade(self, connection: sqlite3.Connection) -> None:
        connection.execute("BEGIN IMMEDIATE")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise ToolDockError(
                SETTINGS_DAMAGED,
                "These settings come from a newer ToolDock. Please update ToolDock.",
            )
        for upgrade in UPGRADES[version:]:
            for statement in upgrade.split(";"):
                if statement.strip():
                    connection.execute(statement)
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        connection.execute("COMMIT")

    # AI app connections

    def add_connection(self, connection_id: str, app: str, *, website: bool = False) -> None:
        with self.open() as db:
            db.execute(
                "INSERT INTO connections (id, app, created_at, website) VALUES (?, ?, ?, ?)",
                (connection_id, app, now(), website),
            )

    def connections(self) -> list[dict]:
        """Return apps on this computer. Websites are separate, so they never share permissions."""
        return self._connections(website=False)

    def websites(self) -> list[dict]:
        return self._connections(website=True)

    def _connections(self, *, website: bool) -> list[dict]:
        with self.open() as db:
            rows = db.execute(
                "SELECT * FROM connections WHERE removed_at IS NULL AND website = ? "
                "ORDER BY app, created_at",
                (website,),
            )
            return [dict(row) for row in rows]

    def connection(self, connection_id: str) -> dict | None:
        with self.open() as db:
            row = db.execute(
                "SELECT * FROM connections WHERE id = ? AND removed_at IS NULL", (connection_id,)
            ).fetchone()
            return dict(row) if row else None

    def mark_opened(self, connection_id: str, way: str) -> None:
        """Remember that the AI app really started ToolDock, and how. See system/helper.py."""
        with self.open() as db:
            db.execute(
                "UPDATE connections SET opened_at = COALESCE(opened_at, ?), opened_version = ? "
                "WHERE id = ?",
                (now(), way, connection_id),
            )

    def remove_connection(self, connection_id: str) -> None:
        with self.open() as db:
            db.execute("DELETE FROM grants WHERE connection_id = ?", (connection_id,))
            db.execute("DELETE FROM website_tokens WHERE connection_id = ?", (connection_id,))
            db.execute("UPDATE connections SET removed_at = ? WHERE id = ?", (now(), connection_id))

    # Folder permissions

    def add_grant(self, connection_id: str, folder_id: str, path: str) -> str:
        """Allow a folder and return its ID. A folder keeps its first ID."""
        with self.open() as db:
            db.execute("INSERT OR IGNORE INTO folders (id, path) VALUES (?, ?)", (folder_id, path))
            saved = db.execute("SELECT id FROM folders WHERE path = ?", (path,)).fetchone()["id"]
            db.execute(
                "INSERT OR IGNORE INTO grants VALUES (?, ?, ?)", (connection_id, saved, now())
            )
            return saved

    def remove_grant(self, connection_id: str, folder_id: str) -> None:
        with self.open() as db:
            db.execute(
                "DELETE FROM grants WHERE connection_id = ? AND folder_id = ?",
                (connection_id, folder_id),
            )

    def grants(self, connection_id: str) -> list[dict]:
        with self.open() as db:
            rows = db.execute(
                "SELECT folders.id, folders.path FROM grants "
                "JOIN folders ON folders.id = grants.folder_id "
                "JOIN connections ON connections.id = grants.connection_id "
                "WHERE grants.connection_id = ? AND connections.removed_at IS NULL "
                "ORDER BY folders.path",
                (connection_id,),
            )
            return [dict(row) for row in rows]

    def delete_unused_folders(self) -> None:
        with self.open() as db:
            db.execute("DELETE FROM folders WHERE id NOT IN (SELECT folder_id FROM grants)")

    def folder_ids(self) -> set[str]:
        with self.open() as db:
            return {row["id"] for row in db.execute("SELECT id FROM folders")}

    # Settings

    def setting(self, name: str) -> str | None:
        with self.open() as db:
            row = db.execute("SELECT value FROM settings WHERE name = ?", (name,)).fetchone()
            return row["value"] if row else None

    def save_setting(self, name: str, value: str) -> None:
        with self.open() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (name, value))

    # Usage counts

    def add_usage(
        self,
        date: str,
        app: str,
        tool: str,
        calls: int,
        sent: int,
        full: int,
        seconds: float = 0,
    ) -> None:
        with self.open() as db:
            db.execute(
                "INSERT INTO usage VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (local_date, app, tool) DO UPDATE SET calls = calls + excluded.calls, "
                "sent_tokens = sent_tokens + excluded.sent_tokens, "
                "full_tokens = full_tokens + excluded.full_tokens, "
                "seconds = seconds + excluded.seconds",
                (date, app, tool, calls, sent, full, seconds),
            )

    def usage(self, date_prefix: str) -> list[dict]:
        """Return the counts of each day, app and tool. A prefix such as 2026-12 selects a month."""
        with self.open() as db:
            rows = db.execute(
                "SELECT * FROM usage WHERE substr(local_date, 1, ?) = ? "
                "ORDER BY local_date, app, tool",
                (len(date_prefix), date_prefix),
            )
            return [dict(row) for row in rows]

    def last_used(self) -> dict[str, str]:
        """Return the last day each app used a tool. Only loading the tool list does not count."""
        with self.open() as db:
            rows = db.execute(
                "SELECT app, MAX(local_date) AS day FROM usage "
                "WHERE tool != 'tool_instructions' GROUP BY app"
            )
            return {row["app"]: row["day"] for row in rows}

    def clear_usage(self) -> None:
        with self.open() as db:
            db.execute("DELETE FROM usage")
