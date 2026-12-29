"""Shortens long answers of git. Git says the most important things first, unlike a build."""

import re

from tooldock.terminal.logs import excerpt
from tooldock.tokens import estimate_tokens

READING = {
    "blame",
    "branch",
    "diff",
    "grep",
    "log",
    "ls-files",
    "ls-tree",
    "reflog",
    "shortlog",
    "show",
    "stash",
    "status",
    "tag",
}
OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
COMMIT = re.compile(r"commit ([0-9a-f]{7,64})( \(.+\))?$")
USUAL_DATE = re.compile(r"\w{3} (\w{3}) (\d{1,2}) [\d:]{8} (\d{4}) [+-]\d{4}$")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
FILE = re.compile(r"diff --(?:git|cc|combined) (.+)$")
TOTAL = re.compile(r" \d+ files? changed")
ADVICE = re.compile(r"^(  |no changes .*|nothing .*) ?\((?:use|create/copy) .*\)$")
SHORT_ID = 8


def reading_command(command: list[str]) -> str | None:
    """Return the git command, such as log, if it only prints something to read."""
    if re.sub(r"\.exe$", "", re.split(r"[/\\]", command[0])[-1].lower()) != "git":
        return None
    words = iter(command[1:])
    for word in words:
        if word in OPTIONS_WITH_VALUE:
            next(words, None)
        elif not word.startswith("-"):
            return word if word in READING else None
    return None


def without_advice(lines: list[str]) -> list[str]:
    """Leave out what git status explains to beginners, such as: (use "git add" to track)."""
    shorter = [ADVICE.sub(r"\1", line).rstrip() for line in lines]
    return [new for new, old in zip(shorter, lines, strict=True) if new or not old]


def shorten(kind: str, lines: list[str], max_tokens: int) -> dict:
    """Return what fits, from the start, and the line to continue from."""
    answer: dict = {}
    files = _files(lines)
    commits = _commits(lines) if kind == "log" else []
    if commits:
        answer = _short_log(commits, max_tokens)
        if not files:
            return answer
        max_tokens = max(max_tokens - estimate_tokens(answer["commits"]), 1)
    if files:
        shown, left_out = _fit(files, max_tokens)
        answer["files"] = "\n".join(shown)
        if left_out:
            answer["more_files"] = left_out
        answer["note"] = "Read a file with terminal_read_output and its line as start_line."
        max_tokens -= estimate_tokens(answer["files"])
    if max_tokens > 0 and not commits:
        answer["output"], following = excerpt(lines, 1, max_tokens, numbered=False)
        if following:
            answer["next_line"] = following
            if TOTAL.match(lines[-1]):
                answer["total"] = lines[-1].strip()
    return answer


def _fit(items: list[str], max_tokens: int) -> tuple[list[str], int]:
    """Return the first items that fit, and how many are left out."""
    used = 0
    for at, item in enumerate(items):
        used += estimate_tokens(item) + 1
        if used > max_tokens and at:
            return items[:at], len(items) - at
    return items, 0


def _short_log(commits: list[dict], max_tokens: int) -> dict:
    """Show each commit in one line, so that many of them fit."""
    authors = {commit["author"] for commit in commits}
    texts = []
    for commit in commits:
        words = [commit["id"], _short_date(commit["date"]), commit["title"]]
        if len(authors) > 1:
            words.append(f"({commit['author']})")
        texts.append(" ".join(word for word in words if word))
    shown, left_out = _fit(texts, max_tokens)
    answer: dict = {"commits": "\n".join(shown)}
    if len(authors) == 1 and "" not in authors:
        answer["author"] = authors.pop()
    if left_out:
        answer["more_commits"] = left_out
        answer["next_line"] = commits[len(shown)]["line"]
    answer["note"] = "Only the first line of each message. Use git show for more."
    return answer


def _commits(lines: list[str]) -> list[dict]:
    """Read the usual format of git log. Any other format returns nothing."""
    found: list[dict] = []
    if not lines or not COMMIT.match(lines[0]):
        return found
    for number, line in enumerate(lines, 1):
        start = COMMIT.match(line)
        if start:
            name = start[1][:SHORT_ID] + (start[2] or "")
            found.append({"id": name, "line": number, "author": "", "date": "", "title": ""})
        elif line.startswith("Author:"):
            found[-1]["author"] = found[-1]["author"] or line[7:].split("<")[0].strip()
        elif line.startswith(("Date:", "AuthorDate:")):
            found[-1]["date"] = found[-1]["date"] or line.split(":", 1)[1].strip()
        elif line.startswith("    ") and not found[-1]["title"]:
            found[-1]["title"] = line.strip()
    return found


def _short_date(date: str) -> str:
    usual = USUAL_DATE.match(date)
    if usual is None or usual[1] not in MONTHS:
        return date
    return f"{usual[3]}-{MONTHS.index(usual[1]) + 1:02}-{int(usual[2]):02}"


def _files(lines: list[str]) -> list[str]:
    """List the files of a diff with their changes and the line where each one starts."""
    files: list[dict] = []
    in_changes = False
    for number, line in enumerate(lines, 1):
        start = FILE.match(line)
        if start:
            in_changes = False
            counted = line.startswith("diff --git")  # A merge has two columns of signs.
            name = _file_name(start[1])
            files.append({"name": name, "line": number, "+": 0, "-": 0, "what": ""})
        elif not files:
            continue
        elif line.startswith("@@"):
            in_changes = True
        elif in_changes:
            if counted and line[:1] in ("+", "-"):
                files[-1][line[0]] += 1
        elif line.startswith("new file"):
            files[-1]["what"] = " new"
        elif line.startswith("deleted file"):
            files[-1]["what"] = " deleted"
        elif line.startswith("rename to "):
            files[-1]["what"] = " renamed"
            files[-1]["name"] = line[len("rename to ") :]
        elif line.startswith("Binary files"):
            files[-1]["what"] += " binary"
    return [
        f"{file['name']}{file['what']}"
        + "".join(f" {sign}{file[sign]}" for sign in "+-" if file[sign])
        + f" line {file['line']}"
        for file in files
    ]


def _file_name(both: str) -> str:
    """Git names each file twice, usually as: a/file b/file."""
    usual = re.match(r'"?(\w)/(.+?)"? "?(?!\1)\w/\2"?$', both)
    plain = re.match(r"(.+) \1$", both)
    return usual[2] if usual else plain[1] if plain else both
