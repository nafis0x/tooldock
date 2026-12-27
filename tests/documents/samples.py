"""Builds small documents with known contents."""

import io
import zipfile

import docx
import openpyxl
from fpdf import FPDF
from pptx import Presentation


def pdf(pages: list, *, bookmarks: bool = False, password: str = "", header: str = "") -> bytes:
    """Each page is a list of (style, text): h1, h2, bold, text, image, table or right column."""
    document = FPDF()
    document.set_auto_page_break(True, 15)
    if password:
        document.set_encryption(owner_password="owner", user_password=password)
    for page in pages:
        document.add_page()
        if header:
            document.set_font("helvetica", "B", 18)
            document.cell(0, 10, header, new_x="LMARGIN", new_y="NEXT")
        for style, value in page:
            if style == "table":
                document.set_font("helvetica", "", 11)
                with document.table() as table:
                    for cells in value:
                        row = table.row()
                        for cell in cells:
                            row.cell(cell)
                continue
            if style == "image":
                document.image(picture(), x=0, y=0, w=document.w, h=document.h)
                continue
            if style in ("h1", "h2") and bookmarks:
                document.start_section(value, level=int(style[1]) - 1)
            size = {"h1": 20, "h2": 15}.get(style, 11)
            document.set_font("helvetica", "" if style == "text" else "B", size)
            document.multi_cell(0, size / 2 + 1, value, new_x="LMARGIN", new_y="NEXT")
    return bytes(document.output())


def picture():
    from PIL import Image

    return Image.new("RGB", (60, 80), (200, 180, 160))


def word(items: list[tuple[str, str]]) -> bytes:
    document = docx.Document()
    for style, text in items:
        if style.startswith("h"):
            document.add_heading(text, int(style[1]))
        else:
            document.add_paragraph(text)
    return _saved(document)


def excel(sheets: dict[str, list[list]]) -> bytes:
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
    return _saved(book)


def slides(items: list[tuple[str, str]]) -> bytes:
    show = Presentation()
    for title, body in items:
        slide = show.slides.add_slide(show.slide_layouts[1])
        slide.shapes.title.text = title
        slide.placeholders[1].text = body
    return _saved(show)


def add_files(data: bytes, files: dict[str, str], links: dict[str, list[tuple[str, str]]]) -> bytes:
    """Put more XML files in an Office file, and link to them as (kind, target)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(buffer, "w") as new:
        for entry in old.infolist():
            text = old.read(entry)
            if entry.filename in links:
                added = "".join(
                    f'<Relationship Id="added{at}" Target="{target}" Type="http://x/{kind}"/>'
                    for at, (kind, target) in enumerate(links[entry.filename])
                )
                text = text.replace(b"</Relationships>", added.encode() + b"</Relationships>")
            new.writestr(entry, text)
        for name, text in files.items():
            new.writestr(name, text)
    return buffer.getvalue()


def _saved(document) -> bytes:
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
