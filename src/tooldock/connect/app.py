"""What ToolDock needs to know about each AI app."""

import json
import os
import sys
from pathlib import Path

from tooldock.connect.settings_file import get_entry, set_entry

ENTRY_NAME = "tooldock"


def start_command(connection_id: str) -> list[str]:
    """The command an AI app runs to start ToolDock. Full paths work without the user's PATH.

    -P stops Python from loading files out of whatever project the AI app has open.
    """
    return [sys.executable, "-P", "-m", "tooldock", "serve", "--connection", connection_id]


class App:
    """An AI app that keeps its MCP servers in a JSON file. Other apps override the methods."""

    name = ""
    title = ""
    section = "mcpServers"
    after_connecting = "Restart it to load ToolDock."

    def settings_path(self) -> Path:
        raise NotImplementedError

    def is_installed(self) -> bool:
        return self.settings_path().parent.is_dir()

    def entry(self) -> dict | None:
        """Return the current ToolDock entry, if there is one."""
        return get_entry(self.settings_path(), self.section, ENTRY_NAME)

    def new_entry(self, connection_id: str) -> dict:
        command, *arguments = start_command(connection_id)
        return {"command": command, "args": arguments}

    def connect(self, connection_id: str) -> None:
        set_entry(self.settings_path(), self.section, ENTRY_NAME, self.new_entry(connection_id))

    def disconnect(self) -> None:
        set_entry(self.settings_path(), self.section, ENTRY_NAME, None)

    def change_text(self, connection_id: str) -> str:
        """Describe the change before it is made."""
        return f"Add a ToolDock entry to {self.settings_path()}"

    def manual_text(self, connection_id: str) -> str:
        entry = {self.section: {ENTRY_NAME: self.new_entry(connection_id)}}
        return f"Add this to {self.settings_path()}:\n{json.dumps(entry, indent=2)}"


def connection_in(entry: dict | None) -> str | None:
    """Return the connection ID from an entry, or None if ToolDock did not make it."""
    arguments = (entry or {}).get("args")
    if isinstance(arguments, list) and "serve" in arguments and "--connection" in arguments[:-1]:
        return str(arguments[arguments.index("--connection") + 1])
    return None


def roaming_folder() -> Path:
    """Where desktop apps keep user settings."""
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
