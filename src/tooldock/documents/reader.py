"""What an AI can do with a document: see its outline, search it, read a section or export it."""

import re
from collections import Counter
from pathlib import Path

from tooldock.documents.index import Document, ManyDocuments
from tooldock.documents.outline import GUESSED_HEADINGS, NO_HEADINGS, PLACES
from tooldock.documents.parts import as_ranges
from tooldock.documents.search import find_excerpts
from tooldock.errors import FILE_UNAVAILABLE, INVALID_INPUT, STALE_SOURCE, ToolDockError
from tooldock.storage.cache import DocumentCache
from tooldock.tokens import cut_to_tokens, estimate_tokens

SHORT_REVISION = 12
SHOWN_WARNINGS = 5
MOST_MATCHES = 50
MATCHES_FOR_EACH_FILE = 2  # In a search over many documents.
NAMES_TOKENS = 60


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
        found, note = find_excerpts(self.cache, {document.id: ""}, query)
        if note:
            data["note"] = note
        matches: list[dict] = []
        used = estimate_tokens(str(data))
        for row in self.cache.excerpts(found[after : after + MOST_MATCHES + 1]):
            match = self._match(document, row)
            used += estimate_tokens(str(match))
            if matches and used > max_tokens or len(matches) == MOST_MATCHES:
                data["next"] = after + len(matches)
                break
            matches.append(match)
        data["matches"] = matches
        return data

    def search_many(self, many: ManyDocuments, query: str, after: int, max_tokens: int) -> dict:
        """Return the best excerpts of all documents, and the names of others that match."""
        paths: dict[int, list[str]] = {}
        for path, document in many.ready.items():  # Two equal files are one document.
            paths.setdefault(document.id, []).append(path)
        names = {number: " ".join(same) for number, same in paths.items()}
        found, note = find_excerpts(self.cache, names, query)
        data: dict = {"documents_searched": len(many.ready)}
        if many.waiting:
            data["not_ready"] = many.waiting
            data["message"] = (
                "Some documents are still being prepared. Search again to include them."
            )
        if note:
            data["note"] = f"{note} Search the best file alone to find more in it."
        self._add_unread(data, many)
        counts = Counter(number for _, number in found)
        # One long document must not hide the others, so its other matches come at the end.
        shown: Counter = Counter()
        chosen, later = [], []
        for ids in found:
            shown[ids[1]] += 1
            (chosen if shown[ids[1]] <= MATCHES_FOR_EACH_FILE else later).append(ids)
        chosen += later
        files: dict[int, dict] = {}
        used = estimate_tokens(str(data))
        # Leave room for the names of the other files.
        limit = max_tokens if note else max_tokens * 7 // 8
        rows = self.cache.excerpts(chosen[after : after + MOST_MATCHES + 1])
        for matches, row in enumerate(rows):
            number = row["document_id"]
            document = many.ready[paths[number][0]]
            match = self._match(document, row)
            file = files.get(number)
            if file is None:
                file = {"path": paths[number][0], "revision": document.revision[:SHORT_REVISION]}
                _add_names(file, "same_file", paths[number][1:], NAMES_TOKENS)
                if counts[number] > MATCHES_FOR_EACH_FILE and not note:
                    file["all_matches"] = counts[number]
                used += estimate_tokens(str(file))
                file["matches"] = []
            used += estimate_tokens(str(match))
            if matches and used > limit or matches == MOST_MATCHES:
                data["next"] = after + matches
                break
            files[number] = file
            file["matches"].append(match)
        data["files"] = list(files.values())
        if not note and not after:  # With only some of the words, almost every file would match.
            others = [paths[number][0] for number in counts if number not in files]
            _add_names(data, "also_in", others, max(max_tokens // 8, 50))
        return data

    def _add_unread(self, data: dict, many: ManyDocuments) -> None:
        """Name everything that this search could not see."""
        failed = [f"{path}: {message}" for path, message in many.failed.items()]
        _add_names(data, "not_searched", failed, NAMES_TOKENS)
        partly = [
            path
            for path, document in many.ready.items()
            if document.info["unreadable"]
            or set(document.info["warnings"]) - {GUESSED_HEADINGS, NO_HEADINGS}
        ]
        _add_names(data, "partly_unreadable", partly, NAMES_TOKENS)

    def _match(self, document: Document, row: dict) -> dict:
        match = {"section_id": f"s{row['section']}", "heading": row["title"]}
        match |= self._place(document, row["part"], row["part"])
        match["text"] = row["text"]
        return match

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
        warnings = document.info["warnings"]
        if warnings:
            data["warnings"] = warnings[:SHOWN_WARNINGS]
            if len(warnings) > SHOWN_WARNINGS:
                data["warnings"].append(f"And {len(warnings) - SHOWN_WARNINGS} more like these.")
        return data

    def _place(self, document: Document, first: int, last: int) -> dict:
        place = PLACES.get(document.ending)
        if place is None:
            return {}
        return {place: first} if first == last else {f"{place}s": f"{first}-{last}"}


def _add_names(data: dict, key: str, names: list[str], max_tokens: int) -> None:
    """Add the names that fit, and say how many more there are."""
    if not names:
        return
    used = 0
    for at, name in enumerate(names):
        used += estimate_tokens(name) + 1
        if used > max_tokens and at:
            data[key] = [*names[:at], f"and {len(names) - at} more"]
            return
    data[key] = names


def _export_problem() -> ToolDockError:
    return ToolDockError(
        FILE_UNAVAILABLE,
        "The export could not be saved. The disk may be full or the export folder missing.",
        retryable=True,
    )
