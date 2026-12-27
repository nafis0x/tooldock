"""Connects AI chat in VS Code."""

from pathlib import Path

from tooldock.connect.app import RELOAD_VSCODE, App, roaming_folder


class VsCode(App):
    name = "vscode"
    title = "VS Code chat"
    section = "servers"
    restart_steps = (RELOAD_VSCODE,)
    after_connecting = "Reload VS Code, then start ToolDock from the MCP servers list if asked."

    def settings_path(self) -> Path:
        return roaming_folder() / "Code/User/mcp.json"

    def new_entry(self, connection_id: str) -> dict:
        return {"type": "stdio", **super().new_entry(connection_id)}
