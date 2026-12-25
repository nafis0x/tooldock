"""How ToolDock starts another copy of itself."""

import sys


def own_command(*arguments: str) -> list[str]:
    """Return the full command. It works from Python and from the packaged desktop app.

    -P stops Python from loading files out of whatever project the AI app has open.
    """
    if getattr(sys, "frozen", False):
        return [sys.executable, *arguments]
    return [sys.executable, "-P", "-m", "tooldock", *arguments]
