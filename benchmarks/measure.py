"""Measures how much an AI has to read with and without ToolDock. No AI is used.

Run it yourself, from the project folder:

    uv run python benchmarks/measure.py

It downloads one public document (6 MB) from NIST, makes the other files itself, and uses its own
temporary settings. It does the same requests that an AI app would send, checks that the answer is
really in the reply, and counts the tokens. Tokens are estimates.
"""

import hashlib
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
PDF = "https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-53r5.pdf"
PDF_SHA256 = "fc63bcd61715d0181dd8e85998b1e6201ae3515fc6626102101cab1841e11ec6"
# What a person might ask, the words an AI would search for, and what a correct reply contains.
PDF_QUESTIONS = [
    ("When was it published?", "publication date September 2020", ["September 2020"]),
    (
        "How are wrong logins limited?",
        "unsuccessful logon attempts",
        ["AC-7", "consecutive invalid logon attempts"],
    ),
    (
        "What must be backed up?",
        "system backup user-level information",
        ["Conduct backups of user-level information"],
    ),
    (
        "What is least privilege?",
        "least privilege authorized accesses necessary",
        ["allowing only authorized accesses"],
    ),
    (
        "What if audit logging fails?",
        "audit logging process failure alert",
        ["AU-5", "in the event of an audit logging process failure"],
    ),
    (
        "Is an insider threat program needed?",
        "insider threat program",
        ["Implement an insider threat program"],
    ),
    (
        "What are the rules for working from home?",
        "alternate work site controls",
        ["PE-17", "Determine and document", "allowed for use by employees"],
    ),
    (
        "What is a supply chain risk plan?",
        "supply chain risk management plan",
        ["Develop a plan for managing supply chain risks"],
    ),
]
WORDS = (
    "The team checks the delivery, writes down the result and tells the customer about the next step. "
    "Every change needs a short note, so that others can follow the work later. "
)


def get_pdf(folder: Path) -> bytes:
    kept = Path(tempfile.gettempdir()) / "tooldock-benchmark.pdf"
    if not kept.exists():
        print("Downloading the document from NIST...")
        # NIST refuses requests without a name of their own.
        request = urllib.request.Request(PDF, headers={"User-Agent": "document-benchmark"})
        kept.write_bytes(urllib.request.urlopen(request, timeout=120).read())
    data = kept.read_bytes()
    found = hashlib.sha256(data).hexdigest()
    if PDF_SHA256 and found != PDF_SHA256:
        print("Note: NIST changed the document, so your numbers can differ a little.")
    (folder / "handbook.pdf").write_bytes(data)
    return data


def make_excel(folder: Path) -> list:
    """Write 4,000 orders and return questions about them."""
    import random

    from openpyxl import Workbook

    chance = random.Random(7)
    book = Workbook()
    sheet = book.active
    sheet.title = "Orders"
    totals = {}
    sheet.append(["Order", "Customer", "Product", "Quantity", "Total", "Status"])
    customers = ["Harbor Foods", "Blue Oak", "Kestrel Ltd", "Mondo Print", "Sunrise Cafe"]
    for number in range(1, 4001):
        customer, status = chance.choice(customers), chance.choice(["paid", "open"])
        if number in (812, 2954):
            customer, status = "Nordlicht", "cancelled"
        row = [f"O-{number:04}", customer, f"Item {chance.randrange(90)}", chance.randrange(1, 40)]
        totals[number] = round(chance.uniform(5, 900), 2)
        sheet.append([*row, totals[number], status])
    book.save(folder / "orders.xlsx")
    return [
        ("What is the total of order 3127?", "O-3127", ["O-3127", str(totals[3127])]),
        ("Which orders did Nordlicht cancel?", "Nordlicht cancelled", ["O-0812", "O-2954"]),
    ]


def make_word(folder: Path) -> list:
    """Write a manual with 300 sections and return questions about it."""
    from docx import Document

    manual = Document()
    for number in range(1, 301):
        manual.add_heading(f"Rule {number}", 1)
        manual.add_paragraph(WORDS * 4)
        if number == 187:
            manual.add_paragraph("Fragile glass must be packed in two layers of blue foam.")
        if number == 262:
            manual.add_paragraph("Refunds above 500 euros need the signature of the finance lead.")
    manual.save(folder / "manual.docx")
    return [
        ("How is glass packed?", "fragile glass packed", ["two layers of blue foam"]),
        ("Who signs large refunds?", "refunds signature", ["finance lead"]),
    ]


def make_slides(folder: Path) -> list:
    """Write 200 slides with speaker notes and return questions about them."""
    from pptx import Presentation

    deck = Presentation()
    for number in range(1, 201):
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text = f"Topic {number}"
        slide.placeholders[1].text = WORDS
        slide.notes_slide.notes_text_frame.text = WORDS
        if number == 143:
            slide.placeholders[1].text = "The new warehouse in Rotterdam opens on 14 May."
        if number == 88:
            slide.notes_slide.notes_text_frame.text = "Say that the pilot saved 31 hours a week."
    deck.save(folder / "plan.pptx")
    return [
        ("When does the warehouse open?", "warehouse Rotterdam opens", ["14 May"]),
        ("What did the pilot save?", "pilot saved hours", ["31 hours"]),
    ]


def make_project(folder: Path) -> None:
    (folder / "test_shop.py").write_text(
        "import pytest\n\n@pytest.mark.parametrize('number', range(2000))\n"
        "def test_price(number):\n    assert number not in (7, 800, 1999)\n"
    )
    (folder / "build.py").write_text(
        "for n in range(3000):\n"
        "    print(f'[{n}/3000] Compiling src/module_{n}.ts with the shop settings')\n"
        "    if n == 1712: print('src/cart.ts:41:7 - error TS2339: Property tax does not exist')\n"
        "raise SystemExit(2)\n"
    )


class App:
    """Sends requests the way an AI app does, and counts what comes back."""

    def __init__(self, folder: Path):
        from tooldock.connect.manage import Manager
        from tooldock.tokens import estimate_tokens
        from tooldock.tools import TOOLS, ToolBox, to_json

        manager = Manager()
        connection = manager.prepare_connection("codex")
        self.workspace = manager.allow(folder, "codex")[0].id
        manager.allow_commands(folder, "codex")
        self.box = ToolBox(manager.database, connection)
        self.count, self.to_json = estimate_tokens, to_json
        texts = (tool.name + tool.description + to_json(tool.schema()) for tool in TOOLS.values())
        self.tool_list = estimate_tokens("".join(texts))

    def ask(self, tool: str, **arguments) -> tuple[dict, int]:
        used = 0
        while True:
            reply = self.box.call(tool, {"workspace_id": self.workspace, **arguments})
            used += self.count(self.to_json(reply))
            if not reply["ok"]:
                raise SystemExit(f"{tool}: {reply['error']}")
            if reply["data"].get("status") != "converting":
                return reply["data"], used

    def find(self, path: str, words: str, answers: list[str]) -> tuple[bool, int, int]:
        """Search, and read the best section only if the answer is not there yet."""
        found, used = self.ask("document_search", path=path, query=words)
        if self.contains(found, answers):
            return True, used, 1
        if not found.get("matches"):
            return False, used, 1
        section = {"section_id": found["matches"][0]["section_id"], "revision": found["revision"]}
        read, more = self.ask("document_read_section", path=path, **section)
        return self.contains(read, answers), used + more, 2

    def contains(self, reply: dict, answers: list[str]) -> bool:
        # Line breaks and page layout do not matter, but every word does.
        text = " ".join(self.to_json(reply).replace("\\n", " ").replace("|", " ").split())
        return all(answer in text for answer in answers)

    def full_size(self, path: str) -> int:
        return self.ask("document_outline", path=path)[0]["total_tokens"]


def terminal(folder: Path, *command: str) -> str:
    done = subprocess.run(
        [sys.executable, *command], cwd=folder, capture_output=True, text=True, check=False
    )
    return done.stdout + done.stderr


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
        os.environ["TOOLDOCK_HOME"] = str(Path(place) / "settings")
        folder = Path(place) / "work"
        folder.mkdir()
        get_pdf(folder)
        documents = [
            ("handbook.pdf", "PDF, 492 pages", PDF_QUESTIONS),
            ("orders.xlsx", "Excel, 4,000 rows", make_excel(folder)),
            ("manual.docx", "Word, 300 sections", make_word(folder)),
            ("plan.pptx", "PowerPoint, 200 slides", make_slides(folder)),
        ]
        make_project(folder)
        app = App(folder)
        rows = []

        def add(what: str, without: int, using: int, note: str) -> None:
            rows.append((what, without, using, f"{100 * (without - using) / without:.1f}%", note))

        for path, title, questions in documents:
            began = time.monotonic()
            size = app.full_size(path)
            print(f"\n{title}: {size:,} tokens, ready after {time.monotonic() - began:.0f} s")
            total = right = 0
            for question, words, answers in questions:
                began = time.monotonic()
                correct, used, calls = app.find(path, words, answers)
                total, right = total + used, right + correct
                seconds = time.monotonic() - began
                print(
                    f"  {'found    ' if correct else 'NOT FOUND'} {used:>6,} tokens "
                    f"{calls} request(s) {seconds:4.1f} s  {question}"
                )
            note = f"{right} of {len(questions)} answers found"
            add(f"{title}: {len(questions)} questions", size, total, note)

        full = app.count(terminal(folder, "-m", "pytest", "-v", "-p", "no:cacheprovider"))
        usual = terminal(folder, "-m", "pytest", "-p", "no:cacheprovider")
        end = app.count("\n".join(usual.splitlines()[-30:]))
        run, used = app.ask("terminal_run", command=[sys.executable, "-m", "pytest"])
        exact = run["tests"]["failed"] == 3 and run["tests"]["passed"] == 1997
        add("2,000 tests, all lines", full, used, "exact" if exact else "WRONG")
        add("2,000 tests, usual output", app.count(usual), used, "exact" if exact else "WRONG")
        add("2,000 tests, last 30 lines only", end, used, "exact" if exact else "WRONG")
        log = app.count(terminal(folder, "build.py"))
        run, used = app.ask("terminal_run", command=[sys.executable, "build.py"])
        shown = "TS2339" in app.to_json(run)
        add("Failed build, 3,000 lines", log, used, "error found" if shown else "ERROR NOT FOUND")

        print(f"\nEach new chat also costs {app.tool_list:,} tokens for the list of tools.\n")
        print("| Job | Without ToolDock | With ToolDock | Saved | Result |\n|---|---|---|---|---|")
        for what, without, using, saved, note in rows:
            print(f"| {what} | {without:,} | {using:,} | {saved} | {note} |")
        app.box.close()


if __name__ == "__main__":
    main()
