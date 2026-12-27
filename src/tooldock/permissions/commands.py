"""Decides which AI apps may run commands. The user answers once for each app and folder."""

import json
import time
from dataclasses import dataclass

from tooldock.errors import (
    ACCESS_DENIED,
    APPROVAL_DENIED,
    APPROVAL_REQUIRED,
    ToolDockError,
    access_denied,
)
from tooldock.storage.database import Database
from tooldock.system.program import is_desktop_app

WAITING_SECONDS = 3600  # A question nobody answered disappears after this.
WARNING = "It can run any command. A command can also change or delete files outside this folder."


@dataclass(frozen=True)
class Question:
    """An app that wants to run commands in a folder, and the first command it wants to run."""

    id: int
    app: str
    folder: str
    subfolder: str
    command: list[str]


class CommandPermissions:
    def __init__(self, database: Database):
        self.database = database

    def turn_on(self, connection_id: str, folder_id: str) -> None:
        """Let an app run any command in a folder it can already read."""
        with self.database.open(changes=True) as db:
            _turn_on(db, connection_id, folder_id)

    def turn_off(self, connection_id: str, folder_id: str) -> bool:
        """Stop commands in a folder. The app cannot ask again. Only the user can turn it on."""
        with self.database.open() as db:
            done = db.execute(
                "DELETE FROM command_folders WHERE connection_id = ? AND folder_id = ?",
                (connection_id, folder_id),
            )
            if done.rowcount:
                _save_question(db, connection_id, folder_id, "", [], "no")
            return done.rowcount > 0

    def is_on(self, connection_id: str, folder_id: str) -> bool:
        with self.database.open() as db:
            return _is_on(db, connection_id, folder_id)

    def ask(
        self, connection_id: str, folder_id: str, subfolder: str, command: list[str]
    ) -> float | None:
        """Return None if the app may run commands here. Otherwise ask the user.

        Returns when the user was first asked, so the caller can wait for the answer.
        """
        with self.database.open() as db:
            known, asked = _look_up(db, connection_id, folder_id)
        if known:
            return asked
        with self.database.open(changes=True) as db:
            # Another command may have asked in the meantime.
            known, asked = _look_up(db, connection_id, folder_id)
            if known:
                return asked
            _check_connection(db, connection_id)
            return _save_question(db, connection_id, folder_id, subfolder, command, "waiting")

    def waiting(self) -> list[Question]:
        with self.database.open() as db:
            rows = db.execute(
                "SELECT command_requests.*, connections.app, folders.path FROM command_requests "
                "JOIN connections ON connections.id = command_requests.connection_id "
                "JOIN folders ON folders.id = command_requests.folder_id "
                "WHERE answer = 'waiting' AND asked >= ? ORDER BY command_requests.id",
                (time.time() - WAITING_SECONDS,),
            )
            return [
                Question(
                    row["id"], row["app"], row["path"], row["subfolder"], json.loads(row["command"])
                )
                for row in rows
            ]

    def answer(self, question_id: int, allow: bool) -> bool:
        """Save the user's answer. False if the question is gone."""
        with self.database.open(changes=True) as db:
            row = db.execute(
                "SELECT * FROM command_requests WHERE id = ? AND answer = 'waiting'", (question_id,)
            ).fetchone()
            if row is None:
                return False
            if allow:
                _turn_on(db, row["connection_id"], row["folder_id"])
            else:
                db.execute("UPDATE command_requests SET answer = 'no' WHERE id = ?", (row["id"],))
            return True


def _look_up(db, connection_id: str, folder_id: str) -> tuple[bool, float | None]:
    """Return whether the user was asked, and since when an open question is waiting.

    (True, None) means that commands are on.
    """
    if _is_on(db, connection_id, folder_id):
        return True, None
    row = db.execute(
        "SELECT * FROM command_requests WHERE connection_id = ? AND folder_id = ?",
        (connection_id, folder_id),
    ).fetchone()
    if row is None:
        return False, None
    if row["answer"] == "no":
        raise _commands_are_off()
    is_open = time.time() - row["asked"] < WAITING_SECONDS
    return is_open, row["asked"] if is_open else None


def _turn_on(db, connection_id: str, folder_id: str) -> None:
    _check_connection(db, connection_id)
    where = (connection_id, folder_id)
    db.execute("INSERT OR IGNORE INTO command_folders VALUES (?, ?)", where)
    db.execute("DELETE FROM command_requests WHERE connection_id = ? AND folder_id = ?", where)


def _check_connection(db, connection_id: str) -> None:
    row = db.execute(
        "SELECT website FROM connections WHERE id = ? AND removed_at IS NULL", (connection_id,)
    ).fetchone()
    if row is None or row["website"]:
        raise ToolDockError(ACCESS_DENIED, "Websites can never run commands.")


def _save_question(
    db, connection_id: str, folder_id: str, subfolder: str, command: list[str], answer: str
) -> float:
    asked = time.time()
    db.execute(
        "INSERT OR REPLACE INTO command_requests "
        "(connection_id, folder_id, subfolder, command, answer, asked) VALUES (?, ?, ?, ?, ?, ?)",
        (
            connection_id,
            folder_id,
            subfolder,
            json.dumps(command, ensure_ascii=False),
            answer,
            asked,
        ),
    )
    return asked


def _is_on(db, connection_id: str, folder_id: str) -> bool:
    row = db.execute(
        "SELECT 1 FROM command_folders WHERE connection_id = ? AND folder_id = ?",
        (connection_id, folder_id),
    ).fetchone()
    return row is not None


def _commands_are_off() -> ToolDockError:
    how = (
        "open ToolDock, go to Folders and turn on Run commands"
        if is_desktop_app()
        else "run: tooldock allow-commands FOLDER"
    )
    return ToolDockError(
        APPROVAL_DENIED,
        f"The user turned off commands in this folder. Nothing was run. The user can {how}",
    )


def needs_answer() -> ToolDockError:
    how = (
        "open ToolDock, go to Approvals and click Allow"
        if is_desktop_app()
        else "run: tooldock approve"
    )
    return ToolDockError(
        APPROVAL_REQUIRED,
        "Nothing was run yet. Commands in this folder need one yes from the user. "
        f"Ask the user to {how}. Then send the same request again.",
        retryable=True,
    )


def unknown_run() -> ToolDockError:
    """Used for missing runs and for runs of other apps, so they cannot be told apart."""
    error = access_denied()
    error.message = "No such run, or it is not allowed."
    return error
