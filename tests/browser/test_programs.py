"""ToolDock downloads one known program, and never runs anything else."""

import hashlib
import io
import tarfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tooldock.browser import programs, tunnels
from tooldock.browser.access import BrowserAccess
from tooldock.browser.programs import GetProblem, get_cloudflared, own_cloudflared

PROGRAM = b"the real program " * 50_000


@pytest.fixture
def offer(monkeypatch):
    """Serve a file from this computer, as if it was Cloudflare's download page."""
    servers = []

    def start(content: bytes, *, real: bytes = PROGRAM, name: str = "program", slow: float = 0):
        class Answer(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200 if content else 404)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                for at in range(0, len(content), 100_000):
                    self.wfile.write(content[at : at + 100_000])
                    time.sleep(slow)

            def log_message(self, *arguments):
                pass

        server = HTTPServer(("127.0.0.1", 0), Answer)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        monkeypatch.setattr(programs, "ADDRESS", f"http://127.0.0.1:{server.server_port}/{{name}}")
        file = (name, hashlib.sha256(real).hexdigest())
        monkeypatch.setattr(programs.platform, "machine", lambda: "TEST")
        monkeypatch.setattr(programs, "FILES", {(programs.sys.platform, "test"): file})

    yield start
    for server in servers:
        server.shutdown()


def archive(name: str) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as target:
        info = tarfile.TarInfo(name)
        info.size = len(PROGRAM)
        target.addfile(info, io.BytesIO(PROGRAM))
    return buffer.getvalue()


def test_download(offer):
    offer(PROGRAM)
    old = own_cloudflared().with_name("cloudflared-2020.1.1")
    old.parent.mkdir(parents=True)
    old.write_bytes(b"old")
    seen = []
    assert get_cloudflared(seen.append).read_bytes() == PROGRAM
    assert seen == sorted(seen) and seen[-1] == 99
    assert [file.name for file in own_cloudflared().parent.iterdir()] == [own_cloudflared().name]
    assert tunnels.find_tunnel_program("cloudflared") == str(own_cloudflared())


def test_archive(offer):
    offer(archive("cloudflared"), name="program.tgz")
    assert get_cloudflared(lambda percent: None).read_bytes() == PROGRAM


@pytest.mark.parametrize(
    ("content", "name", "message"),
    [
        (b"something else", "program", "not the real program"),
        (PROGRAM[:-1], "program", "not the real program"),
        (b"", "program", "internet connection"),
        (b"not an archive", "program.tgz", "damaged"),
        (archive("../../evil"), "program.tgz", "damaged"),
    ],
)
def test_anything_else_is_refused(offer, content, name, message):
    offer(content, name=name)
    with pytest.raises(GetProblem, match=message):
        get_cloudflared(lambda percent: None)
    assert not own_cloudflared().parent.exists() or not list(own_cloudflared().parent.iterdir())


def test_unknown_computers_are_told(monkeypatch):
    monkeypatch.setattr(programs.platform, "machine", lambda: "toaster")
    with pytest.raises(GetProblem, match="this kind of computer"):
        get_cloudflared(lambda percent: None)


def wait_for(access: BrowserAccess, *statuses: str) -> None:
    deadline = time.monotonic() + 20
    while access.status not in statuses and time.monotonic() < deadline:
        time.sleep(0.02)
    assert access.status in statuses, (access.status, access.problem)


def test_one_click_downloads_and_turns_on(offer, manager, monkeypatch):
    offer(PROGRAM, slow=0.05)
    monkeypatch.setattr(
        tunnels.CloudflareTunnel, "start", lambda self: "https://calm-river.trycloudflare.com"
    )
    monkeypatch.setattr(tunnels.CloudflareTunnel, "is_running", lambda self: True)
    percents = []
    access = BrowserAccess(manager, lambda: percents.append(access.progress))
    access.install("cloudflare")
    assert access.status == "installing"
    wait_for(access, "on")
    assert own_cloudflared().is_file() and max(percents) == 99
    access.turn_off()


def test_a_download_can_be_stopped(offer, manager):
    offer(PROGRAM, slow=0.3)
    access = BrowserAccess(manager)
    access.install("cloudflare")
    time.sleep(0.5)
    access.turn_off()
    time.sleep(1.5)
    assert access.status == "off" and not own_cloudflared().exists()


def test_a_failed_download_is_explained(offer, manager):
    offer(b"something else")
    access = BrowserAccess(manager)
    access.install("cloudflare")
    wait_for(access, "failed")
    assert "not the real program" in access.problem


def test_tailscale_is_installed_by_windows(monkeypatch):
    commands = []

    class Done:
        returncode = 0

    monkeypatch.setattr(programs.sys, "platform", "win32")
    monkeypatch.setattr(programs.subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    monkeypatch.setattr(
        programs.subprocess, "run", lambda command, **more: commands.append(command) or Done
    )
    programs.install_tailscale()
    assert commands[0][:4] == ["winget", "install", "--id", "Tailscale.Tailscale"]
    Done.returncode = 1
    with pytest.raises(GetProblem, match="tailscale.com/download"):
        programs.install_tailscale()


def test_tailscale_on_other_systems(monkeypatch):
    monkeypatch.setattr(programs.sys, "platform", "linux")
    with pytest.raises(GetProblem, match="tailscale.com/download"):
        programs.install_tailscale()
