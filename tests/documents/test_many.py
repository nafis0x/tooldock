"""One search over all documents of a folder."""

import json
import os
import sys

import pytest

from tests.documents.samples import pdf
from tooldock.documents import index as index_module
from tooldock.documents.index import DocumentIndex
from tooldock.tokens import estimate_tokens
from tooldock.tools import to_json


@pytest.fixture
def search(client, docs):
    """Save some files, then search all of them."""
    workspace = client.allow(docs)

    def run(query: str, files: dict[str, str] | None = None, **more) -> dict:
        for name, text in (files or {}).items():
            (docs / name).parent.mkdir(exist_ok=True)
            (docs / name).write_text(text, encoding="utf-8")
        return client.data("document_search", workspace_id=workspace, query=query, **more)

    return run


def paths(found: dict) -> list[str]:
    return [file["path"] for file in found["files"]]


def test_finds_the_file_and_the_place(search, client, docs):
    (docs / "b.pdf").write_bytes(
        pdf([[("text", "Welcome.")], [("text", "Late payment costs 2%.")]])
    )
    found = search(
        "late payment", {"a.txt": "Delivery in May.", "sub/c.md": "# Rules\nNo smoking."}
    )
    assert found["documents_searched"] == 3 and paths(found) == ["b.pdf"]
    match = found["files"][0]["matches"][0]
    assert match["page"] == 2 and "2%" in match["text"]
    section = client.data(  # Everything needed to read on is in the answer.
        "document_read_section",
        workspace_id=client.allow(docs),
        path="b.pdf",
        section_id=match["section_id"],
        revision=found["files"][0]["revision"],
    )
    assert "Late payment" in section["text"]


def test_a_subfolder_a_file_and_wrong_places(search, client, docs, tmp_path):
    files = {"a.txt": "red apple", "sub/b.txt": "red car", "sub/c.txt": "blue car"}
    assert set(paths(search("red", files))) == {"a.txt", "sub/b.txt"}
    assert paths(search("red", path="sub")) == ["sub/b.txt"]
    assert "matches" in search("red", path="sub/b.txt")
    (tmp_path / "secret.txt").write_text("red")
    where = {"workspace_id": client.allow(docs), "query": "red"}
    for path in ("..", "../secret.txt", "missing", "C:/"):
        assert client.error("document_search", **where, path=path)["code"] == "ACCESS_DENIED"


def test_the_file_name_counts(search):
    text = "Late payment costs 2% each month."
    found = search(
        "late payment Rahman", {"Contract Rahman.txt": text, "Contract Lee.txt": text + " Always."}
    )
    assert paths(found) == ["Contract Rahman.txt"] and "note" not in found


def test_a_long_file_does_not_hide_the_others(search):
    long = "\n\n".join(f"Payment {n}. " + "word " * 130 for n in range(40))
    files = {"long.txt": long} | {
        f"A file with a long name {n}.txt": f"Payment to {n}. " + "word " * 200 for n in range(30)
    }
    found = search("payment", files)
    assert len(found["files"]) > 2 and estimate_tokens(to_json(found)) < 1700
    left = found["also_in"]
    assert len(found["files"]) + len(left) - 1 + int(left[-1].split()[1]) == 31
    # Every match can be reached.
    seen, after = 0, 0
    while after is not None:
        page = search("payment", after=after, max_tokens=20_000)
        seen += sum(len(file["matches"]) for file in page["files"])
        after = page.get("next")
    assert seen == 70


def test_one_file_can_use_the_whole_answer(search):
    found = search("fee", {"a.txt": "\n\n".join(f"Fee {n}. " + "x " * 300 for n in range(5))})
    assert len(found["files"][0]["matches"]) > 2


def test_equal_files_are_shown_once(search):
    found = search("fee", {"a.txt": "The fee is 5.", "copy.txt": "The fee is 5."})
    assert paths(found) == ["a.txt"] and found["files"][0]["same_file"] == ["copy.txt"]
    many = search("tax", {f"{n}.txt": "The tax is 5." for n in range(200)})
    assert many["files"][0]["same_file"][-1].endswith(" more") and len(to_json(many)) < 900


def test_everything_that_was_not_read_is_named(search, docs):
    (docs / "broken.pdf").write_bytes(b"%PDF-1.4 nothing")
    (docs / "scan.pdf").write_bytes(pdf([[("text", "The fee is 5.")], []]))
    found = search("fee", {"good.txt": "The fee is 6."})
    assert set(paths(found)) == {"good.txt", "scan.pdf"} and found["documents_searched"] == 2
    assert len(found["not_searched"]) == 1 and found["not_searched"][0].startswith("broken.pdf: ")
    empty = search("nothing like this")
    assert empty["files"] == [] and empty["not_searched"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows marks these files")
def test_files_in_the_cloud_are_not_downloaded(search, docs, monkeypatch):
    real = os.stat

    def stat(path, *arguments, **more):
        about = real(path, *arguments, **more)
        if str(path).endswith("online.txt"):
            return type("About", (), {"st_file_attributes": 0x400000, "st_size": 1})()
        return about

    monkeypatch.setattr(index_module.os, "stat", stat)
    found = search("fee", {"online.txt": "The fee is 5.", "here.txt": "The fee is 6."})
    assert paths(found) == ["here.txt"] and "only online" in found["not_searched"][0]


def test_a_slow_folder_answers_with_what_is_ready(search, client, monkeypatch):
    search("fee", {"a.txt": "The fee is 5."})
    client.box.index.wait_seconds = 0.5
    convert = DocumentIndex._run_worker

    def slow(self, *arguments):
        index_module.time.sleep(1.5)
        return convert(self, *arguments)

    monkeypatch.setattr(DocumentIndex, "_run_worker", slow)
    found = search("fee", {f"{n}.txt": f"The fee is {n}0." for n in range(4)})
    assert paths(found) == ["a.txt"] and found["not_ready"] == 4 and "again" in found["message"]
    client.box.index.wait_seconds = 45
    found = search("fee")
    assert len(paths(found)) == 5 and "not_ready" not in found


def test_a_changed_file_is_read_again(search, docs):
    assert paths(search("apple", {"a.txt": "apple", "b.txt": "pear"})) == ["a.txt"]
    assert paths(search("apple", {"a.txt": "a banana"})) == []
    (docs / "b.txt").unlink()
    assert search("banana")["documents_searched"] == 1


def test_languages_without_spaces(search):
    found = search("条件", {"a.txt": "支払条件は三十日です", "b.txt": "こんにちは"})
    assert paths(found) == ["a.txt"]


def test_a_big_folder_says_that_there_is_more(search, monkeypatch):
    monkeypatch.setattr("tooldock.document_tools.MAX_DOCUMENTS", 3)
    found = search("fee", {f"{n}.txt": f"The fee is {n}." for n in range(5)})
    assert found["documents_searched"] == 3 and "subfolders" in found["more_documents"]


def test_other_folders_stay_closed(search, client, other_client, docs):
    search("fee", {"a.txt": "The fee is 5."})
    denied = other_client.error("document_search", workspace_id=client.allow(docs), query="fee")
    assert denied["code"] == "ACCESS_DENIED" and "fee is" not in json.dumps(denied)
