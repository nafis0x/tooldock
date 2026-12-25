"""Shortcuts for approving and running small Python programs."""

import sys

import pytest


class Terminal:
    """One AI app with commands turned on in one folder."""

    def __init__(self, client, folder):
        self.client = client
        self.folder = folder
        self.workspace = client.allow(folder)
        client.manager.allow_commands(folder, client.app)

    def request(self, command: list[str], tool: str = "terminal_run", **more) -> dict:
        return self.client.call(tool, workspace_id=self.workspace, command=command, **more)

    def answer(self, answer: str) -> None:
        for waiting in self.client.manager.commands.waiting():
            self.client.manager.commands.answer(waiting.id, answer)

    def run(self, command: list[str], tool: str = "terminal_run", **more) -> dict:
        """Request, approve and run a command."""
        response = self.request(command, tool, **more)
        if not response["ok"] and response["error"]["code"] == "APPROVAL_REQUIRED":
            self.answer("once")
            response = self.request(command, tool, **more)
        assert response["ok"], response
        return response["data"]

    def python(self, code: str, **more) -> dict:
        return self.run([sys.executable, "-c", code], **more)

    def pytest(self, **more) -> dict:
        return self.run([sys.executable, "-m", "pytest"], "terminal_run_tests", **more)

    def log(self, run: dict) -> str:
        return (self.client.box.runs.folder(run["run_id"]) / "output.log").read_text(
            encoding="utf-8"
        )


@pytest.fixture
def terminal(client, docs):
    yield Terminal(client, docs)
    client.box.close()
