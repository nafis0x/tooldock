"""What an AI can do with a document: see its outline, search it, read a section or export it."""

import re
from pathlib import Path

from tooldock.documents.index import Document
from tooldock.documents.outline import PLACES
from tooldock.documents.search import find_excerpts
from tooldock.errors import FILE_UNAVAILABLE, INVALID_INPUT, STALE_SOURCE, ToolDockError
from tooldock.storage.cache import DocumentCache
from tooldock.tokens import cut_to_tokens, estimate_tokens

SHORT_REVISION = 12


class DocumentReader:
    def __init__(self, cache: DocumentCache):
        self.cache = cache

    def outline(self, document: Document, after: int, max_tokens: int) -> dict:
        """List the sections with their pages and sizes."""
        data = self._about(document)
        data["total_tokens"] = document.info["tokens"]
        sections = self.cache.sections(document.id)
        items: list[dict] = []
        used = estimate_tokens(str(data))
        for section in sections[after:]:
            item = {"id": f"s{section['number']}", "title": section["title"]}
            if section["level"] > 1:
                item["level"] = section["level"]
            item |= self._place(document, section["first"], section["last"])
            item["tokens"] = section["tokens"]
            used += estimate_tokens(str(item))
            if items and used > max_tokens:
                data["next"] = after + len(items)
                break
            items.append(item)
        data["sections"] = items
        return data

    def search(self, document: Document, query: str, after: int, max_tokens: int) -> dict:
        """Return the best excerpts that fit in the limit."""
        data = self._about(document)
        rows, note = find_excerpts(self.cache, document.id, query, after, 51)
        if note:
            data["note"] = note
        matches: list[dict] = []
        used = estimate_tokens(str(data))
        for row in rows:
            match = {"section_id": f"s{row['section']}", "heading": row["title"]}
            match |= self._place(document, row["part"], row["part"])
            match["text"] = row["text"]
            used += estimate_tokens(str(match))
            if matches and used > max_tokens or len(matches) == 50:
                data["next"] = after + len(matches)
                break
            matches.append(match)
        data["matches"] = matches
        return data

    def read_section(
        self, document: Document, section_id: str, revision: str, after: int, max_tokens: int
    ) -> dict:
        """Return one section, or the next part of a long one."""
        if not document.revision.startswith(revision) or len(revision) < SHORT_REVISION:
            raise ToolDockError(
                STALE_SOURCE,
                "The document changed since that outline or search. Get the outline again.",
                retryable=True,
            )
        number = re.fullmatch(r"s(\d{1,9})", section_id)
        section = self.cache.section(document.id, int(number[1])) if number else None
        if section is None:
            raise ToolDockError(
                INVALID_INPUT, "section_id: No such section. Use an ID from the outline."
            )
        text = section["text"][after:]
        cut = cut_to_tokens(text, max_tokens)
        if cut < len(text):
            line_end = text.rfind("\n", cut // 2, cut)
            cut = line_end + 1 if line_end > 0 else cut
        data = self._about(document)
        data["heading"] = section["title"]
        data |= self._place(document, section["first"], section["last"])
        data["text"] = text[:cut]
        if cut < len(text):
            data["next"] = after + cut
        return data

    def export(self, document: Document, source_name: str, folder: Path) -> dict:
        """Save the whole document as a new Markdown file."""
        text = self.cache.full_text(document.id) + "\n"
        stem = Path(source_name).stem
        for number in range(1, 1000):
            name = f"{stem}.md" if number == 1 else f"{stem} ({number}).md"
            path = folder / name
            try:
                folder.mkdir(parents=True, exist_ok=True)
                file = path.open("x", encoding="utf-8", newline="\n")
            except FileExistsError:
                continue
            except OSError as error:
                raise _export_problem() from error
            try:
                with file:
                    file.write(text)
            except OSError as error:
                path.unlink(missing_ok=True)
                raise _export_problem() from error
            data = self._about(document)
            data["file"] = name
            data["message"] = (
                "Saved in the ToolDock export folder. The user can find it with: tooldock status"
            )
            return data
        raise ToolDockError(FILE_UNAVAILABLE, "There are too many exports with this name.")

    def _about(self, document: Document) -> dict:
        """Facts that come with every answer."""
        data: dict = {"revision": document.revision[:SHORT_REVISION]}
        place = PLACES.get(document.ending)
        if place:
            data[f"{place}_count"] = document.info["parts"]
        if document.info["unreadable"]:
            data[f"unreadable_{place}s"] = as_ranges(document.info["unreadable"])
            data["unreadable_note"] = (
                "These are scans or images. ToolDock cannot read or search them."
            )
        if document.info["warnings"]:
            data["warnings"] = document.info["warnings"][:5]
        return data

    def _place(self, document: Document, first: int, last: int) -> dict:
        place = PLACES.get(document.ending)
        if place is None:
            return {}
        return {place: first} if first == last else {f"{place}s": f"{first}-{last}"}


def as_ranges(numbers: list[int]) -> str:
    """Write 4, 5, 6 and 9 as '4-6, 9'."""
    ranges: list[list[int]] = []
    for number in sorted(numbers):
        if ranges and number == ranges[-1][1] + 1:
            ranges[-1][1] = number
        else:
            ranges.append([number, number])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in ranges)


def _export_problem() -> ToolDockError:
    return ToolDockError(
        FILE_UNAVAILABLE,
        "The export could not be saved. The disk may be full or the export folder missing.",
        retryable=True,
    )
