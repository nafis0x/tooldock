"""Usage counts are honest: nothing is counted twice, and nothing private is saved."""

from concurrent.futures import ThreadPoolExecutor

from tooldock.cli import main
from tooldock.tools import ToolBox
from tooldock.usage.report import report_text, usage_report

LONG = "Late payment terms apply to every order. " * 400


def totals(manager) -> dict:
    return usage_report(manager.database, "month")


def test_full_size_counts_once_per_session_and_version(client, docs):
    (docs / "a.txt").write_text(LONG)
    workspace = client.allow(docs)
    for _ in range(3):
        client.data("document_search", workspace_id=workspace, path="a.txt", query="payment")
    size = client.data("document_outline", workspace_id=workspace, path="a.txt")["total_tokens"]
    assert totals(client.manager)["full_tokens"] == size
    ToolBox(client.manager.database, client.connection_id).call(
        "document_outline", {"workspace_id": workspace, "path": "a.txt"}
    )
    assert totals(client.manager)["full_tokens"] == 2 * size
    (docs / "a.txt").write_text(LONG + "changed")
    client.data("document_outline", workspace_id=workspace, path="a.txt")
    assert totals(client.manager)["full_tokens"] > 2 * size


def test_using_more_than_the_full_size_shows_a_loss(client, docs):
    (docs / "a.txt").write_text("short text")
    workspace = client.allow(docs)
    client.box.tools_were_listed()
    client.data("document_outline", workspace_id=workspace, path="a.txt")
    report = totals(client.manager)
    assert report["saved_tokens"] < 0 and "-" in report_text(report, {})


def test_failed_calls_and_exports_save_nothing(client, docs):
    (docs / "a.txt").write_text(LONG)
    workspace = client.allow(docs)
    client.error("document_outline", workspace_id=workspace, path="missing.txt")
    client.data("document_export_markdown", workspace_id=workspace, path="a.txt")
    report = totals(client.manager)
    assert report["full_tokens"] == 0 and report["sent_tokens"] > 0


def test_nothing_private_is_saved(client, docs):
    (docs / "merger-plan.txt").write_text("codename bluebird " * 50)
    workspace = client.allow(docs)
    client.data("document_search", workspace_id=workspace, path="merger-plan.txt", query="bluebird")
    saved = client.manager.database.path.read_bytes()
    assert b"merger-plan" not in saved and b"bluebird" not in saved


def test_apps_are_counted_separately_at_the_same_time(client, other_client, docs):
    client.allow(docs)
    other_client.allow(docs)
    with ThreadPoolExecutor(8) as pool:
        for app in (client, other_client) * 20:
            pool.submit(app.call, "workspace_list")
    apps = totals(client.manager)["apps"]
    assert apps["claude-code"]["calls"] == apps["gemini-cli"]["calls"] == 20


def test_day_month_and_year(manager):
    manager.database.add_usage("2025-12-31", "claude-code", "x", 1, 10, 100)
    manager.database.add_usage("2026-01-01", "claude-code", "x", 1, 20, 200)
    manager.database.add_usage("2026-02-01", "claude-code", "x", 1, 30, 300)
    assert usage_report(manager.database, "year", "2026")["full_tokens"] == 500
    assert usage_report(manager.database, "month", "2026-01")["saved_tokens"] == 180
    assert usage_report(manager.database, "day", "2025-12-31")["saved_percent"] == 90


def test_off_clear_and_empty(client, docs, capsys):
    client.allow(docs)
    assert main(["stats", "--off"]) == 0
    client.data("workspace_list")
    assert main(["stats"]) == 0
    assert "No AI app has used ToolDock" in capsys.readouterr().out
    main(["stats", "--on"])
    client.data("workspace_list")
    assert totals(client.manager)["apps"]
    main(["stats", "--clear"])
    assert not totals(client.manager)["apps"]
