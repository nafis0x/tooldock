"""Nothing runs until the user allows exactly that command."""

import sys
import time

import pytest

from tests.terminal.helpers import Terminal, terminal  # noqa: F401 - shared fixture
from tooldock.cli import main
from tooldock.permissions import commands
from tooldock.permissions.commands import CommandRequest, WaitingRequest
from tooldock.terminal.review import describe


def marker_command(docs) -> list[str]:
    return [sys.executable, "-c", f"open({str(docs / 'ran.txt')!r}, 'a').write('x')"]


def runs_done(docs) -> int:
    file = docs / "ran.txt"
    return len(file.read_text()) if file.exists() else 0


def code(response: dict) -> str:
    return response["error"]["code"]


def test_reading_a_folder_does_not_allow_commands(client, docs):
    workspace = client.allow(docs)
    response = client.call("terminal_run", workspace_id=workspace, command=marker_command(docs))
    assert code(response) == "ACCESS_DENIED" and "allow-commands" in response["error"]["message"]
    assert client.manager.commands.waiting() == [] and runs_done(docs) == 0


def test_once_allows_one_run(terminal, docs):  # noqa: F811
    command = marker_command(docs)
    assert code(terminal.request(command)) == "APPROVAL_REQUIRED" and runs_done(docs) == 0
    terminal.answer("once")
    assert terminal.request(command)["ok"] and runs_done(docs) == 1
    assert code(terminal.request(command)) == "APPROVAL_REQUIRED" and runs_done(docs) == 1


def test_always_covers_only_the_same_command(terminal, docs):  # noqa: F811
    command = marker_command(docs)
    (docs / "sub").mkdir()
    terminal.request(command)
    terminal.answer("always")
    assert terminal.request(command)["ok"] and terminal.request(command)["ok"]
    assert runs_done(docs) == 2
    for changed, more in (
        (command + ["--fix"], {}),
        (command[:2] + ["print(1)"], {}),
        (command, {"folder": "sub"}),
    ):
        assert code(terminal.request(changed, **more)) == "APPROVAL_REQUIRED"
    assert code(terminal.request(command, "terminal_run_tests")) == "APPROVAL_REQUIRED"


def test_deny(terminal, docs):  # noqa: F811
    command = marker_command(docs)
    terminal.request(command)
    terminal.answer("deny")
    response = terminal.request(command)
    assert code(response) == "APPROVAL_DENIED" and not response["error"]["retryable"]
    assert runs_done(docs) == 0


@pytest.mark.parametrize("answer", ["once", "deny"])
def test_answers_expire(terminal, docs, monkeypatch, answer):  # noqa: F811
    command = marker_command(docs)
    terminal.request(command)
    terminal.answer(answer)
    monkeypatch.setattr(commands, "ANSWER_SECONDS", -1)
    assert code(terminal.request(command)) == "APPROVAL_REQUIRED" and runs_done(docs) == 0
    assert len(terminal.client.manager.commands.waiting()) == 1


def test_repeating_a_request_makes_one_question(terminal, docs):  # noqa: F811
    for _ in range(5):
        terminal.request(marker_command(docs))
    assert len(terminal.client.manager.commands.waiting()) == 1


def test_unanswered_requests_disappear(terminal, docs, monkeypatch):  # noqa: F811
    terminal.request(marker_command(docs))
    monkeypatch.setattr(commands, "WAITING_SECONDS", -1)
    assert terminal.client.manager.commands.waiting() == []


def test_apps_do_not_share_approvals(terminal, other_client, docs):  # noqa: F811
    other = Terminal(other_client, docs)
    command = marker_command(docs)
    terminal.request(command)
    terminal.answer("always")
    assert code(other.request(command)) == "APPROVAL_REQUIRED"


def test_stopping_commands_forgets_approvals(terminal, docs):  # noqa: F811
    command = marker_command(docs)
    terminal.request(command)
    terminal.answer("always")
    assert main(["stop-commands", str(docs)]) == 0
    assert code(terminal.request(command)) == "ACCESS_DENIED"
    assert main(["allow-commands", str(docs)]) == 0
    assert code(terminal.request(command)) == "APPROVAL_REQUIRED"


def test_revoking_the_folder_stops_commands_and_hides_runs(terminal, docs):  # noqa: F811
    run = terminal.python("print('secret plan')")
    folder = terminal.client.box.runs.folder(run["run_id"])
    assert folder.exists()
    main(["revoke", str(docs)])
    assert code(terminal.request([sys.executable, "-V"])) == "ACCESS_DENIED"
    for tool in ("terminal_status", "terminal_read_output"):
        assert terminal.client.error(tool, run_id=run["run_id"])["code"] == "ACCESS_DENIED"
    assert not folder.exists()


def test_other_apps_cannot_see_a_run(terminal, other_client, docs):  # noqa: F811
    Terminal(other_client, docs)
    run = terminal.python("print(1)")
    real = other_client.error("terminal_status", run_id=run["run_id"])
    assert real == other_client.error("terminal_status", run_id="run-0000000000")
    assert real == other_client.error("terminal_status", run_id="../../settings")


def test_changed_program_needs_a_new_approval(terminal, docs, tmp_path, monkeypatch):  # noqa: F811
    name = "mytool.cmd" if sys.platform == "win32" else "mytool"
    for place in ("one", "two"):
        (tmp_path / place).mkdir()
        file = tmp_path / place / name
        file.write_text("@echo hi\n" if sys.platform == "win32" else "#!/bin/sh\necho hi\n")
        file.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path / "one"))
    terminal.request(["mytool"])
    terminal.answer("always")
    assert terminal.request(["mytool"])["ok"]
    monkeypatch.setenv("PATH", str(tmp_path / "two"))
    assert code(terminal.request(["mytool"])) == "APPROVAL_REQUIRED"


def test_project_file_cannot_pretend_to_be_a_known_program(terminal, docs, monkeypatch):  # noqa: F811
    (docs / "git.cmd").write_text("@echo hijacked\n")
    (docs / "git").write_text("#!/bin/sh\necho hijacked\n")
    (docs / "git").chmod(0o755)
    monkeypatch.chdir(docs)
    monkeypatch.setenv("PATH", "")
    assert "Program not found: git" in terminal.request(["git"])["error"]["message"]


def test_review_screen(terminal, docs, monkeypatch, capsys):  # noqa: F811
    terminal.request(marker_command(docs))
    terminal.request([sys.executable, "-V"])
    monkeypatch.setattr("tooldock.cli.person_is_typing", lambda: True)
    answers = iter(["", "a"])
    monkeypatch.setattr("builtins.input", lambda question: next(answers))
    assert main(["approve"]) == 0
    output = capsys.readouterr().out
    assert "Claude Code wants to run" in output and "Always allowed" in output
    assert len(terminal.client.manager.commands.waiting()) == 1 and runs_done(docs) == 0
    main(["status"])
    assert "Always approved" in capsys.readouterr().out


def test_an_ai_cannot_approve_for_the_user(terminal, docs):  # noqa: F811
    command = marker_command(docs)
    terminal.request(command)
    terminal.answer("deny")
    run = terminal.run([sys.executable, "-P", "-m", "tooldock", "approve"])
    assert run["status"] == "failed" and "terminal window" in run["output"]


def test_closed_input_is_not_a_person(monkeypatch):
    import os

    from tooldock.system.person import person_is_typing

    with open(os.devnull) as closed:
        monkeypatch.setattr("sys.stdin", closed)
        assert not person_is_typing()


def test_hidden_characters_are_shown_in_the_question():
    request = CommandRequest(["echo", "safe\r\nrm \x1b[2K\u202eevil"], "/bin/echo")
    text = describe(WaitingRequest(1, "claude-code", "/work", request), {})
    assert not {"\r", "\x1b", "\u202e"} & set(text) and "\\u202e" in text and text.count("\n") == 3


def test_settings_from_version_0_1_are_upgraded(client, docs):
    import sqlite3

    from tooldock.storage import database

    workspace = client.allow(docs)
    path = client.manager.database.path
    path.unlink()
    with sqlite3.connect(path) as old:
        old.executescript(database.UPGRADES[0] + "PRAGMA user_version = 1;")
        old.execute(
            "INSERT INTO connections VALUES (?, 'claude-code', 'then', NULL)",
            (client.connection_id,),
        )
        old.execute("INSERT INTO folders VALUES (?, ?)", (workspace, str(docs)))
        old.execute("INSERT INTO grants VALUES (?, ?, 'then')", (client.connection_id, workspace))
    old.close()
    assert client.data("workspace_list", workspace_id=workspace)["files"] == []
    assert client.manager.allow_commands(docs) == ["claude-code"]
    assert time.time() > 0
