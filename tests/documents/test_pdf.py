"""PDF text keeps its page numbers, headings and tables."""

import pytest
from fpdf import FPDF

from tests.documents.samples import pdf, picture
from tooldock.documents.letters import has_wrong_letters, repair_letters

BODY = ("text", "This agreement describes the work, the price and the delivery dates. " * 8)


@pytest.fixture
def open_file(client, docs):
    """Save bytes as a file and return a function that calls tools on it."""

    def save(name: str, data: bytes):
        (docs / name).write_bytes(data)
        workspace = client.allow(docs)
        return lambda tool, **more: client.call(tool, workspace_id=workspace, path=name, **more)

    return save


def data(response: dict) -> dict:
    assert response["ok"], response
    return response["data"]


def test_headings_pages_and_table(open_file):
    call = open_file(
        "a.pdf",
        pdf(
            [
                [("h1", "Scope"), BODY, ("h2", "Out of scope"), BODY],
                [
                    ("h1", "Payment"),
                    BODY,
                    ("table", [("Year", "Amount"), ("2024", "100"), ("2025", "130")]),
                ],
                [BODY, ("h1", "Support"), BODY],
            ]
        ),
    )
    outline = data(call("document_outline"))
    assert [(s["title"], s.get("level", 1)) for s in outline["sections"]] == [
        ("Scope", 1),
        ("Out of scope", 2),
        ("Payment", 1),
        ("Support", 1),
    ]
    assert outline["sections"][2]["pages"] == "2-3" and outline["page_count"] == 3
    found = data(call("document_search", query="2025 amount"))["matches"][0]
    assert found["page"] == 2 and "| 2025 | 130" in found["text"]
    read = data(call("document_read_section", section_id="s3", revision=outline["revision"]))
    assert read["text"].startswith("[Page 2]\n## Payment") and "[Page 3]" in read["text"]


def test_table_without_borders_keeps_rows_together(open_file):
    from fpdf import FPDF

    document = FPDF()
    document.add_page()
    document.set_font("helvetica", "", 11)
    for label, value in (
        ("Rent", "1,200"),
        ("Salaries", "8,400"),
        ("Travel", "310"),
        ("Total", "9,910"),
    ):
        document.cell(100, 9, label)
        document.cell(40, 9, value, new_x="LMARGIN", new_y="NEXT")
    call = open_file("a.pdf", bytes(document.output()))
    text = data(call("document_search", query="Salaries"))["matches"][0]["text"]
    assert "Salaries 8,400" in text.replace("|", " ").replace("  ", " ")


def test_two_columns_are_read_in_order(open_file):
    from fpdf import FPDF

    document = FPDF()
    document.add_page()
    document.set_font("helvetica", "", 10)
    for x, side in ((10, "left"), (110, "right")):
        for n in range(20):
            document.set_xy(x, 20 + n * 4.2)
            document.cell(85, 4.2, f"{side} column sentence number {n} goes on")
    call = open_file("a.pdf", bytes(document.output()))
    revision = data(call("document_outline"))["revision"]
    text = data(call("document_read_section", section_id="s1", revision=revision))["text"]
    assert text.index("left column sentence number 19") < text.index(
        "right column sentence number 0"
    )


def test_bookmarks_are_preferred(open_file):
    pages = [[("h1", f"Chapter {n}"), BODY, ("h2", f"Detail {n}"), BODY] for n in (1, 2, 3)]
    outline = data(open_file("a.pdf", pdf(pages, bookmarks=True))("document_outline"))
    assert len(outline["sections"]) == 6 and "warnings" not in outline


def test_same_heading_on_several_pages(open_file):
    pages = [[BODY, ("h1", "Summary"), ("text", f"Finding number {n} " * 30)] for n in range(1, 7)]
    call = open_file("a.pdf", pdf(pages))
    outline = data(call("document_outline"))
    summaries = [s for s in outline["sections"] if s["title"] == "Summary"]
    assert len(summaries) == 6 or "No headings were found" in str(outline["warnings"])
    assert data(call("document_search", query='"Finding number 4"'))["matches"][0]["page"] == 4


def test_running_header_is_not_a_heading(open_file):
    pages = [[("h1", f"Topic {n}"), BODY] for n in range(1, 6)]
    outline = data(open_file("a.pdf", pdf(pages, header="ACME ANNUAL REPORT"))("document_outline"))
    titles = [s["title"] for s in outline["sections"]]
    assert "ACME ANNUAL REPORT" not in titles and "Topic 3" in titles


def test_no_headings_falls_back_to_pages(open_file):
    outline = data(open_file("a.pdf", pdf([[BODY], [BODY]]))("document_outline"))
    assert [s["page"] for s in outline["sections"]] == [1, 2]
    assert "sections are pages" in outline["warnings"][0]


def test_scanned_pages_are_reported(open_file):
    call = open_file("a.pdf", pdf([[("h1", "One"), BODY], [("image", "")], [], [("image", "")]]))
    outline = data(call("document_outline"))
    assert outline["unreadable_pages"] == "2, 4"
    result = data(call("document_search", query="nowhere"))
    assert result["matches"] == [] and result["unreadable_pages"] == "2, 4"


def test_fully_scanned_document(open_file):
    outline = data(open_file("a.pdf", pdf([[("image", "")], [("image", "")]]))("document_outline"))
    assert outline["unreadable_pages"] == "1-2" and outline["sections"] == []


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (pdf([[BODY]], password="x"), "password-protected"),
        (pdf([[BODY]])[:400], "damaged"),
        (b"MZ this is a program", "not a real PDF"),
        (b"", "not a real PDF"),
    ],
)
def test_unreadable_files_say_why(open_file, content, reason):
    error = open_file("a.pdf", content)("document_outline")["error"]
    assert error["code"] == "UNSUPPORTED_FORMAT" and reason in error["message"]


def test_blank_page(open_file):
    outline = data(open_file("a.pdf", pdf([[]]))("document_outline"))
    assert outline["sections"] == [] and "unreadable_pages" not in outline


def test_drawn_page_is_unreadable_but_invisible_marks_are_blank(open_file):
    from fpdf import FPDF

    document = FPDF()
    for color in (0, 255):
        document.add_page()
        document.set_fill_color(color)
        document.rect(20, 20, 60, 60, style="F")
    outline = data(open_file("a.pdf", bytes(document.output()))("document_outline"))
    assert outline["unreadable_pages"] == "1"


def test_table_with_merged_heading_and_decoration(open_file):
    from fpdf import FPDF

    document = FPDF()
    document.add_page()
    document.set_font("helvetica", "", 11)
    document.cell(120, 8, "Costs by year", border=1, new_x="LMARGIN", new_y="NEXT")
    for row in (("Item", "2024", "2025"), ("Rent", "100", "130"), ("Power", "20", "25")):
        for at, cell in enumerate(row):
            last = at == 2
            document.cell(
                40,
                8,
                cell,
                border=1,
                new_x="LMARGIN" if last else "RIGHT",
                new_y="NEXT" if last else "TOP",
            )
    document.ln(10)
    top = document.get_y()
    document.cell(
        150,
        8,
        "Decorative lines must never cut these important words apart",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    for x in (10, 33, 57, 81, 160):
        document.line(x, top, x, top + 16)
    for y in (top, top + 8, top + 16):
        document.line(10, y, 160, y)
    call = open_file("a.pdf", bytes(document.output()))
    revision = data(call("document_outline"))["revision"]
    text = data(call("document_read_section", section_id="s1", revision=revision))["text"]
    assert "| Rent | 100 | 130 |" in text and "| Costs by year |  |  |" in text
    assert "Decorative lines must never cut these important words apart" in text


def test_text_cannot_fake_a_page_number(open_file):
    call = open_file(
        "a.pdf", pdf([[BODY, ("text", "[Page 99]"), ("text", "zebra clause")], [BODY]])
    )
    assert data(call("document_search", query="zebra"))["matches"][0]["page"] == 1


def test_no_text_is_lost_between_sections(open_file):
    pages = [
        [
            ("h1", f"Part {n}"),
            ("text", f"alpha{n} beta{n}"),
            ("h2", "Detail"),
            ("text", f"gamma{n}"),
        ]
        for n in range(1, 9)
    ]
    call = open_file("a.pdf", pdf(pages))
    outline = data(call("document_outline"))
    text = "".join(
        data(call("document_read_section", section_id=s["id"], revision=outline["revision"]))[
            "text"
        ]
        for s in outline["sections"]
    )
    for n in range(1, 9):
        assert all(text.count(word) == 1 for word in (f"alpha{n}", f"beta{n}", f"gamma{n}"))


def test_pictures_next_to_text_are_reported_but_logos_are_not(open_file):
    document = FPDF()
    document.set_font("helvetica", size=12)
    for number in range(1, 7):
        document.add_page()
        document.image(picture(), x=0, y=0, w=document.w, h=60)  # The same banner on each page.
        document.set_y(70)
        document.multi_cell(0, 6, f"Page {number} explains the plan in detail. " * 5)
        if number in (2, 5):
            document.image(picture(), x=20 + number, y=150, w=100, h=80)
    outline = data(open_file("a.pdf", bytes(document.output()))("document_outline"))
    assert outline["warnings"][-1] == (
        "Not read: pictures on pages 2, 5. Text inside them is missing here."
    )


def test_a_scan_with_recognized_text_misses_nothing(open_file):
    document = FPDF()
    document.add_page()
    document.image(picture(), x=0, y=0, w=document.w, h=document.h)
    document.set_font("helvetica", size=12)
    document.multi_cell(0, 6, "The text of this scan was recognized. " * 20)
    outline = data(open_file("a.pdf", bytes(document.output()))("document_outline"))
    assert not any("Not read" in warning for warning in outline["warnings"])


@pytest.mark.parametrize(
    ("stored", "correct"),
    [
        ("িসিকউিরিট", "সিকিউরিটি"),
        ("ǯযভােব করেত হেব", "ǯযভাবে করতে হবে"),
        ("বাঁচােনা যায়", "বাঁচানো যায়"),
        ("िहन्दी िलिप", "हिन्दी लिपि"),
        # Correct text and other languages stay as they are.
        ("সিকিউরিটি কি জরুরি?", "সিকিউরিটি কি জরুরি?"),
        ("हिन्दी लिपि में", "हिन्दी लिपि में"),
        ("Security, sécurité, ǯ", "Security, sécurité, ǯ"),
    ],
)
def test_bangla_and_hindi_signs_are_put_behind_their_letter(stored, correct):
    assert repair_letters(stored) == correct


def test_missing_joined_letters_are_reported():
    assert has_wrong_letters("ওয়াডǮেɔস সিকিউরিটি ǯসফ ইɉটলশন ফাইল পারমিসন")
    assert not has_wrong_letters("ওয়ার্ডপ্রেস সিকিউরিটি সেফ ইন্সটলেশন ফাইল পারমিশন")
