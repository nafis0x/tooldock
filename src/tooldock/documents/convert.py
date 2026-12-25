"""Turns each kind of document into Markdown parts: pages, slides, sheets or whole texts.

This code runs in a separate helper process. See worker.py.
"""

import csv
import io
import re
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import pairwise

from tooldock.documents.tables import find_grids
from tooldock.errors import RESOURCE_LIMIT, UNSUPPORTED_FORMAT, ToolDockError

MAX_PAGES = 2000
MAX_TABLE_ROWS = 5000
MAX_TABLE_COLUMNS = 200
MAX_UNPACKED_BYTES = 500 * 1024 * 1024
OFFICE_FOLDERS = {".docx": "word/", ".xlsx": "xl/", ".pptx": "ppt/"}
IMAGE_TAG = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
# PDFium marks a dash at the end of a line with one of these characters.
LINE_END_DASH = re.compile("[\u00ad\u0002\ufffe](\r?\n)?")
LINE_END_NUMBER_DASH = re.compile("(?<=\\d)[\u0002\ufffe](\r?\n)?(?=\\d)")
SLIDE_MARK = re.compile(r"<!-- Slide number: (\d+) -->\n?")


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


def convert(data: bytes, ending: str) -> Iterator[Part | Bookmarks | Total]:
    """Convert a document one part at a time."""
    if ending in OFFICE_FOLDERS:
        _check_office_file(data, ending)
    if ending == ".pdf":
        yield from _pdf(data)
    elif ending == ".docx":
        yield Part(
            1, _tidy(_markitdown().convert_stream(io.BytesIO(data), **_kind(ending)).markdown)
        )
    elif ending == ".pptx":
        yield from _pptx(data)
    elif ending == ".xlsx":
        yield from _xlsx(data)
    elif ending == ".csv":
        yield _csv(data)
    elif ending in (".txt", ".md"):
        yield Part(1, _tidy(_decode(data)))
    else:
        raise ToolDockError(
            UNSUPPORTED_FORMAT, f"ToolDock cannot read {ending or 'this kind of'} file."
        )


def _markitdown():
    from markitdown import MarkItDown

    return MarkItDown(enable_plugins=False)


def _kind(ending: str) -> dict:
    from markitdown import StreamInfo

    return {"stream_info": StreamInfo(extension=ending)}


def _tidy(text: str) -> str:
    """Remove image data and wasted space."""
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = IMAGE_TAG.sub(lambda tag: f"[Image: {tag[1]}]" if tag[1].strip() else "[Image]", text)
    text = "\n".join(line.rstrip() for line in text.replace("\f", "\n").split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _check_office_file(data: bytes, ending: str) -> None:
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise ToolDockError(
            UNSUPPORTED_FORMAT, "The file is password-protected or in an old Office format."
        )
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
    except zipfile.BadZipFile as error:
        raise ToolDockError(
            UNSUPPORTED_FORMAT, "The file is damaged or not an Office file."
        ) from error
    if len(entries) > 10_000 or sum(entry.file_size for entry in entries) > MAX_UNPACKED_BYTES:
        raise ToolDockError(RESOURCE_LIMIT, "The file expands to more than ToolDock can read.")
    if not any(entry.filename.startswith(OFFICE_FOLDERS[ending]) for entry in entries):
        raise ToolDockError(UNSUPPORTED_FORMAT, f"The contents are not a real {ending} file.")


# PDF


def _pdf(data: bytes) -> Iterator[Part | Bookmarks | Total]:
    import pypdfium2 as pdfium

    if b"%PDF-" not in data[:1024]:
        raise ToolDockError(UNSUPPORTED_FORMAT, "The contents are not a real PDF.")
    try:
        document = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as error:
        reason = "password-protected" if "password" in str(error).lower() else "damaged"
        raise ToolDockError(UNSUPPORTED_FORMAT, f"The PDF is {reason}.") from error
    if len(document) > MAX_PAGES:
        raise ToolDockError(RESOURCE_LIMIT, f"The PDF has more than {MAX_PAGES} pages.")
    yield Total(len(document))
    yield Bookmarks(_bookmarks(document))
    for index in range(len(document)):
        yield _pdf_page(document, index)


def _bookmarks(document) -> list:
    items = []
    for bookmark in document.get_toc(max_depth=6):
        destination = bookmark.get_dest()
        page = destination.get_index() if destination else None
        title = " ".join(bookmark.get_title().split())
        if title and page is not None and 0 <= page < len(document):
            items.append([title, bookmark.level + 1, page + 1])
    return items


def _pdf_page(document, index: int) -> Part:
    """Read one page. PDFium keeps the spaces and keeps table rows on one line."""
    page = document[index]
    part = Part(index + 1, "")
    text_page = page.get_textpage()
    part.text = _pdf_text(text_page.get_text_range())
    part.text = _with_tables(page, text_page, part.text)
    _judge_page(part, page)
    if part.state == "ok":
        part.lines, part.sizes = _notable_lines(text_page)
    text_page.close()
    page.close()
    return part


def _pdf_text(text: str) -> str:
    """Join words that were split at the end of a line. Number ranges keep their dash."""
    text = LINE_END_NUMBER_DASH.sub("-", text)
    return _tidy(LINE_END_DASH.sub("", text))


def _with_tables(page, text_page, plain: str) -> str:
    """Show bordered tables as Markdown, with the other text above and below them."""
    width, height = page.get_size()
    inside = 1  # Stay off the border, so text from the next cell is not included.

    def text_in(left: float, bottom: float, right: float, top: float) -> str:
        if top - bottom < 2 or right - left < 2:
            return ""
        return _pdf_text(text_page.get_text_bounded(left, bottom, right, top))

    tables = []
    for grid in find_grids(page):
        rows = []
        for at in range(len(grid.rows) - 1):
            cells = grid.cells(at)
            rows.append(
                [
                    _cell(text_in(c[0] + inside, c[1] + inside, c[2] - inside, c[3] - inside))
                    if c
                    else ""
                    for c in cells
                ]
            )
        area = text_in(grid.columns[0], grid.rows[-1], grid.columns[-1], grid.rows[0])
        if _is_real_table(rows) and _keeps_words(rows, area):
            tables.append((grid, _without_empty_columns(rows)))
    if not tables or any(a[0].rows[-1] < b[0].rows[0] - 1 for a, b in pairwise(tables)):
        return plain  # No table, or tables side by side. The plain text is safer.
    pieces, position = [], height
    for grid, rows in tables:
        pieces += [text_in(0, grid.rows[0], width, position), _table_part(1, rows, False).text]
        position = grid.rows[-1]
    pieces.append(text_in(0, 0, width, position))
    text = _tidy("\n\n".join(piece for piece in pieces if piece))
    # Losing words would be worse than an untidy table.
    return text if _letters(text) >= _letters(plain) * 0.98 else plain


def _keeps_words(rows: list[list[str]], area: str) -> bool:
    """Reject lines that cut through words, because those are decoration and not cell borders."""
    in_cells = Counter(word for row in rows for cell in row for word in re.findall(r"\w+", cell))
    on_page = Counter(re.findall(r"\w+", area))
    return (on_page - in_cells).total() <= on_page.total() * 0.02


def _without_empty_columns(rows: list[list[str]]) -> list[list[str]]:
    used = [at for at in range(len(rows[0])) if any(row[at] for row in rows)]
    return [[row[at] for at in used] for row in rows]


def _letters(text: str) -> int:
    return sum(character.isalnum() for character in text)


def _is_real_table(rows: list[list[str]]) -> bool:
    """Reject charts and boxes that only look like tables."""
    cells = [cell for row in rows for cell in row]
    columns = max(len(row) for row in rows)
    return len(rows) >= 2 and columns >= 2 and sum(map(bool, cells)) >= len(cells) / 2


def _judge_page(part: Part, page) -> None:
    """Decide whether the text on a page can be trusted."""
    from pypdfium2 import raw

    length = len(part.text)
    if length < 50:
        width, height = page.get_size()
        objects = list(page.get_objects(max_depth=3))
        covered = 0.0
        for item in objects:
            if item.type == raw.FPDF_PAGEOBJ_IMAGE:
                left, bottom, right, top = item.get_bounds()
                covered = max(covered, (right - left) * (top - bottom) / (width * height))
        if covered > 0.4 or (not length and objects and _shows_something(page)):
            part.state = "unreadable"
        elif not length:
            part.state = "blank"
        return
    broken = sum(
        1
        for character in part.text
        if character == "\ufffd" or unicodedata.category(character) == "Co"
    ) + sum(len(match) for match in re.findall(r"\(cid:\d+\)", part.text))
    if broken > length * 0.3:
        part.state = "unreadable"
    elif broken > length * 0.02:
        part.warnings.append("Some characters could not be read because of the PDF's fonts.")


def _shows_something(page) -> bool:
    """Draw a tiny picture of the page to tell a blank page from one made of shapes."""
    picture = page.render(scale=0.25, grayscale=True)
    pixels = bytes(picture.buffer)
    return min(pixels) < 250


def _notable_lines(text_page) -> tuple[list, dict]:
    """Collect short lines with their letter size, which later reveals the headings."""
    import ctypes

    from pypdfium2 import raw

    lines: list = []
    sizes: dict[str, int] = {}
    current: list[int] = []

    def measure(at: int) -> tuple[float, bool, float, bool]:
        matrix = raw.FS_MATRIX()
        raw.FPDFText_GetMatrix(text_page, at, matrix)
        scale = (matrix.b**2 + matrix.d**2) ** 0.5 or 1.0
        left, top = ctypes.c_double(), ctypes.c_double()
        raw.FPDFText_GetCharOrigin(text_page, at, left, top)
        name = ctypes.create_string_buffer(128)
        raw.FPDFText_GetFontInfo(text_page, at, name, 128, None)
        bold = raw.FPDFText_GetFontWeight(text_page, at) >= 600 or b"bold" in name.value.lower()
        return (
            round(raw.FPDFText_GetFontSize(text_page, at) * scale, 1),
            bold,
            round(top.value),
            abs(matrix.b) > abs(matrix.a),
        )

    def finish() -> None:
        visible = [at for at in current if not chr(characters[at]).isspace()]
        if visible:
            size, bold, height, sideways = measure(visible[0])
            bold = bold and measure(visible[-1])[1]
            key = f"{size}{'b' if bold else ''}"
            sizes[key] = sizes.get(key, 0) + len(visible)
            text = " ".join(_pdf_text("".join(chr(characters[at]) for at in current)).split())
            if len(text) <= 120 and not sideways and any(character.isalpha() for character in text):
                lines.append([unicodedata.normalize("NFC", text), size, bold, height])
        current.clear()

    count = text_page.count_chars()
    characters = [raw.FPDFText_GetUnicode(text_page, at) for at in range(count)]
    for at, code in enumerate(characters):
        if code in (10, 13):
            finish()
        elif code and not 0xD800 <= code <= 0xDFFF:
            current.append(at)
    finish()
    return lines, sizes


# PowerPoint


def _pptx(data: bytes) -> Iterator[Part | Total]:
    text = _markitdown().convert_stream(io.BytesIO(data), **_kind(".pptx")).markdown
    pieces = SLIDE_MARK.split(text)
    yield Total(len(pieces) // 2)
    for number, slide in zip(pieces[1::2], pieces[2::2], strict=True):
        tidy = _tidy(slide)
        heading = re.match(r"# (.+)", tidy)
        state = "ok" if tidy.replace("[Image]", "").strip() else "unreadable" if tidy else "blank"
        yield Part(int(number), tidy, title=heading[1] if heading else "", state=state)


# Excel and CSV. MarkItDown shows empty cells and missing results alike as "NaN" and has no row
# limit, so ToolDock writes these tables itself.


def _xlsx(data: bytes) -> Iterator[Part | Total]:
    import openpyxl

    saved = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    formulas = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=False)
    yield Total(len(saved.worksheets))
    for number, sheet in enumerate(saved.worksheets, 1):
        formula_sheet = formulas[sheet.title]
        for view in (sheet, formula_sheet):
            view.reset_dimensions()  # Some programs save wrong sizes.
        missing = 0
        rows: list[list[str]] = []
        more = False
        pairs = zip(sheet.iter_rows(), formula_sheet.iter_rows(), strict=False)
        for at, (values, sources) in enumerate(pairs):
            if at >= MAX_TABLE_ROWS:
                more = True
                break
            row = []
            for value, source in zip(values, sources, strict=False):
                if value.value is None and source.data_type == "f":
                    missing += 1
                    row.append("[not calculated]")
                else:
                    row.append(_cell(value.value))
            rows.append(row)
        part = _table_part(number, rows, more)
        part.title = sheet.title + ("" if sheet.sheet_state == "visible" else " (hidden)")
        if missing:
            part.warnings.append(
                f"Sheet {sheet.title}: {missing} formulas have no saved result. "
                "Open and save the file in Excel to add them."
            )
        yield part


def _csv(data: bytes) -> Part:
    text = _decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:20_000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    csv.field_size_limit(10_000_000)
    rows: list[list[str]] = []
    try:
        for row in csv.reader(io.StringIO(text, newline=""), dialect):
            if len(rows) >= MAX_TABLE_ROWS:
                return _table_part(1, rows, True)
            rows.append([_cell(value) for value in row])
    except csv.Error as error:
        raise ToolDockError(UNSUPPORTED_FORMAT, "The CSV file is damaged.") from error
    return _table_part(1, rows, False)


def _cell(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return (
            value.isoformat(" ")
            if hasattr(value, "hour") and hasattr(value, "year")
            else value.isoformat()
        )
    text = f"{value:.15g}" if isinstance(value, float) else str(value)
    return " ".join(unicodedata.normalize("NFC", text).split()).replace("|", "\\|")


def _table_part(number: int, rows: list[list[str]], more: bool) -> Part:
    """Write a Markdown table without the empty rows and columns around it."""
    part = Part(number, "")
    if more:
        part.warnings.append(
            f"Only the first {MAX_TABLE_ROWS:,} rows of a table are included. Do not total them."
        )
    rows = [row for row in rows if any(row)]
    width = max((max(at for at, cell in enumerate(row) if cell) + 1 for row in rows), default=0)
    if width > MAX_TABLE_COLUMNS:
        width = MAX_TABLE_COLUMNS
        part.warnings.append(f"Only the first {MAX_TABLE_COLUMNS} columns of a table are included.")
    if not rows:
        part.state = "blank"
        return part
    lines = ["| " + " | ".join((row + [""] * width)[:width]) + " |" for row in rows]
    lines.insert(1, "|" + " --- |" * width)
    part.text = "\n".join(lines)
    return part


def _decode(data: bytes) -> str:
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
