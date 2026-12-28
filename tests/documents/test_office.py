"""Word, Excel, PowerPoint, CSV and text files."""

import datetime
import io
import zipfile

import docx
import openpyxl
import pytest
from lxml import etree
from openpyxl.chart import BarChart
from openpyxl.comments import Comment
from pptx import Presentation

from tests.documents import samples
from tests.documents.test_pdf import data, open_file  # noqa: F401 - shared fixture
from tooldock.documents.sheets import show_value


def test_word_headings(open_file):  # noqa: F811
    call = open_file(
        "a.docx",
        samples.word(
            [
                ("text", "Before"),
                ("h1", "Scope"),
                ("text", "Build a site."),
                ("h2", "Extras"),
                ("text", "None."),
            ]
        ),
    )
    outline = data(call("document_outline"))
    assert [s["title"] for s in outline["sections"]] == ["Beginning", "Scope", "Extras"]
    read = data(call("document_read_section", section_id="s2", revision=outline["revision"]))
    assert read["text"] == "# Scope\n\nBuild a site."


def test_word_without_headings(open_file):  # noqa: F811
    paragraphs = [("text", f"Paragraph {n} talks about deliveries. " * 5) for n in range(60)]
    outline = data(open_file("a.docx", samples.word(paragraphs))("document_outline"))
    assert len(outline["sections"]) > 2 and "no headings" in outline["warnings"][0]


def test_word_comments_page_headers_and_pictures(open_file):  # noqa: F811
    document = docx.Document()
    heading = document.add_heading("Payment", 1)
    paragraph = document.add_paragraph("Pay within 30 days.")
    document.add_comment(heading.runs, "Check with the lawyer", author="Ann")
    document.add_comment(paragraph.runs, "Make it 14", author="Bo")
    document.add_heading("Law", 1)
    picture = io.BytesIO()
    samples.picture().save(picture, "PNG")
    document.add_picture(picture)
    document.sections[0].header.paragraphs[0].text = "Contract 7781"
    document.sections[0].footer.paragraphs[0].text = "Page 3 of 12"
    call = open_file("a.docx", samples._saved(document))
    outline = data(call("document_outline"))
    assert [section["title"] for section in outline["sections"]] == ["Payment", "Law"]
    assert outline["warnings"] == ["Not read: 1 picture. Text inside them is missing here."]
    text = data(call("document_read_section", section_id="s1", revision=outline["revision"]))
    assert text["text"] == (
        "# Payment\n\n[Comment by Ann: Check with the lawyer]\n\n"
        "Pay within 30 days. [Comment by Bo: Make it 14]"
    )
    assert data(call("document_search", query="7781"))["matches"]
    assert "Page footer" not in data(call("document_search", query="7781"))["matches"][0]["text"]


@pytest.mark.parametrize(
    ("value", "look", "shown"),
    [
        (0.25, "0%", "25%"),
        (0.256, "0%", "25.6%"),
        (0.07, "0.00%", "7.00%"),
        (0.00001, "0%", "0.001%"),
        (1234.5, '"$"#,##0.00', "$1,234.50"),
        (1234.5, '"$"#,##0', "$1,234.5"),
        (-1234.5, '_($* #,##0.00_);_($* (#,##0.00);_($* "-"??_)', "-$1,234.50"),
        (1250, "#,##0.00 [$€-407]", "1,250.00 €"),
        (99, "[$USD] 0", "USD 99"),
        (5, '0 "kg"', "5 kg"),
        (42, "00000", "00042"),
        (5, '0."00"', "5"),  # Once shown as 500.
        (7039.12, '0."00"', "7039.12"),
        (5, '"1"0', "5"),
        (5, '0" m2"', "5 m2"),
        (1, '"Y";"Y";"N"', "Y"),
        (-1, '"up";"down"', "down"),
        (0, '"Y";"Y";"N"', "N"),
        (0, '"up";"down"', "up"),
        (3, ";;;", "3"),  # Excel hides this, but the AI should know it.
        (1234567, "#,##0", "1234567"),
        (1500000, '0.0,,"M"', "1500000"),
        (12345678, "000-0000", "12345678"),
        (2.5, "General", "2.5"),
        (0.1 + 0.2, "General", "0.3"),
        (True, "General", "TRUE"),
        ("_x000a_Room_x000D__x000a_charge", "General", "Room charge"),
        (datetime.datetime(2026, 3, 4), "yyyy-mm-dd", "2026-03-04"),
        (datetime.datetime(2026, 3, 4), "mmm d, yyyy", "2026-03-04"),
        (datetime.datetime(2026, 3, 4, 14, 30), "d/m/yy h:mm", "2026-03-04 14:30"),
        (datetime.datetime(2026, 3, 4, 14, 29, 59, 999990), "h:mm", "2026-03-04 14:30"),
        (datetime.timedelta(hours=26, minutes=30), "[h]:mm", "26:30"),
        (datetime.time(9, 5), "h:mm", "09:05"),
    ],
)
def test_excel_values_look_like_in_excel(value, look, shown):
    assert show_value(value, look) == shown


def test_excel_comments_and_hidden_parts(open_file):  # noqa: F811
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Sales"
    for row in (["Item", "Share", "Cost"], ["Rent", 0.25, 7], ["Secret", 0.5, 8], ["End", 1, 9]):
        sheet.append(row)
    for row in range(2, 5):
        sheet.cell(row, 2).number_format = "0%"
    sheet["A2"].comment = Comment("Ann:\nStill open", "Ann")
    sheet["C6"].comment = Comment("Below the table", "")
    sheet.row_dimensions[3].hidden = True
    sheet.column_dimensions["C"].hidden = True
    sheet.add_chart(BarChart(), "F2")
    book.create_sheet("Old").sheet_state = "hidden"
    book["Old"]["A1"] = "x"
    call = open_file("a.xlsx", samples._saved(book))
    outline = data(call("document_outline"))
    assert [section["title"] for section in outline["sections"]] == ["Sales", "Old (hidden)"]
    assert outline["warnings"] == [
        "Sheet Sales: 1 row and 1 column hidden in Excel, marked [hidden].",
        "Not read: 1 chart.",
    ]
    text = data(call("document_read_section", section_id="s1", revision=outline["revision"]))
    assert text["text"].split("\n") == [
        "| Item | Share | [hidden] Cost |",
        "| --- | --- | --- |",
        "| Rent [Comment by Ann: Still open] | 25% | 7 |",
        "| [hidden] Secret | 50% | 8 |",
        "| End | 100% | 9 |",
        "|  |  | [Comment: Below the table] |",
    ]


def test_new_excel_talks_replace_the_old_notice(open_file):  # noqa: F811
    book = openpyxl.Workbook()
    book.active["A1"] = "Rent"
    book.active["A1"].comment = Comment("[Threaded comment] Your version of Excel ...", "tc=1")
    talk = (
        '<ThreadedComments xmlns="x"><threadedComment ref="A1" personId="{1}"><text>Why so high?'
        '</text></threadedComment><threadedComment ref="A1" personId="{2}"><text>New office'
        '</text></threadedComment><threadedComment ref="B9"><text>Far below</text>'
        "</threadedComment></ThreadedComments>"
    )
    people = (
        '<personList xmlns="x"><person displayName="Ann" id="{1}"/>'
        '<person displayName="Bo" id="{2}"/></personList>'
    )
    content = samples.add_files(
        samples._saved(book),
        {"xl/threadedComments/t1.xml": talk, "xl/persons/person.xml": people},
        {
            "xl/worksheets/_rels/sheet1.xml.rels": [
                ("threadedComment", "../threadedComments/t1.xml")
            ]
        },
    )
    text = data(open_file("a.xlsx", content)("document_search", query="Rent"))["matches"][0]["text"]
    assert "Rent [Comment by Ann: Why so high?] [Comment by Bo: New office]" in text
    assert "Threaded" not in text and "[Row 9] [Comment: Far below]" in text


def test_excel_values_gaps_and_missing_results(open_file):  # noqa: F811
    call = open_file(
        "a.xlsx",
        samples.excel(
            {
                "Sales": [
                    ["Item", "Total", "Note"],
                    ["Rent", 100, None],
                    ["a|b", 2.5, "x"],
                    ["Sum", "=B2+B3", None],
                ],
                "Empty": [],
            }
        ),
    )
    outline = data(call("document_outline"))
    assert "No saved result for 1 formula" in outline["warnings"][0]
    text = data(call("document_read_section", section_id="s1", revision=outline["revision"]))[
        "text"
    ]
    assert "| Rent | 100 |  |" in text and "| Sum | [not calculated] |  |" in text
    assert "NaN" not in text and "a\\|b" in text


def test_large_excel_sheet_is_limited_and_says_so(open_file):  # noqa: F811
    rows = [["Order", "Amount"]] + [[f"order-{n}", n] for n in range(20_000)]
    call = open_file("a.xlsx", samples.excel({"Orders": rows}))
    outline = data(call("document_outline"))
    assert "first 5,000 rows" in outline["warnings"][0]
    match = data(call("document_search", query="order-4321"))["matches"][0]
    assert match["text"].startswith("| Order | Amount |") and match["sheet"] == 1


def test_slides(open_file):  # noqa: F811
    call = open_file(
        "a.pptx", samples.slides([("Plan", "Start in May"), ("Budget", "Ten thousand")])
    )
    outline = data(call("document_outline"))
    assert [(s["title"], s["slide"]) for s in outline["sections"]] == [("Plan", 1), ("Budget", 2)]
    assert data(call("document_search", query="thousand"))["matches"][0]["slide"] == 2


def test_hidden_slides_comments_and_pictures(open_file):  # noqa: F811
    show = Presentation()
    for title in ("Plan", "Backup"):
        show.slides.add_slide(show.slide_layouts[1]).shapes.title.text = title
    show.slides[1]._element.set("show", "0")
    # PowerPoint lists the slides again when they are grouped in sections.
    section = etree.fromstring('<s:list xmlns:s="z"><s:sldId id="256"/></s:list>')
    show.part._element.append(section)
    picture = io.BytesIO()
    samples.picture().save(picture, "PNG")
    show.slides[0].shapes.add_picture(picture, 0, 0)
    old = '<cmLst xmlns="x"><cm authorId="0"><text>Too late?</text></cm></cmLst>'
    new = (
        '<cmLst xmlns="x" xmlns:a="y"><cm authorId="{A}"><replyLst><reply authorId="{B}"><txBody>'
        "<a:p><a:r><a:t>Yes, drop it</a:t></a:r></a:p></txBody></reply></replyLst><txBody><a:p>"
        "<a:r><a:t>Still needed?</a:t></a:r></a:p></txBody></cm></cmLst>"
    )
    diagram = '<m xmlns="x" xmlns:a="y"><pt><a:t>Design</a:t></pt><pt><a:t>Build</a:t></pt></m>'
    content = samples.add_files(
        samples._saved(show),
        {
            "ppt/comments/c1.xml": old,
            "ppt/comments/c2.xml": new,
            "ppt/diagrams/data1.xml": diagram,
            "ppt/commentAuthors.xml": '<l xmlns="x"><cmAuthor id="0" name="Ann"/></l>',
            "ppt/authors.xml": (
                '<l xmlns="x"><author id="{A}" name="Bo"/><author id="{B}" name="Cy"/></l>'
            ),
        },
        {
            "ppt/slides/_rels/slide1.xml.rels": [
                ("comments", "../comments/c1.xml"),
                ("diagramData", "../diagrams/data1.xml"),
            ],
            "ppt/slides/_rels/slide2.xml.rels": [("comments", "../comments/c2.xml")],
            "ppt/_rels/presentation.xml.rels": [
                ("commentAuthors", "commentAuthors.xml"),
                ("authors", "authors.xml"),
            ],
        },
    )
    call = open_file("a.pptx", content)
    outline = data(call("document_outline"))
    assert [section["title"] for section in outline["sections"]] == ["Plan", "Backup (hidden)"]
    assert outline["warnings"] == [
        "Not read: 1 picture (slide 1). Text inside them is missing here."
    ]
    first, second = (
        data(call("document_read_section", section_id=name, revision=outline["revision"]))["text"]
        for name in ("s1", "s2")
    )
    assert "[Diagram: Design; Build]" in first and "[Comment by Ann: Too late?]" in first
    assert "[Comment by Bo: Still needed?]" in second
    assert "[Comment by Cy: Yes, drop it]" in second


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_csv_encodings_and_separators(open_file, encoding):  # noqa: F811
    call = open_file("a.csv", "Name;City\nরহিম;Dhaka\nZoë;Zürich\n".encode(encoding))
    found = data(call("document_search", query="Zürich"))["matches"][0]["text"]
    assert "| Zoë | Zürich |" in found and "রহিম" in found


def test_old_windows_text(open_file):  # noqa: F811
    call = open_file("a.txt", "Prix: 10 € – café".encode("cp1252"))
    assert "10 € – café" in data(call("document_search", query="café"))["matches"][0]["text"]


@pytest.mark.parametrize("name", ["a.txt", "a.csv", "a.docx", "a.xlsx", "a.pptx"])
@pytest.mark.parametrize("content", [b"", b"\0\1\2\xff" * 50, b"PK\3\4broken"])
def test_strange_contents_never_crash(open_file, name, content):  # noqa: F811
    response = open_file(name, content)("document_outline")
    assert response["ok"] or response["error"]["code"] == "UNSUPPORTED_FORMAT"


def test_wrong_ending_and_old_office_format(open_file):  # noqa: F811
    wrong = open_file("a.docx", samples.excel({"A": [["x"]]}))("document_outline")
    assert "not a real .docx" in wrong["error"]["message"]
    old = open_file("b.xlsx", b"\xd0\xcf\x11\xe0" + b"\0" * 600)("document_outline")
    assert "password-protected or in an old" in old["error"]["message"]
    other = open_file("c.exe", b"x")("document_outline")
    assert ".pdf" in other["error"]["message"]


def test_file_that_expands_enormously(open_file):  # noqa: F811
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "x")
        with archive.open("word/document.xml", "w", force_zip64=True) as entry:
            for _ in range(600):
                entry.write(b"\0" * 1024 * 1024)
    error = open_file("a.docx", buffer.getvalue())("document_outline")["error"]
    assert error["code"] == "RESOURCE_LIMIT"
