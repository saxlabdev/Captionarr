"""How two computers of one operator prove to each other who is asking and who is answering.

Both know one key, and it is never sent. A listener can read what goes over plain HTTP, but cannot ask, cannot send the
same question again and cannot change an answer. The digest of the body is signed, so a body that nobody signed for is
never read.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass

VERSION = "captionarr-speech-1"
TIME, ONCE, DIGEST, SIGN = (f"X-Captionarr-{name}" for name in ("Time", "Once", "Digest", "Sign"))
DRIFT = 300  # seconds that the two clocks may differ
SHORTEST = 32  # characters of a key
METHOD = "POST"  # the only one there is


class Rejected(Exception):
    """``reason`` is "key", or for whoever has the key "clock" or "repeated"."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def new_key() -> str:
    return secrets.token_urlsafe(32)


def checked(key: str) -> bytes:
    key = key.strip()
    if len(key) < SHORTEST or not key.isascii() or not key.isprintable():
        raise ValueError(f"the key needs at least {SHORTEST} plain characters")
    return key.encode()


def _sign(key: bytes, *parts: str) -> str:
    return hmac.new(key, "\n".join((VERSION, *parts)).encode(), hashlib.sha256).hexdigest()


def _same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8", "replace"), b.encode("utf-8", "replace"))


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def question(key: bytes, path: str, body: bytes, now: float) -> dict[str, str]:
    at, once, what = str(int(now)), secrets.token_hex(16), digest(body)
    return {TIME: at, ONCE: once, DIGEST: what, SIGN: _sign(key, "question", METHOD, path, at, once, what)}


def answer(key: bytes, once: str, status: int, body: bytes) -> dict[str, str]:
    return {SIGN: _sign(key, "answer", once, str(status), digest(body))}


def is_answer(key: bytes, once: str, status: int, body: bytes, sign: str | None) -> bool:
    return _same(sign or "", _sign(key, "answer", once, str(status), digest(body)))


@dataclass(frozen=True)
class Asked:
    once: str
    digest: str


class Guard:
    """Lets each signed question in once. It forgets after a restart, so then a listener could repeat one of the last
    minutes. That gives only the same answer again, to somebody who could read it the first time."""

    def __init__(self, key: str, clock: Callable[[], float] = time.time):
        self.key, self.clock = checked(key), clock
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def admit(self, path: str, headers: Mapping[str, str]) -> Asked:
        """Looks only at the headers, before anything else is read."""
        at, once, what, sign = (headers.get(name) or "" for name in (TIME, ONCE, DIGEST, SIGN))
        if not _same(sign, _sign(self.key, "question", METHOD, path, at, once, what)):
            raise Rejected("key")
        now = self.clock()
        if not at.isdecimal() or abs(now - int(at[:12])) > DRIFT:
            raise Rejected("clock")
        with self._lock:
            self._seen = {o: t for o, t in self._seen.items() if now - t <= 2 * DRIFT}
            if once in self._seen:
                raise Rejected("repeated")
            self._seen[once] = now
        return Asked(once, what)
