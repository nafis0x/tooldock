"""Runs the tools AI apps can use. The MCP server and the command line both call this."""

import json
import math
from pathlib import Path

from pydantic import ValidationError

from tooldock.document_tools import DOCUMENT_TOOLS
from tooldock.documents.index import WAIT_SECONDS, DocumentIndex, StillConverting
from tooldock.documents.reader import DocumentReader
from tooldock.errors import ACCESS_DENIED, INTERNAL_ERROR, INVALID_INPUT, ToolDockError
from tooldock.permissions.commands import CommandPermissions
from tooldock.permissions.folders import FolderPermissions
from tooldock.storage.cache import DocumentCache
from tooldock.storage.database import Database
from tooldock.storage.runs import RunStore
from tooldock.system.helper import way_of_this_process
from tooldock.system.log import log_error
from tooldock.system.program import is_desktop_app
from tooldock.terminal.runner import CommandRunner
from tooldock.terminal_tools import TERMINAL_TOOLS
from tooldock.tokens import estimate_tokens
from tooldock.usage.record import UsageRecorder

EXPORT_FOLDER_SETTING = "export_folder"
TOOLS = {tool.name: tool for tool in (*DOCUMENT_TOOLS, *TERMINAL_TOOLS)}
# Websites can only read. Exports and commands are left out.
WEBSITE_TOOLS = {
    name: TOOLS[name]
    for name in ("workspace_list", "document_outline", "document_search", "document_read_section")
}


def export_folder(database: Database) -> Path:
    """Return the folder the user chose for exports, or the usual one."""
    saved = database.setting(EXPORT_FOLDER_SETTING)
    return Path(saved) if saved else Path.home() / "ToolDock Exports"


class ToolBox:
    """Runs tools for one connected AI app."""

    def __init__(self, database: Database, connection_id: str, *, from_terminal: bool = False):
        self.permissions = FolderPermissions(database)
        self.database = database
        self.connection_id = connection_id
        self._recorder: UsageRecorder | None = None
        self._listed = False
        # A person at the terminal can wait. An AI app would give up, so it gets progress instead.
        self._record = not from_terminal
        self.cache = DocumentCache()
        self.index = DocumentIndex(self.cache, math.inf if from_terminal else WAIT_SECONDS)
        self.reader = DocumentReader(self.cache)
        self.commands = CommandPermissions(database)
        self.runs = RunStore(database)
        self.runner = CommandRunner(self.runs, self._command_finished)
        self.from_terminal = from_terminal
        self.tools = TOOLS

    def close(self) -> None:
        """Stop commands that are still running when the AI app disconnects."""
        self.runner.close()

    def call(self, name: str, arguments: dict) -> dict:
        """Run a tool. Problems come back as a clear error instead of an exception."""
        source = run_id = None
        try:
            connection = self.database.connection(self.connection_id)
            if connection is None:
                how = "open ToolDock and connect it" if is_desktop_app() else "run: tooldock setup"
                raise ToolDockError(
                    ACCESS_DENIED, f"This AI app is not connected. The user can {how}"
                )
            self._start_recording(connection)
            if connection["website"]:
                self.tools = WEBSITE_TOOLS
            tool = self.tools.get(name)
            if tool is None:
                raise ToolDockError(INVALID_INPUT, f"Unknown tool: {name}")
            result = tool.run(self, tool.arguments.model_validate(arguments))
            source, run_id = result.source, result.run_id
            response = {"ok": True, "data": result.data}
        except StillConverting as progress:
            response = {"ok": True, "data": _progress(progress)}
        except ValidationError as error:
            response = _failure(ToolDockError(INVALID_INPUT, _explain(error)))
        except ToolDockError as error:
            response = _failure(error)
        except Exception as error:  # noqa: BLE001 - the AI must always get an answer
            log_error(f"tool {name}", error)
            response = _failure(
                ToolDockError(
                    INTERNAL_ERROR, "ToolDock had an unexpected problem with this request."
                )
            )
        if self._recorder is not None:
            known = name if name in TOOLS else "unknown"
            used = arguments if response["ok"] else {}
            self._recorder.record(
                known,
                estimate_tokens(to_text(response)),
                source,
                run_id=run_id,
                folder_id=used.get("workspace_id"),
            )
        return response

    def tools_were_listed(self) -> None:
        """Note the size of the tool list. It counts when the AI uses a tool for the first time."""
        try:
            connection = self.database.connection(self.connection_id)
            if connection is None or self._listed:
                return
            self._listed = True
            if connection["website"]:
                self.tools = WEBSITE_TOOLS
            self._start_recording(connection)
        except ToolDockError:
            return
        if self._recorder is not None:
            text = "".join(
                t.name + t.description + to_json(t.schema()) for t in self.tools.values()
            )
            self._recorder.instructions = estimate_tokens(text)

    def export_folder(self) -> Path:
        return export_folder(self.database)

    def _start_recording(self, connection: dict) -> None:
        if self._record and self._recorder is None:
            self._recorder = UsageRecorder(self.database, connection["id"], connection["app"])
            if connection["opened_version"] != way_of_this_process():
                self.database.mark_opened(connection["id"], way_of_this_process())

    def _command_finished(self, seconds: float) -> None:
        if self._recorder is not None:
            self._recorder.command_finished(seconds)


def to_json(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def to_text(response: dict) -> str:
    """Write an answer for an AI.

    When a command worked and its whole output is here, the AI gets only the output, exactly like
    in a terminal. Anything around it would make a short output cost more than without ToolDock.
    """
    data = response.get("data", {})
    if data.keys() == {"status", "output"} and data["status"] == "completed":
        return data["output"]
    return to_json(response)


def _progress(progress: StillConverting) -> dict:
    done = f"{progress.done} of {progress.total}" if progress.total else "Some"
    return {
        "status": "converting",
        "message": f"{done} pages are ready. This happens once per file version. "
        "Call the same tool again to continue.",
    }


def _failure(error: ToolDockError) -> dict:
    return {"ok": False, "error": error.as_dict()}


def _explain(error: ValidationError) -> str:
    problem = error.errors()[0]
    field = ".".join(str(part) for part in problem["loc"]) or "arguments"
    return f"{field}: {problem['msg']}"
