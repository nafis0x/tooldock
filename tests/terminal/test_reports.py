"""Test results are exact, and doubt is never reported as success."""

import json
import sys
from pathlib import Path

import pytest

from tests.terminal.helpers import terminal  # noqa: F401 - shared fixture
from tooldock.terminal.reports import read_report, report_arguments, report_tool


def write(docs, name: str, text: str) -> None:
    (docs / name).parent.mkdir(parents=True, exist_ok=True)
    (docs / name).write_text(text)


def test_exact_failures_and_one_error(terminal, docs):  # noqa: F811
    write(
        docs,
        "tests/test_a.py",
        (
            "import pytest\n\nclass TestCart:\n    def test_total(self):\n        items = 3\n        assert items == 4\n\n"
            "@pytest.mark.parametrize('x', ['a b', '[1]'])\ndef test_x(x):\n    assert x == 'a b'\n\n"
            "@pytest.fixture\ndef db():\n    raise RuntimeError('no database')\n\ndef test_db(db):\n    pass\n\n"
            "def test_ok():\n    pass\n\n@pytest.mark.skip\ndef test_later():\n    pass\n"
        ),
    )
    run = terminal.pytest()
    assert run["tests"] == {"outcome": "failed", "total": 6, "passed": 2, "failed": 3, "skipped": 1}
    failures = {item["test_id"]: item for item in run["failures"]}
    cart = failures["tests/test_a.py::TestCart::test_total"]
    assert cart["location"] == "tests/test_a.py:6" and "assert 3 == 4" in cart["message"]
    assert "no database" in failures["tests/test_a.py::test_db"]["message"]
    details = terminal.client.data(
        "terminal_get_errors", run_id=run["run_id"], test_id=cart["test_id"]
    )
    assert "items = 3" in details["details"]
    assert (
        terminal.client.error("terminal_get_errors", run_id=run["run_id"], test_id="x")["code"]
        == "INVALID_INPUT"
    )
    for test_id, outcome in (
        (cart["test_id"], "failed"),
        ("tests/test_a.py::test_ok", "passed"),
        ("tests/test_a.py::test_x[[1]]", "failed"),
    ):
        chosen = terminal.pytest(test_ids=[test_id])
        assert (chosen["tests"]["total"], chosen["tests"]["outcome"]) == (1, outcome), test_id


def test_two_thousand_tests_with_three_failures(terminal, docs):  # noqa: F811
    write(
        docs,
        "test_many.py",
        (
            "import pytest\n@pytest.mark.parametrize('n', range(2000))\ndef test_n(n):\n    assert n not in (7, 800, 1999)\n"
        ),
    )
    run = terminal.pytest()
    assert run["tests"] == {
        "outcome": "failed",
        "total": 2000,
        "passed": 1997,
        "failed": 3,
        "skipped": 0,
    }
    assert [item["test_id"] for item in run["failures"]] == [
        f"test_many.py::test_n[{n}]" for n in (7, 800, 1999)
    ]
    assert len(json.dumps(run)) < 1500


@pytest.mark.parametrize(
    ("code", "outcome"),
    [
        ("def test_ok(): pass", "passed"),
        ("x = 1", "no_tests"),
        ("import os\ndef test_a(): pass\ndef test_b(): os._exit(0)", "incomplete"),
        ("import missing_module_x", "failed"),
        ("def test_a(: pass", "failed"),
        ("import pytest\ndef test_a(): pass\ndef test_b(): pytest.exit('stop')", "incomplete"),
    ],
)
def test_only_real_success_is_called_passed(terminal, docs, code, outcome):  # noqa: F811
    write(docs, "test_a.py", code)
    assert terminal.pytest()["tests"]["outcome"] == outcome


def test_passing_tests_with_a_bad_exit_code(terminal, docs):  # noqa: F811
    write(docs, "test_a.py", "def test_ok(): pass")
    write(docs, "conftest.py", "def pytest_unconfigure(config):\n    import os\n    os._exit(4)\n")
    run = terminal.pytest()
    assert (
        run["exit_code"] == 4
        and run["tests"]["outcome"] == "incomplete"
        and "do not treat" in run["note"]
    )


def test_stopped_tests_are_incomplete(terminal, docs):  # noqa: F811
    write(docs, "test_a.py", "import time\ndef test_a(): time.sleep(60)")
    run = terminal.pytest(background=True)
    stopped = terminal.client.data("terminal_stop", run_id=run["run_id"])
    assert stopped["status"] == "cancelled" and stopped["tests"]["outcome"] == "incomplete"


def test_unknown_test_program_is_not_guessed(terminal):  # noqa: F811
    run = terminal.run([sys.executable, "-c", "print('5 passed')"], "terminal_run_tests")
    assert (
        run["tests"]["outcome"] == "unknown"
        and "cannot count" in run["note"]
        and run["output"] == "5 passed"
    )


def test_secrets_in_failures_are_hidden(terminal, docs):  # noqa: F811
    write(docs, "test_a.py", "def test_a():\n    key = 'ghp_' + 'a1B2' * 9\n    assert key == ''")
    run = terminal.pytest()
    details = terminal.client.data(
        "terminal_get_errors", run_id=run["run_id"], test_id="test_a.py::test_a"
    )
    folder = terminal.client.box.runs.folder(run["run_id"])
    saved = "".join(file.read_text(encoding="utf-8") for file in folder.iterdir())
    assert "ghp_a1B2" not in json.dumps([run, details]) + saved and "[hidden]" in saved


@pytest.mark.parametrize(
    "test_id",
    [
        "--co",
        "-p evil",
        "@args.txt",
        "../outside/test_x.py",
        "C:/x/test_x.py",
        "/x/test_x.py",
        "",
        "missing.py::test",
        "a\nb",
    ],
)
def test_test_ids_cannot_be_options_or_leave_the_folder(terminal, docs, test_id):  # noqa: F811
    write(docs, "../outside/test_x.py", "def test_x(): pass")
    command = [sys.executable, "-m", "pytest"]
    response = terminal.request(command, "terminal_run_tests", test_ids=[test_id])
    assert response["error"]["code"] in ("INVALID_INPUT", "ACCESS_DENIED")
    assert terminal.client.manager.commands.waiting() == []


def test_recognizes_test_tools(docs):
    (docs / "package.json").write_text('{"scripts": {"test": "vitest run"}}')
    for command, tool in (
        (["pytest"], "pytest"),
        (["python", "-m", "pytest", "-x"], "pytest"),
        (["uv", "run", "pytest"], "pytest"),
        (["npx", "vitest", "run"], "vitest"),
        (["npm", "test"], "vitest"),
        (["npm", "run", "build"], None),
        (["node_modules/.bin/jest"], "jest"),
        (["C:\\x\\pytest.exe"], "pytest"),
        (["cargo", "test"], None),
    ):
        assert report_tool(command, docs) == tool, command
    assert report_arguments("vitest", ["npm", "test"], Path("r"), ["a.js > b c"])[0] == "--"
    assert report_arguments("jest", ["npx", "jest"], Path("r"), ["a.js > b c"])[-1] == "a.js"


def test_javascript_report(tmp_path):
    suites = [
        {
            "name": str(tmp_path / "src/a.test.js"),
            "status": "failed",
            "message": "",
            "assertionResults": [
                {"status": "passed", "fullName": "math adds"},
                {
                    "status": "failed",
                    "fullName": "math fails",
                    "failureMessages": [
                        "\x1b[31mAssertionError: expected 2 to be 3\x1b[0m\n    at C:/p/src/a.test.js:12:5"
                    ],
                },
                {"status": "skipped", "fullName": "math later"},
                {"status": "todo", "fullName": "math idea"},
            ],
        },
        {
            "name": str(tmp_path / "src/b.test.js"),
            "status": "failed",
            "message": "Cannot find module",
            "assertionResults": [],
        },
    ]
    file = tmp_path / "report.json"
    file.write_text(json.dumps({"testResults": suites}))
    report = read_report("vitest", file, tmp_path)
    assert (report.total, report.passed, report.skipped) == (5, 1, 2)
    first, second = report.failures
    assert (first.test_id, first.location, first.message) == (
        "src/a.test.js > math fails",
        "src/a.test.js:12",
        "AssertionError: expected 2 to be 3",
    )
    assert (second.test_id, second.message) == ("src/b.test.js", "Cannot find module")


@pytest.mark.parametrize("content", ["", "{", "[]", '{"testResults": [{}]}', "null"])
def test_broken_report_is_not_a_result(tmp_path, content):
    file = tmp_path / "report"
    file.write_text(content)
    assert (
        read_report("jest", file, tmp_path) is None
        and read_report("pytest", file, tmp_path) is None
    )
