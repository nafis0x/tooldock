"""Starts the tunnel program that gives this computer a public https address."""

import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque
from urllib.parse import urlsplit

from tooldock.browser.programs import own_cloudflared
from tooldock.errors import INVALID_INPUT, ToolDockError
from tooldock.system.paths import data_folder
from tooldock.system.processes import LimitedProcess

START_SECONDS = 45
KNOWN_SECONDS = 20
APPROVE_SECONDS = 300  # Time for the user to say yes on a page of Tailscale.
PUBLIC_NAME_SERVER = ("1.1.1.1", 53)  # Cloudflare's own, so it learns nothing new from this.
CLOUDFLARE_ADDRESS = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
CLOUDFLARE_READY = "Registered tunnel connection"
TAILSCALE_READY = "Available on the internet"
TAILSCALE_PAGE = re.compile(r"https://login\.tailscale\.com/[A-Za-z0-9/?=&_.%-]+")
PLACES = {
    "cloudflared": [
        r"%ProgramFiles(x86)%\cloudflared\cloudflared.exe",
        r"%ProgramFiles%\cloudflared\cloudflared.exe",
        r"%LOCALAPPDATA%\Microsoft\WinGet\Links\cloudflared.exe",
        "/opt/homebrew/bin/cloudflared",
        "/usr/local/bin/cloudflared",
    ],
    "tailscale": [
        r"%ProgramFiles%\Tailscale\tailscale.exe",
        "/opt/homebrew/bin/tailscale",
        "/usr/local/bin/tailscale",
    ],
}
INSTALL = {
    "cloudflared": "winget install --id Cloudflare.cloudflared",
    "tailscale": "winget install --id Tailscale.Tailscale",
}


class TunnelProblem(ToolDockError):
    """The tunnel could not start. The message tells the user what to do."""

    def __init__(self, message: str):
        super().__init__(INVALID_INPUT, message)


def find_tunnel_program(name: str) -> str | None:
    """Look in PATH and in the usual install folders, because a new install changes PATH only later."""
    if name == "cloudflared" and own_cloudflared().is_file():
        return str(own_cloudflared())
    found = shutil.which(name)
    if found and os.path.isabs(found):
        return found
    for place in PLACES[name]:
        path = os.path.expandvars(place)
        if os.path.isfile(path):
            return path
    return None


def _program(name: str) -> str:
    program = find_tunnel_program(name)
    if program is None:
        title = "Tailscale" if name == "tailscale" else "Cloudflare's tunnel program"
        how = f" Run this in a terminal: {INSTALL[name]}" if sys.platform == "win32" else ""
        raise TunnelProblem(f"{title} is not installed.{how}")
    return program


class Tunnel:
    """A tunnel program that runs as long as browser access is on."""

    def __init__(self, port: int):
        self.port = port
        self._process: LimitedProcess | None = None
        self._lines: deque[str] = deque(maxlen=200)

    def start(self) -> str:
        """Start the tunnel and return its public address."""
        raise NotImplementedError

    def is_running(self) -> bool:
        return self._process is not None and self._process.process.poll() is None

    def stop(self) -> None:
        if self._process is not None:
            self._process.stop()
            self._process = None

    def _run(self, command: list[str]) -> None:
        self._process = LimitedProcess(command, accepts_input=False, errors_in_output=True)
        threading.Thread(target=self._read, args=(self._process,), daemon=True).start()

    def _read(self, process: LimitedProcess) -> None:
        with process.process.stdout as output:
            for line in output:
                self._lines.append(line.decode("utf-8", "replace"))

    def _wait_for(self, *wanted: str) -> str:
        """Wait until the program has said all of the wanted texts, and return what it said."""
        deadline = time.monotonic() + START_SECONDS
        while time.monotonic() < deadline:
            text = "".join(list(self._lines))
            if all(re.search(part, text) for part in wanted):
                return text
            if not self.is_running():
                time.sleep(0.3)
                break
            time.sleep(0.1)
        self._explain("".join(list(self._lines)))
        raise TunnelProblem(
            "The tunnel did not start. Check your internet connection and try again."
        )

    def _explain(self, text: str) -> None:
        """Raise a more helpful problem if the program's output shows the cause."""


class CloudflareTunnel(Tunnel):
    """A quick tunnel: no account, but a new address each time."""

    def start(self) -> str:
        # The user's own Cloudflare settings would stop a quick tunnel from starting.
        settings = data_folder() / "cloudflared-empty.yml"
        settings.write_text("", encoding="utf-8")
        self._run([
            _program("cloudflared"), "tunnel", "--config", str(settings), "--no-autoupdate",
            "--url", f"http://127.0.0.1:{self.port}",
        ])  # fmt: skip
        text = self._wait_for(CLOUDFLARE_ADDRESS.pattern, CLOUDFLARE_READY)
        address = CLOUDFLARE_ADDRESS.search(text)[0]
        wait_until_known(address.removeprefix("https://"))
        return address


class TailscaleTunnel(Tunnel):
    """Tailscale Funnel: the same address every time, and traffic its relays cannot read."""

    def start(self) -> str:
        program = _program("tailscale")
        address = _tailscale_address(program)
        if address is None:
            raise TunnelProblem("Tailscale is not connected. Open Tailscale and sign in.")
        # Without --bg, the funnel ends together with this process.
        self._run([program, "funnel", f"http://127.0.0.1:{self.port}"])
        self._let_user_approve()
        self._wait_for(TAILSCALE_READY)
        return address

    def _let_user_approve(self) -> None:
        """The first time, Tailscale asks on a web page. Open it and wait for the user."""
        page = None
        deadline = time.monotonic() + START_SECONDS
        while time.monotonic() < deadline and self.is_running():
            text = "".join(list(self._lines))
            if TAILSCALE_READY in text:
                return
            if page is None and (page := TAILSCALE_PAGE.search(text)):
                open_page(page[0])
                deadline = time.monotonic() + APPROVE_SECONDS
            time.sleep(0.2)

    def _explain(self, text: str) -> None:
        page = TAILSCALE_PAGE.search(text)
        if page:
            raise TunnelProblem(f"Tailscale needs your yes first. Open this page: {page[0]}")
        if "already" in text or "foreground" in text:
            raise TunnelProblem(
                "Tailscale already shares something at this address. Stop that first."
            )


def open_page(address: str) -> None:
    """Open a web page in the user's browser."""
    webbrowser.open(address)


def _tailscale_status(program: str) -> dict:
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        answer = subprocess.run(
            [program, "status", "--json"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=15, creationflags=flags, check=False,
        )  # fmt: skip
        status = json.loads(answer.stdout)
        return status if isinstance(status, dict) else {}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


def _tailscale_address(program: str) -> str | None:
    """Return this computer's address, or None while Tailscale is not signed in."""
    status = _tailscale_status(program)
    name = str((status.get("Self") or {}).get("DNSName") or "").rstrip(".")
    return f"https://{name}" if status.get("BackendState") == "Running" and name else None


def tailscale_step() -> str:
    """Return what the user has to do next: install, sign_in or nothing (ready)."""
    program = find_tunnel_program("tailscale")
    if program is None:
        return "install"
    return "ready" if _tailscale_address(program) else "sign_in"


class TailscaleSignIn(Tunnel):
    """Opens Tailscale's own sign-in page. ToolDock never sees the account."""

    def __init__(self):
        super().__init__(0)

    def start(self) -> str:
        program = _program("tailscale")
        self._run([program, "up"])
        deadline = time.monotonic() + START_SECONDS
        while time.monotonic() < deadline:
            page = TAILSCALE_PAGE.search("".join(list(self._lines)))
            page = page or TAILSCALE_PAGE.search(str(_tailscale_status(program).get("AuthURL")))
            if page:
                open_page(page[0])
                return page[0]
            if _tailscale_address(program):
                return ""  # It was signed in already, and only had to connect.
            if not self.is_running():
                break
            time.sleep(0.5)
        raise TunnelProblem("Open Tailscale from the Start menu and sign in there.")


class OwnTunnel(Tunnel):
    """An address the user set up. ToolDock only needs to know it."""

    def __init__(self, port: int, address: str):
        super().__init__(port)
        self.address = check_address(address)

    def start(self) -> str:
        return self.address

    def is_running(self) -> bool:
        return True


def check_address(address: str) -> str:
    """Accept only a plain https address without a path."""
    parts = urlsplit(address.strip())
    host = (parts.hostname or "").lower()
    plain = parts.path in ("", "/", "/mcp") and not (
        parts.query or parts.fragment or parts.username
    )
    if parts.scheme != "https" or not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host) or not plain:
        raise TunnelProblem("Enter an address such as https://docs.example.com")
    try:
        port = parts.port
    except ValueError:
        raise TunnelProblem("Enter an address such as https://docs.example.com") from None
    return f"https://{host}" + (f":{port}" if port and port != 443 else "")


def wait_until_known(host: str) -> None:
    """Wait until a new address can be looked up.

    Whoever opens it sooner gets "not found", and many routers then remember that for minutes.
    So this asks a public name server directly and leaves the router alone.
    """
    labels = b"".join(bytes([len(label)]) + label.encode() for label in host.split("."))
    question = struct.pack(">HHHHHH", 1, 0x100, 1, 0, 0, 0) + labels + b"\0\0\1\0\1"
    deadline = time.monotonic() + KNOWN_SECONDS
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as query:
            query.settimeout(2)
            try:
                query.sendto(question, PUBLIC_NAME_SERVER)
                answer = query.recv(2048)
            except OSError:
                answer = b""
        if len(answer) > 12 and int.from_bytes(answer[6:8]) > 0:
            time.sleep(1)
            return
        time.sleep(1)


def installed() -> dict[str, bool]:
    return {
        "tailscale": find_tunnel_program("tailscale") is not None,
        "cloudflare": find_tunnel_program("cloudflared") is not None,
    }
