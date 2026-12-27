"""Starts commands, watches them, and stops them completely when needed."""

import json
import re
import secrets
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from tooldock.errors import INVALID_INPUT, RESOURCE_LIMIT, ToolDockError
from tooldock.storage.runs import RunStore
from tooldock.system.log import log_error
from tooldock.system.processes import LimitedProcess
from tooldock.terminal.logs import LogWriter
from tooldock.terminal.redact import Redactor
from tooldock.terminal.reports import TestReport, read_report

MAX_ACTIVE_RUNS = 8
FAILURES_NAME = "failures.json"
MAX_DETAILS = 20_000
SLOW_TEST = 10  # Seconds. Faster tests are not worth mentioning.


@dataclass
class Plan:
    """One approved command, ready to start."""

    connection_id: str
    folder_id: str
    folder: Path
    program: str
    arguments: list[str]
    shown_as: str
    time_limit: float
    test_tool: str | None = None  # Which test program will write a report, if any.
    report_name: str = "report"
    environment: dict[str, str] = field(default_factory=dict)
    is_script: bool = False  # A script from package.json, such as npm run build.
    chosen_tests: bool = False  # Only some tests, so later runs are not compared with it.


@dataclass
class Run:
    id: str
    plan: Plan
    finished: threading.Event = field(default_factory=threading.Event)
    stop: threading.Event = field(default_factory=threading.Event)


class CommandRunner:
    """Owns the commands started by one AI app session."""

    def __init__(self, store: RunStore, on_finish: Callable[[float], None] = lambda seconds: None):
        self.store = store
        self.on_finish = on_finish
        self._active: dict[str, Run] = {}
        self._lock = threading.Lock()
        self._closing = False

    def new_id(self) -> str:
        return f"run-{secrets.token_hex(5)}"

    def start(self, run_id: str, plan: Plan) -> None:
        """Start a command. It keeps going until it ends, is stopped or runs out of time."""
        run = Run(run_id, plan)
        with self._lock:
            if self._closing or len(self._active) >= MAX_ACTIVE_RUNS:
                raise ToolDockError(
                    RESOURCE_LIMIT,
                    f"{MAX_ACTIVE_RUNS} commands are already running. Stop one first.",
                )
            self._active[run_id] = run
        started = threading.Event()
        problem: list[OSError] = []
        threading.Thread(target=self._watch, args=(run, started, problem), daemon=True).start()
        started.wait()
        if problem:
            raise ToolDockError(
                INVALID_INPUT,
                f"This file could not be started as a program: {Path(plan.program).name}",
            ) from problem[0]

    def wait(self, run_id: str, seconds: float) -> None:
        """Wait until a run ends, also when another session of the same AI app started it."""
        run = self._active.get(run_id)
        if run is not None:
            run.finished.wait(None if seconds == float("inf") else seconds)
            return
        stop = time.monotonic() + seconds
        while time.monotonic() < stop and (self.store.get(run_id) or {}).get("status") == "running":
            time.sleep(0.5)

    def stop(self, run_id: str) -> None:
        """Stop a run, also when another session of the same AI app started it."""
        self.store.request_stop(run_id)
        run = self._active.get(run_id)
        if run is not None:
            run.stop.set()
            run.finished.wait(15)

    def close(self) -> None:
        """Stop everything because the AI app has gone."""
        with self._lock:
            self._closing = True
            runs = list(self._active.values())
        for run in runs:
            run.stop.set()
        for run in runs:
            run.finished.wait(5)

    def _watch(self, run: Run, started: threading.Event, problem: list) -> None:
        """Run one command from start to end. This is the whole life of its thread."""
        plan = run.plan
        folder = self.store.folder(run.id)
        began = time.monotonic()
        process = log = None
        status, result = "failed", {}
        try:
            folder.mkdir(parents=True, exist_ok=True)
            log = LogWriter(folder)
            process = LimitedProcess(
                [plan.program, *plan.arguments],
                # Without this, Python keeps its output back until the end.
                environment={"PYTHONUNBUFFERED": "1", "NO_COLOR": "1", **plan.environment},
                folder=str(plan.folder),
                accepts_input=False,
                errors_in_output=True,
            )
            self.store.add(run.id, plan.connection_id, plan.folder_id, plan.shown_as)
            started.set()
            status = self._follow(run, process, log, began)
            result = {
                "exit_code": process.process.returncode
                if status in ("completed", "failed")
                else None
            }
        except OSError as error:
            if not started.is_set():
                problem.append(error)
            else:
                log_error("run", error)
        except Exception as error:  # noqa: BLE001 - a run must always end with a result
            log_error("run", error)
        finally:
            if process is not None:
                process.stop()
            if log is not None:
                log.close()
        try:
            if problem or not started.is_set():
                shutil.rmtree(folder, ignore_errors=True)
                return
            result["seconds"] = round(time.monotonic() - began, 1)
            if plan.test_tool:
                result["tests"] = self._test_result(run, status, result.get("exit_code"))
                if not plan.chosen_tests:
                    result["all_tests_in"] = str(plan.folder)
            result["log_tokens"] = log.tokens
            if plan.is_script:
                result["script"] = True
            self.store.finish(run.id, status, result)
            self.on_finish(result["seconds"])
        except (OSError, ToolDockError) as error:
            log_error("finish run", error)
        finally:
            with self._lock:
                self._active.pop(run.id, None)
            started.set()
            run.finished.set()

    def _follow(self, run: Run, process: LimitedProcess, log: LogWriter, began: float) -> str:
        """Copy output to the log until the command ends. Returns how it ended."""

        def copy() -> None:
            with process.process.stdout as pipe:
                while data := pipe.read1(65536):
                    log.write(data)

        reader = threading.Thread(target=copy, daemon=True)
        reader.start()
        status = ""
        reported = time.monotonic()
        while not status:
            code = process.process.poll()
            if code is not None:
                status = "completed" if code == 0 else "failed"
            elif run.stop.is_set():
                status = "interrupted" if self._closing else "cancelled"
            elif time.monotonic() - began > run.plan.time_limit:
                status = "timed_out"
            elif time.monotonic() - reported > 1:
                reported = time.monotonic()
                try:
                    if not self.store.still_running(run.id):
                        run.stop.set()
                except ToolDockError:
                    pass  # The settings are busy. Try again in a second.
            else:
                run.stop.wait(0.05)
        if status in ("completed", "failed"):
            reader.join(2)  # Programs it left behind may keep the output open.
        process.stop()
        reader.join(10)
        return status

    def _test_result(self, run: Run, status: str, exit_code: int | None) -> dict:
        """Decide how the tests went. Anything uncertain is never called passed."""
        plan = run.plan
        folder = self.store.folder(run.id)
        path = folder / plan.report_name
        report = read_report(plan.test_tool, path, plan.folder)
        path.unlink(missing_ok=True)  # The raw report is not cleaned of secrets.
        if report is None:
            return {"outcome": "incomplete"}
        redactor = Redactor()
        changes, new = self._compare(run, report)
        # New failures come first, because they are the most interesting.
        failures = [
            {
                "test_id": failure.test_id,
                "location": failure.location,
                "message": redactor.clean_text(failure.message),
                "details": redactor.clean_text(failure.details)[:MAX_DETAILS],
            }
            for failure in sorted(report.failures, key=lambda item: item.test_id not in new)
        ]
        text = json.dumps(failures, ensure_ascii=False)
        (folder / FAILURES_NAME).write_text(text, encoding="utf-8")
        if status not in ("completed", "failed"):
            outcome = "incomplete"
        elif report.total == 0:
            outcome = "no_tests"
        elif failures:
            outcome = "failed"
        elif exit_code != 0:
            outcome = "incomplete"
        else:
            outcome = "passed"
        tests = {
            "outcome": outcome,
            "total": report.total,
            "passed": report.passed,
            "failed": len(failures),
            "skipped": report.skipped,
        }
        if changes:
            tests["since_last_run"] = changes
        if report.flaky:
            tests["passed_on_retry"] = report.flaky
        slowest = sorted(report.times, key=lambda item: -item[1])[:3]
        slowest = [{"test_id": name, "seconds": round(s)} for name, s in slowest if s >= SLOW_TEST]
        if slowest:
            tests["slowest"] = slowest
        return tests

    def _compare(self, run: Run, report: TestReport) -> tuple[dict | None, set[str]]:
        """Say what changed since the last run of the same tests. Also return the new failures."""
        before = self.store.last_tests(run.id, str(run.plan.folder))
        if before is None:
            return None, set()
        failed_before = {
            _same_test(item["test_id"]) for item in read_failures(self.store.folder(before))
        }
        failing = {_same_test(item.test_id) for item in report.failures}
        passed = {_same_test(name) for name, _ in report.times} - failing
        new = failing - failed_before
        changes = {
            "fixed": len(failed_before & passed),
            "new_failures": len(new),
            "still_failing": len(failing & failed_before),
        }
        names = {item.test_id for item in report.failures if _same_test(item.test_id) in new}
        return (changes if any(changes.values()) else None), names


def _same_test(test_id: str) -> str:
    """Leave out the line number, because it changes when the file is edited."""
    return re.sub(r":\d+(?= > )", "", test_id, count=1)


def read_failures(folder: Path) -> list[dict]:
    try:
        return json.loads((folder / FAILURES_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
