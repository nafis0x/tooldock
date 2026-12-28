"""Turns each kind of document into Markdown parts: pages, slides, sheets or whole texts.

This code runs in a separate helper process. See worker.py.
"""

import io
import re
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Iterator
from itertools import pairwise

from tooldock.documents.letters import has_wrong_letters, repair_letters
from tooldock.documents.office import read_slides, read_word
from tooldock.documents.parts import Bookmarks, Part, Total, as_ranges, decode, tidy
from tooldock.documents.sheets import read_csv, read_excel, show_value, table_part
from tooldock.documents.tables import find_grids
from tooldock.errors import RESOURCE_LIMIT, UNSUPPORTED_FORMAT, ToolDockError

MAX_PAGES = 2000
PICTURE_SHARE = 0.08  # Pictures below this part of a page are most likely decoration.
Picture = tuple[tuple[int, int, int, int], float]
MAX_UNPACKED_BYTES = 500 * 1024 * 1024
OFFICE_FOLDERS = {".docx": "word/", ".xlsx": "xl/", ".pptx": "ppt/"}
# PDFium marks a dash at the end of a line with one of these characters.
LINE_END_DASH = re.compile("[\u00ad\u0002\ufffe](\r?\n)?")
LINE_END_NUMBER_DASH = re.compile("(?<=\\d)[\u0002\ufffe](\r?\n)?(?=\\d)")


def convert(data: bytes, ending: str) -> Iterator[Part | Bookmarks | Total]:
    """Convert a document one part at a time."""
    if ending in OFFICE_FOLDERS:
        _check_office_file(data, ending)
    if ending == ".pdf":
        yield from _pdf(data)
    elif ending == ".docx":
        yield read_word(data)
    elif ending == ".pptx":
        yield from read_slides(data)
    elif ending == ".xlsx":
        yield from read_excel(data)
    elif ending == ".csv":
        yield read_csv(data)
    elif ending in (".txt", ".md"):
        yield Part(1, tidy(decode(data)))
    else:
        raise ToolDockError(
            UNSUPPORTED_FORMAT, f"ToolDock cannot read {ending or 'this kind of'} file."
        )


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
    pictures: list[list[Picture]] = []
    part = None
    for index in range(len(document)):
        if part is not None:
            yield part
        part, found = _pdf_page(document, index)
        pictures.append([] if part.state != "ok" or _is_scan(part, found) else found)
    if part is not None:
        with_pictures = _pages_with_pictures(pictures)
        if with_pictures:
            part.warnings.append(
                f"Not read: pictures on page{'s' if len(with_pictures) > 1 else ''} "
                f"{as_ranges(with_pictures)}. "
                "Text inside them is missing here."
            )
        yield part


def _pictures(page) -> list[Picture]:
    """Return the place and the share of the page of each picture."""
    from pypdfium2 import raw

    width, height = page.get_size()
    found = []
    for item in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=3):
        left, bottom, right, top = item.get_bounds()
        left, bottom, right, top = max(left, 0), max(bottom, 0), min(right, width), min(top, height)
        if right > left and top > bottom:
            place = (round(left), round(bottom), round(right), round(top))
            found.append((place, (right - left) * (top - bottom) / (width * height)))
    return found


def _is_scan(part: Part, pictures: list[Picture]) -> bool:
    """A scan with recognized text shows the same words as a picture, so nothing is missing."""
    return len(part.text) > 300 and any(share > 0.85 for _, share in pictures)


def _pages_with_pictures(pictures: list[list[Picture]]) -> list[int]:
    """Leave out small pictures, and logos and backgrounds that are the same on many pages."""
    often = Counter(place for page in pictures for place, _ in set(page))
    many = max(2, len(pictures) * 0.2)
    return [
        number
        for number, page in enumerate(pictures, 1)
        if sum(share for place, share in page if often[place] <= many) > PICTURE_SHARE
    ]


def _bookmarks(document) -> list:
    items = []
    for bookmark in document.get_toc(max_depth=6):
        destination = bookmark.get_dest()
        page = destination.get_index() if destination else None
        title = " ".join(bookmark.get_title().split())
        if title and page is not None and 0 <= page < len(document):
            items.append([title, bookmark.level + 1, page + 1])
    return items


def _pdf_page(document, index: int) -> tuple[Part, list[Picture]]:
    """Read one page. PDFium keeps the spaces and keeps table rows on one line."""
    page = document[index]
    part = Part(index + 1, "")
    text_page = page.get_textpage()
    part.text = _pdf_text(text_page.get_text_range())
    part.text = _with_tables(page, text_page, part.text)
    pictures = _pictures(page)
    _judge_page(part, page, sum(share for _, share in pictures))
    if part.state == "ok":
        part.lines, part.sizes = _notable_lines(text_page)
    text_page.close()
    page.close()
    return part, pictures


def _pdf_text(text: str) -> str:
    """Join words that were split at the end of a line. Number ranges keep their dash."""
    text = LINE_END_NUMBER_DASH.sub("-", text)
    return repair_letters(tidy(LINE_END_DASH.sub("", text)))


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
                    show_value(text_in(c[0] + inside, c[1] + inside, c[2] - inside, c[3] - inside))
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
        pieces += [text_in(0, grid.rows[0], width, position), table_part(1, rows, False).text]
        position = grid.rows[-1]
    pieces.append(text_in(0, 0, width, position))
    text = tidy("\n\n".join(piece for piece in pieces if piece))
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


def _judge_page(part: Part, page, covered: float) -> None:
    """Decide whether the text on a page can be trusted. Pictures cover a part of it."""
    length = len(part.text)
    if length < 50:
        has_objects = next(iter(page.get_objects(max_depth=3)), None) is not None
        if covered > 0.4 or (not length and has_objects and _shows_something(page)):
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
    if has_wrong_letters(part.text):
        part.warnings.append(
            "This PDF stores some letters wrongly, so words are misspelled here and a search can "
            "miss them. If a search finds nothing, the word can still be there."
        )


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
