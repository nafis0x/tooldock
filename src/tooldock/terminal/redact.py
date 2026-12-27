"""Hides passwords and keys in logs. It knows common patterns, so it cannot catch everything."""

import os
import re

HIDDEN = "[hidden]"
KNOWN_KEYS = re.compile(
    r"\b(?:sk-[\w-]{16,}|gh[pousr]_\w{6,}|github_pat_\w{6,}|glpat-[\w-]{16,}|npm_[A-Za-z0-9]{20,}"
    r"|xox[abeprs]-[\w-]{10,}|A(?:KIA|SIA)[A-Z0-9]{16}|AIza[\w-]{30,}|[rs]k_(?:live|test)_\w{16,}"
    r"|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*)"
)
NAMED_VALUES = re.compile(
    r"""((?:password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)["']?\s*[:=]\s*["']?)"""
    r"""(?!\[hidden\])([^\s"',;()\[\]{}]{6,})(?![\w(])""",
    re.IGNORECASE,
)
AUTHORIZATION = re.compile(r"(\b(?:bearer|basic)\s+)([\w.+/=~-]{12,})", re.IGNORECASE)
ADDRESS_LOGIN = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@]*:)([^\s@/]+)(@)", re.IGNORECASE)
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL", re.IGNORECASE)


class Redactor:
    """Cleans one log, line by line."""

    def __init__(self):
        # Values of environment variables such as API_TOKEN are hidden wherever they appear.
        values = {
            value
            for name, value in os.environ.items()
            if SECRET_NAME.search(name) and len(value) >= 8
        }
        self._values = sorted(values, key=len, reverse=True)
        self._in_private_key = False

    def clean(self, line: str) -> str:
        if self._in_private_key:
            self._in_private_key = "-----END" not in line
            return HIDDEN
        if "-----BEGIN" in line and "PRIVATE KEY" in line:
            self._in_private_key = "-----END" not in line
            return HIDDEN
        for value in self._values:
            line = line.replace(value, HIDDEN)
        line = KNOWN_KEYS.sub(HIDDEN, line)
        line = ADDRESS_LOGIN.sub(rf"\1{HIDDEN}\3", line)
        line = AUTHORIZATION.sub(rf"\1{HIDDEN}", line)
        return NAMED_VALUES.sub(rf"\1{HIDDEN}", line)

    def clean_text(self, text: str) -> str:
        return "\n".join(self.clean(line) for line in text.split("\n"))
