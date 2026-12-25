"""Logs are complete, readable and free of known secrets."""

import pytest

from tooldock.terminal.logs import LogWriter, read_lines
from tooldock.terminal.redact import Redactor


def log_of(folder, *pieces: bytes) -> list[str]:
    log = LogWriter(folder)
    for piece in pieces:
        log.write(piece)
    log.close()
    return read_lines(folder)


GITHUB = "ghp_" + "a1B2" * 9


@pytest.mark.parametrize(
    ("line", "secret"),
    [
        (f"cloning with {GITHUB}", GITHUB),
        ("OPENAI_API_KEY=sk-proj-abcdefghijklmnop1234", "sk-proj-abcdefghijklmnop1234"),
        ('{"password": "hunter2hunter2"}', "hunter2hunter2"),
        ("db: postgres://admin:s3cretpw@db.local/app", "s3cretpw"),
        ("Authorization: Bearer abcdef1234567890", "abcdef1234567890"),
        ("aws AKIAIOSFODNN7EXAMPLE used", "AKIAIOSFODNN7EXAMPLE"),
    ],
)
def test_known_secrets_are_hidden(tmp_path, line, secret):
    data = line.encode()
    for at in range(0, len(data), 7):
        saved = "\n".join(log_of(tmp_path / str(at), data[:at], data[at:]))
        assert secret not in saved and "[hidden]" in saved


def test_environment_secrets_are_hidden(monkeypatch):
    monkeypatch.setenv("MY_SERVICE_TOKEN", "plain-looking-value")
    assert Redactor().clean("sent plain-looking-value ok") == "sent [hidden] ok"


def test_private_key_blocks_are_hidden():
    text = "a\n-----BEGIN RSA PRIVATE KEY-----\nMIIEow\nxyz\n-----END RSA PRIVATE KEY-----\nb"
    assert Redactor().clean_text(text) == "a\n[hidden]\n[hidden]\n[hidden]\n[hidden]\nb"


@pytest.mark.parametrize(
    "line",
    [
        "token = get_token()",
        "3 tokens: ok",
        "password: str | None",
        "basic usage",
        "assert secret == x",
    ],
)
def test_ordinary_code_is_kept(line):
    assert Redactor().clean(line) == line


def test_colors_progress_and_strange_bytes(tmp_path):
    lines = log_of(
        tmp_path,
        b"\x1b[31mred\x1b[0m\r\n",
        b"10%\r50%\r100% done\n",
        b"a\x00b\x07\n",
        b"caf\xe9\n",
        "নমুনা\n".encode(),
    )
    assert lines[:2] == ["red", "100% done"] and lines[2] == "a\ufffdb\ufffd" and lines[4] == "নমুনা"
    assert lines[3].startswith("caf")


def test_letters_split_between_pieces(tmp_path):
    data = "মেয়াদ শেষ\n".encode()
    assert log_of(tmp_path, *[data[at : at + 1] for at in range(len(data))]) == ["মেয়াদ শেষ"]


def test_endless_line_and_missing_last_newline(tmp_path):
    lines = log_of(tmp_path, b"x" * 300_000, b"y" * 300_000, b"\nnext\nlast")
    assert lines[0].endswith("[line cut]") and lines[1:] == ["next", "last"]


def test_huge_log_keeps_the_start_and_the_end(tmp_path):
    line = b"some build output that repeats " * 3 + b"\n"
    lines = log_of(tmp_path, b"first\n", *[line * 1000] * 150, b"BUILD FAILED\n")
    assert lines[0] == "first" and lines[-1] == "BUILD FAILED"
    assert any("were not saved" in text for text in lines)
    assert (tmp_path / "output.log").stat().st_size < 12_000_000
