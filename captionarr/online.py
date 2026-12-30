"""The only module that connects to another computer, and only with a permission of :mod:`captionarr.sharing`.

It asks one address over https and gives back what came. It follows no redirect, because the permission is for one
recipient, and an answer has a largest size. No message holds what was asked or answered.
"""

from __future__ import annotations

import email.utils
import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .sharing import Share, Sharing

AGENT = "Captionarr (+https://github.com/saxlabdev/Captionarr)"
SCHEME = "https"
TIMEOUT = 30.0  # seconds without a byte
LARGEST = 8 << 20  # bytes of an answer
LATER = 3600.0  # seconds to leave a service alone if it does not say how long
SOON = 600.0  # after a failure that often passes, such as a network that is gone
LONGEST = 86400.0


class Unanswered(Exception):
    """There was no answer that can be used. ``wait`` is how many seconds not to ask again. With ``whole`` that is for
    everything at this service, and else only for the same question. ``status`` is the number it answered with, if it
    did, and ``sent`` whether it may have got the question."""

    def __init__(self, reason: str, wait: float = LATER, whole: bool = True, status: int | None = None,
                 sent: bool = True):  # fmt: skip
        super().__init__(reason)
        self.whole, self.status, self.sent = whole, status, sent
        self.wait = min(max(wait, 60.0), LONGEST)


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # which makes it an error


def _wait(headers) -> float:
    said = (headers.get("Retry-After") or "").strip()
    if said.isascii() and said.isdigit():
        return float(said[:9])
    try:
        return email.utils.parsedate_to_datetime(said).timestamp() - time.time()
    except (TypeError, ValueError, OverflowError):
        return LATER


def get(sharing: Sharing, share: Share, path: str, query: dict, accept: str, post: bool = False,
        key: str | None = None, timeout: float = TIMEOUT) -> bytes:  # fmt: skip
    """With ``post`` the query is sent as JSON, which some services want. ``key`` goes into the header and
    into no message. Raises ``Refused`` without a permission, and
    :class:`Unanswered` for everything that goes wrong."""
    url, headers, body = f"{SCHEME}://{share.address}{path}", {"User-Agent": AGENT, "Accept": accept}, None
    if post:
        headers["Content-Type"], body = "application/json", json.dumps(query).encode()
    else:
        url += "?" + urllib.parse.urlencode(query)
    if key is not None:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(url, data=body, headers=headers)
    with sharing.sending(share):
        try:
            with urllib.request.build_opener(_Stay).open(request, timeout=timeout) as answer:
                data = answer.read(LARGEST + 1)
        except urllib.error.HTTPError as error:
            with error:
                whole = error.code in (429, 503) or "Retry-After" in error.headers
                wait = _wait(error.headers) if whole or error.code < 500 else SOON
                raise Unanswered(f"the service answered {error.code}", wait, whole, error.code) from None
        except urllib.error.URLError as error:  # before the question was sent as a whole
            raise Unanswered(f"no answer: {type(error).__name__}", SOON, whole=False, sent=False) from None
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise Unanswered(f"no answer: {type(error).__name__}", SOON, whole=False) from None
        if len(data) > LARGEST:
            raise Unanswered("the answer is too large", whole=False)
        return data
