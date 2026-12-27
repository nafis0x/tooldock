"""Connects and disconnects AI apps, and manages which folders they can read."""

import secrets
import sys
from pathlib import Path

from tooldock.connect.app import connection_in
from tooldock.connect.apps import APPS, COMMAND_LINE
from tooldock.connect.settings_file import ManualStepNeeded
from tooldock.errors import INVALID_INPUT, ToolDockError
from tooldock.permissions.commands import CommandPermissions
from tooldock.permissions.folders import Folder, FolderPermissions
from tooldock.storage.cache import DocumentCache
from tooldock.storage.database import Database
from tooldock.storage.runs import RunStore
from tooldock.system.helper import delete_old_helpers, helper_folder
from tooldock.system.log import log_error


def _is_this_tooldock(command: str) -> bool:
    """Say whether an entry starts this installation, directly or through its helper."""
    return command == sys.executable or Path(command).is_relative_to(helper_folder())


class Manager:
    """Used by setup and the command line."""

    def __init__(self, database: Database | None = None):
        self.database = database or Database()
        self.permissions = FolderPermissions(self.database)
        self.commands = CommandPermissions(self.database)

    def connection_for(self, app_name: str) -> str | None:
        for connection in self.database.connections():
            if connection["app"] == app_name:
                return connection["id"]
        return None

    def prepare_connection(self, app_name: str) -> str:
        """Return the app's connection ID, creating it the first time."""
        existing = self.connection_for(app_name)
        if existing:
            return existing
        connection_id = f"{app_name}-{secrets.token_hex(8)}"
        self.database.add_connection(connection_id, app_name)
        return connection_id

    def is_foreign(self, app_name: str) -> bool:
        """Say whether the app has a 'tooldock' entry that ToolDock did not make."""
        entry = APPS[app_name].entry()
        return entry is not None and connection_in(entry) is None

    def connect(self, app_name: str) -> bool:
        """Connect an app. Returns False when it was already set up."""
        app = APPS[app_name]
        connection_id = self.prepare_connection(app_name)
        current = app.entry()
        wanted = app.new_entry(connection_id)
        if current and all(current.get(key) == value for key, value in wanted.items()):
            return False
        app.connect(connection_id)
        return True

    def refresh_entries(self) -> None:
        """After an update, bring ToolDock's own entries in the AI apps up to date."""
        in_use = set()
        for row in self.database.connections():
            app = APPS.get(row["app"])
            if app is None:
                continue
            try:
                entry = app.entry() or {}
                wanted = app.new_entry(row["id"])
                if (
                    connection_in(entry) == row["id"]
                    and _is_this_tooldock(str(entry.get("command", "")))
                    and any(entry.get(key) != value for key, value in wanted.items())
                ):
                    app.connect(row["id"])
                in_use.add(str((app.entry() or {}).get("command", "")))
            except ManualStepNeeded as problem:
                log_error(f"refresh {row['app']}", problem)
                return  # Keep every helper, because this app may still use an old one.
        delete_old_helpers(in_use)

    def disconnect(self, app_name: str) -> str | None:
        """Remove access first, then the app's entry. Returns a note if the user must finish it."""
        connection_id = self.connection_for(app_name)
        if connection_id:
            self.database.remove_connection(connection_id)
            self._delete_unused_indexes()
        app = APPS[app_name]
        try:
            if connection_in(app.entry()):
                app.disconnect()
        except ManualStepNeeded as problem:
            return f"{problem} Access is off. Remove the tooldock entry when you can."
        return None

    def allow(self, folder: str | Path, app_name: str | None = None) -> tuple[Folder, list[str]]:
        """Allow a folder for one app, or for every connected app."""
        if app_name:
            connection_id = self.connection_for(app_name)
            if connection_id is None:
                raise ToolDockError(
                    INVALID_INPUT, f"{app_name} is not connected. Run: tooldock connect {app_name}"
                )
            targets = {app_name: connection_id}
        else:
            self.prepare_connection(COMMAND_LINE)
            targets = {row["app"]: row["id"] for row in self.database.connections()}
        allowed = [
            self.permissions.allow(connection_id, folder) for connection_id in targets.values()
        ]
        return allowed[0], list(targets)

    def revoke(self, folder: str | Path, app_name: str | None = None) -> list[str]:
        """Remove folder access and return the apps that lost it."""
        lost = [
            row["app"]
            for row in self.database.connections() + self.database.websites()
            if app_name in (None, row["app"]) and self.permissions.revoke(row["id"], folder)
        ]
        self._delete_unused_indexes()
        return lost

    def allow_website(self, connection_id: str, folder: str | Path) -> None:
        """Let one website read a folder. Local apps are not affected."""
        self._check_website(connection_id)
        self.permissions.allow(connection_id, folder)

    def revoke_website(self, connection_id: str, folder: str | Path) -> None:
        self._check_website(connection_id)
        self.permissions.revoke(connection_id, folder)
        self._delete_unused_indexes()

    def disconnect_website(self, connection_id: str) -> None:
        self._check_website(connection_id)
        self.database.remove_connection(connection_id)
        self._delete_unused_indexes()

    def _check_website(self, connection_id: str) -> None:
        if connection_id not in {row["id"] for row in self.database.websites()}:
            raise ToolDockError(INVALID_INPUT, "This website is not connected.")

    def allow_commands(self, folder: str | Path, app_name: str | None = None) -> list[str]:
        """Let apps that can read a folder run any command there."""
        return self._change_commands(folder, app_name, self.commands.turn_on)

    def stop_commands(self, folder: str | Path, app_name: str | None = None) -> list[str]:
        """Stop commands in a folder. The logs stay visible to the user, but not to the apps."""
        return self._change_commands(folder, app_name, self.commands.turn_off)

    def _change_commands(self, folder: str | Path, app_name: str | None, change) -> list[str]:
        changed = []
        for row in self.database.connections():
            found = self.permissions.find_allowed(row["id"], folder)
            if app_name in (None, row["app"]) and found and change(row["id"], found) is not False:
                changed.append(row["app"])
        return changed

    def _delete_unused_indexes(self) -> None:
        self.database.delete_unused_folders()
        RunStore(self.database).delete()
        DocumentCache().keep_only(self.database.folder_ids())
