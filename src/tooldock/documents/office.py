"""Reads Word and PowerPoint files.

MarkItDown reads the main text. It leaves out comments, page headers, diagrams and hidden slides
without saying so, so ToolDock adds those here and says what is still missing.
"""

import io
import posixpath
import re
import zipfile
from collections.abc import Iterator

from tooldock.documents.parts import IMAGE_TAG, Part, Total, amounts, as_ranges, tidy

SLIDE_MARK = re.compile(r"<!-- Slide number: (\d+) -->\n?")
# These mark an added note until MarkItDown is done. No real document uses them.
NOTE_START, NOTE_END = "\ue000", "\ue001"
NOTE = re.compile(f" ?{NOTE_START}([^{NOTE_END}]*){NOTE_END}")
ONLY_PAGE_NUMBERS = re.compile(r"[\W\d_]*(page|slide)?[\W\d_]*(of)?[\W\d_]*", re.IGNORECASE)
EXTRAS_FAILED = "Comments, page headers and hidden parts of this file could not be checked."


def read_word(data: bytes) -> Part:
    warnings: list[str] = []
    ending: list[str] = []
    charts = 0
    try:
        data, ending, charts = _add_word_notes(data)
    except Exception:  # noqa: BLE001 - an odd file must still show its main text
        warnings.append(EXTRAS_FAILED)
    raw = _main_text(data, ".docx")
    # A comment on a heading goes below it, so that the heading stays short.
    raw = re.sub(rf"^#.*{NOTE_START}.*$", _notes_below, raw, flags=re.MULTILINE)
    missing = amounts({"picture": len(IMAGE_TAG.findall(raw)), "chart": charts})
    if missing:
        warnings.append(f"Not read: {missing}. Text inside them is missing here.")
    raw = NOTE.sub(r" [\1] ", raw)
    raw = re.sub(r"(?<=\]) (?=[.,;:!?)\s])", "", raw)
    text = tidy("\n\n".join([raw, *ending]))
    return Part(1, text, warnings=warnings)


def read_slides(data: bytes) -> Iterator[Part | Total]:
    pieces = SLIDE_MARK.split(_main_text(data, ".pptx"))
    warnings: list[str] = []
    extras: list[tuple[bool, list[str]]] = []
    try:
        extras = _slide_extras(data)
    except Exception:  # noqa: BLE001 - an odd file must still show its main text
        warnings.append(EXTRAS_FAILED)
    slides = [(int(number), text) for number, text in zip(pieces[1::2], pieces[2::2], strict=True)]
    pictures = {number: len(IMAGE_TAG.findall(text)) for number, text in slides}
    with_pictures = [number for number, count in pictures.items() if count]
    if with_pictures:
        warnings.append(
            f"Not read: {amounts({'picture': sum(pictures.values())})} "
            f"(slide{'s' if len(with_pictures) > 1 else ''} {as_ranges(with_pictures)}). Text inside them is missing here."
        )
    yield Total(len(slides))
    for number, raw in slides:
        hidden, notes = extras[number - 1] if number <= len(extras) else (False, [])
        text = tidy("\n\n".join([raw, *notes]))
        heading = re.search(r"^# (.+)", text, re.MULTILINE)  # A picture can come before it.
        title = heading[1] if heading else ""
        if hidden:
            title = f"{title or f'Slide {number}'} (hidden)"
        state = "ok" if text.replace("[Image]", "").strip() else "unreadable" if text else "blank"
        yield Part(number, text, title=title, state=state, warnings=warnings)
        warnings = []


def _main_text(data: bytes, ending: str) -> str:
    from markitdown import MarkItDown, StreamInfo

    converter = MarkItDown(enable_plugins=False)
    return converter.convert_stream(
        io.BytesIO(data), stream_info=StreamInfo(extension=ending)
    ).markdown


def _notes_below(line: re.Match) -> str:
    notes = [f"[{note[1]}]" for note in NOTE.finditer(line[0])]
    return "\n\n".join([NOTE.sub("", line[0]), *notes])


def _add_word_notes(data: bytes) -> tuple[bytes, list[str], int]:
    """Put comments and diagram texts where they belong. Also return page headers and charts."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        path = next(iter(linked_files(archive, "", "officeDocument").values()))
        root = read_xml(archive, path)
        notes = []
        comments = {}
        for file in linked_files(archive, path, "comments").values():
            for comment in read_xml(archive, file).iter("{*}comment"):
                comments[_attribute(comment, "id")] = _comment(
                    _attribute(comment, "author"), all_text(comment)
                )
        for mark in list(root.iter("{*}commentReference")):
            notes.append((mark, comments.get(_attribute(mark, "id"), "")))
        diagrams = linked_files(archive, path, "diagramData")
        for diagram in list(root.iter("{*}relIds")):
            drawing = next(diagram.iterancestors("{*}drawing"), None)
            file = diagrams.get(_attribute(diagram, "dm"))
            if drawing is not None and file:
                notes.append((drawing, _diagram(archive, file)))
        for place, text in notes:
            if text:
                run_text = place.makeelement(re.sub("}.*", "}t", root.tag))
                run_text.text = f"{NOTE_START}{text}{NOTE_END}"
                place.addnext(run_text)
        charts = sum(
            1 for _ in root.iter("{http://schemas.openxmlformats.org/drawingml/2006/chart}chart")
        )
        ending = []
        for kind in ("header", "footer"):
            for file in linked_files(archive, path, kind).values():
                text = all_text(read_xml(archive, file))
                if not ONLY_PAGE_NUMBERS.fullmatch(text):
                    ending.append(f"[Page {kind}: {text}]")
        if any(text for _, text in notes):
            data = _replace_file(archive, path, root)
    return data, list(dict.fromkeys(ending)), charts


def _slide_extras(data: bytes) -> list[tuple[bool, list[str]]]:
    """Return for each slide if it is hidden, and its comments and diagram texts."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        path = next(iter(linked_files(archive, "", "officeDocument").values()))
        authors = {}
        for kind in ("commentAuthors", "authors"):  # Older and newer versions of PowerPoint.
            for file in linked_files(archive, path, kind).values():
                for author in read_xml(archive, file):
                    authors[author.get("id")] = author.get("name")
        files = linked_files(archive, path, "slide")
        extras = []
        for slide in read_xml(archive, path).iterfind("{*}sldIdLst/{*}sldId"):
            file = files[_attribute(slide, "id", linked=True)]
            notes = [
                _diagram(archive, diagram)
                for diagram in linked_files(archive, file, "diagramData").values()
            ]
            for comments in linked_files(archive, file, "comments").values():
                for comment in read_xml(archive, comments).iter("{*}cm", "{*}reply"):
                    text = " ".join(
                        all_text(part) for part in comment.iterchildren("{*}text", "{*}txBody")
                    )
                    notes.append(_comment(authors.get(comment.get("authorId")), text))
            hidden = read_xml(archive, file).get("show") in ("0", "false")
            extras.append((hidden, [f"[{note}]" for note in notes if note]))
        return extras


def _comment(author: str | None, text: str) -> str:
    if not text:
        return ""
    return f"Comment by {author}: {text}" if author else f"Comment: {text}"


def _diagram(archive: zipfile.ZipFile, file: str) -> str:
    items = [all_text(item) for item in read_xml(archive, file).iter("{*}pt")]
    return "Diagram: " + "; ".join(item for item in items if item) if any(items) else ""


# Office files are ZIP archives of XML files that link to each other.


def linked_files(archive: zipfile.ZipFile, path: str, kind: str) -> dict[str, str]:
    """Return the files of one kind that an XML file links to, by link ID."""
    folder, name = posixpath.split(path)
    links = posixpath.join(folder, "_rels", f"{name}.rels")
    if links not in archive.namelist():
        return {}
    found = {}
    for link in read_xml(archive, links):
        if link.get("Type", "").endswith(f"/{kind}") and link.get("TargetMode") != "External":
            target = posixpath.normpath(posixpath.join("/", folder, link.get("Target", "")))
            if target[1:] in archive.namelist():
                found[link.get("Id")] = target[1:]
    return found


def read_xml(archive: zipfile.ZipFile, path: str):
    from lxml import etree

    safe = etree.XMLParser(resolve_entities=False, no_network=True, remove_comments=True)
    return etree.fromstring(archive.read(path), safe)


def all_text(element) -> str:
    """Return the text of an element on one line."""
    pieces = []
    for part in element.iter("{*}t", "{*}text", "{*}p", "{*}tab", "{*}br"):
        name = part.tag.rsplit("}", 1)[-1]
        pieces.append((part.text or "") if name in ("t", "text") else " ")
    return " ".join("".join(pieces).split())


def _attribute(element, name: str, linked: bool = False) -> str | None:
    """Find an attribute by its plain name. A link ID and an own ID can have the same name."""
    for key, value in element.attrib.items():
        if key.rsplit("}", 1)[-1] == name and (not linked or "relationships" in key):
            return value
    return None


def _replace_file(archive: zipfile.ZipFile, path: str, root) -> bytes:
    from lxml import etree

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as copy:
        for entry in archive.infolist():
            changed = entry.filename == path
            copy.writestr(entry, etree.tostring(root) if changed else archive.read(entry))
    return buffer.getvalue()
