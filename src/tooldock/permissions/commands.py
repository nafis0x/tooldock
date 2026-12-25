"""Decides which commands each AI app may run. The user answers for every new command."""

import json
import time
from dataclasses import asdict, dataclass

from tooldock.errors import (
    ACCESS_DENIED,
    APPROVAL_DENIED,
    APPROVAL_REQUIRED,
    ToolDockError,
    access_denied,
)
from tooldock.storage.database import Database

WAITING_SECONDS = 3600  # An unanswered request disappears after this.
ANSWER_SECONDS = 600  # "Once" and "deny" stop counting after this.


@dataclass(frozen=True)
class CommandRequest:
    """Everything an approval covers. Any difference needs a new approval."""

    command: list[str]
    program: str  # The full path of the program that will really start.
    subfolder: str = ""
    chooses_tests: bool = False  # The AI may also pick which tests to run.

    def key(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, sort_keys=True)


@dataclass(frozen=True)
class WaitingRequest:
    id: int
    app: str
    folder: str
    request: CommandRequest


class CommandPermissions:
    def __init__(self, database: Database):
        self.database = database

    def turn_on(self, connection_id: str, folder_id: str) -> None:
        """Let an app ask to run commands in a folder it can already read."""
        connection = self.database.connection(connection_id)
        if connection is None or connection["website"]:
            raise ToolDockError(ACCESS_DENIED, "Websites can never run commands.")
        with self.database.open() as db:
            db.execute(
                "INSERT OR IGNORE INTO command_folders VALUES (?, ?)", (connection_id, folder_id)
            )

    def turn_off(self, connection_id: str, folder_id: str) -> bool:
        """Stop commands in a folder and forget every approval for it."""
        with self.database.open() as db:
            done = db.execute(
                "DELETE FROM command_folders WHERE connection_id = ? AND folder_id = ?",
                (connection_id, folder_id),
            )
            return done.rowcount > 0

    def is_on(self, connection_id: str, folder_id: str) -> bool:
        with self.database.open() as db:
            return _is_on(db, connection_id, folder_id)

    def check_on(self, connection_id: str, folder_id: str) -> None:
        if not self.is_on(connection_id, folder_id):
            raise _commands_are_off()

    def use_approval(self, connection_id: str, folder_id: str, request: CommandRequest) -> None:
        """Return if the command may start now. A 'once' answer is used up by this."""
        with self.database.open() as db:
            db.execute(
                "DELETE FROM approvals WHERE answer = 'waiting' AND updated < ?",
                (time.time() - WAITING_SECONDS,),
            )
            if not _is_on(db, connection_id, folder_id):
                raise _commands_are_off()
            row = db.execute(
                "SELECT * FROM approvals WHERE connection_id = ? AND folder_id = ? AND request = ?",
                (connection_id, folder_id, request.key()),
            ).fetchone()
            if row is not None:
                fresh = time.time() - row["updated"] < ANSWER_SECONDS
                if row["answer"] == "always":
                    return
                if row["answer"] == "once" and fresh:
                    db.execute("DELETE FROM approvals WHERE id = ?", (row["id"],))
                    return
                if row["answer"] == "deny" and fresh:
                    raise_later = _denied()
                else:
                    raise_later = _needs_approval()
                    if row["answer"] != "waiting":
                        db.execute(
                            "UPDATE approvals SET answer = 'waiting', updated = ? WHERE id = ?",
                            (time.time(), row["id"]),
                        )
            else:
                raise_later = _needs_approval()
                db.execute(
                    "INSERT INTO approvals (connection_id, folder_id, request, answer, updated) "
                    "VALUES (?, ?, ?, 'waiting', ?)",
                    (connection_id, folder_id, request.key(), time.time()),
                )
        # Raised after the block above, so the waiting request is saved first.
        raise raise_later

    def waiting(self) -> list[WaitingRequest]:
        return self._list("waiting", time.time() - WAITING_SECONDS)

    def always(self) -> list[WaitingRequest]:
        return self._list("always", 0)

    def answer(self, approval_id: int, answer: str) -> bool:
        """Save the user's answer: once, always or deny. False if the request is gone."""
        with self.database.open() as db:
            done = db.execute(
                "UPDATE approvals SET answer = ?, updated = ? WHERE id = ? AND answer = 'waiting'",
                (answer, time.time(), approval_id),
            )
            return done.rowcount > 0

    def forget(self, approval_id: int) -> None:
        """Take back an "always" answer. The app has to ask again."""
        with self.database.open() as db:
            db.execute("DELETE FROM approvals WHERE id = ? AND answer = 'always'", (approval_id,))

    def _list(self, answer: str, since: float) -> list[WaitingRequest]:
        with self.database.open() as db:
            rows = db.execute(
                "SELECT approvals.id, approvals.request, connections.app, folders.path "
                "FROM approvals JOIN connections ON connections.id = approvals.connection_id "
                "JOIN folders ON folders.id = approvals.folder_id "
                "WHERE approvals.answer = ? AND approvals.updated >= ? ORDER BY approvals.id",
                (answer, since),
            )
            return [
                WaitingRequest(
                    row["id"], row["app"], row["path"], CommandRequest(**json.loads(row["request"]))
                )
                for row in rows
            ]


def _is_on(db, connection_id: str, folder_id: str) -> bool:
    row = db.execute(
        "SELECT 1 FROM command_folders WHERE connection_id = ? AND folder_id = ?",
        (connection_id, folder_id),
    ).fetchone()
    return row is not None


def _commands_are_off() -> ToolDockError:
    return ToolDockError(
        ACCESS_DENIED,
        "Commands are off for this folder. The user can run: tooldock allow-commands FOLDER",
    )


def _needs_approval() -> ToolDockError:
    return ToolDockError(
        APPROVAL_REQUIRED,
        "Nothing was run. Ask the user to run 'tooldock approve' in a terminal, "
        "then send exactly the same request again.",
        retryable=True,
    )


def _denied() -> ToolDockError:
    return ToolDockError(APPROVAL_DENIED, "The user refused this command. Do not request it again.")


def unknown_run() -> ToolDockError:
    """Used for missing runs and for runs of other apps, so they cannot be told apart."""
    error = access_denied()
    error.message = "No such run, or it is not allowed."
    return error
