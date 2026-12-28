"""Hears on another computer of the same operator, with the service of :mod:`captionarr.ear`.

:class:`Remote` is a :class:`speech.Recognizer`, so the words are kept, continued and reused as if they were heard
here. If the service cannot hear now, it raises :class:`Away`: the pieces that were heard stay, and the same call goes
on later. It never hears here instead.

It connects only inside ``sending``, which is ``Sharing.sending`` for this address. Plain HTTP goes only to an address
of the home network or of this computer.

The setting is two variables: ``CAPTIONARR_SPEECH``, the address, and ``CAPTIONARR_SPEECH_KEY``, the file with the key.
Without the first one nothing here is used.
"""

from __future__ import annotations

import contextlib
import http.client
import ipaddress
import json
import os
import pathlib
import socket
import time
import urllib.parse
from collections.abc import Callable, Iterable, Mapping
from contextlib import AbstractContextManager
from dataclasses import asdict

from . import ear, sharing, signing
from .access import Access
from .recognition import Request, Word
from .sharing import Share
from .speech import Limits, Passage, Recognizer
from .store import StoreError

SETTING, KEY = "CAPTIONARR_SPEECH", "CAPTIONARR_SPEECH_KEY"
HOME = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "::1/128", "fc00::/7")]
CONNECT = 10.0  # seconds
HEAR = 1800.0  # seconds for one piece. A computer that is switched off is noticed long before
LARGEST = 16 << 20  # bytes of an answer
NOW = {"busy", "changed"}  # reasons that can pass


class Away(Exception):
    """The work can go on later. ``reason`` is "away" (no answer), "busy", "changed" (another version or model since
    the first question), "clock" (the two clocks differ) or "refused" (an answer without the key)."""

    def __init__(self, reason: str):
        super().__init__(f"the speech service cannot hear now: {reason}")
        self.reason = reason

    @property
    def passes(self) -> bool:
        """Whether it can pass by itself. A wrong key and a wrong clock do not, so a person has to be told."""
        return self.reason in NOW | {"away"}


class Broken(StoreError):
    """The service answered that it cannot do this, so asking again is of no use before somebody looks."""


class NoKey(Broken):
    """The setting for the key names no file with one, so the service cannot be asked."""

    reason = "refused"  # for a person it is the same as a wrong one


def share(address: str) -> Share:
    return Share(
        "Your own speech service", "speech", address,
        "The sound of episodes in pieces, and character names if name correction is on. It is your own computer. At an"
        " http address, whoever can listen in your network can read both and the words.",
    )  # fmt: skip


def _split(address: str) -> tuple[str, str, int]:
    try:
        parts = urllib.parse.urlsplit(address)
        port = parts.port or (443 if parts.scheme == "https" else ear.PORT)
    except ValueError:
        parts = None
    if not parts or parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
        raise ValueError("the address of the speech service is http:// or https://, a name and a port")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("the address of the speech service ends after the port")
    return parts.scheme, parts.hostname, port



def address(environ: Mapping[str, str] = os.environ) -> str | None:
    """The address of the setting, always written in the same way, or ``None`` without one."""
    if not (given := environ.get(SETTING, "").strip()):
        return None
    scheme, host, port = _split(given)
    return f"{scheme}://{f'[{host}]' if ':' in host else host}:{port}"


def known(environ: Mapping[str, str] = os.environ) -> tuple[Share, ...]:
    """Everything that something could be sent to on this installation."""
    where = address(environ)
    return (*sharing.KNOWN, share(where)) if where else sharing.KNOWN


def chosen(state, here: Callable[..., Recognizer], environ: Mapping[str, str] = os.environ) -> Callable[..., Recognizer]:
    """What makes a recogniser: ``here`` without the setting, or else the service, and then never ``here``.

    ``state`` is the folder whose page Access has the permission."""
    where = address(environ)
    if where is None:
        return here
    try:
        key = pathlib.Path(environ.get(KEY, "")).read_text("utf-8")
        signing.checked(key)
    except (OSError, ValueError):
        raise NoKey(f"{KEY} does not name a file with the key of the speech service") from None

    @contextlib.contextmanager
    def sending():
        if not os.path.isfile(os.path.join(state, "access.db")):  # do not make one only to find nothing in it
            raise sharing.Refused("permission")
        one = share(where)
        with sharing.Sharing(Access(state), (one,)).sending(one):
            yield

    return lambda **how: Remote(where, key, sending, **how)


class Remote:
    def __init__(
        self,
        address: str,
        key: str,
        sending: Callable[[], AbstractContextManager],
        *,
        language: str = "en",
        prompt: str = "",
        names: Iterable[str] = (),
        clock: Callable[[], float] = time.time,
    ):
        self._where, self._key, self.sending, self.clock = _split(address), signing.checked(key), sending, clock
        if isinstance(names, str):
            raise ValueError("names are a list, not one text")
        self._given = {"language": language, "prompt": prompt, "names": list(names)}
        self._request: Request | None = None
        self.left_out: tuple[str, ...] = ()

    def request(self) -> Request:
        if self._request is None:
            self._request = self._ask()
        return self._request

    def hear(self, samples: bytes) -> list[Word | Passage | Limits]:
        asked = self.request()
        if self._ask() != asked:  # before any sound leaves
            raise Away("changed")
        said = self._post("/hear", {"given": self._given, "request": asdict(asked)}, samples)
        try:
            return ear.unpacked(said["heard"])
        except (ValueError, TypeError, KeyError):
            raise Broken("the speech service gave an answer of another form") from None

    def _ask(self) -> Request:
        said = self._post("/ask", {"given": self._given})
        try:
            asked, self.left_out = Request(**said["request"]), tuple(map(str, said["left_out"]))
        except (TypeError, KeyError):
            raise Broken("the speech service gave an answer of another form") from None
        return asked

    def _connect(self) -> http.client.HTTPConnection:
        scheme, host, port = self._where
        if scheme == "https":
            link = http.client.HTTPSConnection(host, port, timeout=CONNECT)
        else:
            found = {row[4][0] for row in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
            if not all(any(ipaddress.ip_address(a) in net for net in HOME) for a in found):
                raise Broken("plain http is only for an address of the home network")
            link = http.client.HTTPConnection(sorted(found)[0], port, timeout=CONNECT)  # and not looked up again
        link.connect()
        link.sock.settimeout(HEAR)
        link.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        for name, value in (("TCP_KEEPIDLE", 30), ("TCP_KEEPINTVL", 10), ("TCP_KEEPCNT", 3)):
            if hasattr(socket, name):
                link.sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, name), value)
        return link

    def _post(self, path: str, about: dict, samples: bytes = b"") -> dict:
        body = json.dumps(about).encode() + b"\n" + samples
        headers = signing.question(self._key, path, body, self.clock())
        with self.sending():
            try:
                with contextlib.closing(self._connect()) as link:
                    link.request("POST", path, body, headers)
                    answer = link.getresponse()
                    status, sign, data = answer.status, answer.getheader(signing.SIGN), answer.read(LARGEST + 1)
            except (OSError, http.client.HTTPException):
                raise Away("away") from None
        if not signing.is_answer(self._key, headers[signing.ONCE], status, data, sign):
            said = {}
            with contextlib.suppress(ValueError, AttributeError):
                said = json.loads(data).get("reason")
            # Nobody signed this, so it can only choose between two words that both mean waiting.
            raise Away("clock" if said == "clock" else "refused")
        try:
            said = json.loads(data)
            if status == 200:
                return said
            reason = str(said["reason"])
        except (ValueError, TypeError, KeyError):
            raise Broken("the speech service gave an answer of another form") from None
        if reason in NOW:
            raise Away(reason)
        raise Broken(f"the speech service cannot do this: {reason[:60]}")
