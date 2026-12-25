"""Connecting an AI app changes only ToolDock's own entry in that app's settings."""

import json
import sys

import pytest

from tooldock.cli import main
from tooldock.connect.apps import APPS

JSON_APPS = ["gemini-cli", "vscode", "claude-desktop"]


@pytest.fixture(autouse=True)
def fake_claude_command(monkeypatch):
    """Stand in for the claude command. The real one is checked separately."""
    app = APPS["claude-code"]

    def run(arguments: list[str]) -> None:
        path = app.settings_path()
        settings = json.loads(path.read_text()) if path.exists() else {}
        servers = settings.setdefault("mcpServers", {})
        if arguments[1] == "add":
            command, *rest = arguments[arguments.index("--") + 1 :]
            servers["tooldock"] = {"command": command, "args": rest}
        else:
            servers.pop("tooldock")
        path.write_text(json.dumps(settings))

    monkeypatch.setattr(app, "_run", run)


def write(app: str, text: str):
    path = APPS[app].settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize("app", list(APPS))
@pytest.mark.parametrize("start", [None, ""])
def test_connect_repeat_and_disconnect(app, start):
    if start is not None and app != "claude-code":
        write(app, start)
    assert main(["connect", app]) == 0
    entry = APPS[app].entry()
    assert entry["command"] == sys.executable and "-P" in entry["args"]
    before = APPS[app].settings_path().read_bytes()
    assert main(["connect", app]) == 0
    assert APPS[app].settings_path().read_bytes() == before
    assert main(["disconnect", app]) == 0
    assert APPS[app].entry() is None


@pytest.mark.parametrize("app", JSON_APPS)
def test_other_settings_are_kept_and_backed_up(app):
    section = APPS[app].section
    original = {"theme": "নীল", section: {"other": {"command": "x"}}}
    path = write(app, json.dumps(original, ensure_ascii=False))
    main(["connect", app])
    settings = json.loads(path.read_text(encoding="utf-8"))
    assert settings["theme"] == "নীল" and settings[section]["other"] == {"command": "x"}
    backup = path.with_name(path.name + ".tooldock-backup")
    assert json.loads(backup.read_text(encoding="utf-8")) == original
    main(["disconnect", app])
    assert json.loads(path.read_text(encoding="utf-8")) == original


@pytest.mark.parametrize(
    "text", ["{broken", '{\n // a comment\n "a": 1}', "[1]", '{"mcpServers": 5}']
)
def test_unusual_json_is_never_changed(text, capsys):
    path = write("gemini-cli", text)
    assert main(["connect", "gemini-cli"]) == 1
    assert path.read_text(encoding="utf-8") == text
    assert "Add this to" in capsys.readouterr().out


def test_codex_keeps_comments_and_other_servers():
    original = '# my notes\nmodel = "x"\n\n[mcp_servers.other]\ncommand = "y"\n'
    path = write("codex", original)
    main(["connect", "codex"])
    assert path.read_text(encoding="utf-8").startswith(original)
    assert main(["disconnect", "codex"]) == 0
    assert path.read_text(encoding="utf-8").strip() == original.strip()


@pytest.mark.parametrize("text", ["broken = = 1", 'mcp_servers = {other = {command = "y"}}\n'])
def test_unusual_codex_settings_are_never_changed(text):
    path = write("codex", text)
    assert main(["connect", "codex"]) == 1
    assert path.read_text(encoding="utf-8") == text


def test_another_programs_entry_is_not_replaced(monkeypatch):
    path = write("gemini-cli", '{"mcpServers": {"tooldock": {"command": "someone-else"}}}')
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    assert main(["connect", "gemini-cli"]) == 1
    assert main(["disconnect", "gemini-cli"]) == 0
    assert "someone-else" in path.read_text()


def test_disconnecting_one_app_leaves_the_other(client, other_client, docs):
    client.allow(docs)
    other_client.allow(docs)
    main(["disconnect", "claude-code"])
    assert "not connected" in client.error("workspace_list")["message"]
    assert other_client.data("workspace_list")["workspaces"]


def test_reconnecting_does_not_restore_old_folders(client, docs, manager):
    client.allow(docs)
    main(["disconnect", "claude-code"])
    main(["connect", "claude-code"])
    connection = manager.connection_for("claude-code")
    assert connection != client.connection_id and manager.permissions.folders(connection) == []


def test_setup_without_questions(docs, capsys, manager):
    command = ["setup", "--yes", "--app", "gemini-cli", "--app", "vscode", "--folder", str(docs)]
    assert main(command) == 0
    assert main(command) == 0
    for app in ("gemini-cli", "vscode"):
        assert len(manager.permissions.folders(manager.connection_for(app))) == 1
    assert "What documents can you see" in capsys.readouterr().out


def test_setup_with_questions(docs, monkeypatch, capsys, manager):
    for app in APPS.values():
        monkeypatch.setattr(app, "is_installed", lambda app=app: app.name in JSON_APPS)
    answers = iter(["9", "2", f'"{docs}"', "y"])
    monkeypatch.setattr("builtins.input", lambda question: next(answers))
    assert main(["setup"]) == 0
    assert manager.connection_for("vscode") and not manager.connection_for("gemini-cli")


def test_setup_saying_no_changes_nothing(docs, monkeypatch, manager):
    monkeypatch.setattr(
        "builtins.input", lambda question: "n" if "Continue" in question else str(docs)
    )
    assert main(["setup", "--app", "gemini-cli"]) == 1
    assert APPS["gemini-cli"].entry() is None and manager.database.connections() == []


def test_setup_without_any_app(monkeypatch, capsys):
    for app in APPS.values():
        monkeypatch.setattr(app, "is_installed", lambda: False)
    assert main(["setup"]) == 1
    assert "Claude Desktop" in capsys.readouterr().out


def test_whole_drive_needs_a_clear_yes(docs, monkeypatch, manager):
    monkeypatch.setattr("builtins.input", lambda question: "n")
    assert main(["allow", docs.anchor]) == 1
    monkeypatch.setattr("builtins.input", lambda question: "y")
    assert main(["allow", docs.anchor]) == 0


def test_doctor_explains_a_missing_program(client, docs, capsys):
    main(["connect", "gemini-cli"])
    path = APPS["gemini-cli"].settings_path()
    settings = json.loads(path.read_text())
    settings["mcpServers"]["tooldock"]["command"] = str(docs / "gone.exe")
    path.write_text(json.dumps(settings))
    assert main(["doctor"]) == 1
    output = capsys.readouterr().out
    assert "no longer exists" in output and "tooldock connect gemini-cli" in output


def test_doctor_is_happy_after_setup(docs, capsys):
    main(["setup", "--yes", "--app", "gemini-cli", "--folder", str(docs)])
    assert main(["doctor"]) == 0, capsys.readouterr().out
    assert "Everything looks good" in capsys.readouterr().out


def test_doctor_explains_damaged_settings(manager, capsys):
    manager.prepare_connection("vscode")
    manager.database.path.write_bytes(b"broken" * 500)
    assert main(["doctor"]) == 1
    assert "Rename" in capsys.readouterr().out
