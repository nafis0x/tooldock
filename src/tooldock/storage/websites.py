"""Remembers which websites signed in. Tokens are saved only as hashes."""

import hashlib
import json
import time

from tooldock.storage.database import Database

MAX_WAITING_CLIENTS = 50
WAITING_SECONDS = 3600


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class WebsiteStore:
    def __init__(self, database: Database):
        self.database = database

    def add_client(self, client_id: str, info: dict) -> bool:
        """Remember a website's registration. Returns False when too many never signed in."""
        with self.database.open() as db:
            unused = "id NOT IN (SELECT client_id FROM website_tokens)"
            db.execute(
                f"DELETE FROM website_clients WHERE created < ? AND {unused}",
                (time.time() - WAITING_SECONDS,),
            )
            waiting = db.execute(f"SELECT COUNT(*) FROM website_clients WHERE {unused}").fetchone()[
                0
            ]
            if waiting >= MAX_WAITING_CLIENTS:
                return False
            db.execute(
                "INSERT INTO website_clients VALUES (?, ?, ?)",
                (client_id, json.dumps(info), time.time()),
            )
            return True

    def client(self, client_id: str) -> dict | None:
        with self.database.open() as db:
            row = db.execute(
                "SELECT info FROM website_clients WHERE id = ?", (client_id,)
            ).fetchone()
            return json.loads(row["info"]) if row else None

    def add_token(
        self,
        token: str,
        kind: str,
        connection_id: str,
        client_id: str,
        resource: str,
        seconds: float,
    ) -> None:
        with self.database.open() as db:
            db.execute("DELETE FROM website_tokens WHERE expires < ?", (time.time(),))
            db.execute(
                "INSERT INTO website_tokens VALUES (?, ?, ?, ?, ?, ?, NULL)",
                (
                    token_hash(token),
                    kind,
                    connection_id,
                    client_id,
                    resource,
                    time.time() + seconds,
                ),
            )

    def token(self, token: str, kind: str) -> dict | None:
        """Return a token that has not expired and whose website is still connected."""
        with self.database.open() as db:
            row = db.execute(
                "SELECT website_tokens.* FROM website_tokens "
                "JOIN connections ON connections.id = website_tokens.connection_id "
                "WHERE hash = ? AND kind = ? AND expires > ? AND removed_at IS NULL",
                (token_hash(token), kind, time.time()),
            ).fetchone()
            return dict(row) if row else None

    def mark_used(self, token: str) -> None:
        """Note the first use of a refresh token, which should be its only one."""
        with self.database.open() as db:
            db.execute(
                "UPDATE website_tokens SET used = ? WHERE hash = ? AND used IS NULL",
                (time.time(), token_hash(token)),
            )

    def delete_tokens(self, connection_id: str) -> None:
        with self.database.open() as db:
            db.execute("DELETE FROM website_tokens WHERE connection_id = ?", (connection_id,))
