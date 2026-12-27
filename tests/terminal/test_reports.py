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
    run = terminal.run([sys.executable, "-c", "print('5 passed')"])
    assert "tests" not in run and run["output"] == "5 passed"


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
    response = terminal.request(command, test_ids=[test_id])
    assert response["error"]["code"] in ("INVALID_INPUT", "ACCESS_DENIED")


SCRIPTS = {
    "test": "vitest run",
    "check:levels": "vitest run --config vitest.levels.mts",
    "e2e": "cross-env CI=1 playwright test --workers=1",
    "unit": "jest --ci",
    "build": "tsc && vite build",
    "verify": "node check.mjs && npm test",
    "watch": "vitest --watch",
}


@pytest.mark.parametrize(
    ("command", "tool"),
    [
        ("pytest", "pytest"),
        ("python -m pytest -x", "pytest"),
        ("python3.12 -P -m pytest", "pytest"),
        ("uv run pytest", "pytest"),
        ("C:/x/pytest.exe", "pytest"),
        ("npx vitest run", "vitest"),
        ("npx --yes vitest@latest run", "vitest"),
        ("npm test", "vitest"),
        ("npm t", "vitest"),
        ("npm test -- --maxWorkers=1", "vitest"),
        ("npm run check:levels", "vitest"),
        ("npm run e2e", "playwright"),
        ("pnpm unit", "jest"),
        ("yarn run unit", "jest"),
        ("node_modules/.bin/jest", "jest"),
        ("npx playwright test --reporter=line", "playwright"),
        # These do not run tests, or ToolDock cannot be sure.
        ("npm run build", None),
        ("npm run verify", None),
        ("npm run watch", None),
        ("npm run missing", None),
        ("npm install", None),
        ("npm", None),
        ("pip install pytest", None),
        ("python tools/pytest", None),
        ("python -c pytest", None),
        ("pytest --collect-only", None),
        ("npx vitest list", None),
        ("npx vitest --reporter=json", None),
        ("npx playwright install chromium", None),
        ("npx playwright test --ui", None),
        ("npx playwright show-report", None),
        ("cargo test", None),
    ],
)
def test_recognizes_test_programs(docs, command, tool):
    (docs / "package.json").write_text(json.dumps({"scripts": SCRIPTS}))
    assert report_tool(command.split(), docs) == tool


def test_a_strange_package_file_is_no_problem(docs):
    for content in ("", "[]", '{"scripts": []}', '{"scripts": {"test": 5}}'):
        (docs / "package.json").write_text(content)
        assert report_tool(["npm", "test"], docs) is None


def test_added_arguments(docs):
    (docs / "package.json").write_text(json.dumps({"scripts": SCRIPTS}))

    def added(tool, command, *test_ids):
        return report_arguments(tool, command.split(), docs, Path("r"), list(test_ids))

    assert added("vitest", "npm test", "a.js > b c")[0] == "--"
    assert "--" not in added("vitest", "npm test -- --maxWorkers=1")
    assert added("jest", "npx jest", "a.js > b c")[-1] == "a.js"
    assert added("vitest", "npx vitest --reporter=dot")[0] == "--reporter=json"
    assert added("playwright", "npx playwright test --reporter line") == ["--reporter=line,json"]
    assert added("playwright", "npx playwright test", "e2e/a.spec.ts:7 > cart > pays") == [
        "--reporter=list,json",
        "e2e/a.spec.ts:7",
    ]


def test_slow_tests_are_named(terminal, docs, monkeypatch):  # noqa: F811
    monkeypatch.setattr("tooldock.terminal.runner.SLOW_TEST", 1)
    write(docs, "test_a.py", "import time\ndef test_slow(): time.sleep(1.2)\ndef test_ok(): pass")
    run = terminal.pytest()
    slow = {"test_id": "test_a.py::test_slow", "seconds": 1}
    assert run["tests"] == {"outcome": "passed", "total": 2, "passed": 2, "slowest": slow}
    # The window shows more than the AI needs.
    saved = terminal.client.box.runs.get(run["run_id"])["result"]["tests"]
    assert saved["slowest"] == [slow] and saved["failed"] == 0


def test_playwright_report(tmp_path):
    def result(status, *errors):
        return {"status": status, "duration": 1500, "errors": list(errors)}

    def spec(title, line, status, *results, project=""):
        tests = [{"status": status, "projectName": project, "results": list(results)}]
        return {"title": title, "file": "a.spec.ts", "line": line, "tests": tests}

    error = {
        "message": "\x1b[31mError: expected 2 to be 3\x1b[0m\nmore",
        "location": {"file": str(tmp_path / "e2e/a.spec.ts"), "line": 12, "column": 3},
    }
    data = {
        "config": {"rootDir": str(tmp_path / "e2e")},
        "suites": [
            {
                "title": "a.spec.ts",
                "specs": [
                    spec("opens", 3, "expected", result("passed")),
                    spec("later", 5, "skipped"),
                    spec("shaky", 7, "flaky", result("failed", error), result("passed")),
                ],
                "suites": [
                    {
                        "title": "cart",
                        "specs": [
                            spec("pays", 11, "unexpected", result("failed", error), project="web")
                        ],
                    }
                ],
            }
        ],
        "errors": [{"message": "Error: Cannot find module './x'"}],
    }
    file = tmp_path / "report.json"
    file.write_text(json.dumps(data))
    report = read_report("playwright", file, tmp_path)
    assert (report.total, report.passed, report.skipped, report.flaky) == (5, 2, 1, 1)
    pays, module = report.failures
    assert (pays.test_id, pays.location, pays.message) == (
        "e2e/a.spec.ts:11 > cart > pays [web]",
        "e2e/a.spec.ts:12",
        "Error: expected 2 to be 3",
    )
    assert module.message == "Error: Cannot find module './x'"
    assert ("e2e/a.spec.ts:7 > shaky", 3.0) in report.times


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
        and read_report("playwright", file, tmp_path) is None
    )


def test_what_changed_since_the_last_run(terminal, docs):  # noqa: F811
    def tests(**values) -> None:
        write(
            docs, "test_a.py", "\n\n".join(f"def test_{n}(): assert {v}" for n, v in values.items())
        )

    def changes(run: dict) -> dict | None:
        return run["tests"].get("since_last_run")

    tests(a=False, b=False, c=True, d=True)
    assert changes(terminal.pytest()) is None  # There is nothing to compare with yet.
    tests(a=True, b=False, c=False, d=True)
    run = terminal.pytest()
    assert changes(run) == {"fixed": 1, "new_failures": 1, "still_failing": 1}
    assert run["failures"][0]["test_id"] == "test_a.py::test_c"  # The new one comes first.
    # Running one test does not count as "the last run", and a deleted test was not fixed.
    terminal.pytest(test_ids=["test_a.py::test_d"])
    tests(c=True, d=True)
    assert changes(terminal.pytest()) == {"fixed": 1}
    assert changes(terminal.pytest()) is None


def test_runs_in_other_folders_are_not_compared(terminal, docs):  # noqa: F811
    write(docs, "api/test_a.py", "def test_a(): assert False")
    write(docs, "web/test_a.py", "def test_a(): assert True")
    terminal.pytest(folder="api")
    assert "since_last_run" not in terminal.pytest(folder="web")["tests"]


def test_moved_tests_are_the_same_tests():
    from tooldock.terminal.runner import _same_test

    assert (
        _same_test("e2e/a.spec.ts:7 > cart > at 10:30 > x") == "e2e/a.spec.ts > cart > at 10:30 > x"
    )
    assert _same_test("tests/test_a.py::test_a[x:1]") == "tests/test_a.py::test_a[x:1]"
