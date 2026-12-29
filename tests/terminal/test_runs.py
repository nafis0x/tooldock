"""Commands end cleanly, however they end, and results stay short."""

import json
import os
import shutil
import sys
import time

import pytest

from tests.terminal.helpers import terminal  # noqa: F401 - shared fixture
from tooldock import terminal_tools
from tooldock.cli import main
from tooldock.tools import to_text
from tooldock.usage.report import usage_report

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows behavior")
CHILD = "import subprocess, sys, time; "
BEAT = "while True: open('beat.txt', 'a').write('x'); time.sleep(0.05)"


def is_beating(docs) -> bool:
    """Say whether a child process is still writing to its file."""
    file = docs / "beat.txt"
    before = file.stat().st_size if file.exists() else 0
    time.sleep(0.6)
    return (file.stat().st_size if file.exists() else 0) > before


def start_family(terminal, **more) -> dict:  # noqa: F811
    """Start a command whose child process keeps writing to a file."""
    child = f"import time\n{BEAT}"
    return terminal.python(
        CHILD + f"subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(60)",
        background=True,
        **more,
    )


def wait_for_beat(docs) -> None:
    deadline = time.monotonic() + 15
    while not (docs / "beat.txt").exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert is_beating(docs)


def test_success_and_failure(terminal):  # noqa: F811
    good = terminal.python("print('hello')")
    assert (good["status"], good["output"]) == ("completed", "hello")
    assert "exit_code" not in good and "log_lines" not in good  # Nothing more to know.
    bad = terminal.python("print('working'); raise SystemExit(7)")
    assert (bad["status"], bad["exit_code"]) == ("failed", 7)


def test_errors_are_found_in_a_long_log(terminal):  # noqa: F811
    code = "for n in range(3000): print('warning: old style', n, '\\nsrc/a.c:9: error: missing ;' if n == 40 else '')"
    run = terminal.python(code + "\nraise SystemExit(1)")
    assert (
        run["problems"][0]["text"] == "src/a.c:9: error: missing ;" and len(json.dumps(run)) < 4000
    )
    line = run["problems"][0]["line"]
    text = terminal.client.data("terminal_read_output", run_id=run["run_id"], start_line=line)[
        "text"
    ]
    assert text.startswith(f"{line}: src/a.c:9")


@pytest.mark.parametrize(
    "words", [["&&", "echo", "hacked"], ["|", "more"], ["; echo hacked"], ["$(whoami)"], ["%PATH%"]]
)
def test_shell_signs_are_plain_text(terminal, words):  # noqa: F811
    run = terminal.run([sys.executable, "-c", "import sys; print(sys.argv[1:])", *words])
    assert run["output"] == str(words)


@windows_only
def test_batch_files_refuse_shell_signs(terminal, docs):  # noqa: F811
    (docs / "tool.cmd").write_text("@echo got %*\n")
    assert terminal.run(["./tool.cmd", "two words", "ok"])["output"] == 'got "two words" ok'
    for word in ("a&calc", "a|b", "%PATH%", 'a"b', "a^b", "a>b", "a\nb"):
        error = terminal.request(["./tool.cmd", word])["error"]
        assert error["code"] == "INVALID_INPUT" and "tool.cmd" in error["message"]


@pytest.mark.parametrize(
    "command", [["no-such-program"], ["cd", "src"], [""], [" "], ["../outside"], ["a\0b"]]
)
def test_missing_programs_are_named(terminal, command):  # noqa: F811
    if command == ["cd", "src"] and sys.platform != "win32":
        pytest.skip("Some systems have a cd program")
    error = terminal.request(command)["error"]
    assert error["code"] == "INVALID_INPUT"


def test_file_that_is_not_a_program(terminal, docs):  # noqa: F811
    (docs / "fake.exe").write_bytes(b"not a program")
    (docs / "fake.exe").chmod(0o755)
    response = terminal.request(["./fake.exe"])
    assert not response["ok"] or response["data"]["status"] == "failed"


def test_input_is_closed(terminal):  # noqa: F811
    run = terminal.python("print(input('Continue? '))")
    assert run["status"] == "failed" and "EOFError" in run["output"] and run["seconds"] < 10


def test_subfolder_and_outside_folder(terminal, docs):  # noqa: F811
    (docs / "app").mkdir()
    run = terminal.python("import os; print(os.path.basename(os.getcwd()))", folder="app")
    assert run["output"] == "app"
    assert terminal.request([sys.executable, "-V"], folder="..")["error"]["code"] == "ACCESS_DENIED"


def test_stop_ends_the_whole_family(terminal, docs):  # noqa: F811
    run = start_family(terminal)
    assert run["status"] == "running" and "terminal_status" in run["message"]
    wait_for_beat(docs)
    stopped = terminal.client.data("terminal_stop", run_id=run["run_id"])
    assert stopped["status"] == "cancelled" and not is_beating(docs)
    again = terminal.client.data("terminal_stop", run_id=run["run_id"])
    assert again["status"] == "cancelled"


def test_time_limit_ends_the_whole_family(terminal, docs, monkeypatch):  # noqa: F811
    from tooldock.terminal import runner

    original = runner.CommandRunner.start

    def start_with_short_limit(self, run_id, plan):
        plan.time_limit = 3
        original(self, run_id, plan)

    monkeypatch.setattr(runner.CommandRunner, "start", start_with_short_limit)
    run = start_family(terminal)
    wait_for_beat(docs)
    deadline = time.monotonic() + 15
    while run["status"] == "running" and time.monotonic() < deadline:
        run = terminal.client.data("terminal_status", run_id=run["run_id"])
    assert run["status"] == "timed_out" and not is_beating(docs)


def test_stopping_one_run_leaves_others(terminal, docs, monkeypatch):  # noqa: F811
    monkeypatch.setattr(terminal_tools, "WAIT_SECONDS", 1)
    first = terminal.python(
        "import time; print('one', flush=True); time.sleep(60)", background=True
    )
    second = terminal.python(
        "import time; print('two', flush=True); time.sleep(60)", background=True
    )
    terminal.client.data("terminal_stop", run_id=first["run_id"])
    assert terminal.client.data("terminal_status", run_id=second["run_id"])["status"] == "running"
    deadline = time.monotonic() + 10
    while "two" not in terminal.log(second) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert "two" in terminal.log(second) and "two" not in terminal.log(first)


def test_programs_left_behind_do_not_block_the_result(terminal, docs):  # noqa: F811
    child = f"import time\n{BEAT}"
    run = terminal.python(
        CHILD + f"subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(1); print('done')"
    )
    seconds = terminal.client.box.runs.get(run["run_id"])["result"]["seconds"]
    assert run["status"] == "completed" and seconds < 10 and not is_beating(docs)


def test_slow_command_continues_in_the_background(terminal, monkeypatch):  # noqa: F811
    with monkeypatch.context() as patch:
        patch.setattr(terminal_tools, "WAIT_SECONDS", 0.3)
        run = terminal.python("import time; time.sleep(2); print('finished')")
    assert run["status"] == "running"
    done = terminal.client.data("terminal_status", run_id=run["run_id"])
    assert done["status"] == "completed" and done["output"] == "finished"


def test_another_session_of_the_same_app_can_stop_it(terminal, manager):  # noqa: F811
    from tooldock.tools import ToolBox

    run = terminal.python("import time; time.sleep(60)", background=True)
    second = ToolBox(manager.database, terminal.client.connection_id)
    assert second.call("terminal_stop", {"run_id": run["run_id"]})["ok"]
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        status = second.call("terminal_status", {"run_id": run["run_id"]})["data"]["status"]
        if status != "running":
            break
    assert status == "cancelled"


def test_closing_the_app_marks_runs_as_interrupted(terminal, docs):  # noqa: F811
    run = start_family(terminal)
    wait_for_beat(docs)
    terminal.client.box.close()
    assert terminal.client.box.runs.get(run["run_id"])[
        "status"
    ] == "interrupted" and not is_beating(docs)


def test_a_crash_is_never_a_success(terminal, monkeypatch):  # noqa: F811
    from tooldock.storage import runs

    store = terminal.client.box.runs
    store.add("run-aaaaaaaaaa", terminal.client.connection_id, terminal.workspace, "pytest")
    monkeypatch.setattr(runs, "SILENT_SECONDS", -1)
    assert (
        terminal.client.data("terminal_status", run_id="run-aaaaaaaaaa")["status"] == "interrupted"
    )


def test_too_many_runs(terminal):  # noqa: F811
    command = [sys.executable, "-c", "import time; time.sleep(60)"]
    for _ in range(8):
        assert terminal.request(command, background=True)["ok"]
    assert terminal.request(command, background=True)["error"]["code"] == "RESOURCE_LIMIT"


def test_search_and_pages_in_a_log(terminal):  # noqa: F811
    run = terminal.python(
        "for n in range(1, 2001): print('row', n, 'Match' if n % 100 == 0 else '')"
    )
    call = terminal.client.data
    found = call("terminal_read_output", run_id=run["run_id"], search="match")["text"].split("\n")
    assert len(found) == 20 and found[0] == "100: row 100 Match"
    lines, start = [], 1
    while start:
        page = call("terminal_read_output", run_id=run["run_id"], start_line=start, max_tokens=3000)
        lines += page["text"].split("\n")
        start = page.get("next_line")
    assert len(lines) == 2000 and lines[-1].startswith("2000: ")


def test_savings_count_the_whole_log_once(terminal):  # noqa: F811
    run = terminal.python("for n in range(5000): print('compiling file number', n)")
    for _ in range(3):
        terminal.client.data("terminal_status", run_id=run["run_id"])
    report = usage_report(terminal.client.manager.database, "month")
    size = terminal.client.box.runs.get(run["run_id"])["result"]["log_tokens"]
    assert report["full_tokens"] == size > 20_000 and report["saved_percent"] > 90


def test_user_can_see_and_delete_runs(terminal, capsys):  # noqa: F811
    run = terminal.python("print('visible to the user')")
    main(["runs"])
    main(["runs", run["run_id"]])
    output = capsys.readouterr().out
    assert run["run_id"] in output and "visible to the user" in output
    main(["runs", "--clear"])
    assert not os.path.exists(terminal.client.box.runs.folder(run["run_id"]))
    assert terminal.client.error("terminal_status", run_id=run["run_id"])["code"] == "ACCESS_DENIED"


def test_status_waits_for_the_result(terminal):  # noqa: F811
    run = terminal.python("import time; time.sleep(2); print('ready')", background=True)
    began = time.monotonic()
    done = terminal.client.data("terminal_status", run_id=run["run_id"])
    assert done["status"] == "completed" and time.monotonic() - began < 10


def test_status_also_waits_in_another_session(terminal, manager):  # noqa: F811
    from tooldock.tools import ToolBox

    run = terminal.python("import time; time.sleep(2)", background=True)
    second = ToolBox(manager.database, terminal.client.connection_id)
    done = second.call("terminal_status", {"run_id": run["run_id"]})
    assert done["data"]["status"] == "completed"


def test_a_running_answer_is_very_short(terminal, monkeypatch):  # noqa: F811
    monkeypatch.setattr(terminal_tools, "WAIT_SECONDS", 1)
    code = "import time\nfor n in range(500): print('compiling a file with a long name', n, flush=True)\ntime.sleep(60)"
    run = terminal.python(code, background=True)
    status = terminal.client.data("terminal_status", run_id=run["run_id"])
    assert status["status"] == "running" and status["last_line"].endswith("499")
    assert len(json.dumps(status)) < 250


def test_each_run_knows_what_the_ai_was_sent(terminal):  # noqa: F811
    run = terminal.python("for n in range(5000): print('compiling file number', n)")
    store = terminal.client.box.runs
    first = store.get(run["run_id"])["sent_tokens"]
    terminal.client.data("terminal_read_output", run_id=run["run_id"], start_line=10)
    later = store.get(run["run_id"])
    assert 0 < first < later["sent_tokens"] < later["result"]["log_tokens"]


def test_time_of_commands_survives_deleting_them(terminal):  # noqa: F811
    terminal.python("import time; time.sleep(1)")
    main(["runs", "--clear"])
    commands = usage_report(terminal.client.manager.database, "month")["commands"]
    assert commands["finished"] == 1 and commands["seconds"] >= 1


def test_environment(terminal):  # noqa: F811
    code = "import os; print(os.environ['PLACE'], 'PATH' in os.environ)"
    more = {"PLACE": "C:/my tools & more", "API_TOKEN": "abcdef0123456789abcdef"}
    run = terminal.python(code, environment=more)
    assert run["output"] == "C:/my tools & more True"
    shown = terminal.client.box.runs.get(run["run_id"])["command"]
    assert "PLACE=C:/my tools & more" in shown and "abcdef0123456789" not in shown


@pytest.mark.parametrize("name", ["", "A=B", "A B", "1A", "A\0", "A" * 0 + "-x"])
def test_strange_variable_names_are_refused(terminal, name):  # noqa: F811
    error = terminal.request([sys.executable, "-V"], environment={name: "1"})["error"]
    assert error["code"] == "INVALID_INPUT"


def answer(terminal, command: list[str], **more) -> dict:  # noqa: F811
    """Exactly what the AI gets."""
    response = terminal.request(command, **more)
    assert response["ok"]
    return response["data"]


@pytest.fixture
def scripts(docs):
    """An npm project. The scripts run Python, so no Node program is needed for the output."""

    def write(**code: str) -> None:
        for name, text in code.items():
            (docs / f"{name}.py").write_text(text)
        commands = {name: f'"{sys.executable}" {name}.py' for name in code}
        (docs / "package.json").write_text(json.dumps({"name": "shop", "scripts": commands}))

    if not shutil.which("npm"):
        pytest.skip("npm is not installed")
    return write


def test_short_output_costs_almost_nothing(terminal):  # noqa: F811
    assert answer(terminal, [sys.executable, "-c", "pass"]) == {"status": "completed"}
    short = answer(terminal, [sys.executable, "-c", "print('one'); print(); print('two')"])
    assert short == {"status": "completed", "output": "one\n\ntwo"}
    run = terminal.client.box.runs.recent(1)[0]
    assert run["sent_tokens"] > 0  # Activity still knows what it cost.


def test_a_complete_short_output_looks_like_in_a_terminal(terminal):  # noqa: F811
    good = terminal.request([sys.executable, "-c", "print('\"one\"'); print('two')"])
    assert to_text(good) == '"one"\ntwo'
    run = terminal.client.box.runs.recent(1)[0]
    # It never costs more than without ToolDock.
    assert run["sent_tokens"] <= run["result"]["log_tokens"]
    silent = terminal.request([sys.executable, "-c", "pass"])
    failed = terminal.request([sys.executable, "-c", "print('one'); raise SystemExit(1)"])
    cut = terminal.request([sys.executable, "-c", "print('word ' * 900)"])
    for response in (silent, failed, cut):  # Here the AI needs to know more than the output.
        assert json.loads(to_text(response)) == response


def test_a_script_that_worked_shows_only_its_end(terminal, scripts):  # noqa: F811
    lines = "for n in range(40): print('compiled a file with a long name', n)\n"
    scripts(
        quiet="pass", build=lines + "print('Build done')", odd="print('error: old key')\n" + lines
    )
    assert answer(terminal, ["npm", "run", "quiet"]) == {"status": "completed"}
    build = answer(terminal, ["npm", "run", "build"])
    assert build["end_of_output"].endswith("39\nBuild done") and "npm" not in json.dumps(build)
    assert build["log_lines"] > 40 and len(json.dumps(build)) < 320
    whole = terminal.client.data("terminal_read_output", run_id=build["run_id"], search="name 0")
    assert "long name 0" in whole["text"]
    # The AI can ask for more, and complaints are never hidden.
    more = answer(terminal, ["npm", "run", "build"], max_tokens=2000)
    assert "long name 0" in more["output"]
    assert "old key" in answer(terminal, ["npm", "run", "odd"])["problems"][0]["text"]


def test_a_script_that_failed_shows_everything_as_before(terminal, scripts):  # noqa: F811
    scripts(build="print('src/a.ts: error: missing name')\nraise SystemExit(2)")
    failed = answer(terminal, ["npm", "run", "build"])
    assert failed["status"] == "failed" and failed["exit_code"] and failed["run_id"]
    assert "missing name" in failed["output"]


def test_other_commands_are_not_cut_like_scripts(terminal):  # noqa: F811
    code = "for n in range(30): print('commit', n, 'by a person')"
    shown = answer(terminal, [sys.executable, "-c", code])
    assert shown["output"].count("\n") == 29 and "end_of_output" not in shown
