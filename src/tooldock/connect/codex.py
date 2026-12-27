"""Connects Codex, which keeps its settings in a TOML file."""

import json
import os
import re
import tomllib
from pathlib import Path

from tooldock.connect.app import ENTRY_NAME, IN_TERMINAL, RELOAD_VSCODE, App
from tooldock.connect.settings_file import ManualStepNeeded, write_text
from tooldock.system.paths import data_folder

OUR_TABLE = re.compile(
    rf"^\[mcp_servers\.{ENTRY_NAME}\][^\n]*\n(?:(?!\s*\[)[^\n]*(?:\n|$))*", re.MULTILINE
)


class Codex(App):
    name = "codex"
    title = "Codex"
    after_connecting = "Start a new Codex session to load ToolDock."
    restart_steps = (RELOAD_VSCODE, IN_TERMINAL)

    def settings_path(self) -> Path:
        return Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "config.toml"

    def entry(self) -> dict | None:
        servers = self._parse(self._text()).get("mcp_servers")
        entry = servers.get(ENTRY_NAME) if isinstance(servers, dict) else None
        return entry if isinstance(entry, dict) else None

    def new_entry(self, connection_id: str) -> dict:
        # Codex starts ToolDock in the folder of the chat, which may not exist anymore.
        # It also gives up after 10 seconds, which can be too short on a busy computer.
        return {
            **super().new_entry(connection_id),
            "cwd": str(data_folder()),
            "startup_timeout_sec": 60,
        }

    def connect(self, connection_id: str) -> None:
        entry = self.full_entry(connection_id)
        text = self._without_entry()
        separator = "\n" if text and not text.endswith("\n") else ""
        self._save(f"{text}{separator}\n{self._table(entry)}", entry)

    def disconnect(self) -> None:
        self._save(self._without_entry(), None)

    def manual_text(self, connection_id: str) -> str:
        return f"Add this to {self.settings_path()}:\n{self._table(self.new_entry(connection_id))}"

    def _table(self, entry: dict) -> str:
        # JSON strings, numbers and lists are also valid TOML. Tables inside the entry have their
        # own place in the file and stay there.
        lines = [
            f"{key} = {json.dumps(value, ensure_ascii=False)}"
            for key, value in entry.items()
            if not isinstance(value, dict)
        ]
        return "\n".join([f"[mcp_servers.{ENTRY_NAME}]", *lines]) + "\n"

    def _text(self) -> str:
        try:
            return self.settings_path().read_text(encoding="utf-8")
        except FileNotFoundError:
            return ""
        except (OSError, UnicodeDecodeError) as error:
            raise ManualStepNeeded(f"{self.settings_path()} could not be read.") from error

    def _parse(self, text: str) -> dict:
        try:
            return tomllib.loads(text)
        except tomllib.TOMLDecodeError as error:
            raise ManualStepNeeded(
                f"{self.settings_path()} is not valid, so it was not changed."
            ) from error

    def _without_entry(self) -> str:
        return OUR_TABLE.sub("", self._text()).rstrip("\n") + "\n" if self.entry() else self._text()

    def _save(self, text: str, entry: dict | None) -> None:
        """Write only if ToolDock's entry is the one thing that changed."""
        expected = self._parse(self._text())
        servers = expected.setdefault("mcp_servers", {})
        servers.pop(ENTRY_NAME, None)
        if entry is not None:
            servers[ENTRY_NAME] = entry
        actual = self._parse(text)
        actual.setdefault("mcp_servers", {})
        if actual != expected:
            raise ManualStepNeeded(
                f"{self.settings_path()} has an unusual layout, so it was not changed."
            )
        write_text(self.settings_path(), text)
