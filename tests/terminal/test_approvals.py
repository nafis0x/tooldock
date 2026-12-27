"""Commands need one yes from the user for each app and folder. Without it, nothing runs."""

import sqlite3
import sys
import threading
import time

import pytest

from tests.terminal.helpers import Terminal, terminal  # noqa: F401 - shared fixture
from tooldock import terminal_tools
from tooldock.cli import main
from tooldock.permissions import commands
from tooldock.permissions.commands import Question
from tooldock.storage import database
from tooldock.terminal.review import describe


def marker_command(docs) -> list[str]:
    return [sys.executable, "-c", f"open({str(docs / 'ran.txt')!r}, 'a').write('x')"]


def runs_done(docs) -> int:
    file = docs / "ran.txt"
    return len(file.read_text()) if file.exists() else 0


def code(response: dict) -> str:
    return response["error"]["code"]


class Asking:
    """An app that can read a folder, but has not asked about commands yet."""

    def __init__(self, client, folder):
        self.client = client
        self.workspace = client.allow(folder)
        self.permissions = client.manager.commands

    def request(self, command: list[str], **more) -> dict:
        return self.client.call(
            "terminal_run", workspace_id=self.workspace, command=command, **more
        )

    def answer(self, allow: bool) -> None:
        (question,) = self.permissions.waiting()
        assert self.permissions.answer(question.id, allow)


@pytest.fixture
def asking(client, docs) -> Asking:
    return Asking(client, docs)


def test_the_first_command_asks_and_does_not_run(asking, docs):
    response = asking.request(marker_command(docs))
    assert code(response) == "APPROVAL_REQUIRED" and response["error"]["retryable"]
    assert "Nothing was run" in response["error"]["message"] and runs_done(docs) == 0
    (question,) = asking.permissions.waiting()
    assert question.app == "claude-code" and question.command == marker_command(docs)


def test_one_yes_allows_every_later_command(asking, docs):
    (docs / "sub").mkdir()
    asking.request(marker_command(docs))
    asking.answer(True)
    assert asking.request(marker_command(docs))["ok"]
    assert asking.request(marker_command(docs), folder="sub")["ok"]
    assert asking.request([sys.executable, "-c", "print('something else')"])["ok"]
    assert runs_done(docs) == 2 and asking.permissions.waiting() == []


def test_the_command_starts_as_soon_as_the_user_says_yes(asking, docs, monkeypatch):
    monkeypatch.setattr(terminal_tools, "ANSWER_SECONDS", 20)

    def say_yes():
        while not asking.permissions.waiting():
            time.sleep(0.05)
        assert runs_done(docs) == 0
        asking.answer(True)

    user = threading.Thread(target=say_yes)
    user.start()
    began = time.monotonic()
    response = asking.request(marker_command(docs))
    user.join()
    assert response["ok"] and runs_done(docs) == 1 and time.monotonic() - began < 15


def test_an_ai_that_asks_again_does_not_wait_the_full_time_again(asking, docs, monkeypatch):
    asking.request(marker_command(docs))
    with asking.client.manager.database.open() as db:
        db.execute("UPDATE command_requests SET asked = asked - 60")
    monkeypatch.setattr(terminal_tools, "ANSWER_SECONDS", 45)
    monkeypatch.setattr(terminal_tools, "ASK_AGAIN_SECONDS", 0.5)
    began = time.monotonic()
    assert code(asking.request(marker_command(docs))) == "APPROVAL_REQUIRED"
    assert time.monotonic() - began < 5


def test_no_means_no_until_the_user_changes_it(asking, docs):
    asking.request(marker_command(docs))
    asking.answer(False)
    for _ in range(2):
        response = asking.request(marker_command(docs))
        assert code(response) == "APPROVAL_DENIED" and not response["error"]["retryable"]
    assert asking.permissions.waiting() == [] and runs_done(docs) == 0
    asking.client.manager.allow_commands(docs)
    assert asking.request(marker_command(docs))["ok"] and runs_done(docs) == 1


def test_no_stops_a_command_that_is_waiting(asking, docs, monkeypatch):
    monkeypatch.setattr(terminal_tools, "ANSWER_SECONDS", 20)

    def say_no():
        while not asking.permissions.waiting():
            time.sleep(0.05)
        asking.answer(False)

    user = threading.Thread(target=say_no)
    user.start()
    assert code(asking.request(marker_command(docs))) == "APPROVAL_DENIED"
    user.join()
    assert runs_done(docs) == 0


def test_blocked_commands_are_shown_to_the_user_only(terminal, docs):  # noqa: F811
    terminal.client.manager.stop_commands(docs)
    for _ in range(3):
        assert code(terminal.request(marker_command(docs))) == "APPROVAL_DENIED"
    (blocked,) = terminal.client.box.runs.recent()
    assert blocked["status"] == "blocked" and "ran.txt" in blocked["command"]
    terminal.client.manager.allow_commands(docs)
    assert terminal.client.error("terminal_status", run_id=blocked["id"])["code"] == "ACCESS_DENIED"


def test_many_commands_make_one_question(asking, docs):
    asking.request(marker_command(docs))
    for number in range(4):
        asking.request([sys.executable, "-c", str(number)])
    (question,) = asking.permissions.waiting()
    assert question.command == marker_command(docs)


def test_an_old_question_disappears_and_can_be_asked_again(asking, docs, monkeypatch):
    asking.request(marker_command(docs))
    (old,) = asking.permissions.waiting()
    with monkeypatch.context() as patch:
        patch.setattr(commands, "WAITING_SECONDS", -1)
        assert asking.permissions.waiting() == []
        asking.request([sys.executable, "-V"])
    (new,) = asking.permissions.waiting()
    assert new.command == [sys.executable, "-V"]
    assert not asking.permissions.answer(old.id, True) or old.id == new.id


def test_apps_and_folders_do_not_share_a_yes(terminal, other_client, docs, tmp_path):  # noqa: F811
    other = Asking(other_client, docs)
    assert code(other.request(marker_command(docs))) == "APPROVAL_REQUIRED"
    second = tmp_path / "Second"
    second.mkdir()
    assert code(Asking(terminal.client, second).request([sys.executable, "-V"])) == (
        "APPROVAL_REQUIRED"
    )
    assert runs_done(docs) == 0


def test_revoking_the_folder_stops_commands_and_deletes_runs(terminal, docs):  # noqa: F811
    run = terminal.python("print('secret plan')")
    folder = terminal.client.box.runs.folder(run["run_id"])
    assert folder.exists()
    main(["revoke", str(docs)])
    assert code(terminal.request([sys.executable, "-V"])) == "ACCESS_DENIED"
    for tool in ("terminal_status", "terminal_read_output"):
        assert terminal.client.error(tool, run_id=run["run_id"])["code"] == "ACCESS_DENIED"
    assert not folder.exists()
    # Allowing the folder again does not bring back the old yes.
    assert code(Asking(terminal.client, docs).request([sys.executable, "-V"])) == (
        "APPROVAL_REQUIRED"
    )


def test_stopping_commands_hides_runs_from_the_ai_but_not_from_the_user(terminal, docs):  # noqa: F811
    run = terminal.python("print(1)")
    assert main(["stop-commands", str(docs)]) == 0
    assert terminal.client.error("terminal_status", run_id=run["run_id"])["code"] == "ACCESS_DENIED"
    assert terminal.client.box.runs.get(run["run_id"])["status"] == "completed"


def test_websites_cannot_ask(client, docs):
    client.manager.database.add_connection("web-1", "claude-web", website=True)
    folder = client.manager.permissions.allow("web-1", docs)
    with pytest.raises(Exception, match="Websites can never"):
        client.manager.commands.ask("web-1", folder.id, "", ["npm", "test"])
    with pytest.raises(Exception, match="Websites can never"):
        client.manager.commands.turn_on("web-1", folder.id)
    assert client.manager.commands.waiting() == []


def test_other_apps_cannot_see_a_run(terminal, other_client, docs):  # noqa: F811
    Terminal(other_client, docs)
    run = terminal.python("print(1)")
    real = other_client.error("terminal_status", run_id=run["run_id"])
    assert real == other_client.error("terminal_status", run_id="run-0000000000")
    assert real == other_client.error("terminal_status", run_id="../../settings")


def test_project_file_cannot_pretend_to_be_a_known_program(terminal, docs, monkeypatch):  # noqa: F811
    (docs / "git.cmd").write_text("@echo hijacked\n")
    (docs / "git").write_text("#!/bin/sh\necho hijacked\n")
    (docs / "git").chmod(0o755)
    monkeypatch.chdir(docs)
    monkeypatch.setenv("PATH", "")
    assert "Program not found: git" in terminal.request(["git"])["error"]["message"]


def test_question_in_the_terminal(asking, docs, monkeypatch, capsys):
    asking.request(marker_command(docs))
    monkeypatch.setattr("tooldock.cli.person_is_typing", lambda: True)
    answers = iter(["", "maybe", "y"])
    monkeypatch.setattr("builtins.input", lambda question: next(answers))
    for _ in range(2):
        assert main(["approve"]) == 0
        assert "Nothing has run" in capsys.readouterr().out
    main(["approve"])
    output = capsys.readouterr().out
    assert "Claude Code wants to run commands in" in output and "delete files" in output
    assert "Allowed." in output and asking.permissions.waiting() == [] and runs_done(docs) == 0
    main(["status"])
    assert "can run commands" in capsys.readouterr().out


def test_an_ai_cannot_answer_for_the_user(terminal, other_client, docs):  # noqa: F811
    other = Asking(other_client, docs)
    other.request(marker_command(docs))
    for command in (["approve"], ["allow-commands", str(docs)]):
        run = terminal.run([sys.executable, "-P", "-m", "tooldock", *command])
        assert run["status"] == "failed" and "terminal window" in run["output"]
    assert code(other.request(marker_command(docs))) == "APPROVAL_REQUIRED"


def test_turning_commands_on_in_the_terminal_needs_a_yes(asking, docs, monkeypatch):
    monkeypatch.setattr("tooldock.cli.person_is_typing", lambda: True)
    monkeypatch.setattr("builtins.input", lambda question: "n")
    assert main(["allow-commands", str(docs)]) == 1
    assert code(asking.request(marker_command(docs))) == "APPROVAL_REQUIRED"
    monkeypatch.setattr("builtins.input", lambda question: "y")
    assert main(["allow-commands", str(docs)]) == 0
    assert asking.request(marker_command(docs))["ok"]


def test_closed_input_is_not_a_person(monkeypatch):
    import os

    from tooldock.system.person import person_is_typing

    with open(os.devnull) as closed:
        monkeypatch.setattr("sys.stdin", closed)
        assert not person_is_typing()


def test_hidden_characters_are_shown_in_the_question():
    command = ["echo", "safe\r\nrm \x1b[2K\u202eevil"]
    text = describe(Question(1, "claude-code", "/work", "", command), {})
    assert not {"\r", "\x1b", "\u202e"} & set(text) and "\\u202e" in text and text.count("\n") == 3


def old_settings(client, version: int) -> sqlite3.Connection:
    """Replace the settings with those of an older ToolDock that had one app and one folder."""
    path = client.manager.database.path
    path.unlink()
    old = sqlite3.connect(path)
    old.executescript("".join(database.UPGRADES[:version]) + f"PRAGMA user_version = {version};")
    old.execute(
        "INSERT INTO connections (id, app, created_at) VALUES (?, 'claude-code', 'then')",
        (client.connection_id,),
    )
    return old


def test_settings_from_version_0_1_are_upgraded(client, docs):
    workspace = client.allow(docs)
    old = old_settings(client, 1)
    old.execute("INSERT INTO folders VALUES (?, ?)", (workspace, str(docs)))
    old.execute("INSERT INTO grants VALUES (?, ?, 'then')", (client.connection_id, workspace))
    old.commit()
    old.close()
    assert client.data("workspace_list", workspace_id=workspace)["files"] == {}
    assert client.manager.allow_commands(docs) == ["claude-code"]


def test_an_old_ask_me_first_does_not_become_a_yes(client, docs):
    workspace = client.allow(docs)
    old = old_settings(client, 3)
    old.execute("INSERT INTO folders VALUES (?, ?)", (workspace, str(docs)))
    for table in ("grants VALUES (?, ?, 'then')", "command_folders VALUES (?, ?)"):
        old.execute(f"INSERT INTO {table}", (client.connection_id, workspace))
    old.execute(
        "INSERT INTO approvals (connection_id, folder_id, request, answer, updated) "
        "VALUES (?, ?, 'npm test', 'always', 1)",
        (client.connection_id, workspace),
    )
    old.execute(
        "INSERT INTO runs VALUES ('run-0000000001', ?, ?, 'npm test', 'completed', 1798365567, "
        '1798365604, 0, \'{"exit_code": 0, "seconds": 37.2, "log_tokens": 391}\')',
        (client.connection_id, workspace),
    )
    # One day with only a connection check, and one day with real use.
    for day, tool in (("01", "tool_instructions"), ("02", "tool_instructions"), ("02", "x")):
        old.execute(f"INSERT INTO usage VALUES ('2026-11-{day}', 'claude-code', '{tool}', 1, 9, 0)")
    old.commit()
    old.close()
    response = client.call("terminal_run", workspace_id=workspace, command=marker_command(docs))
    assert code(response) == "APPROVAL_REQUIRED" and runs_done(docs) == 0
    assert client.box.runs.get("run-0000000001")["result"]["seconds"] == 37.2
    rows = client.manager.database.usage("2026")
    assert ("2026-11-01", "tool_instructions") not in {(r["local_date"], r["tool"]) for r in rows}
    assert [r["seconds"] for r in rows if r["tool"] == "command_finished"] == [37.2]
    assert client.manager.database.connections()[0]["opened_at"]


def test_commands_sent_at_the_same_moment_make_one_question(asking, docs):
    """Codex sends several commands at once. None of them may fail because the settings are busy."""
    from concurrent.futures import ThreadPoolExecutor

    for _ in range(2):
        with ThreadPoolExecutor(12) as pool:
            answers = list(pool.map(lambda _: asking.request(marker_command(docs)), range(12)))
        assert {code(answer) for answer in answers} == {"APPROVAL_REQUIRED"}
        asking.answer(True)
        with ThreadPoolExecutor(2) as pool:  # Answer while other work changes the settings.
            busy = pool.submit(lambda: [asking.client.data("workspace_list") for _ in range(30)])
            for _ in range(15):
                asking.client.manager.stop_commands(docs)
                asking.client.manager.allow_commands(docs)
            busy.result()
        with asking.client.manager.database.open() as db:
            db.execute("DELETE FROM command_folders")
    assert runs_done(docs) == 0
