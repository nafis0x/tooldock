"""Pairing codes: proof that the person in the browser can also see this computer's screen."""

import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # Without letters and numbers that look alike.
LENGTH = 8
VALID_SECONDS = 600
MAX_WRONG_TRIES = 5


@dataclass
class Pairing:
    """One code and the folders it gives access to."""

    code: str
    folders: list[str]
    expires: float
    wrong_tries: int = field(default=0)

    @property
    def shown(self) -> str:
        return f"{self.code[:4]}-{self.code[4:]}"


class PairingDesk:
    """Holds at most one code at a time. Codes are never saved to disk."""

    def __init__(self, on_change: Callable[[], None] = lambda: None):
        self.on_change = on_change  # Called when a code appears or stops working.
        self._current: Pairing | None = None
        self._lock = threading.Lock()

    def create(self, folders: list[str]) -> Pairing:
        code = "".join(secrets.choice(LETTERS) for _ in range(LENGTH))
        with self._lock:
            self._current = pairing = Pairing(code, folders, time.time() + VALID_SECONDS)
        end = threading.Timer(max(VALID_SECONDS, 0) + 1, self.on_change)
        end.daemon = True
        end.start()
        self.on_change()
        return pairing

    def current(self) -> Pairing | None:
        with self._lock:
            if self._current is not None and self._current.expires < time.time():
                self._current = None
            return self._current

    def cancel(self) -> None:
        with self._lock:
            had_code, self._current = self._current is not None, None
        if had_code:
            self.on_change()

    def use(self, typed: str) -> Pairing | None:
        """Return the pairing if the code is right. A code works only once."""
        pairing = self._check(typed)
        if self.current() is None:
            self.on_change()
        return pairing

    def _check(self, typed: str) -> Pairing | None:
        cleaned = "".join(character for character in typed.upper() if character.isalnum())
        with self._lock:
            pairing = self._current
            if pairing is None or pairing.expires < time.time():
                self._current = None
                return None
            if secrets.compare_digest(cleaned.encode(), pairing.code.encode()):
                self._current = None
                return pairing
            pairing.wrong_tries += 1
            if pairing.wrong_tries >= MAX_WRONG_TRIES:
                self._current = None
            return None
