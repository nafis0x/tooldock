"""What ToolDock needs to know about each AI app."""

import json
import os
import sys
from pathlib import Path

from tooldock.connect.settings_file import get_entry, set_entry
from tooldock.system.helper import helper
from tooldock.system.program import own_command

ENTRY_NAME = "tooldock"
RELOAD_VSCODE = (
    f"In VS Code: press {'Cmd' if sys.platform == 'darwin' else 'Ctrl'}+Shift+P, type "
    "Reload Window and press Enter. Then open your chat again."
)
IN_TERMINAL = "In a terminal: close it and start it again."


def start_command(connection_id: str) -> list[str]:
    """The command an AI app runs to start ToolDock. Full paths work without the user's PATH."""
    program = helper()
    if program is None:
        return own_command("serve", "--connection", connection_id)
    return [str(program), "serve", "--connection", connection_id, "--engine", sys.executable]


class App:
    """An AI app that keeps its MCP servers in a JSON file. Other apps override the methods."""

    name = ""
    title = ""
    section = "mcpServers"
    after_connecting = "Restart it to load ToolDock."
    # What the user does when open chats lost ToolDock, for example after an update.
    restart_steps: tuple[str, ...] = ("Close it and start it again.",)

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

    def full_entry(self, connection_id: str) -> dict:
        """The new entry, with what the user or the app added to ToolDock's entry before."""
        current = self.entry() or {}
        added = current if connection_in(current) == connection_id else {}
        return {**added, **self.new_entry(connection_id)}

    def connect(self, connection_id: str) -> None:
        set_entry(self.settings_path(), self.section, ENTRY_NAME, self.full_entry(connection_id))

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
