"""Turns usage counts into a short report."""

from datetime import datetime

from tooldock.storage.database import Database
from tooldock.usage.prices import price

PERIODS = {"day": "%Y-%m-%d", "month": "%Y-%m", "year": "%Y"}
NOT_REQUESTS = ("tool_instructions", "command_finished")


def usage_report(database: Database, period: str, when: str | None = None) -> dict:
    """Total the usage for one day, month or year."""
    prefix = when or datetime.now().strftime(PERIODS[period])
    rows = database.usage(prefix)
    apps: dict[str, dict] = {}
    documents = {"requests": 0, "sent_tokens": 0, "full_tokens": 0}
    commands = {"finished": 0, "seconds": 0.0, "sent_tokens": 0, "full_tokens": 0}
    for row in rows:
        tool = row["tool"]
        app = apps.setdefault(row["app"], {"calls": 0, "sent_tokens": 0, "full_tokens": 0})
        requests = 0 if tool in NOT_REQUESTS else row["calls"]
        app["calls"] += requests
        kind = None
        if tool == "command_finished":
            commands["finished"] += row["calls"]
            commands["seconds"] += row["seconds"]
        elif tool.startswith("document_"):
            documents["requests"] += requests
            kind = documents
        elif tool.startswith("terminal_"):
            kind = commands
        for total in (app, kind):
            if total is not None:
                total["sent_tokens"] += row["sent_tokens"]
                total["full_tokens"] += row["full_tokens"]
    sent = sum(app["sent_tokens"] for app in apps.values())
    full = sum(app["full_tokens"] for app in apps.values())
    chosen = price(database)
    return {
        "period": prefix,
        "estimated": True,
        "compared_with": "reading every opened document and command log in full",
        "full_tokens": full,
        "sent_tokens": sent,
        "saved_tokens": full - sent,
        "saved_percent": round(100 * (full - sent) / full) if full else None,
        "saved_dollars": round((full - sent) * chosen["dollars"] / 1_000_000, 4),
        "price": chosen,
        # Lists of files and tools. They help the AI, but they do not replace any text.
        "other_tokens": sent - documents["sent_tokens"] - commands["sent_tokens"],
        "documents": documents,
        "commands": commands,
        "apps": apps,
    }


def report_text(report: dict, titles: dict[str, str]) -> str:
    """Format a report for the terminal."""
    if not report["apps"]:
        return f"No AI app has used ToolDock in {report['period']} yet."
    percent = "" if report["saved_percent"] is None else f" ({report['saved_percent']}%)"
    commands, documents = report["commands"], report["documents"]
    dollars = report["saved_dollars"]
    money = f"{'-' if dollars < 0 else ''}${abs(dollars):,.2f}"
    lines = [
        f"{report['period']} (estimates)",
        f"Full content   {report['full_tokens']:>12,} tokens",
        f"Sent to AI     {report['sent_tokens']:>12,} tokens",
        f"Saved, about   {report['saved_tokens']:>12,} tokens{percent}",
        f"Money, about   {money:>12} at the API price of {report['price']['model']}",
        f"Commands       {commands['finished']:,} in {duration(commands['seconds'])}",
        f"Documents      {documents['requests']:,} requests",
        "",
    ]
    lines += [
        f"{titles.get(app, app)}: {total['calls']:,} calls" for app, total in report["apps"].items()
    ]
    lines += ["", "Compared with reading every opened document and command log in full."]
    return "\n".join(lines)


def duration(seconds: float) -> str:
    """Write a time in words, such as 11 min 39 s."""
    minutes, rest = divmod(round(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours} h {minutes} min"
    return f"{minutes} min {rest} s" if minutes else f"{rest} s"
