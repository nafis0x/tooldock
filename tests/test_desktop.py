"""The desktop window can do everything it needs, and nothing more."""

import json
import os
import subprocess
import sys
import time

import pytest

from tooldock.connect.apps import APPS
from tooldock.desktop import DesktopActions, answer_request
from tooldock.system.program import own_command
from tooldock.tools import ToolBox


class Window:
    def __init__(self, manager):
        self.actions = DesktopActions(manager)

    def ask(self, action: str, **arguments) -> dict:
        line = json.dumps({"id": 7, "action": action, "arguments": arguments})
        answer = answer_request(self.actions, line)
        assert answer["id"] == 7
        return answer

    def data(self, action: str, **arguments) -> dict:
        answer = self.ask(action, **arguments)
        assert answer["ok"], answer
        return answer["data"]


@pytest.fixture
def window(manager) -> Window:
    return Window(manager)


def test_connect_allow_and_disconnect(window, docs):
    assert not any(app["connected"] for app in window.data("state")["apps"])
    assert window.data("connect", app="gemini-cli")["status"] == "connected"
    assert window.data("allow", folder=str(docs), apps=["gemini-cli"])["status"] == "allowed"
    state = window.data("state")
    app = next(app for app in state["apps"] if app["name"] == "gemini-cli")
    assert app["connected"] and app["problem"] is None
    assert state["folders"] == [{
        "path": str(docs), "name": "Reports", "reachable": True, "readers": ["gemini-cli"], "runners": [],
    }]  # fmt: skip
    window.data("disconnect", app="gemini-cli")
    assert window.data("state")["folders"] == [] and APPS["gemini-cli"].entry() is None


def test_foreign_and_unusual_settings_are_explained(window):
    path = APPS["vscode"].settings_path()
    path.parent.mkdir(parents=True)
    path.write_text('{"servers": {"tooldock": {"command": "other"}}}')
    assert window.data("connect", app="vscode")["status"] == "other_entry"
    assert "other" in path.read_text()
    assert window.data("connect", app="vscode", replace=True)["status"] == "connected"
    path.write_text("{ // comment\n}")
    answer = window.data("connect", app="vscode")
    assert answer["status"] == "manual" and "tooldock" in answer["steps"]


def test_whole_drive_needs_a_second_yes(window, docs):
    window.data("connect", app="gemini-cli")
    assert window.data("allow", folder=docs.anchor, apps=["gemini-cli"]) == {"status": "broad"}
    assert window.data("state")["folders"] == []
    window.data("allow", folder=docs.anchor, apps=["gemini-cli"], broad_is_fine=True)
    assert len(window.data("state")["folders"]) == 1


def test_access_switches(window, docs, client, other_client):
    client.allow(docs)
    other_client.allow(docs)
    window.data("set_access", folder=str(docs), app="claude-code", reading=True, commands=True)
    folder = window.data("state")["folders"][0]
    assert folder["runners"] == ["claude-code"] and sorted(folder["readers"]) == [
        "claude-code",
        "gemini-cli",
    ]
    window.data("set_access", folder=str(docs), app="claude-code", reading=False, commands=True)
    folder = window.data("state")["folders"][0]
    assert folder["runners"] == [] and folder["readers"] == ["gemini-cli"]
    docs.rmdir()
    assert window.data("state")["folders"][0]["reachable"] is False
    assert window.data("revoke", folder=str(docs))["apps"] == ["gemini-cli"]


def test_one_yes_in_the_window_is_enough(window, client, docs):
    workspace = client.allow(docs)
    command = [sys.executable, "-c", "print('ran')"]
    client.error("terminal_run", workspace_id=workspace, command=command)
    (question,) = window.data("state")["waiting"]
    assert question["app"] == "Claude Code" and question["folder"] == str(docs)
    assert "print('ran')" in question["command"]
    assert window.data("answer", request_id=question["id"], allow=True) == {"saved": True}
    assert window.data("answer", request_id=question["id"], allow=False) == {"saved": False}
    assert window.data("state")["folders"][0]["runners"] == ["claude-code"]
    run = client.data("terminal_run", workspace_id=workspace, command=command)
    assert run["output"] == "ran"
    shown = window.data("recent_runs")["runs"][0]
    assert (shown["status"], shown["exit_code"]) == ("completed", 0)
    assert shown["seconds"] is not None and shown["sent_tokens"] > 0 and shown["full_tokens"] > 0
    assert window.data("run_log", run_id=shown["id"], first_line=-500)["lines"] == ["ran"]
    assert window.data("delete_run", run_id=shown["id"]) == {"deleted": 1}
    assert not window.ask("run_log", run_id=shown["id"])["ok"]


def test_no_in_the_window_and_the_switch_in_folders(window, client, docs):
    workspace = client.allow(docs)
    command = [sys.executable, "-V"]
    client.error("terminal_run", workspace_id=workspace, command=command)
    question = window.data("state")["waiting"][0]
    window.data("answer", request_id=question["id"], allow=False)
    error = client.error("terminal_run", workspace_id=workspace, command=command)
    assert error["code"] == "APPROVAL_DENIED"
    (blocked,) = window.data("recent_runs")["runs"]
    assert blocked["status"] == "blocked" and blocked["app"] == "Claude Code"
    window.data("set_access", folder=str(docs), app="claude-code", reading=True, commands=True)
    assert client.call("terminal_run", workspace_id=workspace, command=command)["ok"]


def test_allowing_reading_does_not_answer_the_question_about_commands(window, client, docs):
    client.manager.prepare_connection("claude-code")
    window.data("set_access", folder=str(docs), app="claude-code", reading=True, commands=False)
    workspace = client.data("workspace_list")["workspaces"][0]["workspace_id"]
    error = client.error("terminal_run", workspace_id=workspace, command=[sys.executable, "-V"])
    assert error["code"] == "APPROVAL_REQUIRED" and window.data("state")["waiting"]


def test_added_is_not_the_same_as_opened(window, client, docs):
    def app():
        return next(app for app in window.data("state")["apps"] if app["name"] == "claude-code")

    assert app()["connected"] and not app()["opened"] and app()["last_used"] is None
    client.box.tools_were_listed()  # The app opened ToolDock, but no AI used it.
    assert app()["opened"] and app()["last_used"] is None and app()["month"] is None
    client.data("workspace_list")
    assert app()["last_used"] and app()["month"]["calls"] == 1


def test_after_an_update_each_app_needs_a_restart(window, client, docs, monkeypatch):
    def app():
        return next(app for app in window.data("state")["apps"] if app["name"] == "claude-code")

    assert not app()["needs_restart"]  # It was never open, so nothing was lost.
    client.box.tools_were_listed()
    assert not app()["needs_restart"]
    monkeypatch.setattr("tooldock.desktop.current_way", lambda: "99.0.0")
    assert app()["needs_restart"] and "Reload Window" in app()["restart_steps"][0]
    monkeypatch.setattr("tooldock.tools.way_of_this_process", lambda: "99.0.0")
    ToolBox(client.manager.database, client.connection_id).tools_were_listed()
    assert not app()["needs_restart"]


def test_only_known_pages_open(window, monkeypatch):
    opened = []
    monkeypatch.setattr("tooldock.desktop.open_page", opened.append)
    window.data("open_site", site="claude")
    assert opened == ["https://claude.ai/customize/connectors"]
    assert not window.ask("open_site", site="https://evil.example")["ok"] and len(opened) == 1
    assert not window.ask("install_tunnel", kind="own")["ok"]


def test_licenses_open_only_in_the_installed_app(window, monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr("tooldock.desktop.open_page", opened.append)
    assert "installed app" in window.ask("open_licenses")["error"]["message"]
    (tmp_path / "licenses.txt").write_text("MIT")
    monkeypatch.setattr("tooldock.desktop.is_desktop_app", lambda: True)
    monkeypatch.setattr("sys.executable", str(tmp_path / "tooldock-engine"))
    window.data("open_licenses")
    assert opened == [(tmp_path / "licenses.txt").as_uri()]


def test_document_use_is_shown_without_the_name(window, client, docs):
    (docs / "merger-plan.txt").write_text("codename bluebird " * 500)
    workspace = client.allow(docs)
    client.data("document_search", workspace_id=workspace, path="merger-plan.txt", query="bluebird")
    (shown,) = window.data("recent_runs")["runs"]
    assert shown["status"] == "document" and shown["command"] == "Searched a document"
    assert shown["full_tokens"] > shown["sent_tokens"] > 0
    assert "merger" not in json.dumps(window.data("recent_runs"))


def test_price(window, manager):
    manager.database.add_usage("2026-12-01", "vscode", "x", 1, 0, 1_000_000)

    def dollars():
        return window.data("usage", period="month", when="2026-12")["saved_dollars"]

    models = window.data("state")["models"]
    assert dollars() == models[window.data("state")["price"]["model"]] > 0
    window.data("set_price", model="Claude Opus 5.6")
    assert dollars() == models["Claude Opus 5.6"]
    window.data("set_price", model="My own price", dollars=1.5)
    assert dollars() == 1.5 and window.data("state")["price"]["model"] == "My own price"
    for wrong in (
        {"model": "x"},
        {"model": "My own price"},
        {"model": "My own price", "dollars": -1.0},
    ):
        assert not window.ask("set_price", **wrong)["ok"]
    assert dollars() == 1.5


def test_stop_a_run_from_the_window(window, client, docs):
    workspace = client.allow(docs)
    client.manager.allow_commands(docs)
    arguments = {
        "workspace_id": workspace,
        "command": [sys.executable, "-c", "import time; time.sleep(60)"],
    }
    run = client.data("terminal_run", **arguments, background=True)
    assert window.data("delete_run", run_id=run["run_id"]) == {"deleted": 0}
    window.data("stop_run", run_id=run["run_id"])
    deadline = time.monotonic() + 10
    while (
        time.monotonic() < deadline and window.data("recent_runs")["runs"][0]["status"] == "running"
    ):
        time.sleep(0.1)
    assert window.data("recent_runs")["runs"][0]["status"] == "cancelled"
    client.box.close()


def test_usage_bars(window, manager):
    manager.database.add_usage("2026-12-01", "vscode", "x", 2, 10, 100)
    manager.database.add_usage("2026-12-03", "vscode", "x", 1, 30, 20)
    manager.database.add_usage("2026-11-03", "vscode", "x", 1, 5, 50)
    month = window.data("usage", period="month", when="2026-12")
    assert month["bars"] == {
        "2026-12-01": {"sent": 10, "full": 100}, "2026-12-03": {"sent": 30, "full": 20},
    }  # fmt: skip
    assert month["saved_tokens"] == 80 and month["apps"][0]["title"] == "VS Code chat"
    assert list(window.data("usage", period="year", when="2026")["bars"]) == ["2026-11", "2026-12"]
    assert not window.ask("usage", period="year", when="%")["ok"]


@pytest.mark.parametrize(
    "line",
    [
        "not json",
        "[]",
        "5",
        '{"id": 7}',
        '{"id": 7, "action": "manager"}',
        '{"id": 7, "action": "_run"}',
        '{"id": 7, "action": "__class__"}',
        '{"id": 7, "action": "state", "arguments": {"x": 1}}',
        '{"id": 7, "action": "answer", "arguments": {"request_id": "1", "allow": true}}',
        '{"id": 7, "action": "answer", "arguments": {"request_id": 1, "allow": "yes"}}',
        '{"id": 7, "action": ["state"]}',
        '{"id": 7, "action": "disconnect", "arguments": {"app": "../x"}}',
    ],
)
def test_unexpected_requests_are_refused(window, line):
    answer = answer_request(window.actions, line)
    assert answer["ok"] is False and answer["error"]["code"] == "INVALID_INPUT"


def test_the_window_hears_about_changes_made_elsewhere(manager, docs):
    manager.database.connections()
    process = subprocess.Popen(
        own_command("desktop-worker"),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env=dict(os.environ),
    )
    process.stdin.write(b'{"id": 1, "action": "state"}\n')
    process.stdin.flush()
    seen = [json.loads(process.stdout.readline()) for _ in range(2)]
    assert {message.get("id", message.get("event")) for message in seen} == {1, "changed"}
    manager.prepare_connection("codex")
    assert json.loads(process.stdout.readline())["event"] == "changed"
    process.stdin.close()
    assert process.wait(10) == 0


def test_disconnect_all(window, docs, capsys):
    from tooldock.cli import main

    for app in ("gemini-cli", "vscode", "codex"):
        window.data("connect", app=app)
    assert main(["disconnect-all"]) == 0
    assert all(APPS[app].entry() is None for app in ("gemini-cli", "vscode", "codex"))


def test_websites_from_the_window(window, docs, manager, monkeypatch):
    from tooldock.browser import tunnels

    monkeypatch.setattr(
        tunnels.CloudflareTunnel, "start", lambda self: "https://calm-river.trycloudflare.com"
    )
    monkeypatch.setattr(tunnels.CloudflareTunnel, "is_running", lambda self: True)
    assert window.data("state")["browser"]["status"] == "off"
    assert not window.ask("pair", folders=[str(docs)])["ok"]
    assert not window.ask("browser_on", kind="own", address="http://x")["ok"]
    window.data("browser_on", kind="cloudflare")
    deadline = time.monotonic() + 15
    while window.data("state")["browser"]["status"] == "starting" and time.monotonic() < deadline:
        time.sleep(0.05)
    browser = window.data("state")["browser"]
    assert browser["address"] == "https://calm-river.trycloudflare.com/mcp", browser
    code = window.data("pair", folders=[str(docs)])["code"]
    assert window.data("state")["browser"]["pairing"]["code"] == code
    window.data("cancel_pairing")
    assert window.data("state")["browser"]["pairing"] is None
    manager.database.add_connection("web-1", "claude-web", website=True)
    window.data("set_website_folder", website="web-1", folder=str(docs), on=True)
    state = window.data("state")
    assert state["browser"]["websites"][0]["folders"] == [str(docs)] and state["folders"] == []
    assert not window.ask("set_website_folder", website="web-1", folder=docs.anchor, on=True)["ok"]
    assert not window.ask("disconnect_website", website="claude-code-1")["ok"]
    window.data("disconnect_website", website="web-1")
    window.data("browser_off")
    assert (
        window.data("state")["browser"] | {"websites": [], "status": "off"}
        == window.data("state")["browser"]
    )
