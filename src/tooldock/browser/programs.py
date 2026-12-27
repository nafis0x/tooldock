"""Gets the programs that websites need, after the user clicked a button for it."""

import contextlib
import hashlib
import io
import os
import platform
import ssl
import subprocess
import sys
import tarfile
import urllib.request
from collections.abc import Callable
from pathlib import Path

import certifi

from tooldock.errors import INVALID_INPUT, ToolDockError
from tooldock.system.log import log_error
from tooldock.system.paths import data_folder

# Cloudflare publishes these SHA-256 sums with each version. ToolDock runs nothing else.
# https://github.com/cloudflare/cloudflared/releases
VERSION = "2026.12.2"
ADDRESS = "https://github.com/cloudflare/cloudflared/releases/download/{version}/{name}"
WINDOWS = (
    "cloudflared-windows-amd64.exe",
    "6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264",
)
FILES = {
    ("win32", "amd64"): WINDOWS,
    ("win32", "arm64"): WINDOWS,  # Windows on Arm runs it too.
    ("darwin", "arm64"): (
        "cloudflared-darwin-arm64.tgz",
        "fc141a98e7ea45a691b9c5b72fde614b1e5f17bf4ae3e499084a8da6d6595082",
    ),
    ("darwin", "x86_64"): (
        "cloudflared-darwin-amd64.tgz",
        "9baf2bba0c2d8e7cf4e78e7a452cd69a045d4c02d4b46e2267d2bb8e5230bbe7",
    ),
    ("linux", "x86_64"): (
        "cloudflared-linux-amd64",
        "758796d8fdea3c095a6899865e50a7a80b99d12d63a6e0e881ac14dcb1da51c2",
    ),
    ("linux", "aarch64"): (
        "cloudflared-linux-arm64",
        "4dcab96c353485a9b7f3919c2762f2875560553469460c821a696b6f16e2d947",
    ),
}
MAX_BYTES = 200 * 1024 * 1024
INSTALL_SECONDS = 600
TAILSCALE = [
    "winget", "install", "--id", "Tailscale.Tailscale", "--exact", "--source", "winget",
    "--accept-source-agreements", "--accept-package-agreements", "--disable-interactivity",
]  # fmt: skip


class GetProblem(ToolDockError):
    """A program could not be downloaded or installed."""

    def __init__(self, message: str):
        super().__init__(INVALID_INPUT, message)


def own_cloudflared() -> Path:
    """Where ToolDock keeps its own copy. A new version gets a new name."""
    ending = ".exe" if sys.platform == "win32" else ""
    return data_folder() / "programs" / f"cloudflared-{VERSION}{ending}"


def get_cloudflared(on_progress: Callable[[int], None]) -> Path:
    """Download Cloudflare's program, check it and save it. Reports the progress in percent."""
    file = FILES.get((sys.platform, platform.machine().lower()))
    if file is None:
        raise GetProblem("Cloudflare has no program for this kind of computer.")
    name, checksum = file
    data = _download(ADDRESS.format(version=VERSION, name=name), on_progress)
    if name.endswith(".tgz"):
        data = _unpack(data)
    if hashlib.sha256(data).hexdigest() != checksum:
        raise GetProblem("The download was not the real program, so it was deleted. Try again.")
    target = own_cloudflared()
    target.parent.mkdir(parents=True, exist_ok=True)
    unfinished = target.with_name(f"{target.name}.new")
    unfinished.write_bytes(data)
    unfinished.chmod(0o755)
    os.replace(unfinished, target)
    for old in target.parent.glob("cloudflared-*"):
        if old != target:
            with contextlib.suppress(OSError):
                old.unlink()
    return target


def _download(address: str, on_progress: Callable[[int], None]) -> bytes:
    trust = ssl.create_default_context()
    trust.load_verify_locations(certifi.where())  # The packaged app may not find the system's own.
    received = io.BytesIO()
    try:
        with urllib.request.urlopen(address, timeout=30, context=trust) as answer:
            size = int(answer.headers.get("Content-Length") or 0)
            while part := answer.read(256 * 1024):
                received.write(part)
                if received.tell() > MAX_BYTES:
                    raise GetProblem("The download is larger than expected, so it was stopped.")
                on_progress(min(99, 100 * received.tell() // size) if size else 0)
    except OSError as error:
        log_error("download", error)
        raise GetProblem(
            "The download did not work. Check your internet connection and try again."
        ) from error
    return received.getvalue()


def _unpack(data: bytes) -> bytes:
    try:
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            return archive.extractfile("cloudflared").read()
    except (tarfile.TarError, KeyError, AttributeError, OSError) as error:
        raise GetProblem("The download is damaged. Try again.") from error


def install_tailscale() -> None:
    """Install Tailscale with the installer of Windows. Windows asks the user for permission."""
    by_hand = "Tailscale could not be installed. Get it from tailscale.com/download instead."
    if sys.platform != "win32":
        raise GetProblem("Get Tailscale from tailscale.com/download, then come back here.")
    try:
        done = subprocess.run(
            TAILSCALE,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=INSTALL_SECONDS,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        log_error("install tailscale", error)
        raise GetProblem(by_hand) from error
    if done.returncode:
        raise GetProblem(by_hand)
