"""Finds the program a command would start, without surprises."""

import os
import re
import sys
from pathlib import Path

from tooldock.errors import INVALID_INPUT, ToolDockError

WINDOWS = sys.platform == "win32"
UNSAFE_IN_BATCH = set('&|<>^%"!\r\n')


def find_program(name: str, folder: Path) -> str:
    """Return the full path of a program.

    A plain name is searched in PATH only. Windows would also look in the project folder first,
    where a file could pretend to be a known program. A path such as .venv/Scripts/python is
    taken from the project folder.
    """
    if "/" in name or "\\" in name:
        places = [folder / name]
    else:
        places = [
            Path(place) / name
            for place in os.environ.get("PATH", "").split(os.pathsep)
            if place and os.path.isabs(place)
        ]
    endings = [""]
    if WINDOWS:
        known = os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").lower().split(";")
        endings = [""] if Path(name).suffix.lower() in known else known
    for place in places:
        for ending in endings:
            candidate = Path(f"{place}{ending}")
            if candidate.is_file() and (WINDOWS or os.access(candidate, os.X_OK)):
                return os.path.abspath(candidate)
    raise ToolDockError(
        INVALID_INPUT,
        f"Program not found: {name}. Shell commands such as dir, cd or && do not work here. "
        "Give one program and its arguments.",
    )


def check_environment(variables: dict[str, str]) -> None:
    """Accept only normal names, because a strange one could change what other variables mean."""
    for name, value in variables.items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or "\0" in value:
            raise ToolDockError(INVALID_INPUT, f"environment: Not a usable variable: {name[:50]}")


def check_batch_arguments(program: str, arguments: list[str]) -> None:
    """Windows passes .cmd files such as npm through a shell, where some characters are commands."""
    if program.lower().endswith((".cmd", ".bat")) and UNSAFE_IN_BATCH & set("".join(arguments)):
        raise ToolDockError(
            INVALID_INPUT,
            f'{Path(program).name} cannot safely receive these characters on Windows: & | < > ^ % " !',
        )
