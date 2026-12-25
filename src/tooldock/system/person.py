"""Tells whether a person is typing in a terminal window."""

import sys


def person_is_typing() -> bool:
    """Say whether input comes from a real terminal.

    isatty() is not enough on Windows, where closed input also counts as a terminal.
    """
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    if sys.platform != "win32":
        return True
    import ctypes
    import msvcrt

    mode = ctypes.c_ulong()
    handle = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdin.fileno()))
    return bool(ctypes.WinDLL("kernel32").GetConsoleMode(handle, ctypes.byref(mode)))
