"""Connects Gemini CLI."""

from pathlib import Path

from tooldock.connect.app import App


class GeminiCli(App):
    name = "gemini-cli"
    title = "Gemini CLI"
    after_connecting = "Start a new Gemini CLI session to load ToolDock."

    def settings_path(self) -> Path:
        return Path.home() / ".gemini/settings.json"
