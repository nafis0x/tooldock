"""Saves the output of a command as clean lines, and reads parts of it back."""

import locale
import re
from collections import deque
from pathlib import Path

from tooldock.terminal.redact import Redactor
from tooldock.tokens import cut_to_tokens, estimate_tokens

LOG_NAME = "output.log"
MAX_LINE_BYTES = 64 * 1024
MAX_LINE_LENGTH = 2000
START_CHARACTERS = 5_000_000  # Keep this much from the start and as much from the end.
COLORS = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")
UNSEEN = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
PROBLEM = re.compile(
    r"\b(?:error|fatal|exception|panic|traceback|failed|failure)\b|\w+(?:Error|Exception)\b",
    re.IGNORECASE,
)
NO_PROBLEM = re.compile(r"\b(?:0|no) (?:errors?|failed|failures?)\b", re.IGNORECASE)


class LogWriter:
    """Receives raw output in pieces of any size. Only whole, cleaned lines are saved."""

    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        self._file = (folder / LOG_NAME).open("w", encoding="utf-8", newline="\n")
        self._redactor = Redactor()
        self._pending = b""
        self._skipping = False
        self._written = 0
        self._end: deque[str] = deque()
        self._end_size = 0
        self._left_out = 0
        self.tokens = 0

    def write(self, data: bytes) -> None:
        *lines, rest = (self._pending + data).split(b"\n")
        for line in lines:
            if self._skipping:
                self._skipping = False  # This was the end of a line that was too long.
            else:
                self._line(line)
        self._pending = b"" if self._skipping else rest
        if len(self._pending) > MAX_LINE_BYTES:
            self._line(self._pending)
            self._pending = b""
            self._skipping = True
        self._file.flush()

    def close(self) -> None:
        if self._pending:
            self._line(self._pending)
        if self._left_out:
            self._file.write(f"[{self._left_out} lines in the middle were not saved]\n")
        self._file.writelines(self._end)
        self._file.close()

    def _line(self, raw: bytes) -> None:
        text = _decode(raw).rstrip("\r")
        text = text.rsplit("\r", 1)[-1]  # A progress bar redraws one line. Keep its last state.
        text = UNSEEN.sub("\ufffd", COLORS.sub("", text))
        text = self._redactor.clean(text).rstrip()
        if len(text) > MAX_LINE_LENGTH:
            text = text[:MAX_LINE_LENGTH] + " [line cut]"
        self.tokens += estimate_tokens(text) + 1
        line = text + "\n"
        if self._written < START_CHARACTERS and not self._end:
            self._file.write(line)
            self._written += len(line)
            return
        self._end.append(line)
        self._end_size += len(line)
        while self._end_size > START_CHARACTERS:
            self._end_size -= len(self._end.popleft())
            self._left_out += 1


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode(locale.getpreferredencoding(False), "replace")


def read_lines(folder: Path) -> list[str]:
    try:
        return (folder / LOG_NAME).read_text(encoding="utf-8").split("\n")[:-1]
    except FileNotFoundError:
        return []


def last_lines(lines: list[str], max_tokens: int) -> str:
    """Return the end of a log, which usually says how it went."""
    kept: list[str] = []
    used = 0
    for line in reversed(lines):
        used += estimate_tokens(line) + 1
        if used > max_tokens and kept:
            break
        kept.append(line)
    text = "\n".join(reversed(kept)).strip("\n")
    return text[: cut_to_tokens(text, max_tokens)]


def problem_lines(lines: list[str], limit: int = 10) -> list[dict]:
    """Return the first lines that look like errors, with their line numbers."""
    found = []
    for number, line in enumerate(lines, 1):
        if PROBLEM.search(line) and not NO_PROBLEM.search(line):
            found.append({"line": number, "text": line.strip()[:300]})
            if len(found) == limit:
                break
    return found


def excerpt(
    lines: list[str], start: int, max_tokens: int, *, numbered: bool = True
) -> tuple[str, int | None]:
    """Return the lines that fit, and the line to continue from."""
    shown: list[str] = []
    used = 0
    for number in range(start, len(lines) + 1):
        text = f"{number}: {lines[number - 1]}" if numbered else lines[number - 1]
        used += estimate_tokens(text) + 1
        if used > max_tokens and shown:
            return "\n".join(shown), number
        shown.append(text)
    return "\n".join(shown), None
