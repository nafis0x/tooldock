"""Turns browser access on and off, and keeps the tunnel running."""

import threading
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from tooldock.browser.pairing import Pairing, PairingDesk
from tooldock.browser.server import LocalServer, reserve_port
from tooldock.browser.signin import SignIn
from tooldock.browser.tunnels import (
    CloudflareTunnel,
    OwnTunnel,
    TailscaleTunnel,
    Tunnel,
    TunnelProblem,
)
from tooldock.connect.manage import Manager
from tooldock.connect.setup import is_broad
from tooldock.errors import INVALID_INPUT, ToolDockError
from tooldock.system.log import log_error

OWN_PORT = 47823  # Fixed, because the user has to enter it in their own tunnel.
CHECK_SECONDS = 2


class BrowserAccess:
    """Everything between 'off' and 'websites can sign in'."""

    def __init__(self, manager: Manager, on_change: Callable[[], None] = lambda: None):
        self.manager = manager
        self.desk = PairingDesk(on_change)
        self.on_change = on_change
        self.status = "off"  # off, starting, on or failed
        self.address = ""
        self.problem = ""
        self.kind = ""
        self._tunnel: Tunnel | None = None
        self._server: LocalServer | None = None
        self._lock = threading.RLock()
        self._turn = 0  # Counts turns on and off, so an old attempt cannot change a new one.

    def turn_on(self, kind: str, own_address: str = "") -> None:
        """Start in the background. Watch `status` for the result."""
        tunnel_check = OwnTunnel(OWN_PORT, own_address) if kind == "own" else None
        if kind not in ("tailscale", "cloudflare", "own"):
            raise ToolDockError(INVALID_INPUT, "Unknown tunnel.")
        self.turn_off()
        with self._lock:
            self._turn += 1
            turn = self._turn
            self.kind = kind
            self._set("starting")
        threading.Thread(target=self._start, args=(turn, kind, tunnel_check), daemon=True).start()

    def turn_off(self) -> None:
        with self._lock:
            self._turn += 1
            tunnel, server = self._tunnel, self._server
            self._tunnel = self._server = None
            self.desk.cancel()
            self._set("off")
        _stop(tunnel, server)

    def pair(self, folders: list[str]) -> Pairing:
        """Make a code for one website and these folders."""
        if self.status != "on":
            raise ToolDockError(INVALID_INPUT, "Turn on browser access first.")
        if not folders:
            raise ToolDockError(INVALID_INPUT, "Choose at least one folder.")
        for folder in folders:
            if is_broad(Path(folder)):
                raise ToolDockError(
                    INVALID_INPUT, "Websites cannot get a whole drive or home folder."
                )
        return self.desk.create(folders)

    def _start(self, turn: int, kind: str, own: OwnTunnel | None) -> None:
        tunnel: Tunnel | None = None
        server: LocalServer | None = None
        try:
            listener = reserve_port(OWN_PORT if own else 0)
            port = listener.getsockname()[1]
            tunnel = own or (
                TailscaleTunnel(port) if kind == "tailscale" else CloudflareTunnel(port)
            )
            address = tunnel.start()
            server = LocalServer(
                SignIn(self.manager, self.desk, address), urlsplit(address).netloc, listener
            )
            if not server.start():
                raise TunnelProblem("ToolDock's local server could not start.")
        except Exception as error:  # noqa: BLE001 - the user must always see a result
            _stop(tunnel, server)
            if not isinstance(error, ToolDockError):
                log_error("browser access", error)
            text = (
                error.message
                if isinstance(error, ToolDockError)
                else "Browser access could not start."
            )
            with self._lock:
                if turn == self._turn:
                    self._set("failed", problem=text)
            return
        with self._lock:
            if turn == self._turn:
                self._tunnel, self._server = tunnel, server
                self._set("on", address=address)
                threading.Thread(target=self._watch, args=(turn, kind), daemon=True).start()
                return
        _stop(tunnel, server)  # It was turned off in the meantime.

    def _watch(self, turn: int, kind: str) -> None:
        """Notice when the tunnel ends by itself, for example after a lost connection."""
        while turn == self._turn:
            tunnel = self._tunnel
            if tunnel is not None and not tunnel.is_running():
                break
            time.sleep(CHECK_SECONDS)
        with self._lock:
            if turn != self._turn:
                return
            tunnel, server = self._tunnel, self._server
            self._tunnel = self._server = None
            self.desk.cancel()
            again = " Its next address will be different." if kind == "cloudflare" else ""
            self._set("failed", problem=f"The tunnel stopped. Turn browser access on again.{again}")
        _stop(tunnel, server)

    def _set(self, status: str, *, address: str = "", problem: str = "") -> None:
        self.status, self.address, self.problem = status, address, problem
        self.on_change()


def _stop(tunnel: Tunnel | None, server: LocalServer | None) -> None:
    # The tunnel goes first, so nobody can reach the server while it closes.
    if tunnel is not None:
        tunnel.stop()
    if server is not None:
        server.stop()
