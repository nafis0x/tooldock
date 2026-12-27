"""Refuses requests that come too often, are too large or did not come through the tunnel."""

import time
from collections import deque

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# Path, most requests, and the number of seconds they are counted over.
LIMITS = {
    "/register": (30, 3600),
    "/authorize": (30, 60),
    "/connect": (30, 60),
    "/token": (120, 60),
    "/revoke": (30, 60),
    "/mcp": (600, 60),
}
OTHER_PATHS = (120, 60)
MAX_BODY_BYTES = 1024 * 1024


class RateLimit:
    """Counts requests in a sliding window."""

    def __init__(self, most: int, seconds: float):
        self.most = most
        self.seconds = seconds
        self._times: deque[float] = deque()

    def allows(self) -> bool:
        now = time.monotonic()
        while self._times and now - self._times[0] > self.seconds:
            self._times.popleft()
        if len(self._times) >= self.most:
            return False
        self._times.append(now)
        return True


def _counted(receive: Receive) -> Receive:
    """Cut off a body that grows too large without announcing its size."""
    received = 0

    async def limited() -> dict:
        nonlocal received
        message = await receive()
        received += len(message.get("body", b""))
        if received > MAX_BODY_BYTES:
            return {"type": "http.disconnect"}
        return message

    return limited


class Gate:
    """The first check for every request."""

    def __init__(self, app: ASGIApp, host: str):
        self.app = app
        self.host = host.lower()
        self._limits = {path: RateLimit(*limit) for path, limit in LIMITS.items()}
        self._others = RateLimit(*OTHER_PATHS)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {name: value.decode("latin-1") for name, value in scope["headers"]}
        problem = self._problem(scope["path"], headers)
        if problem:
            status, text = problem
            retry = {"Retry-After": "60"} if status == 429 else None
            await JSONResponse({"error": text}, status_code=status, headers=retry)(
                scope, receive, send
            )
            return
        await self.app(scope, _counted(receive), send)

    def _problem(self, path: str, headers: dict[bytes, str]) -> tuple[int, str] | None:
        # A web page in the user's own browser could reach 127.0.0.1, but not with this host name.
        if headers.get(b"host", "").lower().removesuffix(":443") != self.host:
            return 421, "Wrong address"
        length = headers.get(b"content-length", "0")
        if not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return 413, "Request too large"
        if not self._limits.get(path, self._others).allows():
            return 429, "Too many requests"
        return None
