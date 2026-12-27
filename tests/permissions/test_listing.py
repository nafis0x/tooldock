"""Listing files stays correct and quick in large folders."""

import time


def every_page(client, workspace, **options) -> list[str]:
    paths, after = [], ""
    while True:
        page = client.data("workspace_list", workspace_id=workspace, after=after, **options)
        paths += page["files"]
        if "next" not in page:
            return paths
        after = page["next"]


def test_shows_documents_and_skips_dependencies(client, docs):
    for name in ("a.pdf", "b.exe", "node_modules/x.txt", ".git/x.txt", "sub/c.DOCX"):
        (docs / name).parent.mkdir(exist_ok=True)
        (docs / name).write_text("x")
    workspace = client.allow(docs)
    assert every_page(client, workspace) == ["a.pdf", "sub/c.DOCX"]
    assert every_page(client, workspace, all_files=True) == ["a.pdf", "b.exe", "sub/c.DOCX"]


def test_hidden_folders_are_shown_only_when_named(client, docs):
    (docs / ".notes" / "deep").mkdir(parents=True)
    (docs / ".notes" / "deep" / "old copy.md").write_text("x")
    (docs / ".visible.md").write_text("x")
    workspace = client.allow(docs)
    assert every_page(client, workspace) == [".visible.md"]
    assert every_page(client, workspace, folder=".notes") == [".notes/deep/old copy.md"]


def test_pages_have_no_gaps_or_repeats(client, docs):
    names = []
    for folder in ("", "A", "a-b", "B", "B/deep", "c.txt-folder"):
        (docs / folder).mkdir(parents=True, exist_ok=True)
        for number in range(7):
            path = f"{folder}/{number}.txt".lstrip("/")
            (docs / path).write_text("x")
            names.append(path)
    workspace = client.allow(docs)
    for limit in (1, 3, 10, 500):
        found = every_page(client, workspace, limit=limit)
        assert sorted(found) == sorted(names) and len(found) == len(names)


def test_pattern_and_subfolder(client, docs):
    (docs / "2025").mkdir()
    for name in ("2025/Annual Report.pdf", "2025/other.pdf", "Annual report.pdf"):
        (docs / name).write_text("x")
    workspace = client.allow(docs)
    assert len(every_page(client, workspace, pattern="*annual*")) == 2
    assert every_page(client, workspace, pattern="annual*", folder="2025") == [
        "2025/Annual Report.pdf"
    ]
    assert (
        client.error("workspace_list", workspace_id=workspace, folder="../")["code"]
        == "ACCESS_DENIED"
    )


def test_large_folder_is_quick(client, docs):
    for number in range(20):
        (docs / f"{number:02}").mkdir()
        for file in range(500):
            (docs / f"{number:02}" / f"{file:03}.txt").touch()
    workspace = client.allow(docs)
    started = time.monotonic()
    page = client.data("workspace_list", workspace_id=workspace)
    assert len(page["files"]) == 50 and time.monotonic() - started < 2
    assert len(every_page(client, workspace, limit=500)) == 10_000


def test_several_folders_are_offered_as_a_choice(client, docs):
    assert "tooldock allow" in client.data("workspace_list")["message"]
    (docs / "sub").mkdir()
    client.allow(docs)
    client.allow(docs / "sub")
    data = client.data("workspace_list")
    assert len(data["workspaces"]) == 2 and "files" not in data
