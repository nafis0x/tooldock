"""The small program that AI apps start, so an update does not end their chats.

It comes with the desktop app. ToolDock copies it next to its data, into a folder named after its
content. So an update never has to replace a copy that is in use, and AI apps only need a restart
when the helper itself changed. The source is in desktop/connect.
"""

import hashlib
import os
import shutil
import sys
from functools import cache
from pathlib import Path

from tooldock.system.paths import data_folder
from tooldock.system.program import is_desktop_app, own_version

NAME = "tooldock-connect.exe" if sys.platform == "win32" else "tooldock-connect"


def helper_folder() -> Path:
    return data_folder() / "connect"


def helper() -> Path | None:
    """Return the helper, copying it first if needed. The command line version has none."""
    return _copy(sys.executable, helper_folder()) if is_desktop_app() else None


@cache
def _copy(engine: str, folder: Path) -> Path | None:
    included = Path(engine).with_name(NAME)
    if not included.is_file():
        return None
    content = included.read_bytes()
    target = folder / hashlib.sha256(content).hexdigest()[:12] / NAME
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        new = target.with_name(f"{NAME}.{os.getpid()}.new")
        new.write_bytes(content)
        new.chmod(0o755)
        os.replace(new, target)
    return target


def current_way() -> str:
    """How an AI app talks to this ToolDock. It needs a restart when it still uses another way."""
    program = helper()
    return program.parent.name if program else own_version()


def way_of_this_process() -> str:
    """How the AI app that started this process talks to ToolDock."""
    return os.environ.get("TOOLDOCK_HELPER") or own_version()


def delete_old_helpers(in_use: set[str]) -> None:
    """Delete helpers that no AI app is set up to use. One that still runs stays until later."""
    program = helper()
    if program is None:
        return
    for folder in helper_folder().iterdir():
        if folder != program.parent and str(folder / NAME) not in in_use:
            shutil.rmtree(folder, ignore_errors=True)
