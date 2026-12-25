"""The tools for running approved commands and tests."""

import re
from typing import Annotated

from pydantic import Field, StringConstraints

from tooldock.errors import INVALID_INPUT, ToolDockError
from tooldock.permissions.commands import CommandRequest, unknown_run
from tooldock.terminal import reports
from tooldock.terminal.logs import excerpt, last_lines, problem_lines, read_lines
from tooldock.terminal.programs import check_batch_arguments, find_program
from tooldock.terminal.review import command_text
from tooldock.terminal.runner import Plan, read_failures
from tooldock.tokens import cut_to_tokens, estimate_tokens
from tooldock.tool_base import Arguments, Result, Tool, Workspace

WAIT_SECONDS = 45  # AI apps give up on slow calls, so answer before they do.
SHOWN_FAILURES = 20
Word = Annotated[str, StringConstraints(max_length=8000)]
RunId = Annotated[str, Field(description="Run ID from an earlier result")]


class CommandArguments(Arguments):
    workspace_id: Workspace
    command: list[Word] = Field(
        min_length=1,
        max_length=200,
        description='Program and arguments as a list, such as ["npm", "run", "build"]. No shell syntax',
    )
    folder: str = Field("", description="Run inside this subfolder")
    background: bool = Field(False, description="Return at once. For servers and long work")
    time_limit_minutes: int = Field(
        0, ge=0, le=480, description="0 means 10, or 60 in the background"
    )


class RunArguments(CommandArguments):
    max_tokens: int = Field(500, ge=100, le=10_000)


class TestArguments(CommandArguments):
    test_ids: list[Word] = Field(
        default_factory=list,
        max_length=100,
        description="Only these tests, using IDs from a result",
    )


class RunIdArguments(Arguments):
    run_id: RunId


class ErrorArguments(RunIdArguments):
    test_id: str = Field(description="Test ID from the result")
    max_tokens: int = Field(2000, ge=100, le=20_000)


class OutputArguments(RunIdArguments):
    start_line: int = Field(1, ge=1)
    search: str = Field("", max_length=300, description="Only show lines that contain this text")
    max_tokens: int = Field(2000, ge=100, le=20_000)


def terminal_run(box, arguments: RunArguments) -> Result:
    return _start(box, arguments, max_tokens=arguments.max_tokens)


def terminal_run_tests(box, arguments: TestArguments) -> Result:
    return _start(box, arguments, test_ids=arguments.test_ids)


def _start(box, arguments, *, test_ids: list[str] | None = None, max_tokens: int = 500) -> Result:
    """Check permission and approval, start the command and wait a short while for it."""
    folder = box.permissions.find_folder(box.connection_id, arguments.workspace_id)
    box.commands.check_on(box.connection_id, folder.id)
    place = box.permissions.resolve_subfolder(folder, arguments.folder)
    if any("\0" in word for word in arguments.command) or not arguments.command[0].strip():
        raise ToolDockError(INVALID_INPUT, "command: Give a program name first.")
    program = find_program(arguments.command[0], place)
    words = arguments.command[1:]
    is_test_run = test_ids is not None
    tool = reports.report_tool(arguments.command, place) if is_test_run else None
    run_id = box.runner.new_id()
    report_name = "report.xml" if tool == "pytest" else "report.json"
    if is_test_run:
        reports.check_test_ids(tool, test_ids, place)
    if tool:
        report = box.runs.folder(run_id) / report_name
        words = words + reports.report_arguments(tool, arguments.command, report, test_ids)
    check_batch_arguments(program, words)
    subfolder = place.relative_to(folder.path).as_posix()
    request = CommandRequest(
        arguments.command, program, "" if subfolder == "." else subfolder, chooses_tests=is_test_run
    )
    box.commands.use_approval(box.connection_id, folder.id, request)
    minutes = arguments.time_limit_minutes or (60 if arguments.background else 10)
    plan = Plan(
        box.connection_id,
        folder.id,
        place,
        program,
        words,
        command_text(arguments.command),
        time_limit=minutes * 60,
        test_tool=tool,
        is_test_run=is_test_run,
        report_name=report_name,
    )
    box.runner.start(run_id, plan)
    if box.from_terminal:
        box.runner.wait(run_id, float("inf"))
    else:
        box.runner.wait(run_id, 0.5 if arguments.background else WAIT_SECONDS)
    return _summary(box, _find_run(box, run_id), max_tokens)


def terminal_status(box, arguments: RunIdArguments) -> Result:
    run = _find_run(box, arguments.run_id)
    if run["status"] == "running":
        box.runner.wait(run["id"], 5)  # Saves a second call when it is nearly done.
        run = _find_run(box, arguments.run_id)
    return _summary(box, run, 500)


def terminal_stop(box, arguments: RunIdArguments) -> Result:
    run = _find_run(box, arguments.run_id)
    if run["status"] == "running":
        box.runner.stop(run["id"])
        run = _find_run(box, arguments.run_id)
        if run["status"] == "running":
            return Result({"run_id": run["id"], "status": "stopping"})
    return _summary(box, run, 200)


def terminal_get_errors(box, arguments: ErrorArguments) -> Result:
    run = _find_run(box, arguments.run_id)
    for failure in read_failures(box.runs.folder(run["id"])):
        if failure["test_id"] == arguments.test_id:
            details = failure["details"].strip("\n")
            data = {"test_id": failure["test_id"], "location": failure["location"]}
            data["details"] = _middle_cut(details, arguments.max_tokens)
            return Result(data, _full_size(run))
    raise ToolDockError(INVALID_INPUT, "test_id: This run has no failed test with that ID.")


def terminal_read_output(box, arguments: OutputArguments) -> Result:
    run = _find_run(box, arguments.run_id)
    lines = read_lines(box.runs.folder(run["id"]))
    data: dict = {"run_id": run["id"], "status": run["status"], "total_lines": len(lines)}
    if not arguments.search:
        data["text"], following = excerpt(lines, arguments.start_line, arguments.max_tokens)
        if following:
            data["next_line"] = following
        return Result(data, _full_size(run))
    wanted = arguments.search.casefold()
    matches, used = [], 0
    for number in range(arguments.start_line, len(lines) + 1):
        line = lines[number - 1]
        if wanted in line.casefold():
            text = f"{number}: {line}"
            used += estimate_tokens(text) + 1
            if used > arguments.max_tokens and matches:
                data["next_line"] = number
                break
            matches.append(text)
    data["text"] = "\n".join(matches)
    return Result(data, _full_size(run))


def _find_run(box, run_id: str) -> dict:
    """Return a run of this app, checking again that commands are still allowed in its folder."""
    run = box.runs.get(run_id) if re.fullmatch(r"run-[0-9a-f]{10}", run_id) else None
    if run is None or run["connection_id"] != box.connection_id:
        raise unknown_run()
    if not box.commands.is_on(box.connection_id, run["folder_id"]):
        raise unknown_run()
    return run


def _full_size(run: dict) -> tuple[str, int] | None:
    """The whole log counts as the comparison, once the run has finished."""
    tokens = run["result"].get("log_tokens")
    return (run["id"], tokens) if tokens else None


def _summary(box, run: dict, max_tokens: int) -> Result:
    """Describe a run in as few tokens as possible."""
    folder = box.runs.folder(run["id"])
    result = run["result"]
    data: dict = {"run_id": run["id"], "status": run["status"]}
    for name in ("exit_code", "seconds"):
        if result.get(name) is not None:
            data[name] = result[name]
    lines = read_lines(folder)
    if run["status"] == "running":
        data["message"] = (
            "Still running. Continue other work, then call terminal_status with this run_id."
        )
        data["output"] = last_lines(lines, 200)
        return Result(data)
    data["log_lines"] = len(lines)
    tests = result.get("tests")
    if tests:
        data["tests"] = tests
        failures = read_failures(folder)
        data["failures"] = [
            {name: failure[name] for name in ("test_id", "location", "message")}
            for failure in failures[:SHOWN_FAILURES]
        ]
        if len(failures) > SHOWN_FAILURES:
            data["note"] = f"Only the first {SHOWN_FAILURES} failures are shown."
        if tests["outcome"] in ("passed", "failed", "no_tests"):
            return Result(data, _full_size(run))
        data["note"] = {
            "incomplete": "The test run did not finish properly, so do not treat it as passed.",
            "unknown": "ToolDock cannot count tests for this command. Judge by the exit code and output.",
        }[tests["outcome"]]
    output = last_lines(lines, max_tokens)
    if run["status"] != "completed":
        shown = set(output.split("\n"))
        problems = [item for item in problem_lines(lines) if item["text"] not in shown]
        if problems:
            data["problems"] = problems
    data["output"] = output
    return Result(data, _full_size(run))


def _middle_cut(text: str, max_tokens: int) -> str:
    """Keep the start and the end, because the end of a traceback names the error."""
    if estimate_tokens(text) <= max_tokens:
        return text
    start = text[: cut_to_tokens(text, max_tokens // 3)]
    backwards = text[::-1]
    end = backwards[: cut_to_tokens(backwards, max_tokens * 2 // 3)][::-1]
    return f"{start}\n[middle left out]\n{end}"


TERMINAL_TOOLS = (
    Tool(
        "terminal_run",
        "Run a program in an allowed folder and get a short result. The user approves each new "
        "command. Commands that take longer continue in the background.",
        RunArguments,
        terminal_run,
    ),
    Tool(
        "terminal_run_tests",
        "Run tests and get exact counts and short failures. Works with pytest, Vitest and Jest. "
        "Give the usual test command.",
        TestArguments,
        terminal_run_tests,
    ),
    Tool("terminal_status", "Check a run and get its result.", RunIdArguments, terminal_status),
    Tool("terminal_stop", "Stop a run and everything it started.", RunIdArguments, terminal_stop),
    Tool(
        "terminal_get_errors",
        "Get the full error of one failed test.",
        ErrorArguments,
        terminal_get_errors,
    ),
    Tool(
        "terminal_read_output",
        "Read or search the log of a run by line number.",
        OutputArguments,
        terminal_read_output,
    ),
)
