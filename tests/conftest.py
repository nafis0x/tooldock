"""Shared test setup. Every test gets its own data folder and never touches real settings."""

import json
import os
import sys
from pathlib import Path

import pytest

from tooldock import terminal_tools
from tooldock.connect.manage import Manager
from tooldock.tools import ToolBox

WINDOWS = sys.platform == "win32"


@pytest.fixture(autouse=True)
def private_home(tmp_path_factory, monkeypatch) -> Path:
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("TOOLDOCK_HOME", str(home / "tooldock-data"))
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("APPDATA", str(home / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "Local"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "config"))
    monkeypatch.setenv("CODEX_HOME", str(home / ".codex"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home))
    # Nobody answers questions during tests, so do not wait for an answer.
    monkeypatch.setattr(terminal_tools, "ANSWER_SECONDS", 0)
    monkeypatch.setattr(terminal_tools, "ASK_AGAIN_SECONDS", 0)
    return home


@pytest.fixture
def docs(tmp_path) -> Path:
    folder = tmp_path / "Reports"
    folder.mkdir()
    return Path(os.path.realpath(folder))


class Client:
    """One connected AI app, used the way the MCP server uses it."""

    def __init__(self, manager: Manager, app: str):
        self.manager = manager
        self.app = app
        self.connection_id = manager.prepare_connection(app)
        self.box = ToolBox(manager.database, self.connection_id)

    def allow(self, folder: Path) -> str:
        return self.manager.allow(folder, self.app)[0].id

    def call(self, tool: str, **arguments) -> dict:
        return self.box.call(tool, arguments)

    def data(self, tool: str, **arguments) -> dict:
        response = self.call(tool, **arguments)
        assert response["ok"], json.dumps(response, ensure_ascii=False)
        return response["data"]

    def error(self, tool: str, **arguments) -> dict:
        response = self.call(tool, **arguments)
        assert not response["ok"], json.dumps(response, ensure_ascii=False)
        return response["error"]


@pytest.fixture
def manager() -> Manager:
    return Manager()


@pytest.fixture
def client(manager) -> Client:
    return Client(manager, "claude-code")


@pytest.fixture
def other_client(manager) -> Client:
    return Client(manager, "gemini-cli")
