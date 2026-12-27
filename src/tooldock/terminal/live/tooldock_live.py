"""Tells ToolDock about each test as soon as it ends, and can run only chosen tests.

pytest's own report comes only at the end.

pytest loads this file in the user's project, so it must work with old Python versions too.
"""

import json
import os


def _write(data):
    # Helpers of pytest-xdist report to the main program, which writes here.
    if "PYTEST_XDIST_WORKER" in os.environ:
        return
    try:
        with open(os.environ["TOOLDOCK_LIVE"], "a", encoding="utf-8") as file:
            file.write(json.dumps(data) + "\n")
    except (OSError, KeyError):
        pass  # The tests are more important than this file.


def _failure(report):
    crash = getattr(report.longrepr, "reprcrash", None)
    details = str(getattr(report, "longreprtext", "") or report.longrepr or "")
    return {"message": getattr(crash, "message", ""), "details": details}


def pytest_collection_modifyitems(config, items):
    """Run exactly the chosen tests, also when the command already names a whole folder."""
    if "TOOLDOCK_ONLY" not in os.environ:
        return
    with open(os.environ["TOOLDOCK_ONLY"], encoding="utf-8") as file:
        wanted = set(json.load(file))

    def is_wanted(item):
        name = item.nodeid
        places = [name.split("[")[0]]
        while "::" in places[-1]:  # A class or a file can be chosen too.
            places.append(places[-1].rsplit("::", 1)[0])
        return name in wanted or not wanted.isdisjoint(places)

    others = [item for item in items if not is_wanted(item)]
    if len(others) < len(items):
        config.hook.pytest_deselected(items=others)
        items[:] = [item for item in items if is_wanted(item)]


def pytest_collection_finish(session):
    _write({"total": len(session.items)})


def pytest_collectreport(report):
    if report.failed:
        _write(dict(id=report.nodeid, outcome="failed", seconds=0, **_failure(report)))


def pytest_runtest_logreport(report):
    # A test has three steps: setup, call and teardown. The first two can also skip it.
    if report.when != "call" and report.outcome == "passed":
        return
    data = {"id": report.nodeid, "outcome": report.outcome, "seconds": report.duration}
    if report.failed:
        data.update(_failure(report), in_test=report.when == "call")
    _write(data)
