"""Finds setup problems and says how to fix each one."""

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import anyio

from tooldock.connect.app import connection_in, start_command
from tooldock.connect.apps import APPS, COMMAND_LINE, TITLES
from tooldock.connect.manage import Manager
from tooldock.connect.settings_file import ManualStepNeeded
from tooldock.errors import SETTINGS_DAMAGED, ToolDockError
from tooldock.system.paths import data_folder


@dataclass
class Check:
    """One thing that was checked, and how to fix it if it failed."""

    good: bool
    text: str
    fix: str = ""


def run_doctor(manager: Manager) -> int:
    """Print every check. Returns 0 when nothing needs fixing."""
    checks = check_setup(manager)
    for check in checks:
        print(f"{'OK     ' if check.good else 'PROBLEM'} {check.text}")
        if check.fix and not check.good:
            print(f"        Fix: {check.fix}")
    problems = sum(not check.good for check in checks)
    print("\nEverything looks good." if not problems else f"\nProblems found: {problems}")
    return 1 if problems else 0


def check_setup(manager: Manager) -> list[Check]:
    """Check settings, connections, folders and whether ToolDock starts."""
    try:
        connections = [row for row in manager.database.connections() if row["app"] != COMMAND_LINE]
    except ToolDockError as error:
        fix = "Close your AI apps and try again."
        if error.code == SETTINGS_DAMAGED:
            fix = f"Rename {data_folder() / 'settings.db'}, then run: tooldock setup"
        return [Check(False, error.message, fix)]
    checks = [
        Check(True, "Settings can be read"),
        Check(_has_search(), "Search is available", "Use Python 3.12 from python.org."),
        Check(bool(connections), "At least one AI app is connected", "tooldock setup"),
    ]
    for row in connections:
        title = TITLES.get(row["app"], row["app"])
        problem = entry_problem(row)
        text = f"{title} settings" + (f": {problem}" if problem else "")
        checks.append(Check(problem is None, text, f"tooldock connect {row['app']}"))
        folders = manager.permissions.folders(row["id"])
        text = f"{title} has {len(folders)} allowed folders"
        checks.append(Check(bool(folders), text, "tooldock allow FOLDER"))
        for folder in folders:
            fix = f'Reconnect the drive, or run: tooldock revoke "{folder.path}"'
            checks.append(Check(folder.path.is_dir(), f"{title} can reach {folder.path}", fix))
    if connections:
        fix = f"Reinstall ToolDock. Details may be in {data_folder() / 'tooldock.log'}"
        checks.append(Check(_can_start(connections[0]["id"]), "ToolDock starts and answers", fix))
    return checks


def _has_search() -> bool:
    with sqlite3.connect(":memory:") as db:
        try:
            db.execute("CREATE VIRTUAL TABLE test USING fts5(text)")
        except sqlite3.OperationalError:
            return False
    return True


def entry_problem(row: dict) -> str | None:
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
    if entry.get("command") != start_command(row["id"])[0]:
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
