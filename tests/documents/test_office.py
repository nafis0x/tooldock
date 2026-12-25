"""Word, Excel, PowerPoint, CSV and text files."""

import io
import zipfile

import pytest

from tests.documents import samples
from tests.documents.test_pdf import data, open_file  # noqa: F401 - shared fixture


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
    assert "1 formulas have no saved result" in outline["warnings"][0]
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
