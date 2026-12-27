"""The helper stays the same when ToolDock is updated, and the entries in AI apps follow along."""

import json
import sys

import pytest

from tooldock.connect.apps import APPS
from tooldock.connect.doctor import entry_problem
from tooldock.connect.manage import Manager
from tooldock.system import helper
from tooldock.system.paths import data_folder
from tooldock.tools import ToolBox


@pytest.fixture
def installed(monkeypatch, tmp_path):
    """Pretend that this is the desktop app, with a helper that has the given content."""

    def install(content: bytes) -> str:
        engine = tmp_path / "ToolDock" / "engine" / "tooldock-engine.exe"
        engine.parent.mkdir(parents=True, exist_ok=True)
        engine.write_bytes(b"engine")
        engine.with_name(helper.NAME).write_bytes(content)
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "executable", str(engine))
        helper._copy.cache_clear()
        return str(engine)

    yield install
    helper._copy.cache_clear()


def entry(manager: Manager, app: str) -> dict:
    current = APPS[app].entry()
    row = next(row for row in manager.database.connections() if row["app"] == app)
    assert current["args"][:3] == ["serve", "--connection", row["id"]]
    assert entry_problem(row) is None
    return current


def test_apps_start_the_helper(installed, manager):
    engine = installed(b"helper one")
    manager.connect("gemini-cli")
    current = entry(manager, "gemini-cli")
    assert current["args"][3:] == ["--engine", engine]
    assert (
        current["command"] == str(helper.helper()) and helper.helper().read_bytes() == b"helper one"
    )
    assert str(data_folder()) in current["command"]


def test_without_the_desktop_app_there_is_no_helper(manager):
    manager.connect("gemini-cli")
    assert APPS["gemini-cli"].entry()["command"] == sys.executable and helper.helper() is None


@pytest.mark.parametrize("app", ["gemini-cli", "vscode", "codex"])
def test_an_update_from_before_the_helper(installed, manager, app):
    engine = installed(b"helper one")
    connection = manager.prepare_connection(app)
    old = {"command": engine, "args": ["serve", "--connection", connection]}
    monkey = pytest.MonkeyPatch()
    monkey.setattr(type(APPS[app]), "new_entry", lambda self, connection_id: old)
    APPS[app].connect(connection)
    monkey.undo()
    manager.refresh_entries()
    assert entry(manager, app)["command"] == str(helper.helper())


def test_a_new_helper_replaces_the_old_one(installed, manager):
    installed(b"helper one")
    first = helper.helper()
    manager.connect("gemini-cli")
    installed(b"helper two")
    assert first.is_file()  # An open chat may still use it.
    manager.refresh_entries()
    assert entry(manager, "gemini-cli")["command"] == str(helper.helper()) != str(first)
    assert not first.exists()


def test_entries_of_others_are_left_alone(installed, manager, tmp_path):
    installed(b"helper one")
    connection = manager.prepare_connection("gemini-cli")
    foreign = {
        "command": str(tmp_path / "other.exe"),
        "args": ["serve", "--connection", connection],
    }
    monkey = pytest.MonkeyPatch()
    monkey.setattr(type(APPS["gemini-cli"]), "new_entry", lambda self, connection_id: foreign)
    APPS["gemini-cli"].connect(connection)
    monkey.undo()
    manager.refresh_entries()
    assert APPS["gemini-cli"].entry() == foreign


def test_codex_starts_tooldock_where_the_chat_does_not_matter(manager):
    path = APPS["codex"].settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('model = "x"\n')
    manager.connect("codex")
    current = APPS["codex"].entry()
    assert current["cwd"] == str(data_folder()) and current["startup_timeout_sec"] == 60


def test_what_the_user_changed_in_codex_stays(installed, manager):
    engine = installed(b"helper one")
    connection = manager.prepare_connection("codex")
    path = APPS["codex"].settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"[mcp_servers.tooldock]\ncommand = {json.dumps(engine)}\n"
        f'args = ["serve", "--connection", "{connection}"]\nenabled = false\n\n'
        '[mcp_servers.tooldock.tools.terminal_run]\napproval_mode = "prompt"\n\n[other]\na = 1\n'
    )
    manager.refresh_entries()
    current = APPS["codex"].entry()
    assert current["enabled"] is False and current["command"] == str(helper.helper())
    assert current["tools"] == {"terminal_run": {"approval_mode": "prompt"}}
    assert "[other]" in path.read_text()


def test_only_a_new_helper_needs_a_restart(installed, manager, client, monkeypatch):
    from tooldock.desktop import DesktopActions

    def needs_restart() -> bool:
        apps = DesktopActions(manager).state()["apps"]
        return next(app["needs_restart"] for app in apps if app["name"] == "claude-code")

    installed(b"helper one")
    monkeypatch.setenv("TOOLDOCK_HELPER", helper.current_way())
    client.box.tools_were_listed()
    assert not needs_restart()
    monkeypatch.setattr("tooldock.system.helper.own_version", lambda: "99.0")  # An update.
    assert not needs_restart()
    installed(b"helper two")
    assert needs_restart()
    monkeypatch.setenv("TOOLDOCK_HELPER", helper.current_way())
    ToolBox(manager.database, client.connection_id).tools_were_listed()
    assert not needs_restart()
