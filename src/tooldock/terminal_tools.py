"""The tools for running approved commands and tests."""

import re
import time
from typing import Annotated

from pydantic import Field, StringConstraints

from tooldock.errors import APPROVAL_DENIED, INVALID_INPUT, ToolDockError
from tooldock.permissions.commands import needs_answer, unknown_run
from tooldock.terminal import git, reports
from tooldock.terminal.failures import (
    current_ids,
    file_of,
    group_by_message,
    read_failures,
    read_left,
)
from tooldock.terminal.logs import excerpt, last_lines, problem_lines, read_lines
from tooldock.terminal.programs import check_batch_arguments, check_environment, find_program
from tooldock.terminal.redact import Redactor
from tooldock.terminal.review import command_text
from tooldock.terminal.runner import Plan, Step
from tooldock.tokens import cut_to_tokens, estimate_tokens
from tooldock.tool_base import Arguments, Result, Tool, Workspace

WAIT_SECONDS = 45  # AI apps give up on slow calls, so answer before they do.
ANSWER_SECONDS = 45  # The first time, wait this long for the user to click Allow.
ASK_AGAIN_SECONDS = 3  # How long to wait when the user already had time to answer.
SHOWN_FAILURES = 20
USUAL_TOKENS = 500
SCRIPT_LINES = 4  # Enough to see that a build worked. The AI can ask for more.
SCRIPT_TOKENS = 60
MAX_IDS_LENGTH = 5000
LONG_TESTS = 20  # Seconds. Then it is worth running only what failed.
Word = Annotated[str, StringConstraints(max_length=8000)]
RunId = Annotated[str, Field(description="Run ID from an earlier result")]


class RunArguments(Arguments):
    workspace_id: Workspace
    command: list[Word] = Field(
        min_length=1,
        max_length=200,
        description='Program and arguments as a list, such as ["npm", "test"]. No shell syntax',
    )
    folder: str = Field("", description="Run inside this subfolder")
    test_ids: list[Word] = Field(
        default_factory=list,
        max_length=100,
        description="Only these tests, using IDs from a result",
    )
    only_failed: bool = Field(False, description="Only tests that still fail, to check a fix")
    stop_after_failures: int = Field(0, ge=0, le=1000, description="0 means never")
    environment: dict[str, Word] = Field(
        default_factory=dict,
        max_length=50,
        description='Extra environment variables, such as {"CI": "1"}. No need for a shell',
    )
    background: bool = Field(False, description="Only for servers. Not for tests or builds")
    time_limit_minutes: int = Field(
        0, ge=0, le=480, description="0 means 60 for tests, 10 for others"
    )
    max_tokens: int = Field(USUAL_TOKENS, ge=100, le=10_000)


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
    """Check permission, start the command and wait a short while for it."""
    began = time.monotonic()
    folder = box.permissions.find_folder(box.connection_id, arguments.workspace_id)
    place = box.permissions.resolve_subfolder(folder, arguments.folder)
    if any("\0" in word for word in arguments.command) or not arguments.command[0].strip():
        raise ToolDockError(INVALID_INPUT, "command: Give a program name first.")
    shown_as = command_text(arguments.command)
    if arguments.environment:
        settings = [f"{name}={value}" for name, value in arguments.environment.items()]
        shown_as = f"{Redactor().clean_text(command_text(settings))} {shown_as}"
    check_environment(arguments.environment)
    run_id = box.runner.new_id()
    steps = _steps(box, arguments, folder, place, shown_as, run_id)
    _get_permission(box, folder, place, arguments.command, shown_as)
    tests = any(step.test_tool for step in steps)
    minutes = arguments.time_limit_minutes or (60 if tests or arguments.background else 10)
    plan = Plan(
        box.connection_id,
        folder.id,
        place,
        shown_as,
        time_limit=minutes * 60,
        steps=steps,
        is_script=reports.is_script(arguments.command, place),
        git=git.reading_command(arguments.command),
        chosen_tests=bool(
            arguments.test_ids or arguments.only_failed or arguments.stop_after_failures
        ),
        only_failed=arguments.only_failed,
    )
    box.runner.start(run_id, plan)
    left = max(WAIT_SECONDS - (time.monotonic() - began), 1)
    if box.from_terminal:
        left = float("inf")
    box.runner.wait(run_id, 0.5 if arguments.background else left)
    result = _summary(box, _find_run(box, run_id), arguments.max_tokens)
    if result.data["status"] == "running":
        result.data["message"] = "Call terminal_status. It waits for the result."
    return result


def _steps(box, arguments: RunArguments, folder, place, shown_as: str, run_id: str) -> list[Step]:
    """Plan each program to start, with what it needs to write an exact test report."""
    commands = reports.script_steps(arguments.command, place)
    failed: list[dict] = []
    if arguments.only_failed:
        before = box.runs.newest_tests(box.connection_id, folder.id, shown_as, str(place))
        failed = read_left(box.runs.folder(before)) if before else []
        if arguments.test_ids or not current_ids(failed, place):
            raise ToolDockError(
                INVALID_INPUT,
                "only_failed: No failed test of this exact command is known. Run it without "
                "only_failed and test_ids.",
            )
    elif arguments.test_ids and len(commands) > 1:
        names = " or ".join(command_text(command) for command in commands)
        raise ToolDockError(INVALID_INPUT, f"test_ids: Use them with one step: {names}")
    steps = []
    for number, command in enumerate(commands, 1):
        name = command_text(command)
        tool = reports.report_tool(command, place)
        if tool is None and arguments.stop_after_failures and len(commands) == 1:
            raise ToolDockError(
                INVALID_INPUT,
                "stop_after_failures: This works only with pytest, Vitest, Jest and Playwright.",
            )
        # The name is missing when the script had only one step.
        mine = [item for item in failed if len(commands) == 1 or item["step"] == name]
        test_ids = current_ids(mine, place) if arguments.only_failed else arguments.test_ids
        if arguments.only_failed and tool and not test_ids:
            continue
        reports.check_test_ids(tool, test_ids, place)
        named = test_ids
        if sum(map(len, test_ids)) > MAX_IDS_LENGTH:  # Windows allows no longer commands.
            named = list(dict.fromkeys(file_of(test_id) for test_id in test_ids))
        program = find_program(command[0], place)
        words = command[1:]
        report = None
        environment = dict(arguments.environment)
        if tool:
            ending = "xml" if tool == "pytest" else "json"
            report = box.runs.folder(run_id) / f"report-{number}.{ending}"
            words = words + reports.report_arguments(
                tool,
                command,
                place,
                report,
                named,
                projects=sorted({item["project"] for item in mine} - {""}),
                stop_after=arguments.stop_after_failures,
            )
            environment |= reports.report_environment(tool, report, test_ids, environment)
        check_batch_arguments(program, words)
        steps.append(Step(program, words, name, environment, tool, report, test_ids))
    return steps


def _get_permission(box, folder, place, command: list[str], shown_as: str) -> None:
    """Return when the user allowed commands in this folder. Only the first command asks."""
    subfolder = place.relative_to(folder.path).as_posix()
    ask = (box.connection_id, folder.id, "" if subfolder == "." else subfolder, command)
    try:
        asked = box.commands.ask(*ask)
        if asked is None:
            return
        # Waiting here lets the command start as soon as the user clicks Allow.
        stop = time.monotonic() + max(asked + ANSWER_SECONDS - time.time(), ASK_AGAIN_SECONDS)
        while time.monotonic() < stop:
            time.sleep(0.3)
            if box.commands.ask(*ask) is None:
                return
    except ToolDockError as error:
        if error.code == APPROVAL_DENIED:
            box.runs.add_blocked(box.connection_id, folder.id, shown_as)
        raise
    raise needs_answer()


def terminal_status(box, arguments: RunIdArguments) -> Result:
    run = _find_run(box, arguments.run_id)
    if run["status"] == "running":
        box.runner.wait(run["id"], WAIT_SECONDS)
        run = _find_run(box, arguments.run_id)
    return _summary(box, run, USUAL_TOKENS)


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
            return Result(data, _full_size(run), run["id"])
    raise ToolDockError(INVALID_INPUT, "test_id: This run has no failed test with that ID.")


def terminal_read_output(box, arguments: OutputArguments) -> Result:
    run = _find_run(box, arguments.run_id)
    lines = read_lines(box.runs.folder(run["id"]))
    data: dict = {"run_id": run["id"], "status": run["status"], "total_lines": len(lines)}
    if not arguments.search:
        data["text"], following = excerpt(lines, arguments.start_line, arguments.max_tokens)
        if following:
            data["next_line"] = following
        return Result(data, _full_size(run), run["id"])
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
    return Result(data, _full_size(run), run["id"])


def _find_run(box, run_id: str) -> dict:
    """Return a run of this app, checking again that commands are still allowed in its folder."""
    run = box.runs.get(run_id) if re.fullmatch(r"run-[0-9a-f]{10}", run_id) else None
    if run is None or run["connection_id"] != box.connection_id:
        raise unknown_run()
    if run["status"] in ("blocked", "document"):  # These are notes for the user, not runs.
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
    if result.get("exit_code"):  # "completed" already means 0.
        data["exit_code"] = result["exit_code"]
    if "seconds" in result:
        data["seconds"] = round(result["seconds"])
    lines = read_lines(folder)
    if run["status"] == "running":
        data["seconds"] = round(time.time() - run["started"])
        if lines:
            data["last_line"] = last_lines(lines[-5:], 40)
        so_far = reports.count_live(folder)
        if so_far:
            data["tests_so_far"] = so_far
        return Result(data, None, run["id"])
    tests = result.get("tests")
    if tests:
        data["tests"] = {name: value for name, value in tests.items() if value}
        if tests.get("slowest"):
            data["tests"]["slowest"] = tests["slowest"][0]
        if tests.get("since_last_run"):
            changes = tests["since_last_run"]
            data["tests"]["since_last_run"] = {name: n for name, n in changes.items() if n}
        failures = read_failures(folder)
        if failures:
            groups = group_by_message(failures)
            data["failures"] = groups[:SHOWN_FAILURES]
            if len(groups) > SHOWN_FAILURES:
                data["note"] = f"{len(groups) - SHOWN_FAILURES} other messages are not shown."
        if result.get("not_started"):
            data["not_started"] = result["not_started"]
        if tests["outcome"] in ("passed", "failed", "no_tests"):
            if tests["outcome"] == "failed" and result["seconds"] >= LONG_TESTS:
                data["next"] = "After a fix, run the same command with only_failed."
            if tests["outcome"] == "passed" and result.get("only_failed"):
                data["next"] = "Run all tests once before you finish."
            return Result(data, _full_size(run), run["id"])
        data["note"] = "The tests did not finish, so do not treat them as passed."
        if tests.get("total") and run["status"] != "failed":  # Stopped, not crashed.
            data["note"] += " These are the results so far."
            return Result(data, _full_size(run), run["id"])
    elif run["status"] == "completed":
        if result.get("git") == "status":
            lines = git.without_advice(lines)
        short = _short_answer(lines, bool(result.get("script")), max_tokens)
        if short is None and result.get("git"):
            answer = git.shorten(result["git"], lines, max_tokens)
            short = {"status": "completed", "log_lines": len(lines), **answer}
        if short is not None:
            return Result(
                {**({"run_id": run["id"]} if "log_lines" in short else {}), **short},
                _full_size(run),
                run["id"],
            )
    output = last_lines(lines, max_tokens)
    if len(output) < sum(map(len, lines)):
        data["log_lines"] = len(lines)  # There is more to read than this.
    if run["status"] != "completed":
        shown = set(output.split("\n"))
        problems = [item for item in problem_lines(lines) if item["text"] not in shown]
        if problems:
            data["problems"] = problems
    data["output"] = output
    return Result(data, _full_size(run), run["id"])


def _short_answer(lines: list[str], is_script: bool, max_tokens: int) -> dict | None:
    """Say only what the AI needs when a command worked. None if the output is too long for that.

    Without this, a command that prints two lines would cost more with ToolDock than without it.
    """
    total = len(lines)
    if is_script:
        # npm first repeats the name and the command, and may advertise a new version at the end.
        lines = [
            line
            for at, line in enumerate(lines)
            if not line.startswith("npm notice") and not (at < 5 and line.startswith("> "))
        ]
    text = "\n".join(lines).strip("\n")
    size = estimate_tokens(text)
    if is_script and size > SCRIPT_TOKENS and max_tokens == USUAL_TOKENS:
        end = [line for line in lines if line.strip()][-SCRIPT_LINES:]
        answer = {"status": "completed", "log_lines": total}
        # A script can work and still complain about something.
        problems = [item for item in problem_lines(lines, 3) if item["text"] not in end]
        if problems:
            answer["problems"] = problems
        return {**answer, "end_of_output": last_lines(end, SCRIPT_TOKENS)}
    if size > max_tokens:
        return None
    return {"status": "completed", **({"output": text} if text else {})}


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
        "Run a command in an allowed folder and get a short result. For pytest, Vitest, Jest and "
        "Playwright you get exact counts and short failures. The first time, the user has to allow it.",
        RunArguments,
        terminal_run,
        can_destroy=True,
        reaches_outside=True,
    ),
    Tool(
        "terminal_status",
        "Wait up to 45 seconds for a run and get its result.",
        RunIdArguments,
        terminal_status,
        read_only=True,
    ),
    Tool(
        "terminal_stop",
        "Stop a run and everything it started.",
        RunIdArguments,
        terminal_stop,
        can_destroy=True,
        same_when_repeated=True,
    ),
    Tool(
        "terminal_get_errors",
        "Get the full error of one failed test.",
        ErrorArguments,
        terminal_get_errors,
        read_only=True,
    ),
    Tool(
        "terminal_read_output",
        "Read or search the log of a run by line number.",
        OutputArguments,
        terminal_read_output,
        read_only=True,
    ),
)
