"""Reads Excel and CSV files as Markdown tables, with the values as Excel shows them.

MarkItDown shows empty cells and missing results alike as "NaN" and has no row limit, so ToolDock
writes these tables itself.
"""

import csv
import datetime
import io
import re
import unicodedata
import zipfile
from collections.abc import Iterator
from functools import lru_cache

from tooldock.documents.office import all_text, linked_files, read_xml
from tooldock.documents.parts import Part, Total, amounts, decode
from tooldock.errors import UNSUPPORTED_FORMAT, ToolDockError

MAX_TABLE_ROWS = 5000
MAX_TABLE_COLUMNS = 200
HIDDEN = "[hidden]"
ROW_OR_COLUMN = re.compile(rb"<(?:\w+:)?(row|col)\s([^>]*)>")
# The pieces of a number format, such as: [$€-407] #,##0.00 "per day";[Red]-0
FORMAT_PIECE = re.compile(
    r'"(?P<quoted>[^"]*)"|\\(?P<single>.)|(?P<space>[_*].)|\[\$(?P<money>[^\]-]*)[^\]]*\]'
    r"|(?P<bracket>\[[^\]]*\])|(?P<digits>[0#?][0#?,]*(?:\.[0#?]*)?,*)|(?P<other>.)"
)


def read_excel(data: bytes) -> Iterator[Part | Total]:
    import openpyxl

    saved = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    formulas = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=False)
    archive = zipfile.ZipFile(io.BytesIO(data))
    names = archive.namelist()
    missing = amounts(
        {
            "picture": sum(name.startswith("xl/media/") for name in names),
            "chart": sum(bool(re.match(r"xl/charts/chart\w*\.xml", name)) for name in names),
        }
    )
    warnings = [f"Not read: {missing}."] if missing else []
    yield Total(len(saved.worksheets))
    for number, sheet in enumerate(saved.worksheets, 1):
        part = _sheet(number, sheet, formulas[sheet.title], archive)
        part.warnings += warnings
        warnings = []
        yield part


def _sheet(number: int, sheet, formula_sheet, archive: zipfile.ZipFile) -> Part:
    for view in (sheet, formula_sheet):
        view.reset_dimensions()  # Some programs save wrong sizes.
    warnings = []
    comments: dict[tuple[int, int], str] = {}
    hidden_rows: set[int] = set()
    hidden_columns: set[int] = set()
    try:
        comments = _comments(archive, sheet._worksheet_path)
        with archive.open(sheet._worksheet_path) as file:
            hidden_rows, hidden_columns = _hidden(file)
    except Exception:  # noqa: BLE001 - an odd file must still show its cells
        warnings.append(f"Sheet {sheet.title}: comments and hidden rows could not be checked.")
    not_calculated = 0
    rows: list[list[str]] = []
    marked_rows = 0
    more = False
    pairs = zip(sheet.iter_rows(), formula_sheet.iter_rows(), strict=False)
    for at, (values, sources) in enumerate(pairs, 1):
        if at > MAX_TABLE_ROWS:
            more = True
            break
        row = []
        for value, source in zip(values, sources, strict=False):
            if value.value is None:
                empty = source.data_type != "f"
                not_calculated += not empty
                row.append("" if empty else "[not calculated]")
            else:
                row.append(show_value(value.value, value.number_format))
        if comments:
            _add_comments(row, at, comments)
        if at in hidden_rows and any(row):
            marked_rows += 1
            first = next(column for column, cell in enumerate(row) if cell)
            row[first] = f"{HIDDEN} {row[first]}"
        rows.append(row)
    if not more:  # Comments below the last filled row.
        for (at, column), text in sorted(comments.items()):
            rows.append([""] * min(column - 1, MAX_TABLE_COLUMNS - 1) + [f"[Row {at}] {text}"])
    marked_columns = 0
    for column in sorted(hidden_columns):
        filled = next((row for row in rows if len(row) >= column and row[column - 1]), None)
        if filled is not None:
            marked_columns += 1
            filled[column - 1] = f"{HIDDEN} {filled[column - 1]}"
    part = table_part(number, rows, more)
    part.title = sheet.title + ("" if sheet.sheet_state == "visible" else " (hidden)")
    part.warnings += warnings
    if not_calculated:
        part.warnings.append(
            f"Sheet {sheet.title}: No saved result for {amounts({'formula': not_calculated})}. "
            "Open and save the file in Excel to add them."
        )
    if marked_rows or marked_columns:
        hidden = amounts({"row": marked_rows, "column": marked_columns})
        part.warnings.append(f"Sheet {sheet.title}: {hidden} hidden in Excel, marked {HIDDEN}.")
    return part


def _add_comments(row: list[str], at: int, comments: dict[tuple[int, int], str]) -> None:
    for place in [place for place in comments if place[0] == at]:
        column = place[1]
        if column <= MAX_TABLE_COLUMNS:
            row.extend([""] * (column - len(row)))
            row[column - 1] = f"{row[column - 1]} {comments.pop(place)}".strip()


def _comments(archive: zipfile.ZipFile, path: str) -> dict[tuple[int, int], str]:
    """Return the comments of a sheet by row and column."""
    from openpyxl.utils.cell import coordinate_to_tuple

    found: dict[tuple[int, int], list[str]] = {}
    for file in linked_files(archive, path, "comments").values():
        root = read_xml(archive, file)
        authors = [author.text or "" for author in root.iter("{*}author")]
        for comment in root.iter("{*}comment"):
            author = authors[int(comment.get("authorId", 0))] if authors else ""
            text = all_text(comment).removeprefix(f"{author}:").strip()
            found[coordinate_to_tuple(comment.get("ref"))] = [_comment(author, text)]
    talks: dict[tuple[int, int], list[str]] = {}
    people: dict[str, str] = {}
    for file in linked_files(archive, path, "threadedComment").values():
        if not people:
            for name in archive.namelist():
                if name.startswith("xl/persons/") and name.endswith(".xml"):
                    for person in read_xml(archive, name):
                        people[person.get("id")] = person.get("displayName") or ""
        for comment in read_xml(archive, file).iter("{*}threadedComment"):
            text = _comment(people.get(comment.get("personId"), ""), all_text(comment))
            talks.setdefault(coordinate_to_tuple(comment.get("ref")), []).append(text)
    # Newer versions of Excel save each talk twice, once as an old comment with a notice.
    return {place: " ".join(texts) for place, texts in (found | talks).items()}


def _comment(author: str, text: str) -> str:
    text = text.replace("|", "\\|")
    return f"[Comment by {author}: {text}]" if author.strip() else f"[Comment: {text}]"


def _hidden(file) -> tuple[set[int], set[int]]:
    """Find hidden rows and columns. This reads the sheet in pieces, because it can be huge."""
    rows: set[int] = set()
    columns: set[int] = set()
    rest = b""
    while chunk := file.read(1024 * 1024):
        text = rest + chunk
        for tag in ROW_OR_COLUMN.finditer(text):
            facts = dict(re.findall(rb"([\w:]+)=[\"']([^\"']*)", tag[2]))
            is_hidden = facts.get(b"hidden") in (b"1", b"true")
            if tag[1] == b"row":
                number = int(facts.get(b"r", 0))
                if number > MAX_TABLE_ROWS:
                    return rows, columns
                if is_hidden:
                    rows.add(number)
            elif is_hidden:
                last = min(int(facts[b"max"]), MAX_TABLE_COLUMNS)
                columns.update(range(int(facts[b"min"]), last + 1))
        rest = text[text.rfind(b"<") :] if b"<" in text else b""
    return rows, columns


def read_csv(data: bytes) -> Part:
    text = decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:20_000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    csv.field_size_limit(10_000_000)
    rows: list[list[str]] = []
    try:
        for row in csv.reader(io.StringIO(text, newline=""), dialect):
            if len(rows) >= MAX_TABLE_ROWS:
                return table_part(1, rows, True)
            rows.append([show_value(value) for value in row])
    except csv.Error as error:
        raise ToolDockError(UNSUPPORTED_FORMAT, "The CSV file is damaged.") from error
    return table_part(1, rows, False)


def table_part(number: int, rows: list[list[str]], more: bool) -> Part:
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


# Values


def show_value(value, look: str = "General") -> str:
    """Write a cell as Excel shows it, but with clear dates and without hiding cents."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, datetime.datetime | datetime.date | datetime.time | datetime.timedelta):
        return _show_time(value, look)
    if isinstance(value, int | float):
        return _show_number(value, look)
    text = re.sub(r"_x000[9adAD]_", " ", str(value))  # How Excel files store a line break or tab.
    text = " ".join(unicodedata.normalize("NFC", text).split())
    return text.replace("|", "\\|")


def _show_time(value, look: str) -> str:
    if isinstance(value, datetime.timedelta):  # Such as 26:30 working hours.
        seconds = round(value.total_seconds())
        minutes, seconds = divmod(abs(seconds), 60)
        sign = "-" if value.total_seconds() < 0 else ""
        end = f":{seconds:02}" if seconds else ""
        return f"{sign}{minutes // 60}:{minutes % 60:02}{end}"
    if isinstance(value, datetime.datetime):
        # Excel counts time in parts of a day, which leaves tiny errors.
        value += datetime.timedelta(microseconds=500_000)
        value = value.replace(microsecond=0)
        shows_time = re.search("[hs]", re.sub(r'"[^"]*"|\\.|\[\$[^\]]*\]', "", look.lower()))
        if value.time() == datetime.time() and not shows_time:
            return value.date().isoformat()
        return value.isoformat(" ").removesuffix(":00") if value.second == 0 else str(value)
    if isinstance(value, datetime.time):
        return value.isoformat("minutes" if value.second == 0 else "seconds")
    return value.isoformat()


def _show_number(value: float, look: str) -> str:
    words = _words_only(look)
    if words:
        # The parts are for positive, negative and zero. Without the last, zero uses the first.
        return (
            words[1]
            if value < 0 and len(words) > 1
            else words[-1 if value == 0 and len(words) == 3 else 0]
        )
    shape = _number_shape(look)
    if shape is None:
        return f"{value:.15g}" if isinstance(value, float) else str(value)
    before, after, places, digits, thousands, percent = shape
    size = round(abs(value) * (100 if percent else 1), 12)
    # Excel may round to whole dollars. The AI gets the cents too, so its sums are right.
    shown = max(places, 2)
    text = f"{size:,.{shown}f}"
    if size and not text.strip("0.,"):
        text = f"{size:.3g}"
    else:
        while shown > places and text.endswith("0"):
            text, shown = text[:-1], shown - 1
        text = text.removesuffix(".")
        if not thousands:
            text = text.replace(",", "")
            whole, dot, rest = text.partition(".")
            text = whole.zfill(digits) + dot + rest
    sign = "-" if value < 0 else ""
    return f"{sign}{before}{text}{after}".replace("|", "\\|")


@lru_cache(maxsize=1000)
def _words_only(look: str) -> list[str]:
    """Return the words of a format such as "Yes";"Yes";"No", which shows no number at all."""
    if not re.fullmatch(r'"[^"]+"(;"[^"]+"){1,2}', look):
        return []
    return re.findall(r'"([^"]+)"', look)


@lru_cache(maxsize=1000)
def _number_shape(look: str) -> tuple[str, str, int, int, bool, bool] | None:
    """Read a number format. None means that the plain number is clear enough."""
    around = ["", ""]  # The text before and after the number.
    digits = ""
    percent = False
    for piece in FORMAT_PIECE.finditer(look):
        text = piece["quoted"] or piece["single"] or piece["money"] or ""
        other = piece["other"] or ""
        if other == ";":  # What follows is for negative numbers.
            break
        if piece["digits"]:
            if digits:
                return None  # Such as 000-0000 or a fraction.
            digits = piece["digits"]
        elif other.isalpha() or re.match(r"[/@]|\[[<>=]", other or piece["bracket"] or ""):
            return None
        percent = percent or other == "%"
        around[bool(digits)] += text + other
    before, after = around[0].lstrip(), around[1].rstrip()
    whole, _, places = digits.partition(".")
    if not digits or digits.endswith(","):  # A comma at the end means thousands or millions.
        return None
    # Digits next to the number, as in 0."00", would look like a part of it.
    if re.match(r"[\d.,]", after) or re.search(r"[\d.,]$", before):
        return None
    if not before and not after and whole.count("0") < 2:
        return None
    return before, after, len(places), whole.count("0"), "," in whole, percent
