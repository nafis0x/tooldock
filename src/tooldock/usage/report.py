"""Turns usage counts into a short report."""

from datetime import datetime

from tooldock.storage.database import Database

PERIODS = {"day": "%Y-%m-%d", "month": "%Y-%m", "year": "%Y"}


def usage_report(database: Database, period: str, when: str | None = None) -> dict:
    """Total the usage for one day, month or year."""
    prefix = when or datetime.now().strftime(PERIODS[period])
    apps: dict[str, dict] = {}
    for row in database.usage(prefix):
        total = apps.setdefault(row["app"], {"calls": 0, "sent_tokens": 0, "full_tokens": 0})
        for name in total:
            total[name] += row[name]
    sent = sum(app["sent_tokens"] for app in apps.values())
    full = sum(app["full_tokens"] for app in apps.values())
    return {
        "period": prefix,
        "estimated": True,
        "compared_with": "reading every opened document and command log in full",
        "full_tokens": full,
        "sent_tokens": sent,
        "saved_tokens": full - sent,
        "saved_percent": round(100 * (full - sent) / full) if full else None,
        "apps": apps,
    }


def report_text(report: dict, titles: dict[str, str]) -> str:
    """Format a report for the terminal."""
    if not report["apps"]:
        return f"No AI app has used ToolDock in {report['period']} yet."
    percent = "" if report["saved_percent"] is None else f" ({report['saved_percent']}%)"
    lines = [
        f"{report['period']} (estimates)",
        f"Full content   {report['full_tokens']:>12,} tokens",
        f"Sent to AI     {report['sent_tokens']:>12,} tokens",
        f"Saved, about   {report['saved_tokens']:>12,} tokens{percent}",
        "",
    ]
    lines += [
        f"{titles.get(app, app)}: {total['calls']:,} calls" for app, total in report["apps"].items()
    ]
    lines += ["", "Compared with reading every opened document and command log in full."]
    return "\n".join(lines)
