"""Every error code and message ToolDock can return."""

ACCESS_DENIED = "ACCESS_DENIED"
INVALID_INPUT = "INVALID_INPUT"
APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
APPROVAL_DENIED = "APPROVAL_DENIED"
UNSUPPORTED_FORMAT = "UNSUPPORTED_FORMAT"
RESOURCE_LIMIT = "RESOURCE_LIMIT"
STALE_SOURCE = "STALE_SOURCE"
FILE_UNAVAILABLE = "FILE_UNAVAILABLE"
WORKSPACE_UNAVAILABLE = "WORKSPACE_UNAVAILABLE"
SETTINGS_BUSY = "SETTINGS_BUSY"
SETTINGS_DAMAGED = "SETTINGS_DAMAGED"
INTERNAL_ERROR = "INTERNAL_ERROR"


class ToolDockError(Exception):
    """A problem that is safe to show to the user and the AI."""

    def __init__(self, code: str, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "retryable": self.retryable}


def access_denied() -> ToolDockError:
    """One message for missing, blocked and forbidden files, so none can be told apart."""
    return ToolDockError(
        ACCESS_DENIED,
        "Not found or not allowed. Use workspace_list to see the available files.",
    )


def file_unavailable() -> ToolDockError:
    return ToolDockError(
        FILE_UNAVAILABLE,
        "The file could not be read right now. It may be open in another program, "
        "still being saved, or stored online only.",
        retryable=True,
    )


def workspace_unavailable() -> ToolDockError:
    return ToolDockError(
        WORKSPACE_UNAVAILABLE,
        "This folder cannot be reached right now. Its drive may be disconnected. "
        "The permission is still saved.",
        retryable=True,
    )
