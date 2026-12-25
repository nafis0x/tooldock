"""Starts ToolDock inside the desktop app, where Python is not installed."""

from tooldock.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
