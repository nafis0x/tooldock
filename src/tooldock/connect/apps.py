"""The AI apps ToolDock can connect to. Add new apps here."""

from tooldock.connect.app import App
from tooldock.connect.claude_code import ClaudeCode
from tooldock.connect.claude_desktop import ClaudeDesktop
from tooldock.connect.codex import Codex
from tooldock.connect.gemini_cli import GeminiCli
from tooldock.connect.vscode import VsCode

APPS: dict[str, App] = {
    app.name: app for app in (ClaudeCode(), ClaudeDesktop(), VsCode(), GeminiCli(), Codex())
}
COMMAND_LINE = "command-line"
WEBSITES = {"claude-web": "Claude on the web", "chatgpt-web": "ChatGPT", "gemini-web": "Gemini"}
TITLES = {name: app.title for name, app in APPS.items()} | {COMMAND_LINE: "Command line"} | WEBSITES
