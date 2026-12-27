"""Shortcuts for running small Python programs."""

import sys

import pytest


class Terminal:
    """One AI app that may run commands in one folder."""

    def __init__(self, client, folder):
        self.client = client
        self.folder = folder
        self.workspace = client.allow(folder)
        client.manager.allow_commands(folder, client.app)

    def request(self, command: list[str], **more) -> dict:
        return self.client.call(
            "terminal_run", workspace_id=self.workspace, command=command, **more
        )

    def run(self, command: list[str], **more) -> dict:
        response = self.request(command, **more)
        assert response["ok"], response
        # ToolDock leaves the ID out when the AI does not need it. Tests may still want it.
        latest = self.client.box.runs.recent(1)[0]["id"]
        return {"run_id": latest, **response["data"]}

    def python(self, code: str, **more) -> dict:
        return self.run([sys.executable, "-c", code], **more)

    def pytest(self, **more) -> dict:
        return self.run([sys.executable, "-m", "pytest"], **more)

    def log(self, run: dict) -> str:
        return (self.client.box.runs.folder(run["run_id"]) / "output.log").read_text(
            encoding="utf-8"
        )


@pytest.fixture
def terminal(client, docs):
    yield Terminal(client, docs)
    client.box.close()
