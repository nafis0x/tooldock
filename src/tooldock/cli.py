"""The commands a person types."""

import argparse
import json
import sys
from pathlib import Path

from tooldock import __doc__ as about
from tooldock.errors import INVALID_INPUT, ToolDockError
from tooldock.system.person import person_is_typing


def main(arguments: list[str] | None = None) -> int:
    """Run one command and return its exit code."""
    arguments = sys.argv[1:] if arguments is None else arguments
    if arguments[:1] == ["convert-worker"]:  # The helper that converts one document.
        from tooldock.documents.worker import run_worker

        run_worker(arguments[1])
        return 0
    if arguments == ["desktop-worker"]:  # Started by the desktop app.
        from tooldock.desktop import run_desktop_worker

        run_desktop_worker()
    options = _parser().parse_args(arguments)
    if options.command == "serve":
        from tooldock.mcp_server import serve

        serve(options.connection)
        return 0
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdin, "reconfigure") and not sys.stdin.isatty():
        sys.stdin.reconfigure(encoding="utf-8-sig")
    try:
        return options.run(options)
    except ToolDockError as error:
        print(error.message, file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.", file=sys.stderr)
        return 1


def _parser() -> argparse.ArgumentParser:
    from tooldock.connect.apps import APPS

    parser = argparse.ArgumentParser(prog="tooldock", description=about)
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    names = list(APPS)

    def add(name: str, run, help_text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help_text, description=help_text)
        command.set_defaults(run=run)
        return command

    setup = add("setup", _setup, "Connect your AI apps and choose a folder")
    setup.add_argument("--app", action="append", choices=names, default=[], help="only this app")
    setup.add_argument("--folder", help="folder the apps can read")
    setup.add_argument("--yes", action="store_true", help="do not ask questions")
    add("connect", _connect, "Connect one AI app").add_argument("app", choices=names)
    add("disconnect", _disconnect, "Disconnect one AI app").add_argument("app", choices=names)
    allow = add("allow", _allow, "Let connected AI apps read a folder")
    allow.add_argument("folder")
    allow.add_argument("--client", choices=names, help="only this app")
    allow.add_argument("--yes", action="store_true", help="allow a whole drive without asking")
    revoke = add("revoke", _revoke, "Stop AI apps from reading a folder")
    revoke.add_argument("folder")
    revoke.add_argument("--client", choices=names, help="only this app")
    for name, run, help_text in (
        ("allow-commands", _allow_commands, "Let AI apps ask to run commands in an allowed folder"),
        ("stop-commands", _stop_commands, "Stop commands in a folder and forget its approvals"),
    ):
        command = add(name, run, help_text)
        command.add_argument("folder")
        command.add_argument("--client", choices=names, help="only this app")
    approve = add("approve", _approve, "Review commands that AI apps want to run")
    approve.add_argument("--watch", action="store_true", help="stay open and ask when one arrives")
    runs = add("runs", _runs, "Show recent commands and their logs")
    runs.add_argument("run_id", nargs="?", help="show the full log of this run")
    runs.add_argument("--clear", action="store_true", help="delete all finished runs and logs")
    add("status", _status, "Show connected apps and allowed folders")
    add("doctor", _doctor, "Find and explain setup problems")
    add("export-folder", _export_folder, "Choose where exports are saved").add_argument("folder")
    stats = add("stats", _stats, "Show usage and estimated savings")
    period = stats.add_mutually_exclusive_group()
    for name, example in (("day", "2026-12-25"), ("month", "2026-12"), ("year", "2026")):
        period.add_argument(f"--{name}", nargs="?", const="", metavar=example)
    stats.add_argument("--json", action="store_true", help="print JSON")
    change = stats.add_mutually_exclusive_group()
    change.add_argument("--off", action="store_true", help="stop counting")
    change.add_argument("--on", action="store_true", help="start counting again")
    change.add_argument("--clear", action="store_true", help="delete all counts")
    call = add("call", _call, "Run one tool and print JSON")
    call.add_argument("tool")
    call.add_argument("arguments", nargs="?", default="{}", help="JSON, or - to read it from stdin")
    add("disconnect-all", _disconnect_all, "Remove ToolDock from every AI app")
    browser = add("browser", _browser, "Let an AI website read chosen folders while this runs")
    browser.add_argument("folder", nargs="+", help="folders the website can read")
    browser.add_argument(
        "--tunnel", choices=["tailscale", "cloudflare", "own"], default="tailscale"
    )
    browser.add_argument("--address", default="", help="your own https address, with --tunnel own")
    commands.add_parser("serve", help="Used by AI apps").add_argument("--connection", required=True)
    return parser


def _manager():
    from tooldock.connect.manage import Manager

    return Manager()


def _setup(options) -> int:
    from tooldock.connect.setup import run_setup

    return run_setup(_manager(), options.app, options.folder, assume_yes=options.yes)


def _connect(options) -> int:
    from tooldock.connect.setup import connect_app

    manager = _manager()
    connected = connect_app(manager, options.app, ask_first=person_is_typing())
    if connected and not manager.permissions.folders(manager.connection_for(options.app)):
        print(f"Next, allow a folder: tooldock allow FOLDER --client {options.app}")
    return 0 if connected else 1


def _disconnect(options) -> int:
    from tooldock.connect.apps import TITLES

    note = _manager().disconnect(options.app)
    print(note or f"{TITLES[options.app]} is disconnected.")
    return 1 if note else 0


def _disconnect_all(options) -> int:
    manager = _manager()
    notes = [
        manager.disconnect(row["app"])
        for row in manager.database.connections()
        if row["app"] in _apps()
    ]
    for row in manager.database.websites():
        manager.disconnect_website(row["id"])
    print("\n".join(note for note in notes if note) or "ToolDock was removed from your AI apps.")
    return 1 if any(notes) else 0


def _browser(options) -> int:
    from tooldock.browser.console import run_browser_access

    return run_browser_access(_manager(), options.folder, options.tunnel, options.address)


def _apps() -> dict:
    from tooldock.connect.apps import APPS

    return APPS


def _allow(options) -> int:
    from tooldock.connect.apps import COMMAND_LINE, TITLES
    from tooldock.connect.setup import confirm_broad, is_broad

    if (
        is_broad(Path(options.folder))
        and not options.yes
        and not confirm_broad(Path(options.folder))
    ):
        print("Nothing was changed.")
        return 1
    folder, apps = _manager().allow(options.folder, options.client)
    print(f"Allowed: {folder.path}")
    readers = [TITLES[app] for app in apps if app != COMMAND_LINE]
    print(
        "For: " + ", ".join(readers)
        if readers
        else "No AI app is connected yet. Run: tooldock setup"
    )
    return 0


def _revoke(options) -> int:
    from tooldock.connect.apps import COMMAND_LINE, TITLES

    lost = _manager().revoke(options.folder, options.client)
    if not lost:
        print("That folder was not allowed. See: tooldock status")
        return 1
    readers = [TITLES[app] for app in lost if app != COMMAND_LINE]
    print("Removed access" + (f" for: {', '.join(readers)}" if readers else "."))
    return 0


def _allow_commands(options) -> int:
    from tooldock.connect.apps import COMMAND_LINE, TITLES

    changed = _manager().allow_commands(options.folder, options.client)
    if not changed:
        print("That folder is not allowed yet. Run: tooldock allow FOLDER")
        return 1
    readers = [TITLES[app] for app in changed if app != COMMAND_LINE]
    print("Commands can now be requested" + (f" by: {', '.join(readers)}" if readers else "."))
    print(
        "Nothing runs until you approve it. Keep this open while you work: tooldock approve --watch"
    )
    return 0


def _stop_commands(options) -> int:
    if not _manager().stop_commands(options.folder, options.client):
        print("Commands were not on for that folder. See: tooldock status")
        return 1
    print("Commands are off, and their approvals and logs were deleted.")
    return 0


def _approve(options) -> int:
    from tooldock.connect.apps import TITLES
    from tooldock.terminal.review import review

    if not person_is_typing():
        # An AI must not be able to answer for the user by running this command.
        raise ToolDockError(INVALID_INPUT, "Run this yourself in a terminal window.")
    return review(_manager().commands, TITLES, keep_watching=options.watch)


def _runs(options) -> int:
    from datetime import datetime

    from tooldock.storage.runs import RunStore
    from tooldock.terminal.logs import read_lines

    store = RunStore(_manager().database)
    if options.clear:
        print(f"Deleted {store.delete(everything=True)} runs.")
        return 0
    if options.run_id:
        run = store.get(options.run_id)
        if run is None:
            raise ToolDockError(INVALID_INPUT, "No such run. See: tooldock runs")
        print("\n".join(read_lines(store.folder(run["id"]))))
        return 0
    for run in store.recent():
        when = datetime.fromtimestamp(run["started"]).strftime("%Y-%m-%d %H:%M")
        print(f"{run['id']}  {when}  {run['status']:<11}  {run['command'][:80]}")
    return 0


def _status(options) -> int:
    from tooldock.connect.apps import COMMAND_LINE, TITLES
    from tooldock.terminal.review import command_text
    from tooldock.tools import ToolBox

    manager = _manager()
    connections = [row for row in manager.database.connections() if row["app"] != COMMAND_LINE]
    if not connections:
        print("No AI app is connected. Run: tooldock setup")
    for row in connections:
        print(TITLES[row["app"]])
        folders = manager.permissions.folders(row["id"])
        for folder in folders:
            notes = [] if folder.path.is_dir() else ["not reachable now"]
            if manager.commands.is_on(row["id"], folder.id):
                notes.append("commands with your approval")
            print(f"  {folder.path}" + (f"  ({', '.join(notes)})" if notes else ""))
        if not folders:
            print("  No folders. Run: tooldock allow FOLDER")
    always = manager.commands.always()
    if always:
        print("Always approved:")
        for item in always:
            print(f"  {command_text(item.request.command)}  in {item.folder}")
    print(f"Exports are saved in: {ToolBox(manager.database, '').export_folder()}")
    return 0


def _doctor(options) -> int:
    from tooldock.connect.doctor import run_doctor

    return run_doctor(_manager())


def _export_folder(options) -> int:
    from tooldock.tools import EXPORT_FOLDER_SETTING

    folder = Path(options.folder).expanduser().resolve()
    if not folder.is_dir():
        raise ToolDockError(INVALID_INPUT, f"Folder not found: {folder}")
    _manager().database.save_setting(EXPORT_FOLDER_SETTING, str(folder))
    print(f"Exports will be saved in: {folder}")
    return 0


def _stats(options) -> int:
    from tooldock.connect.apps import TITLES
    from tooldock.usage.record import RECORDING_SETTING
    from tooldock.usage.report import report_text, usage_report

    database = _manager().database
    if options.clear:
        database.clear_usage()
        print("Usage counts were deleted.")
        return 0
    if options.on or options.off:
        database.save_setting(RECORDING_SETTING, "on" if options.on else "off")
        print("Usage counting is on." if options.on else "Usage counting is off.")
        return 0
    period = next((name for name in ("day", "year") if getattr(options, name) is not None), "month")
    report = usage_report(database, period, getattr(options, period) or None)
    print(json.dumps(report, indent=2) if options.json else report_text(report, TITLES))
    return 0


def _call(options) -> int:
    from tooldock.connect.apps import COMMAND_LINE
    from tooldock.tools import ToolBox, to_json

    text = sys.stdin.read() if options.arguments == "-" else options.arguments
    try:
        arguments = json.loads(text)
        if not isinstance(arguments, dict):
            raise ValueError  # noqa: TRY004 - handled below with invalid JSON
    except ValueError:
        problem = ToolDockError(INVALID_INPUT, "The arguments must be a JSON object.")
        print(to_json({"ok": False, "error": problem.as_dict()}))
        return 1
    manager = _manager()
    box = ToolBox(manager.database, manager.prepare_connection(COMMAND_LINE), from_terminal=True)
    response = box.call(options.tool, arguments)
    print(to_json(response))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
