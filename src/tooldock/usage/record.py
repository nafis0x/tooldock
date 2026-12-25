"""Counts what each AI app was sent and how large the full content was."""

from datetime import datetime

from tooldock.errors import ToolDockError
from tooldock.storage.database import Database

RECORDING_SETTING = "record_usage"


class UsageRecorder:
    """Counts usage for one AI session. It never saves file names, searches or content."""

    def __init__(self, database: Database, app: str):
        self.database = database
        self.app = app
        self._counted: set[str] = set()

    def record(self, tool: str, sent_tokens: int, document: tuple[str, int] | None = None) -> None:
        """Add one call. A document's full size counts once per session and version."""
        full_tokens = 0
        if document is not None and document[0] not in self._counted:
            full_tokens = document[1]
        try:
            if self.database.setting(RECORDING_SETTING) == "off":
                return
            date = datetime.now().strftime("%Y-%m-%d")
            self.database.add_usage(date, self.app, tool, 1, sent_tokens, full_tokens)
        except ToolDockError:
            return  # Counting must never break the AI's request.
        if document is not None:
            self._counted.add(document[0])
