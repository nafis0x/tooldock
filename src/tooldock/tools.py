"""The tools AI apps can use. The MCP server and the command line both call these."""

import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from tooldock.documents.index import WAIT_SECONDS, Document, DocumentIndex, StillConverting
from tooldock.documents.reader import DocumentReader
from tooldock.errors import (
    ACCESS_DENIED,
    INTERNAL_ERROR,
    INVALID_INPUT,
    UNSUPPORTED_FORMAT,
    ToolDockError,
)
from tooldock.permissions.folders import FolderPermissions
from tooldock.permissions.listing import list_files
from tooldock.storage.cache import DocumentCache
from tooldock.storage.database import Database
from tooldock.system.log import log_error
from tooldock.tokens import estimate_tokens
from tooldock.usage.record import UsageRecorder

EXPORT_FOLDER_SETTING = "export_folder"
DOCUMENT_ENDINGS = (".pdf", ".docx", ".xlsx", ".pptx", ".csv", ".txt", ".md")

Workspace = Annotated[str, Field(description="Folder ID from workspace_list")]
FilePath = Annotated[str, Field(description="File path from workspace_list")]


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ListArguments(Arguments):
    workspace_id: str | None = Field(None, description="Leave out to see the allowed folders")
    folder: str = Field("", description="Only look inside this subfolder")
    pattern: str = Field("*", description="Name filter such as *report*")
    all_files: bool = Field(False, description="Also show files that ToolDock cannot read")
    after: str = Field("", description="The next value from the previous page")
    limit: int = Field(100, ge=1, le=500)


class DocumentArguments(Arguments):
    workspace_id: Workspace
    path: FilePath


class OutlineArguments(DocumentArguments):
    after: int = Field(0, ge=0, description="The next value from the previous page")
    max_tokens: int = Field(2000, ge=200, le=20_000)


class SearchArguments(DocumentArguments):
    query: str = Field(min_length=1, max_length=500, description="A few important words")
    after: int = Field(0, ge=0, description="The next value from the previous page")
    max_tokens: int = Field(1500, ge=200, le=20_000)


class SectionArguments(DocumentArguments):
    section_id: str = Field(description="Section ID from the outline or a search")
    revision: str = Field(description="Revision from the same outline or search")
    after: int = Field(0, ge=0, description="The next value from the previous page")
    max_tokens: int = Field(4000, ge=200, le=20_000)


@dataclass(frozen=True)
class Tool:
    """One tool: its name, instructions for the AI, inputs and code."""

    name: str
    description: str
    arguments: type[Arguments]
    run: Callable

    def schema(self) -> dict:
        """Describe the inputs, leaving out titles to save tokens."""
        return _without_titles(self.arguments.model_json_schema())


@dataclass
class Result:
    """What a tool returns, plus the full document size for the savings estimate."""

    data: dict
    document: tuple[str, int] | None = None


class ToolBox:
    """Runs tools for one connected AI app."""

    def __init__(self, database: Database, connection_id: str, *, from_terminal: bool = False):
        self.permissions = FolderPermissions(database)
        self.database = database
        self.connection_id = connection_id
        self._recorder: UsageRecorder | None = None
        # A person at the terminal can wait. An AI app would give up, so it gets progress instead.
        self._record = not from_terminal
        self.cache = DocumentCache()
        self.index = DocumentIndex(self.cache, math.inf if from_terminal else WAIT_SECONDS)
        self.reader = DocumentReader(self.cache)

    def call(self, name: str, arguments: dict) -> dict:
        """Run a tool. Problems come back as a clear error instead of an exception."""
        document = None
        try:
            connection = self.database.connection(self.connection_id)
            if connection is None:
                raise ToolDockError(
                    ACCESS_DENIED, "This AI app is not connected. The user can run: tooldock setup"
                )
            self._start_recording(connection["app"])
            tool = TOOLS.get(name)
            if tool is None:
                raise ToolDockError(INVALID_INPUT, f"Unknown tool: {name}")
            result = tool.run(self, tool.arguments.model_validate(arguments))
            document = result.document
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
            self._recorder.record(known, estimate_tokens(to_json(response)), document)
        return response

    def tools_were_listed(self) -> None:
        """Count the tool instructions, because the AI has to read those too."""
        try:
            connection = self.database.connection(self.connection_id)
        except ToolDockError:
            return
        if connection is not None:
            self._start_recording(connection["app"])
        if self._recorder is not None:
            text = "".join(t.name + t.description + to_json(t.schema()) for t in TOOLS.values())
            self._recorder.record("tool_instructions", estimate_tokens(text))

    def open_document(self, arguments: DocumentArguments) -> Document:
        """Check permission, then return the converted document."""
        ending = PurePosixPath(arguments.path.replace("\\", "/")).suffix.lower()
        file = self.permissions.resolve_read(
            self.connection_id, arguments.workspace_id, arguments.path
        )
        if ending not in DOCUMENT_ENDINGS:
            readable = ", ".join(DOCUMENT_ENDINGS)
            raise ToolDockError(UNSUPPORTED_FORMAT, f"ToolDock can read {readable}.")
        return self.index.get(file.folder.id, file.data, file.revision, ending)

    def export_folder(self) -> Path:
        saved = self.database.setting(EXPORT_FOLDER_SETTING)
        return Path(saved) if saved else Path.home() / "ToolDock Exports"

    def _start_recording(self, app: str) -> None:
        if self._record and self._recorder is None:
            self._recorder = UsageRecorder(self.database, app)


def to_json(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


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


def _without_titles(schema):
    if isinstance(schema, dict):
        return {
            key: _without_titles(value)
            for key, value in schema.items()
            if not (key == "title" and isinstance(value, str))
        }
    if isinstance(schema, list):
        return [_without_titles(item) for item in schema]
    return schema


def workspace_list(box: ToolBox, arguments: ListArguments) -> Result:
    folders = box.permissions.folders(box.connection_id)
    if arguments.workspace_id is None:
        data = {"workspaces": [{"workspace_id": f.id, "name": f.name} for f in folders]}
        if not folders:
            data["message"] = "No folders are allowed yet. The user can run: tooldock allow FOLDER"
        if len(folders) != 1:
            return Result(data)
        workspace_id = folders[0].id
    else:
        data = {}
        workspace_id = arguments.workspace_id
    folder = box.permissions.find_folder(box.connection_id, workspace_id)
    start = box.permissions.resolve_subfolder(folder, arguments.folder)
    files, following = list_files(
        folder,
        start,
        pattern=arguments.pattern,
        endings=() if arguments.all_files else DOCUMENT_ENDINGS,
        after=arguments.after,
        limit=arguments.limit,
    )
    data["files"] = files
    if following is not None:
        data["next"] = following
    return Result(data)


def _with_size(document: Document, data: dict) -> Result:
    return Result(data, (document.revision, document.info["tokens"]))


def document_outline(box: ToolBox, arguments: OutlineArguments) -> Result:
    document = box.open_document(arguments)
    return _with_size(document, box.reader.outline(document, arguments.after, arguments.max_tokens))


def document_search(box: ToolBox, arguments: SearchArguments) -> Result:
    document = box.open_document(arguments)
    data = box.reader.search(document, arguments.query, arguments.after, arguments.max_tokens)
    return _with_size(document, data)


def document_read_section(box: ToolBox, arguments: SectionArguments) -> Result:
    document = box.open_document(arguments)
    data = box.reader.read_section(
        document, arguments.section_id, arguments.revision, arguments.after, arguments.max_tokens
    )
    return _with_size(document, data)


def document_export_markdown(box: ToolBox, arguments: DocumentArguments) -> Result:
    document = box.open_document(arguments)
    name = PurePosixPath(arguments.path.replace("\\", "/")).name
    return Result(box.reader.export(document, name, box.export_folder()))


TOOLS = {
    tool.name: tool
    for tool in (
        Tool(
            "workspace_list",
            "List the folders the user allowed and the documents in them. Start here. "
            "Dependency and hidden system folders are left out.",
            ListArguments,
            workspace_list,
        ),
        Tool(
            "document_outline",
            "List a document's sections with page numbers and sizes. "
            "Use this or document_search before reading.",
            OutlineArguments,
            document_outline,
        ),
        Tool(
            "document_search",
            "Find text in one document. Returns short excerpts with page numbers. "
            "Often enough to answer without reading more.",
            SearchArguments,
            document_search,
        ),
        Tool(
            "document_read_section",
            "Read one section as Markdown.",
            SectionArguments,
            document_read_section,
        ),
        Tool(
            "document_export_markdown",
            "Save a whole document as a Markdown file for the user. Only when they ask for a file. "
            "The text is not returned.",
            DocumentArguments,
            document_export_markdown,
        ),
    )
}
