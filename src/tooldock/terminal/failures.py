"""Remembers failed tests, groups those with the same cause and finds them again after an edit."""

import json
import re
from collections.abc import Iterable
from pathlib import Path

FAILURES_NAME = "failures.json"
LEFT_NAME = "failed-tests.json"
SHOWN_FILES = 8


def read_failures(folder: Path) -> list[dict]:
    """Return the failed tests of one run, with their messages."""
    return _read(folder / FAILURES_NAME)


def read_left(folder: Path) -> list[dict]:
    """Return every test that failed in this or an earlier run and has not passed since."""
    return _read(folder / LEFT_NAME)


def _read(path: Path) -> list[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def same_test(test_id: str) -> str:
    """Leave out the line number, because it changes when the file is edited."""
    return re.sub(r":\d+(?= > )", "", test_id, count=1)


def still_left(before: list[dict], failed: list[dict], ran: Iterable[str]) -> list[dict]:
    """Add the tests that failed now to those that failed earlier and did not run now."""
    ran = {same_test(name) for name in ran} | {same_test(item["test_id"]) for item in failed}
    return [item for item in before if same_test(item["test_id"]) not in ran] + failed


def group_by_message(failures: list[dict]) -> list[dict]:
    """Show failures with the same message once, the most common first."""
    groups: dict[str, list[dict]] = {}
    for failure in failures:
        groups.setdefault(_cause(failure), []).append(failure)
    shown = []
    for group in sorted(groups.values(), key=len, reverse=True):
        item = {name: group[0][name] for name in ("test_id", "location", "message")}
        if len(group) > 1:
            item["tests_with_this_message"] = len(group)
            files = list(dict.fromkeys(file_of(failure["test_id"]) for failure in group))
            if len(files) > 1:
                item["in_files"] = files[:SHOWN_FILES]
                if len(files) > SHOWN_FILES:
                    item["more_files"] = len(files) - SHOWN_FILES
        shown.append(item)
    return shown


def _cause(failure: dict) -> str:
    """Numbers and addresses often differ between tests that fail for the same reason."""
    message = failure["message"]
    # "Expected 2, got 1" in two places is not the same problem. A missing button is.
    compares = re.match(r"(Error: )?expect\(|assert|AssertionError|expected", message)
    if compares and "Locator: " not in message:
        return f"{message} {failure['location']}"
    return re.sub(r"0x[0-9a-f]+|\d+", "#", message)


def file_of(test_id: str) -> str:
    """Leave out the test name and line."""
    return re.sub(r":\d+$", "", re.split("::| > ", test_id, maxsplit=1)[0])


def current_ids(items: list[dict], folder: Path) -> list[str]:
    """Return IDs of tests that still exist. A Playwright test may have moved to another line."""
    found = []
    texts: dict[str, list[str]] = {}
    for item in items:
        test_id = item["test_id"]
        file = file_of(test_id)
        if file not in texts:
            try:
                texts[file] = (folder / file).read_text(encoding="utf-8").split("\n")
            except (OSError, ValueError):
                texts[file] = []
        lines = texts[file]
        if not lines:
            continue
        place = re.match(r"[^>]*?:(\d+) > ", test_id)
        if place:
            title = test_id.split(" > ")[-1].removesuffix(f" [{item.get('project')}]")
            near = [at for at, line in enumerate(lines, 1) if title in line]
            if near:
                line = min(near, key=lambda at: abs(at - int(place[1])))
                test_id = f"{file}:{line}{test_id[place.end(1) :]}"
        found.append(test_id)
    return found
