"""Counts what each AI app was sent and how large the full content was."""

from datetime import datetime

from tooldock.errors import ToolDockError
from tooldock.storage.database import Database
from tooldock.storage.runs import RunStore

RECORDING_SETTING = "record_usage"
# What Activity shows for each document tool. Names of documents are never saved.
DOCUMENT_USES = {
    "document_outline": "Looked at a document's sections",
    "document_search": "Searched a document",
    "document_read_section": "Read part of a document",
}


class UsageRecorder:
    """Counts usage for one AI session. It never saves file names, searches or content."""

    def __init__(self, database: Database, connection_id: str, app: str):
        self.database = database
        self.runs = RunStore(database)
        self.connection_id = connection_id
        self.app = app
        self.instructions = 0  # Tokens of the tool list, until the first tool is used.
        self._counted: set[str] = set()

    def record(
        self,
        tool: str,
        sent_tokens: int,
        source: tuple[str, int] | None = None,
        *,
        run_id: str | None = None,
        folder_id: str | None = None,
    ) -> None:
        """Add one call. The full size of a document version or log counts once per session."""
        full_tokens = 0
        if source is not None and source[0] not in self._counted:
            full_tokens = source[1]
        try:
            if not self._is_on():
                return
            if self.instructions:
                # An app that only checks the connection never gets here, so that costs nothing.
                self._add("tool_instructions", self.instructions, 0)
                self.instructions = 0
            self._add(tool, sent_tokens, full_tokens)
            if run_id:
                self.runs.add_sent(run_id, sent_tokens)
            elif folder_id and tool in DOCUMENT_USES:
                self.runs.add_document(
                    self.connection_id, folder_id, DOCUMENT_USES[tool], sent_tokens, full_tokens
                )
        except ToolDockError:
            return  # Counting must never break the AI's request.
        if source is not None:
            self._counted.add(source[0])

    def command_finished(self, seconds: float) -> None:
        """Count a command and how long it took. Its log may be deleted before the month ends."""
        try:
            if self._is_on():
                self._add("command_finished", 0, 0, seconds)
        except ToolDockError:
            return

    def _is_on(self) -> bool:
        return self.database.setting(RECORDING_SETTING) != "off"

    def _add(self, tool: str, sent: int, full: int, seconds: float = 0) -> None:
        date = datetime.now().strftime("%Y-%m-%d")
        self.database.add_usage(date, self.app, tool, 1, sent, full, seconds)
