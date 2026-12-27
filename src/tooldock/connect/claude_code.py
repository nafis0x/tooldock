"""Connects Claude Code through its own command."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from tooldock.connect.app import ENTRY_NAME, IN_TERMINAL, RELOAD_VSCODE, App, start_command
from tooldock.connect.settings_file import ManualStepNeeded

UNSAFE_IN_BATCH = set('&|<>^%"!')


class ClaudeCode(App):
    name = "claude-code"
    title = "Claude Code"
    after_connecting = "Start a new Claude Code session to load ToolDock."
    restart_steps = (RELOAD_VSCODE, IN_TERMINAL)

    def settings_path(self) -> Path:
        return Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home())) / ".claude.json"

    def is_installed(self) -> bool:
        return shutil.which("claude") is not None

    def connect(self, connection_id: str) -> None:
        if self.entry() is not None:
            self.disconnect()
        self._run(
            ["mcp", "add", "--scope", "user", ENTRY_NAME, "--", *start_command(connection_id)]
        )

    def disconnect(self) -> None:
        if self.entry() is not None:
            self._run(["mcp", "remove", "--scope", "user", ENTRY_NAME])

    def change_text(self, connection_id: str) -> str:
        return "Run: claude mcp add --scope user tooldock"

    def manual_text(self, connection_id: str) -> str:
        command = subprocess.list2cmdline(start_command(connection_id))
        return f"Run this:\nclaude mcp add --scope user {ENTRY_NAME} -- {command}"

    def _run(self, arguments: list[str]) -> None:
        program = shutil.which("claude")
        if program is None:
            raise ManualStepNeeded("The claude command was not found.")
        if program.lower().endswith((".cmd", ".bat")) and UNSAFE_IN_BATCH & set("".join(arguments)):
            raise ManualStepNeeded("The ToolDock path has characters this command cannot accept.")
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        try:
            done = subprocess.run(
                [program, *arguments],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=60,
                creationflags=flags,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ManualStepNeeded("The claude command did not finish.") from error
        if done.returncode:
            raise ManualStepNeeded("The claude command reported a problem.")
