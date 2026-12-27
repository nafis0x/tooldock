"""Tunnels start, explain their problems and never outlive ToolDock."""

import sys
import time

import pytest

from tooldock.browser import tunnels
from tooldock.browser.access import BrowserAccess
from tooldock.browser.tunnels import (
    CloudflareTunnel,
    OwnTunnel,
    TailscaleTunnel,
    TunnelProblem,
    check_address,
)

CLOUDFLARE_OUTPUT = "INF |  https://calm-river-demo.trycloudflare.com  |\nINF Registered tunnel connection connIndex=0\n"


@pytest.fixture
def program(monkeypatch, tmp_path):
    """Replace a tunnel program with a small Python script."""

    monkeypatch.setattr(tunnels, "wait_until_known", lambda host: None)

    def replace(code: str) -> None:
        script = tmp_path / "program.py"
        script.write_text("import sys, time\n" + code)
        original = tunnels.LimitedProcess
        monkeypatch.setattr(tunnels, "_program", lambda name: str(script))
        monkeypatch.setattr(
            tunnels,
            "LimitedProcess",
            lambda command, **more: original([sys.executable, "-u", *command], **more),
        )
        real_run = tunnels.subprocess.run
        monkeypatch.setattr(
            tunnels.subprocess,
            "run",
            lambda command, **more: real_run([sys.executable, *command], **more),
        )

    return replace


def wait_for(access: BrowserAccess, *statuses: str) -> None:
    deadline = time.monotonic() + 20
    while access.status not in statuses and time.monotonic() < deadline:
        time.sleep(0.05)
    assert access.status in statuses, access.problem


def test_cloudflare(program):
    program(f"print({CLOUDFLARE_OUTPUT!r}); time.sleep(60)")
    tunnel = CloudflareTunnel(1234)
    assert tunnel.start() == "https://calm-river-demo.trycloudflare.com"
    process = tunnel._process.process
    assert "http://127.0.0.1:1234" in process.args
    tunnel.stop()
    assert process.poll() is not None


def test_waits_until_the_address_is_known(monkeypatch):
    import socket
    import threading

    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    asked = []

    def answer() -> None:
        for answers in (0, 1):
            question, sender = server.recvfrom(2048)
            asked.append(question)
            server.sendto(question[:6] + bytes([0, answers]) + question[8:], sender)

    threading.Thread(target=answer, daemon=True).start()
    monkeypatch.setattr(tunnels, "PUBLIC_NAME_SERVER", server.getsockname())
    tunnels.wait_until_known("calm-river.trycloudflare.com")
    assert len(asked) == 2 and b"\x0acalm-river\x0dtrycloudflare\x03com\x00" in asked[0]
    server.close()


TAILSCALE = """
if sys.argv[1] == 'status':
    print('{"BackendState": "%s", "Self": {"DNSName": "home.example.ts.net."}}'); sys.exit()
print(%r); time.sleep(%d)
"""


def test_tailscale(program):
    program(TAILSCALE % ("Running", "Available on the internet:\n", 60))
    tunnel = TailscaleTunnel(1234)
    assert tunnel.start() == "https://home.example.ts.net" and tunnel.is_running()
    assert tunnel._process.process.args[-2:] == ["funnel", "http://127.0.0.1:1234"]
    tunnel.stop()


@pytest.mark.parametrize(
    ("state", "output", "message"),
    [
        ("Stopped", "", "sign in"),
        (
            "Running",
            "Funnel is not enabled. To enable, visit: https://login.tailscale.com/f/funnel?node=n1",
            "https://login.tailscale.com/f/funnel?node=n1",
        ),
        ("Running", "foreground listener already exists for port 443", "already shares"),
        ("Running", "something else", "did not start"),
    ],
)
def test_tailscale_problems_are_explained(program, monkeypatch, state, output, message):
    monkeypatch.setattr(tunnels, "open_page", lambda address: None)
    program(TAILSCALE % (state, output, 0))
    with pytest.raises(TunnelProblem, match=message.replace("?", r"\?")):
        TailscaleTunnel(1234).start()


def test_the_first_yes_for_tailscale(program, monkeypatch):
    """Tailscale shows a page once and waits. ToolDock opens it and waits too."""
    opened = []
    monkeypatch.setattr(tunnels, "open_page", opened.append)
    monkeypatch.setattr(tunnels, "START_SECONDS", 4)
    page = "https://login.tailscale.com/f/funnel?node=n1"
    waiting = f"print('To enable, visit: {page}'); time.sleep(6); "
    program(
        TAILSCALE.replace("print(%r)", waiting + "print(%r)")
        % ("Running", "Available on the internet:", 60)
    )
    tunnel = TailscaleTunnel(1234)
    assert tunnel.start() == "https://home.example.ts.net" and opened == [page]
    tunnel.stop()


def test_tailscale_steps(program, monkeypatch):
    monkeypatch.setattr(tunnels, "find_tunnel_program", lambda name: None)
    assert tunnels.tailscale_step() == "install"
    for state, step in (("Running", "ready"), ("NeedsLogin", "sign_in"), ("Stopped", "sign_in")):
        program(TAILSCALE % (state, "", 0))
        monkeypatch.setattr(tunnels, "find_tunnel_program", lambda name: tunnels._program(name))
        assert tunnels.tailscale_step() == step


def test_signing_in_opens_only_pages_of_tailscale(program, monkeypatch):
    opened = []
    monkeypatch.setattr(tunnels, "open_page", opened.append)
    page = "https://login.tailscale.com/a/0123abcd"
    program(
        TAILSCALE
        % ("NeedsLogin", f"See https://evil.example\nTo authenticate, visit:\n\t{page}\n", 60)
    )
    sign_in = tunnels.TailscaleSignIn()
    assert sign_in.start() == page and opened == [page]
    sign_in.stop()
    program(TAILSCALE % ("NeedsLogin", "Visit https://evil.example/login.tailscale.com/a/1", 0))
    with pytest.raises(TunnelProblem, match="Start menu"):
        tunnels.TailscaleSignIn().start()
    assert opened == [page]


def test_missing_program_says_how_to_install(monkeypatch):
    monkeypatch.setattr(tunnels.shutil, "which", lambda name: None)
    monkeypatch.setattr(tunnels, "PLACES", {"cloudflared": [], "tailscale": []})
    with pytest.raises(TunnelProblem, match="not installed"):
        CloudflareTunnel(1).start()


@pytest.mark.parametrize(
    "address",
    [
        "http://a.example.com",
        "a.example.com",
        "https://a.example.com/x",
        "https://localhost",
        "https://a.example.com?x=1",
        "https://user@a.example.com",
        "https://a.example.com:99999",
        "",
        "https://a b.com",
        "https://-",
        "javascript:x",
    ],
)
def test_wrong_own_addresses(address):
    with pytest.raises(TunnelProblem):
        check_address(address)


def test_own_address_is_tidied():
    assert check_address(" https://Docs.Example.com/mcp ") == "https://docs.example.com"
    assert OwnTunnel(1, "https://a.example.com:8443/").start() == "https://a.example.com:8443"


def test_on_pair_and_off(program, manager, docs):
    program(f"print({CLOUDFLARE_OUTPUT!r}); time.sleep(60)")
    changes = []
    access = BrowserAccess(manager, lambda: changes.append(1))
    with pytest.raises(Exception, match="Turn on"):
        access.pair([str(docs)])
    access.turn_on("cloudflare")
    assert access.status == "starting"
    wait_for(access, "on")
    assert access.address == "https://calm-river-demo.trycloudflare.com"
    assert len(access.pair([str(docs)]).code) == 8
    for bad in ([], [docs.anchor]):
        with pytest.raises(Exception, match="folder"):
            access.pair(bad)
    process = access._tunnel._process.process
    access.turn_off()
    assert access.status == "off" and process.poll() is not None and access.desk.current() is None
    assert len(changes) >= 3


def test_a_tunnel_that_stops_is_noticed(program, manager, monkeypatch):
    from tooldock.browser import access as access_module

    monkeypatch.setattr(access_module, "CHECK_SECONDS", 0.1)
    program(f"print({CLOUDFLARE_OUTPUT!r}); time.sleep(1.5)")
    access = BrowserAccess(manager)
    access.turn_on("cloudflare")
    wait_for(access, "on")
    wait_for(access, "failed")
    assert "different" in access.problem and access._server is None


def test_turning_off_while_starting(program, manager):
    program("time.sleep(60)")
    access = BrowserAccess(manager)
    access.turn_on("cloudflare")
    time.sleep(1)
    access.turn_off()
    time.sleep(0.5)
    assert access.status == "off" and access._tunnel is None
