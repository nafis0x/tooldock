"""Turns a test run into exact counts and short failures, using the test tool's own report file."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from tooldock.errors import INVALID_INPUT, ToolDockError
from tooldock.permissions.folders import split_relative_path
from tooldock.system.paths import real_path

MAX_REPORT_BYTES = 100 * 1024 * 1024
JS_ENDINGS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".mts", ".cjs", ".cts")


@dataclass
class Failure:
    test_id: str
    location: str
    message: str  # One short line.
    details: str  # The full traceback.


@dataclass
class TestReport:
    passed: int
    skipped: int
    failures: list[Failure]

    __test__ = False  # Tells pytest that this is not a test.

    @property
    def total(self) -> int:
        return self.passed + self.skipped + len(self.failures)


def report_tool(command: list[str], folder: Path) -> str | None:
    """Recognize pytest, Vitest or Jest, also behind python -m, npx or an npm script."""
    names = [
        re.sub(r"\.(exe|cmd|bat|js|mjs)$", "", re.split(r"[/\\]", part)[-1].lower())
        for part in command
    ]
    for tool in ("pytest", "vitest", "jest"):
        if tool in names[:4]:
            return tool
    if names[0] in ("npm", "pnpm", "yarn") and set(names[1:3]) & {"test", "t"}:
        try:
            script = json.loads((folder / "package.json").read_text(encoding="utf-8"))["scripts"][
                "test"
            ]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        first = str(script).split()[:1]
        if first and first[0] in ("vitest", "jest"):
            return first[0]
    return None


def report_arguments(tool: str, command: list[str], report: Path, test_ids: list[str]) -> list[str]:
    """Return what to add to the command so the tool also writes a report."""
    if tool == "pytest":
        return [f"--junitxml={report}", "-o", "junit_family=xunit1", *test_ids]
    files = list(dict.fromkeys(test_id.split(" > ")[0] for test_id in test_ids))
    if tool == "vitest":
        added = ["--reporter=default", "--reporter=json", f"--outputFile={report}", *files]
    else:
        added = ["--json", f"--outputFile={report}", *files]
    is_npm = Path(command[0]).stem.lower() == "npm"
    return ["--", *added] if is_npm and "--" not in command else added


def check_test_ids(tool: str | None, test_ids: list[str], folder: Path) -> None:
    """Accept only tests inside the folder. A test ID must never act as an option or outside path."""
    if test_ids and tool is None:
        raise ToolDockError(
            INVALID_INPUT, "test_ids: Only pytest, Vitest and Jest can run chosen tests."
        )
    for test_id in test_ids:
        if test_id.startswith(("-", "@")) or any(ord(character) < 32 for character in test_id):
            raise ToolDockError(
                INVALID_INPUT,
                "test_ids: Use IDs from a test result, such as tests/test_a.py::test_b.",
            )
        file = re.split("::| > ", test_id, maxsplit=1)[0]
        parts = split_relative_path(file)
        try:
            inside = bool(parts) and real_path(folder.joinpath(*parts)).is_relative_to(folder)
        except OSError:
            inside = False
        if not inside:
            raise ToolDockError(INVALID_INPUT, f"test_ids: No such test file: {file}")


def read_report(tool: str, path: Path, folder: Path) -> TestReport | None:
    """Read the report file. None means that the tests stopped before writing it."""
    try:
        if path.stat().st_size > MAX_REPORT_BYTES:
            return None
        if tool == "pytest":
            return _pytest(ElementTree.parse(path).getroot())
        return _javascript(json.loads(path.read_text(encoding="utf-8")), folder)
    except (OSError, ValueError, ElementTree.ParseError, KeyError, TypeError, AttributeError):
        return None


def _pytest(root: ElementTree.Element) -> TestReport:
    report = TestReport(0, 0, [])
    for case in root.iter("testcase"):
        problems = [part for part in case if part.tag in ("failure", "error")]
        if problems:
            report.failures += [_pytest_failure(case, problem) for problem in problems]
        elif case.find("skipped") is not None:
            report.skipped += 1
        else:
            report.passed += 1
    return report


def _pytest_failure(case: ElementTree.Element, problem: ElementTree.Element) -> Failure:
    details = problem.text or problem.get("message") or ""
    file = (case.get("file") or "").replace("\\", "/")
    group = case.get("classname") or ""
    name = case.get("name") or ""
    if file:
        module = file.removesuffix(".py").replace("/", ".")
        classes = group.removeprefix(module).strip(".").split(".") if group != module else []
        test_id = "::".join([file, *[item for item in classes if item], name])
    else:
        # A file that could not be loaded has no test inside it.
        test_id = f"{name.replace('.', '/')}.py" if not group else f"{group}::{name}"
    # pytest ends a traceback with file:line: ErrorType.
    places = re.findall(r"^(\S.*?):(\d+): ", details, re.MULTILINE)
    location = f"{places[-1][0]}:{places[-1][1]}".replace("\\", "/") if places else file
    message = _first_line(problem.get("message") or details)
    if problem.tag == "error" and group:
        message = f"Setup or cleanup failed. {message}"
    return Failure(test_id, location, message, details)


def _javascript(data: dict, folder: Path) -> TestReport:
    report = TestReport(0, 0, [])
    for suite in data["testResults"]:
        file = _relative(suite["name"], folder)
        failed_here = False
        for test in suite["assertionResults"]:
            if test["status"] == "passed":
                report.passed += 1
            elif test["status"] == "failed":
                failed_here = True
                details = "\n\n".join(test.get("failureMessages") or [])
                test_id = f"{file} > {test['fullName']}"
                report.failures.append(
                    Failure(
                        test_id, _js_location(details, file, folder), _first_line(details), details
                    )
                )
            else:
                report.skipped += 1
        if suite["status"] == "failed" and not failed_here:
            details = suite.get("message") or "The test file could not run."
            report.failures.append(Failure(file, file, _first_line(details), details))
    return report


def _js_location(details: str, file: str, folder: Path) -> str:
    name = re.escape(file.rsplit("/", 1)[-1])
    place = re.search(rf"{name}:(\d+)", re.sub(r"\x1b\[[0-9;]*m", "", details))
    return f"{file}:{place[1]}" if place else file


def _relative(name: str, folder: Path) -> str:
    try:
        return Path(name).relative_to(folder).as_posix()
    except ValueError:
        return Path(name).name


def _first_line(text: str) -> str:
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    return lines[0][:300] if lines else "No message."
