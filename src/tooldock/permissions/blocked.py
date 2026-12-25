"""Lists places that often hold secrets. ToolDock never opens or shows them."""

from pathlib import PurePath

from tooldock.system.paths import data_folder

BLOCKED_NAMES = {
    ".ssh",
    ".gnupg",
    ".aws",
    ".azure",
    ".kube",
    ".docker",
    ".env",
    ".netrc",
    "_netrc",
    ".npmrc",
    ".pypirc",
    ".git-credentials",
    ".password-store",
    ".mozilla",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
}
BLOCKED_ENDINGS = (".pem", ".key", ".pfx", ".p12", ".ppk", ".kdbx", ".keystore")
BROWSER_PROFILES = (
    ("google", "chrome"),
    ("google", "chrome beta"),
    ("microsoft", "edge"),
    ("mozilla", "firefox"),
    ("bravesoftware", "brave-browser"),
    ("opera software",),
    ("vivaldi",),
    ("application support", "firefox"),
    (".config", "google-chrome"),
    (".config", "chromium"),
)


def is_blocked(path: str | PurePath) -> bool:
    """Say whether any part of a real, full path is a known secret location."""
    parts = tuple(part.casefold() for part in PurePath(path).parts)
    for part in parts:
        if part in BLOCKED_NAMES or part.startswith(".env.") or part.endswith(BLOCKED_ENDINGS):
            return True
    for profile in BROWSER_PROFILES:
        size = len(profile)
        if any(parts[at : at + size] == profile for at in range(len(parts) - size + 1)):
            return True
    own = tuple(part.casefold() for part in data_folder().resolve().parts)
    return parts[: len(own)] == own
