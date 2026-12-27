"""Connects the Claude desktop app."""

import os
import sys
from pathlib import Path

from tooldock.connect.app import App, roaming_folder


class ClaudeDesktop(App):
    name = "claude-desktop"
    title = "Claude Desktop"
    restart_steps = ("Quit it completely, then open it again.",)
    after_connecting = "Quit Claude Desktop completely, then open it again."

    def settings_path(self) -> Path:
        folder = roaming_folder() / "Claude"
        if sys.platform == "win32" and not folder.is_dir():
            # The Microsoft Store style installer keeps a private copy of the settings folder.
            packages = Path(os.environ.get("LOCALAPPDATA", "")) / "Packages"
            for package in sorted(packages.glob("Claude_*")):
                private = package / "LocalCache/Roaming/Claude"
                if private.is_dir():
                    folder = private
        return folder / "claude_desktop_config.json"
