"""Splits a converted document into titled sections."""

import re
from collections import Counter
from dataclasses import dataclass

from tooldock.documents.parts import Part
from tooldock.tokens import estimate_tokens

PLACES = {".pdf": "page", ".pptx": "slide", ".xlsx": "sheet"}
GUESSED_HEADINGS = "Headings were guessed from letter size."
NO_HEADINGS = "No headings were found, so sections are pages."
PART_LENGTH = 4000
MARKDOWN_HEADING = re.compile(r"^(#{1,6}) +(.+?)#*$")


@dataclass
class Section:
    """A titled piece of a document. first and last are page, slide or sheet numbers."""

    title: str
    level: int
    first: int
    last: int
    text: str
    pieces: list[tuple[int, str]]  # The same text by page, slide or sheet, without page marks.

    @property
    def tokens(self) -> int:
        return estimate_tokens(self.text)


@dataclass
class Start:
    """Where a section begins: a part number and a position in its text."""

    part: int
    offset: int
    title: str
    level: int
    marked: bool = False  # The heading text was found there, so it can be marked in Markdown.


def build_sections(
    ending: str, parts: list[Part], bookmarks: list
) -> tuple[list[Section], list[str]]:
    """Return the sections in reading order, and any warnings about how they were found."""
    readable = [part for part in parts if part.text]
    if not readable:
        return [], []
    if ending == ".pdf":
        return _pdf_sections(readable, bookmarks)
    if ending in (".xlsx", ".pptx"):
        return [
            _whole(
                part.title or f"{PLACES[ending].title()} {part.number}",
                part.number,
                part.text,
                f"[Slide {part.number}]\n" if ending == ".pptx" else "",
            )
            for part in readable
        ], []
    if ending == ".csv":
        return [_whole("Table", 1, readable[0].text)], []
    text = readable[0].text
    starts = _markdown_headings(text) if ending in (".docx", ".md") else []
    if starts:
        return _cut(readable, starts, None), []
    note = ["This document has no headings, so it is split by length."] if ending == ".docx" else []
    return _by_length(text), note


def _whole(title: str, part: int, text: str, mark: str = "") -> Section:
    return Section(title, 1, part, part, mark + text, [(part, text)])


def _markdown_headings(text: str) -> list[Start]:
    starts, position, in_code = [], 0, False
    for line in text.split("\n"):
        if line.startswith("```"):
            in_code = not in_code
        heading = None if in_code else MARKDOWN_HEADING.match(line)
        if heading:
            starts.append(Start(1, position, _clean_title(heading[2]), len(heading[1])))
        position += len(line) + 1
    return starts


def _by_length(text: str) -> list[Section]:
    pieces = split_text(text, PART_LENGTH)
    if len(pieces) == 1:
        return [_whole("Full text", 1, text)]
    return [
        _whole(f"Part {number}: {_first_words(piece)}", 1, piece)
        for number, piece in enumerate(pieces, 1)
    ]


# PDF


def _pdf_sections(parts: list[Part], bookmarks: list) -> tuple[list[Section], list[str]]:
    from_bookmarks = _place_bookmarks(parts, bookmarks)
    from_letters = _headings_by_size(parts)
    warnings = []
    starts = from_bookmarks
    too_few = len(from_bookmarks) < max(2, len(parts) / 20)
    if too_few and len(from_letters) > len(from_bookmarks):
        starts = from_letters
        warnings.append(GUESSED_HEADINGS)
    if not starts:
        starts = [
            Start(part.number, 0, f"Page {part.number}: {_first_words(part.text)}", 1)
            for part in parts
        ]
        warnings.append(NO_HEADINGS)
    return _cut(parts, starts, "Page"), warnings


def _place_bookmarks(parts: list[Part], bookmarks: list) -> list[Start]:
    texts = {part.number: part.text for part in parts}
    starts: list[Start] = []
    for title, level, page in bookmarks:
        if page in texts:
            offset = _find_line(texts[page], title, 0)
            starts.append(Start(page, max(offset, 0), title, level, offset >= 0))
    return starts


def _headings_by_size(parts: list[Part]) -> list[Start]:
    sizes: Counter = Counter()
    for part in parts:
        sizes.update(part.sizes)
    if not sizes:
        return []
    usual = sizes.most_common(1)[0][0]
    usual_bold = usual.endswith("b")
    usual_size = float(usual.rstrip("b"))
    seen = Counter((line[0], round(line[3], -1)) for part in parts for line in part.lines)
    found: list[tuple[Part, str, float]] = []
    for part in parts:
        previous = None
        for at, (text, size, bold, height) in enumerate(part.lines):
            repeated = seen[(text, round(height, -1))]
            if repeated >= 3 and repeated > len(parts) / 2:
                continue  # A running header, not a heading.
            large = size >= usual_size * 1.15
            strong = bold and not usual_bold and size >= usual_size * 0.95 and len(text) <= 80
            if not large and not (strong and not text.endswith((".", ",", ";"))):
                continue
            rank = size if large else 0.0
            if previous == (at - 1, rank) and large:
                part_found, earlier, _ = found[-1]
                found[-1] = (part_found, f"{earlier} {text}", rank)  # A heading on two lines.
            else:
                found.append((part, text, rank))
            previous = (at, rank)
    if len(found) > 6 * len(parts):
        return []  # Too many to be real headings.
    levels = {
        rank: at + 1 for at, rank in enumerate(sorted({item[2] for item in found}, reverse=True))
    }
    starts, used = [], {}
    for part, text, rank in found:
        offset = _find_line(part.text, text, used.get((part.number, text), 0))
        if offset >= 0:
            used[(part.number, text)] = offset + 1
            starts.append(Start(part.number, offset, text, min(levels[rank], 6), True))
    return starts


def _find_line(text: str, wanted: str, after: int) -> int:
    """Find a heading at the start of a line, ignoring differences in spacing."""
    pattern = r"\s*".join(re.escape(word) for word in wanted.split())
    number = r"(?:(?:\d+(?:\.\d+)*|[A-Z]|[IVX]+)[.)]?\s+)?"  # Such as 2, 2.1 or A.
    match = re.compile(rf"^{number}{pattern}", re.MULTILINE | re.IGNORECASE).search(text, after)
    return match.start() if match else -1


def _cut(parts: list[Part], starts: list[Start], marker: str | None) -> list[Section]:
    """Cut the document at each start. No text is lost or repeated."""
    order = {part.number: at for at, part in enumerate(parts)}
    starts = sorted(starts, key=lambda start: (order[start.part], start.offset))
    merged: list[Start] = []
    for start in starts:
        if merged and (merged[-1].part, merged[-1].offset) == (start.part, start.offset):
            if start.title != merged[-1].title:
                merged[-1].title = f"{merged[-1].title} / {start.title}"
        else:
            merged.append(start)
    first = parts[0]
    if (merged[0].part, merged[0].offset) != (first.number, 0):
        merged.insert(0, Start(first.number, 0, "Beginning", 1))
    sections = []
    for at, start in enumerate(merged):
        end = merged[at + 1] if at + 1 < len(merged) else None
        last_index = order[end.part] if end else len(parts) - 1
        pieces: list[tuple[int, str]] = []
        shown = []
        for part in parts[order[start.part] : last_index + 1]:
            begin = start.offset if part.number == start.part else 0
            stop = end.offset if end and part.number == end.part else len(part.text)
            piece = part.text[begin:stop].strip()
            if not piece:
                continue
            if start.marked and part.number == start.part:
                piece = "#" * min(start.level + 1, 6) + " " + piece
            pieces.append((part.number, piece))
            shown.append(f"[{marker} {part.number}]\n{piece}" if marker and begin == 0 else piece)
        if pieces:
            title = _clean_title(start.title)
            text = "\n\n".join(shown)
            sections.append(Section(title, start.level, pieces[0][0], pieces[-1][0], text, pieces))
    return sections


# Text helpers


def split_text(text: str, length: int) -> list[str]:
    """Split text near a length, preferring paragraph, line, sentence and word ends."""
    pieces = []
    while len(text) > length:
        cut = 0
        for separator in ("\n\n", "\n", ". ", " "):
            found = text.rfind(separator, length // 3, length)
            if found > 0:
                cut = found + len(separator)
                break
        cut = cut or length
        pieces.append(text[:cut])
        text = text[cut:]
    return [*pieces, text] if text else pieces


def _clean_title(title: str) -> str:
    title = " ".join(re.sub(r"[*_`]+", "", title).split())
    return title if len(title) <= 120 else title[:117] + "..."


def _first_words(text: str) -> str:
    words = " ".join(re.sub(r"[#*|_\-]+", " ", text[:200]).split())
    return words if len(words) <= 50 else words[:47].rsplit(" ", 1)[0] + "..."
