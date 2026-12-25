"""Finds setup problems and says how to fix each one."""

import os
import sqlite3
import sys
from pathlib import Path

import anyio

from tooldock.connect.app import connection_in, start_command
from tooldock.connect.apps import APPS, COMMAND_LINE, TITLES
from tooldock.connect.manage import Manager
from tooldock.connect.settings_file import ManualStepNeeded
from tooldock.errors import SETTINGS_DAMAGED, ToolDockError
from tooldock.system.paths import data_folder


def run_doctor(manager: Manager) -> int:
    """Print every check. Returns 0 when nothing needs fixing."""
    problems = 0

    def report(good: bool, text: str, fix: str = "") -> None:
        nonlocal problems
        problems += not good
        print(
            f"{'OK     ' if good else 'PROBLEM'} {text}"
            + (f"\n        Fix: {fix}" if fix and not good else "")
        )

    try:
        connections = [row for row in manager.database.connections() if row["app"] != COMMAND_LINE]
        report(True, "Settings can be read")
    except ToolDockError as error:
        fix = "Close your AI apps and try again."
        if error.code == SETTINGS_DAMAGED:
            fix = f"Rename {data_folder() / 'settings.db'}, then run: tooldock setup"
        report(False, error.message, fix)
        return 1
    report(_has_search(), "Search is available", "Use Python 3.12 from python.org.")
    report(bool(connections), "At least one AI app is connected", "tooldock setup")
    for row in connections:
        title = TITLES.get(row["app"], row["app"])
        problem = _entry_problem(row)
        report(
            problem is None,
            f"{title} settings" + (f": {problem}" if problem else ""),
            f"tooldock connect {row['app']}",
        )
        folders = manager.permissions.folders(row["id"])
        report(
            bool(folders), f"{title} has {len(folders)} allowed folders", "tooldock allow FOLDER"
        )
        for folder in folders:
            report(
                folder.path.is_dir(),
                f"{title} can reach {folder.path}",
                f'Reconnect the drive, or run: tooldock revoke "{folder.path}"',
            )
    if connections:
        report(
            _can_start(connections[0]["id"]),
            "ToolDock starts and answers",
            f"Reinstall ToolDock. Details may be in {data_folder() / 'tooldock.log'}",
        )
    print("\nEverything looks good." if not problems else f"\nProblems found: {problems}")
    return 1 if problems else 0


def _has_search() -> bool:
    with sqlite3.connect(":memory:") as db:
        try:
            db.execute("CREATE VIRTUAL TABLE test USING fts5(text)")
        except sqlite3.OperationalError:
            return False
    return True


def _entry_problem(row: dict) -> str | None:
    app = APPS.get(row["app"])
    if app is None:
        return "unknown app"
    try:
        entry = app.entry()
    except ManualStepNeeded as problem:
        return str(problem)
    if entry is None:
        return "the ToolDock entry is missing"
    if connection_in(entry) != row["id"]:
        return "the entry belongs to another connection"
    if not Path(str(entry.get("command", ""))).is_file():
        return "it points to a ToolDock that no longer exists"
    if entry.get("command") != sys.executable:
        return "it points to a different ToolDock installation"
    return None


def _can_start(connection_id: str) -> bool:
    """Start ToolDock the way an AI app does and ask for its tools."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def check() -> bool:
        command, *arguments = start_command(connection_id)
        program = StdioServerParameters(command=command, args=arguments, env=dict(os.environ))
        with anyio.fail_after(30):
            async with (
                stdio_client(program, errlog=ignored) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                return bool((await session.list_tools()).tools)

    try:
        with open(os.devnull, "w") as ignored:
            return anyio.run(check)
    except Exception:  # noqa: BLE001 - any failure means it does not start
        return False
