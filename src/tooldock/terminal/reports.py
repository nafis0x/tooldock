"""Turns a test run into exact counts and short failures, using the test tool's own report file."""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from tooldock.errors import INVALID_INPUT, ToolDockError
from tooldock.permissions.folders import split_relative_path
from tooldock.system.paths import real_path

MAX_REPORT_BYTES = 100 * 1024 * 1024
TEST_TOOLS = ("pytest", "vitest", "jest", "playwright")
SCRIPT_RUNNERS = ("npm", "pnpm", "yarn", "bun")
PYTHON_RUNNERS = ("uv", "poetry", "pdm", "hatch", "rye", "pipenv")
# With one of these, the command shows something else, never ends or writes its own report.
NOT_A_TEST_RUN = {
    "-h", "--help", "-V", "--version", "--collect-only", "--co", "--list", "--listTests",
    "--fixtures", "--markers", "--showConfig", "--init", "--ui", "--watch", "--watchAll",
    "--outputFile", "--junitxml", "--junit-xml", "--json",
}  # fmt: skip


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
    flaky: int = 0  # Passed only after another try.
    times: list[tuple[str, float]] = field(default_factory=list)  # Seconds for each test.

    __test__ = False  # Tells pytest that this is not a test.

    @property
    def total(self) -> int:
        return self.passed + self.skipped + len(self.failures)


def report_tool(command: list[str], folder: Path) -> str | None:
    """Say which known test program a command runs, also behind npx or an npm script.

    None means that it is something else, or that it does not run tests, such as --help.
    """
    words = _script_words(command, folder) or command
    found = _program_words(words)
    if not found:
        return None
    tool, *rest = found
    tool = _name(tool)
    options = {word.split("=")[0] for word in rest}
    if tool not in TEST_TOOLS or options & NOT_A_TEST_RUN or "json" in _reporter(rest):
        return None
    first = next((word for word in rest if not word.startswith("-")), "")
    if tool == "playwright" and rest[:1] != ["test"]:
        return None
    if tool == "vitest" and first in ("list", "bench", "init", "watch", "dev"):
        return None
    return tool


def _name(word: str) -> str:
    """Turn C:/tools/pytest.exe or vitest@latest into the plain program name."""
    name = re.split(r"[/\\]", word)[-1].lower()
    return re.sub(r"\.(exe|cmd|bat|js|mjs)$", "", re.sub(r"(?<=.)@.*", "", name))


def _program_words(words: list[str]) -> list[str]:
    """Leave out what only starts the program, such as npx, uv run or python -m."""
    names = [_name(word) for word in words]
    at = 0
    if (names[0] in PYTHON_RUNNERS and names[1:2] == ["run"]) or (
        names[0] in SCRIPT_RUNNERS and names[1:2] in (["exec"], ["dlx"], ["x"])
    ):
        at = 2
    elif names[0] in ("npx", "bunx", "node"):
        at = 1
    while at and at < len(words) and words[at].startswith("-"):
        at += 1
    if at < len(words) and (names[at] == "py" or names[at].startswith("python")):
        options = words[at + 1 : at + 4]
        if "-m" not in options:
            return []
        at += options.index("-m") + 2
    return words[at:]


def _script_words(command: list[str], folder: Path) -> list[str] | None:
    """Return what a script from package.json runs, with the extra words of the command."""
    script = _script(command, folder)
    if script is None or set(script) & set("&|;<>"):
        return None  # Several commands. Extra options would only reach the last one.
    parts = script.split()
    while parts and (parts[0] == "cross-env" or re.match(r"\w+=", parts[0])):
        parts = parts[1:]
    end = command.index("--") if "--" in command else len(command)
    return parts + command[end + 1 :] or None


def is_script(command: list[str], folder: Path) -> bool:
    """Say whether a command runs a script from package.json, such as npm run build."""
    return _script(command, folder) is not None


def _script(command: list[str], folder: Path) -> str | None:
    runner = _name(command[0])
    if runner not in SCRIPT_RUNNERS:
        return None
    end = command.index("--") if "--" in command else len(command)
    words = [word for word in command[1:end] if not word.startswith("-")]
    if words[:1] in (["run"], ["run-script"]):
        words = words[1:]
    elif words[:1] in (["t"], ["tst"]):
        words = ["test"]
    elif runner == "npm" and words[:1] != ["test"]:
        return None
    try:
        package = json.loads((folder / "package.json").read_text(encoding="utf-8-sig"))
        return str(package["scripts"][words[0]])
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def _reporter(words: list[str]) -> str:
    """Return the report style the command already asks for."""
    for at, word in enumerate(words):
        if word.startswith("--reporter="):
            return word.split("=", 1)[1]
        if word == "--reporter" and at + 1 < len(words):
            return words[at + 1]
    return ""


def report_arguments(
    tool: str, command: list[str], folder: Path, report: Path, test_ids: list[str]
) -> list[str]:
    """Return what to add to the command so the test program also writes a report."""
    chosen = _reporter(_script_words(command, folder) or command)
    files = list(dict.fromkeys(test_id.split(" > ")[0] for test_id in test_ids))
    if tool == "pytest":
        added = [f"--junitxml={report}", "-o", "junit_family=xunit1", *test_ids]
    elif tool == "vitest":
        shown = [] if chosen else ["--reporter=default"]
        added = [*shown, "--reporter=json", f"--outputFile={report}", *files]
    elif tool == "playwright":
        # The last --reporter counts. Its file name comes from report_environment.
        added = [f"--reporter={chosen or 'list'},json", *files]
    else:
        added = ["--json", f"--outputFile={report}", *files]
    is_npm = _name(command[0]) == "npm"
    return ["--", *added] if is_npm and "--" not in command else added


def report_environment(tool: str | None, report: Path) -> dict[str, str]:
    if tool != "playwright":
        return {}
    # Older versions know only the second name.
    return {
        "PLAYWRIGHT_JSON_OUTPUT_FILE": str(report),
        "PLAYWRIGHT_JSON_OUTPUT_NAME": str(report),
    }


def check_test_ids(tool: str | None, test_ids: list[str], folder: Path) -> None:
    """Accept only tests inside the folder. A test ID must never act as an option or outside path."""
    if test_ids and tool is None:
        raise ToolDockError(
            INVALID_INPUT,
            "test_ids: Only pytest, Vitest, Jest and Playwright can run chosen tests.",
        )
    for test_id in test_ids:
        if test_id.startswith(("-", "@")) or any(ord(character) < 32 for character in test_id):
            raise ToolDockError(
                INVALID_INPUT,
                "test_ids: Use IDs from a test result, such as tests/test_a.py::test_b.",
            )
        file = re.split("::| > ", test_id, maxsplit=1)[0]
        if tool == "playwright":
            file = re.sub(r":\d+$", "", file)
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
        data = json.loads(path.read_text(encoding="utf-8"))
        return _playwright(data, folder) if tool == "playwright" else _javascript(data, folder)
    except (OSError, ValueError, ElementTree.ParseError, KeyError, TypeError, AttributeError):
        return None


def _pytest(root: ElementTree.Element) -> TestReport:
    report = TestReport(0, 0, [])
    for case in root.iter("testcase"):
        problems = [part for part in case if part.tag in ("failure", "error")]
        report.times.append((_pytest_id(case), float(case.get("time") or 0)))
        if problems:
            report.failures += [_pytest_failure(case, problem) for problem in problems]
        elif case.find("skipped") is not None:
            report.skipped += 1
        else:
            report.passed += 1
    return report


def _pytest_id(case: ElementTree.Element) -> str:
    file = (case.get("file") or "").replace("\\", "/")
    group = case.get("classname") or ""
    name = case.get("name") or ""
    if file:
        module = file.removesuffix(".py").replace("/", ".")
        classes = group.removeprefix(module).strip(".").split(".") if group != module else []
        return "::".join([file, *[item for item in classes if item], name])
    # A file that could not be loaded has no test inside it.
    return f"{name.replace('.', '/')}.py" if not group else f"{group}::{name}"


def _pytest_failure(case: ElementTree.Element, problem: ElementTree.Element) -> Failure:
    details = problem.text or problem.get("message") or ""
    file = (case.get("file") or "").replace("\\", "/")
    # pytest ends a traceback with file:line: ErrorType.
    places = re.findall(r"^(\S.*?):(\d+): ", details, re.MULTILINE)
    location = f"{places[-1][0]}:{places[-1][1]}".replace("\\", "/") if places else file
    message = _first_line(problem.get("message") or details)
    if problem.tag == "error" and case.get("classname"):
        message = f"Setup or cleanup failed. {message}"
    return Failure(_pytest_id(case), location, message, details)


def _javascript(data: dict, folder: Path) -> TestReport:
    report = TestReport(0, 0, [])
    for suite in data["testResults"]:
        file = _relative(suite["name"], folder)
        failed_here = False
        for test in suite["assertionResults"]:
            test_id = f"{file} > {test['fullName']}"
            report.times.append((test_id, (test.get("duration") or 0) / 1000))
            if test["status"] == "passed":
                report.passed += 1
            elif test["status"] == "failed":
                failed_here = True
                details = "\n\n".join(test.get("failureMessages") or [])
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


def _playwright(data: dict, folder: Path) -> TestReport:
    report = TestReport(0, 0, [])
    root = Path(data["config"]["rootDir"])

    def visit(suite: dict, titles: list[str]) -> None:
        for spec in suite.get("specs", []):
            file = _relative(str(root / spec["file"]), folder)
            name = " > ".join([f"{file}:{spec['line']}", *titles, spec["title"]])
            for test in spec["tests"]:
                project = test.get("projectName")
                _playwright_test(report, f"{name} [{project}]" if project else name, test, folder)
        for inner in suite.get("suites", []):
            visit(inner, [*titles, inner["title"]])

    for suite in data["suites"]:
        visit(suite, [])
    for problem in data.get("errors", []):  # For example a test file that could not be loaded.
        details = problem.get("stack") or problem.get("message") or ""
        report.failures.append(Failure("playwright", "", _first_line(details), details))
    return report


def _playwright_test(report: TestReport, test_id: str, test: dict, folder: Path) -> None:
    results = test["results"]
    report.times.append((test_id, sum(result["duration"] for result in results) / 1000))
    if test["status"] == "skipped":
        report.skipped += 1
    elif test["status"] in ("expected", "flaky"):
        report.passed += 1
        report.flaky += test["status"] == "flaky"
    else:
        errors = results[-1].get("errors", []) if results else []
        details = "\n\n".join(error.get("message") or error.get("value") or "" for error in errors)
        place = next((error["location"] for error in errors if error.get("location")), None)
        location = f"{_relative(place['file'], folder)}:{place['line']}" if place else ""
        report.failures.append(
            Failure(test_id, location or test_id.split(" > ")[0], _first_line(details), details)
        )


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
