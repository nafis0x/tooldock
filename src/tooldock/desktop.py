"""Answers the desktop window. It reads one JSON request per line and writes one answer per line."""

import contextlib
import json
import os
import sqlite3
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from pydantic import ConfigDict, TypeAdapter, ValidationError, validate_call

from tooldock.browser.access import OWN_PORT, BrowserAccess
from tooldock.browser.tunnels import installed, open_page, tailscale_step
from tooldock.connect.apps import APPS, COMMAND_LINE, TITLES
from tooldock.connect.doctor import check_setup, entry_problem
from tooldock.connect.manage import Manager
from tooldock.connect.settings_file import ManualStepNeeded
from tooldock.connect.setup import is_broad
from tooldock.errors import FILE_UNAVAILABLE, INTERNAL_ERROR, INVALID_INPUT, ToolDockError
from tooldock.storage.runs import RunStore
from tooldock.system.helper import current_way
from tooldock.system.log import log_error
from tooldock.system.paths import data_folder
from tooldock.system.program import is_desktop_app, own_version
from tooldock.terminal.failures import group_by_message, read_failures
from tooldock.terminal.logs import read_lines
from tooldock.terminal.review import command_text
from tooldock.tools import EXPORT_FOLDER_SETTING, export_folder
from tooldock.usage.prices import MODELS, save_price
from tooldock.usage.record import RECORDING_SETTING
from tooldock.usage.report import usage_report

CHECK_SECONDS = 0.5
TUNNEL_SETTING = "browser_tunnel"  # The tunnel to start again when ToolDock opens.
LOG_LINES = 500
SITES = {
    "claude": "https://claude.ai/customize/connectors",
    "chatgpt": "https://chatgpt.com/",
    "gemini": "https://gemini.google.com/",
    "tailscale": "https://tailscale.com/download",
}
STRICT = ConfigDict(strict=True)


class DesktopActions:
    """Everything the window can ask for. Only the methods in `allowed` can be called."""

    def __init__(self, manager: Manager, on_change: Callable[[], None] = lambda: None):
        self.manager = manager
        self.browser = BrowserAccess(manager, on_change)
        self.runs = RunStore(manager.database)
        self.allowed: dict[str, Callable] = {
            action.__name__: validate_call(config=STRICT)(action)
            for action in (
                self.state, self.connect, self.disconnect, self.allow, self.revoke, self.set_access,
                self.answer, self.set_price, self.recent_runs, self.run_log, self.stop_run,
                self.delete_run, self.clear_runs, self.usage, self.set_recording, self.clear_usage,
                self.set_export_folder, self.check, self.browser_on, self.browser_off, self.pair,
                self.install_tunnel, self.tailscale_step, self.tailscale_sign_in, self.open_site,
                self.cancel_pairing, self.set_website_folder, self.disconnect_website,
                self.open_licenses,
            )
        }  # fmt: skip

    # The whole picture

    def state(self) -> dict:
        """Return what every screen needs, apart from logs and charts."""
        connections = {row["app"]: row for row in self.manager.database.connections()}
        last_used = self.manager.database.last_used()
        month = usage_report(self.manager.database, "month")
        apps = []
        for name, app in APPS.items():
            row = connections.get(name)
            apps.append(
                {
                    "name": name,
                    "title": app.title,
                    "installed": app.is_installed(),
                    "connected": row is not None,
                    "opened": row is not None and row["opened_at"] is not None,
                    "needs_restart": row is not None
                    and row["opened_at"] is not None
                    and row["opened_version"] != current_way(),
                    "restart_steps": app.restart_steps,
                    "problem": entry_problem(row) if row else None,
                    "last_used": last_used.get(name),
                    "month": month["apps"].get(name),
                    "next_step": app.after_connecting,
                }
            )
        return {
            "apps": apps,
            "folders": self._folders(connections),
            "version": own_version(),
            "waiting": waiting_commands(self.manager),
            "price": month["price"],
            "models": MODELS,
            "export_folder": str(export_folder(self.manager.database)),
            "recording": self.manager.database.setting(RECORDING_SETTING) != "off",
            "browser": self._browser(last_used),
        }

    def _browser(self, last_used: dict[str, str]) -> dict:
        pairing = self.browser.desk.current()
        return {
            "status": self.browser.status,
            "kind": self.browser.kind,
            "address": f"{self.browser.address}/mcp" if self.browser.address else "",
            "problem": self.browser.problem,
            "installed": installed(),
            "progress": self.browser.progress,
            "own_port": OWN_PORT,
            "pairing": {"code": pairing.shown, "expires": pairing.expires} if pairing else None,
            "websites": [
                {
                    "id": row["id"],
                    "title": TITLES.get(row["app"], row["app"]),
                    "since": row["created_at"],
                    "last_used": last_used.get(row["app"]),
                    "folders": [
                        str(folder.path) for folder in self.manager.permissions.folders(row["id"])
                    ],
                }
                for row in self.manager.database.websites()
            ],
        }

    def _folders(self, connections: dict[str, dict]) -> list[dict]:
        folders: dict[str, dict] = {}
        for name, row in connections.items():
            if name == COMMAND_LINE:
                continue
            for folder in self.manager.permissions.folders(row["id"]):
                shown = folders.setdefault(
                    folder.id,
                    {
                        "path": str(folder.path),
                        "name": folder.name,
                        "reachable": folder.path.is_dir(),
                        "readers": [],
                        "runners": [],
                    },
                )
                shown["readers"].append(name)
                if self.manager.commands.is_on(row["id"], folder.id):
                    shown["runners"].append(name)
        return sorted(folders.values(), key=lambda folder: folder["path"].casefold())

    # AI apps

    def connect(self, app: str, replace: bool = False) -> dict:
        """Connect an app, or explain what the user has to do by hand."""
        chosen = _app(app)
        try:
            if self.manager.is_foreign(app) and not replace:
                return {"status": "other_entry", "title": chosen.title}
            self.manager.connect(app)
        except ManualStepNeeded as problem:
            steps = chosen.manual_text(self.manager.prepare_connection(app))
            return {"status": "manual", "reason": str(problem), "steps": steps}
        return {"status": "connected", "next_step": chosen.after_connecting}

    def disconnect(self, app: str) -> dict:
        _app(app)
        return {"note": self.manager.disconnect(app)}

    # Folders

    def allow(self, folder: str, apps: list[str], broad_is_fine: bool = False) -> dict:
        """Let apps read a folder. A whole drive needs a second, explicit yes."""
        if not apps:
            raise ToolDockError(INVALID_INPUT, "Connect an AI app first.")
        if is_broad(Path(folder)) and not broad_is_fine:
            return {"status": "broad"}
        for app in apps:
            allowed, _ = self.manager.allow(folder, app)
        return {"status": "allowed", "path": str(allowed.path)}

    def revoke(self, folder: str) -> dict:
        return {"apps": self.manager.revoke(folder)}

    def set_access(self, folder: str, app: str, reading: bool, commands: bool) -> dict:
        """Set both permissions of one app for one folder. Commands need reading."""
        _app(app)
        if reading:
            self.manager.allow(folder, app)
            if commands:
                self.manager.allow_commands(folder, app)
            else:
                self.manager.stop_commands(folder, app)
        else:
            self.manager.revoke(folder, app)
        return {}

    # Websites

    def browser_on(self, kind: str, address: str = "") -> dict:
        self.browser.turn_on(kind, address)
        # A quick tunnel gets a new address each time, so starting it again would not help anyone.
        keep = "" if kind == "cloudflare" else json.dumps([kind, address])
        self.manager.database.save_setting(TUNNEL_SETTING, keep)
        return {}

    def install_tunnel(self, kind: str) -> dict:
        self.browser.install(kind)
        return {}

    def tailscale_step(self) -> dict:
        return {"step": tailscale_step()}

    def tailscale_sign_in(self) -> dict:
        self.browser.sign_in()
        return {}

    def open_site(self, site: str) -> dict:
        """Open one of a few known pages in the user's browser."""
        if site not in SITES:
            raise ToolDockError(INVALID_INPUT, "Unknown page.")
        open_page(SITES[site])
        return {}

    def open_licenses(self) -> dict:
        """Open the text file with the licenses of all included packages."""
        file = Path(sys.executable).with_name("licenses.txt")
        if not is_desktop_app() or not file.exists():
            raise ToolDockError(FILE_UNAVAILABLE, "Only the installed app has this file.")
        open_page(file.as_uri())
        return {}

    def browser_off(self) -> dict:
        self.manager.database.save_setting(TUNNEL_SETTING, "")
        self.browser.turn_off()
        return {}

    def start_saved_tunnel(self) -> None:
        """Turn browser access on again if the user left it on."""
        saved = self.manager.database.setting(TUNNEL_SETTING)
        if saved:
            self.browser.turn_on(*json.loads(saved))

    def pair(self, folders: list[str]) -> dict:
        return {"code": self.browser.pair(folders).shown}

    def cancel_pairing(self) -> dict:
        self.browser.desk.cancel()
        return {}

    def set_website_folder(self, website: str, folder: str, on: bool) -> dict:
        if not on:
            self.manager.revoke_website(website, folder)
        elif is_broad(Path(folder)):
            raise ToolDockError(INVALID_INPUT, "Websites cannot get a whole drive or home folder.")
        else:
            self.manager.allow_website(website, folder)
        return {}

    def disconnect_website(self, website: str) -> dict:
        self.manager.disconnect_website(website)
        return {}

    # Commands

    def answer(self, request_id: int, allow: bool) -> dict:
        return {"saved": self.manager.commands.answer(request_id, allow)}

    def recent_runs(self) -> dict:
        titles = {
            row["id"]: TITLES.get(row["app"], row["app"])
            for row in self.manager.database.connections() + self.manager.database.websites()
        }
        return {
            "runs": [
                {
                    "id": run["id"],
                    "command": run["command"],
                    "app": titles.get(run["connection_id"], "Disconnected app"),
                    "status": run["status"],
                    "started": run["started"],
                    "seconds": run["result"].get("seconds"),
                    "exit_code": run["result"].get("exit_code"),
                    "tests": run["result"].get("tests"),
                    "full_tokens": run["result"].get("log_tokens"),
                    "sent_tokens": run["sent_tokens"],
                }
                for run in self.runs.recent(100)
            ]
        }

    def run_log(self, run_id: str, first_line: int = 0) -> dict:
        """Return part of a log. A negative first line counts from the end."""
        run = self._run(run_id)
        folder = self.runs.folder(run["id"])
        lines = read_lines(folder)
        first = max(len(lines) + first_line, 0) if first_line < 0 else first_line
        return {
            "status": run["status"],
            "total_lines": len(lines),
            "first_line": first,
            "lines": lines[first : first + LOG_LINES],
            "failures": group_by_message(read_failures(folder))[:50],
        }

    def stop_run(self, run_id: str) -> dict:
        self.runs.request_stop(self._run(run_id)["id"])
        return {}

    def delete_run(self, run_id: str) -> dict:
        return {"deleted": self.runs.delete(only=self._run(run_id)["id"])}

    def clear_runs(self) -> dict:
        return {"deleted": self.runs.delete(everything=True)}

    def _run(self, run_id: str) -> dict:
        run = self.runs.get(run_id)
        if run is None:
            raise ToolDockError(INVALID_INPUT, "This run was deleted.")
        return run

    # Usage and settings

    def usage(self, period: str, when: str) -> dict:
        """Return totals and one bar for each day of a month or month of a year."""
        formats = {"day": "%Y-%m-%d", "month": "%Y-%m", "year": "%Y"}
        try:
            datetime.strptime(when, formats[period])
        except (KeyError, ValueError) as error:
            raise ToolDockError(INVALID_INPUT, "Unknown period.") from error
        bars: dict[str, dict] = {}
        length = {"day": 10, "month": 10, "year": 7}[period]
        for row in self.manager.database.usage(when):
            bar = bars.setdefault(row["local_date"][:length], {"sent": 0, "full": 0})
            bar["sent"] += row["sent_tokens"]
            bar["full"] += row["full_tokens"]
        report = usage_report(self.manager.database, period, when)
        apps = [
            {"title": TITLES.get(name, name), **total} for name, total in report["apps"].items()
        ]
        return {**report, "apps": apps, "bars": bars}

    def set_price(self, model: str, dollars: float = 0) -> dict:
        """Choose the AI model, or an own price, for the estimate of money saved."""
        save_price(self.manager.database, model, dollars)
        return {}

    def set_recording(self, on: bool) -> dict:
        self.manager.database.save_setting(RECORDING_SETTING, "on" if on else "off")
        return {}

    def clear_usage(self) -> dict:
        self.manager.database.clear_usage()
        return {}

    def set_export_folder(self, folder: str) -> dict:
        if not Path(folder).is_dir():
            raise ToolDockError(INVALID_INPUT, "That folder does not exist.")
        self.manager.database.save_setting(EXPORT_FOLDER_SETTING, folder)
        return {}

    def check(self) -> dict:
        return {"checks": [vars(check) for check in check_setup(self.manager)]}


def waiting_commands(manager: Manager) -> list[dict]:
    return [_question(item) for item in manager.commands.waiting()]


def _question(item) -> dict:
    """Describe a command so that nothing in it can hide."""
    return {
        "id": item.id,
        "app": TITLES.get(item.app, item.app),
        "command": command_text(item.command),
        "folder": item.folder,
        "subfolder": item.subfolder,
    }


def _app(name: str):
    if name not in APPS:
        raise ToolDockError(INVALID_INPUT, "Unknown app.")
    return APPS[name]


def answer_request(actions: DesktopActions, line: str) -> dict:
    """Run one request. Every request gets exactly one answer with the same ID."""
    request_id = None
    try:
        request = TypeAdapter(dict).validate_json(line)
        request_id = request.get("id")
        action = actions.allowed.get(request.get("action"))
        if action is None:
            raise ToolDockError(INVALID_INPUT, "Unknown action.")
        return {"id": request_id, "ok": True, "data": action(**(request.get("arguments") or {}))}
    except ToolDockError as error:
        problem = error
    except (ValidationError, TypeError):
        problem = ToolDockError(INVALID_INPUT, "The window sent an unexpected request.")
    except Exception as error:  # noqa: BLE001 - the window must always get an answer
        log_error("desktop", error)
        problem = ToolDockError(
            INTERNAL_ERROR, "Something unexpected went wrong. Please try again."
        )
    return {"id": request_id, "ok": False, "error": problem.as_dict()}


def run_desktop_worker() -> None:
    """Serve the window until it closes the connection."""
    output = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", newline="\n")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    lock = threading.Lock()

    def send(message: dict) -> None:
        with lock:
            output.write(json.dumps(message, ensure_ascii=False) + "\n")
            output.flush()

    manager = Manager()

    def tell_window() -> None:
        with contextlib.suppress(ToolDockError):
            send({"event": "changed", "waiting": waiting_commands(manager)})

    actions = DesktopActions(manager, tell_window)
    if is_desktop_app():
        threading.Thread(target=_refresh_entries, args=(manager, tell_window), daemon=True).start()
    threading.Thread(target=_start_saved_tunnel, args=(actions,), daemon=True).start()
    threading.Thread(target=_report_changes, args=(manager, send), daemon=True).start()
    for raw in sys.stdin.buffer:
        line = raw.decode("utf-8", "replace")
        threading.Thread(
            target=lambda text=line: send(answer_request(actions, text)), daemon=True
        ).start()
    actions.browser.turn_off()
    os._exit(0)


def _refresh_entries(manager: Manager, tell_window: Callable[[], None]) -> None:
    try:
        # ToolDock runs, so an update that was stopped in the middle is over too.
        (data_folder() / "updating").unlink(missing_ok=True)
        manager.refresh_entries()
    except (ToolDockError, OSError) as error:
        log_error("refresh entries", error)
    tell_window()


def _start_saved_tunnel(actions: DesktopActions) -> None:
    try:
        actions.start_saved_tunnel()
    except (ToolDockError, ValueError, TypeError) as error:
        log_error("saved tunnel", error)


def _report_changes(manager: Manager, send: Callable[[dict], None]) -> None:
    """Tell the window when anything changed, whoever changed it."""
    seen = None
    watcher = None
    while True:
        try:
            if watcher is None:
                waiting_commands(manager)  # Creates or upgrades the settings first.
                watcher = sqlite3.connect(manager.database.path, timeout=1)
            version = watcher.execute("PRAGMA data_version").fetchone()[0]
            if version != seen:
                send({"event": "changed", "waiting": waiting_commands(manager)})
                seen = version
        except (sqlite3.Error, ToolDockError):
            if watcher is not None:
                watcher.close()
            watcher = None
            time.sleep(2)
        except OSError:
            return  # The window has gone.
        time.sleep(CHECK_SECONDS)
