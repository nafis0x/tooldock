"""Long answers of git: the newest commits and every changed file must stay visible."""

import shutil
import subprocess

import pytest

from tests.terminal.helpers import terminal  # noqa: F401
from tooldock.terminal.git import reading_command, shorten

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


@pytest.fixture
def git(docs):
    def run(*words: str) -> None:
        settings = ["user.name=Ada", "user.email=ada@example.com", "commit.gpgsign=false"]
        options = [part for setting in settings for part in ("-c", setting)]
        subprocess.run(["git", *options, *words], cwd=docs, check=True, capture_output=True)

    run("init")
    return run


@needs_git
def test_a_long_log_keeps_the_newest_commits(terminal, git):  # noqa: F811
    for number in range(20):
        body = "Why this was needed. " * 10
        git("commit", "--allow-empty", "-m", f"Change number {number}", "-m", body)
    shown = terminal.run(["git", "log", "-20"])
    titles = [line.split(" ", 2)[2] for line in shown["commits"].split("\n")]
    assert titles == [f"Change number {number}" for number in reversed(range(20))]
    assert shown["author"] == "Ada" and "more_commits" not in shown and shown["log_lines"] > 100
    few = terminal.run(["git", "log"], max_tokens=100)
    count = few["commits"].count("\n") + 1
    assert few["commits"].startswith(shown["commits"][:40]) and few["more_commits"] == 20 - count
    rest = terminal.client.data(
        "terminal_read_output", run_id=few["run_id"], start_line=few["next_line"]
    )
    assert rest["text"].split("\n")[0].split(": ")[1].startswith("commit ")
    one = terminal.run(["git", "log", "--format=%s %b"], max_tokens=100)
    assert one["output"].startswith("Change number 19") and one["next_line"] > 1


@needs_git
def test_a_long_diff_names_every_file(terminal, git, docs):  # noqa: F811
    lines = [f"line {number}" for number in range(300)]
    names = [f"file {number}.txt" for number in range(12)]
    for name in names:
        (docs / name).write_text("\n".join(lines), encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "Start")
    for name in names:
        (docs / name).write_text("\n".join(lines[5:] + ["new", "++ last"]), encoding="utf-8")
    shown = terminal.run(["git", "diff"])
    files = shown["files"].split("\n")
    assert [line.split(" +")[0] for line in files] == sorted(names)
    # The last old line had no line break, so git shows it as changed too.
    assert all(" +3 -6 line " in line for line in files)
    at = int(files[-1].rsplit(" ", 1)[1])
    part = terminal.client.data("terminal_read_output", run_id=shown["run_id"], start_line=at)
    assert part["text"].startswith(f"{at}: diff --git") and max(names) in part["text"]
    assert shown["output"].startswith("diff --git") and "next_line" in shown


@needs_git
def test_a_short_answer_of_git_is_complete(terminal, git):  # noqa: F811
    git("commit", "--allow-empty", "-m", "Only one", "-m", "With a second line")
    shown = terminal.run(["git", "log"])
    assert "With a second line" in shown["output"] and "commits" not in shown


@needs_git
def test_git_status_without_advice(terminal, git, docs):  # noqa: F811
    (docs / "new (use me).txt").write_text("x")
    text = terminal.run(["git", "status"])["output"]
    assert "new (use me).txt" in text and "nothing added to commit" in text
    assert '(use "git' not in text and "\n\n" in text


def test_special_files_in_a_diff():
    diff = """diff --git a/a b/a b
new file mode 100644
--- /dev/null
+++ b/a b
@@ -0,0 +1 @@
+one
diff --git a/old.py b/sub/new.py
similarity index 100%
rename from old.py
rename to sub/new.py
diff --git a/x.png b/x.png
deleted file mode 100644
Binary files a/x.png and /dev/null differ
diff --git plain/y.py plain/y.py
@@ -1 +1 @@
--- comment
+++ comment
diff --cc both.py
@@@ -1,1 -1,1 +1,1 @@@
++merged"""
    files = shorten("diff", diff.split("\n"), 500)["files"].split("\n")
    assert files[1:] == [
        "sub/new.py renamed line 7",
        "x.png deleted binary line 11",
        "plain/y.py +1 -1 line 14",
        "both.py line 18",
    ]


def test_many_files_are_counted():
    lines = [f"diff --git a/{n}.py b/{n}.py" for n in range(500)]
    shown = shorten("diff", lines, 200)
    assert shown["files"].count("\n") + 1 + shown["more_files"] == 500


def test_a_log_with_changes_has_commits_and_files():
    lines = ["commit " + "a" * 40, "Author: Ada <a@b.c>", "Date:   today", "", "    Title", ""]
    lines += ["diff --git a/x.py b/x.py", "@@ -1 +1 @@", "-a", "+b"]
    shown = shorten("log", lines, 500)
    assert shown["commits"] == "aaaaaaaa today Title" and shown["files"] == "x.py +1 -1 line 7"


def test_a_summary_keeps_its_total():
    lines = [f" {n}.py | 2 +-" for n in range(200)] + [" 200 files changed, 200 insertions(+)"]
    shown = shorten("diff", lines, 100)
    assert shown["output"].startswith(" 0.py") and shown["total"].startswith("200 files")


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (["git", "log", "-5"], "log"),
        (["C:\\Git\\git.exe", "-C", "log", "--no-pager", "diff"], "diff"),
        (["git", "push"], None),
        (["git"], None),
        (["github", "log"], None),
    ],
)
def test_only_reading_commands_of_git(command, expected):
    assert reading_command(command) == expected
