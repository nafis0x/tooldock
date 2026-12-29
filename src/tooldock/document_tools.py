"""The tools for finding and reading documents."""

import time
from pathlib import PurePosixPath
from typing import Annotated

from pydantic import Field

from tooldock.documents.index import Document
from tooldock.errors import UNSUPPORTED_FORMAT, ToolDockError
from tooldock.permissions.listing import list_files
from tooldock.system.program import is_desktop_app
from tooldock.tool_base import Arguments, Result, Tool, Workspace

DOCUMENT_ENDINGS = (".pdf", ".docx", ".xlsx", ".pptx", ".csv", ".txt", ".md")
MAX_DOCUMENTS = 500  # In one search.
FilePath = Annotated[str, Field(description="File path from workspace_list")]


class ListArguments(Arguments):
    workspace_id: str | None = Field(None, description="Leave out to see the allowed folders")
    folder: str = Field("", description="Only look inside this subfolder")
    pattern: str = Field("*", description="Name filter such as *report*")
    all_files: bool = Field(False, description="Also show files that ToolDock cannot read")
    after: str = Field("", description="The next value from the previous page")
    limit: int = Field(50, ge=1, le=500)


class DocumentArguments(Arguments):
    workspace_id: Workspace
    path: FilePath


class OutlineArguments(DocumentArguments):
    after: int = Field(0, ge=0, description="The next value from the previous page")
    max_tokens: int = Field(2000, ge=200, le=20_000)


class SearchArguments(Arguments):
    workspace_id: Workspace
    path: str = Field("", description="File or subfolder. Leave out for all")
    query: str = Field(min_length=1, max_length=500, description="A few important words")
    after: int = Field(0, ge=0, description="The next value from the previous page")
    max_tokens: int = Field(1500, ge=200, le=20_000)


class SectionArguments(DocumentArguments):
    section_id: str = Field(description="Section ID from the outline or a search")
    revision: str = Field(description="Revision from the same outline or search")
    after: int = Field(0, ge=0, description="The next value from the previous page")
    max_tokens: int = Field(4000, ge=200, le=20_000)


def _open_document(box, arguments: DocumentArguments | SearchArguments) -> Document:
    """Check permission, then return the converted document."""
    ending = PurePosixPath(arguments.path.replace("\\", "/")).suffix.lower()
    file = box.permissions.resolve_read(box.connection_id, arguments.workspace_id, arguments.path)
    if ending not in DOCUMENT_ENDINGS:
        readable = ", ".join(DOCUMENT_ENDINGS)
        raise ToolDockError(UNSUPPORTED_FORMAT, f"ToolDock can read {readable}.")
    return box.index.get(file.folder.id, file.data, file.revision, ending)


def workspace_list(box, arguments: ListArguments) -> Result:
    folders = box.permissions.folders(box.connection_id)
    if arguments.workspace_id is None:
        data = {"workspaces": [{"workspace_id": f.id, "name": f.name} for f in folders]}
        if not folders:
            how = (
                "add one in ToolDock, on Folders"
                if is_desktop_app()
                else "run: tooldock allow FOLDER"
            )
            data["message"] = f"No folders are allowed yet. The user can {how}"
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


def document_outline(box, arguments: OutlineArguments) -> Result:
    document = _open_document(box, arguments)
    return _with_size(document, box.reader.outline(document, arguments.after, arguments.max_tokens))


def document_search(box, arguments: SearchArguments) -> Result:
    place = _folder_to_search(box, arguments)
    if place is not None:
        return _search_folder(box, arguments, *place)
    document = _open_document(box, arguments)
    data = box.reader.search(document, arguments.query, arguments.after, arguments.max_tokens)
    return _with_size(document, data)


def _folder_to_search(box, arguments: SearchArguments) -> tuple | None:
    """Return the allowed folder and the place in it, or None when path is a file."""
    if arguments.path.lower().endswith(DOCUMENT_ENDINGS):
        return None
    folder = box.permissions.find_folder(box.connection_id, arguments.workspace_id)
    try:
        return folder, box.permissions.resolve_subfolder(folder, arguments.path)
    except ToolDockError:
        return None  # Opening it as a file explains the problem.


def _search_folder(box, arguments: SearchArguments, folder, start) -> Result:
    deadline = time.monotonic() + box.index.wait_seconds
    listed, following = list_files(
        folder, start, pattern="*", endings=DOCUMENT_ENDINGS, after="", limit=MAX_DOCUMENTS
    )

    def read(path: str):
        return box.permissions.resolve_read(box.connection_id, folder.id, path)

    many = box.index.get_many(folder.id, folder.path, list(listed), read, deadline)
    data = box.reader.search_many(many, arguments.query, arguments.after, arguments.max_tokens)
    if following is not None:
        data["more_documents"] = "This folder has more. Search its subfolders one by one."
    best = many.ready[data["files"][0]["path"]] if data["files"] else None
    # Only the best document counts for the savings. Nobody would read a whole folder.
    return Result(data, (best.revision, best.info["tokens"]) if best else None)


def document_read_section(box, arguments: SectionArguments) -> Result:
    document = _open_document(box, arguments)
    data = box.reader.read_section(
        document, arguments.section_id, arguments.revision, arguments.after, arguments.max_tokens
    )
    return _with_size(document, data)


def document_export_markdown(box, arguments: DocumentArguments) -> Result:
    document = _open_document(box, arguments)
    name = PurePosixPath(arguments.path.replace("\\", "/")).name
    return Result(box.reader.export(document, name, box.export_folder()))


DOCUMENT_TOOLS = (
    Tool(
        "workspace_list",
        "List the allowed folders, and the documents in them with their size in bytes. Start here. "
        "Hidden folders are left out. To see one, give its name as folder.",
        ListArguments,
        workspace_list,
        read_only=True,
    ),
    Tool(
        "document_outline",
        "List a document's sections with page numbers and sizes. "
        "Use this or document_search before reading.",
        OutlineArguments,
        document_outline,
        read_only=True,
    ),
    Tool(
        "document_search",
        "Find text in one document or in all documents of a folder. "
        "Returns short excerpts with pages.",
        SearchArguments,
        document_search,
        read_only=True,
    ),
    Tool(
        "document_read_section",
        "Read one section as Markdown.",
        SectionArguments,
        document_read_section,
        read_only=True,
    ),
    Tool(
        "document_export_markdown",
        "Save a whole document as a Markdown file for the user. Only when they ask for a file. "
        "The text is not returned.",
        DocumentArguments,
        document_export_markdown,
    ),
)
