"""How ToolDock starts another copy of itself."""

import sys
from importlib.metadata import version


def is_desktop_app() -> bool:
    """Say whether this ToolDock came with the desktop app, so help can name the right screen."""
    return bool(getattr(sys, "frozen", False))


def own_version() -> str:
    return version("tooldock")


def own_command(*arguments: str) -> list[str]:
    """Return the full command. It works from Python and from the packaged desktop app.

    -P stops Python from loading files out of whatever project the AI app has open.
    """
    if is_desktop_app():
        return [sys.executable, *arguments]
    return [sys.executable, "-P", "-m", "tooldock", *arguments]
