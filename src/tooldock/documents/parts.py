"""The pieces of a converted document, and small helpers for their text."""

import re
import unicodedata
from dataclasses import dataclass, field

from tooldock.errors import UNSUPPORTED_FORMAT, ToolDockError

IMAGE_TAG = re.compile(r"!\[([^\]]*)\]\([^)]*\)")


@dataclass
class Part:
    """One page, slide, sheet or whole text."""

    number: int
    text: str
    title: str = ""
    state: str = "ok"  # ok, blank or unreadable
    warnings: list[str] = field(default_factory=list)
    # PDF only: large or bold lines as [text, size, bold, height on page], and characters per size.
    lines: list = field(default_factory=list)
    sizes: dict = field(default_factory=dict)


@dataclass
class Bookmarks:
    """The headings stored inside a PDF, as [title, level, page]."""

    items: list


@dataclass
class Total:
    """How many parts to expect, for progress messages."""

    count: int


def tidy(text: str) -> str:
    """Remove image data and wasted space."""
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = IMAGE_TAG.sub(lambda tag: f"[Image: {tag[1]}]" if tag[1].strip() else "[Image]", text)
    text = "\n".join(line.rstrip() for line in text.replace("\f", "\n").split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def as_ranges(numbers: list[int]) -> str:
    """Write 4, 5, 6 and 9 as '4-6, 9'."""
    ranges: list[list[int]] = []
    for number in sorted(numbers):
        if ranges and number == ranges[-1][1] + 1:
            ranges[-1][1] = number
        else:
            ranges.append([number, number])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in ranges)


def amounts(counts: dict[str, int]) -> str:
    """Write what was counted as '3 pictures and 1 chart'."""
    return " and ".join(
        f"{count} {name}{'s' if count > 1 else ''}" for name, count in counts.items() if count
    )


def decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1252", "latin-1"]
    for encoding in encodings:
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ToolDockError(UNSUPPORTED_FORMAT, "The text encoding could not be recognized.")
    if "\0" in text:
        raise ToolDockError(UNSUPPORTED_FORMAT, "The file is not plain text.")
    return text
