"""What may leave this computer: one permission for each recipient and purpose, and all of them are off.

A permission holds for exactly what the person read. If the address or what is sent changes, it is a new question. The
permissions are in ``access.db``, so neither a restored backup nor a new administrator has one from before.

Whoever adds a service adds it to ``KNOWN`` and connects through :mod:`captionarr.online`, which goes through
:meth:`Sharing.sending` before each connection, a repeated one included. See docs/PROVIDERS.md.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
from dataclasses import astuple, dataclass

from .access import Access, Refused


@dataclass(frozen=True)
class Share:
    recipient: str
    purpose: str
    address: str  # the name of the computer that gets it. "*." is for every one directly below
    sends: str  # what leaves, in words for a person

    @property
    def id(self) -> str:
        return hashlib.sha256(json.dumps(astuple(self)).encode()).hexdigest()

    @property
    def about(self) -> str:
        return f"{self.recipient}: {self.purpose}"


# Decision 0015
WIKIDATA = Share(
    "Wikidata", "character names", "query.wikidata.org",
    "The public number of a show or film, for example at TheTVDB. Like every website, it also sees your internet"
    " address, and that Captionarr is asking.",
)  # fmt: skip
ANN = Share(
    "Anime News Network", "character names", "cdn.animenewsnetwork.com",
    "The number of a show or film in its encyclopedia. Like every website, it also sees your internet address, and"
    " that Captionarr is asking.",
)  # fmt: skip

ANILIST = Share(  # decision 0018
    "AniList", "character names", "graphql.anilist.co",
    "The title and year of a show or film, or its public number there or at MyAnimeList. Like every website, it also"
    " sees your internet address, and that Captionarr is asking.",
)  # fmt: skip

# Decision 0021, for an installation with one user. Its purpose is another one, so the question at setup leaves it out.
FANDOM = Share(
    "Fandom", "names from the fan wiki of a show", "*.fandom.com",
    "Guesses at the address of the wiki, made of the titles of a show or film, and names of its characters, to see"
    " whether it is the right one. Then only the names of its pages are read. Like every website, it also sees your"
    " internet address, and that Captionarr is asking. Its terms forbid programs that read it. Allow this only if you"
    " are the only user here and accept that.",
)  # fmt: skip

OPENROUTER = Share(  # decision 0020
    "OpenRouter", "repair of misheard lines", "openrouter.ai",
    "All lines that were heard in an episode, the lines of its translation at the same moments, and names of its"
    " characters. No sound, title or file name. It passes them on to a company that runs the language model, and only to"
    " those that say they keep nothing for themselves. It costs money, from your own account there.",
)  # fmt: skip

KNOWN: tuple[Share, ...] = (WIKIDATA, ANN, ANILIST, FANDOM, OPENROUTER)
# What the page asks for by itself, in one question. Not Fandom: by decision 0021 it is not offered to everybody.
ASKED = ("character names", "repair of misheard lines")


@dataclass(frozen=True)
class Choice:
    id: str
    recipient: str
    purpose: str
    address: str
    sends: str
    allowed: bool
    asks: bool  # the page asks for it until somebody says yes or no


class Sharing:
    def __init__(self, access: Access, known: tuple[Share, ...] = KNOWN):
        self.access, self.known = access, known

    def allows(self, share: Share) -> bool:
        return share in self.known and self.access.permitted(share.id)

    def choices(self) -> tuple[Choice, ...]:
        return tuple(Choice(s.id, *astuple(s), self.access.permitted(s.id), self._asks(s)) for s in self.known)

    def _asks(self, share: Share) -> bool:
        return share.purpose in ASKED and not self.access.answered(share.id)

    def asks(self) -> bool:
        return any(map(self._asks, self.known))

    def choose(self, token: str, id: str, allow: bool) -> None:
        """Allowing needs the password of a short while ago. Taking it back does not."""
        share = next((s for s in self.known if s.id == id), None)
        if share is None:
            raise Refused("share")
        self.access.permit(token, share.id, share.about, allow)

    @contextlib.contextmanager
    def sending(self, share: Share):
        """Around one connection. Without a permission, or if it cannot be recorded, nothing inside is reached."""
        if not self.allows(share):
            raise Refused("permission")
        with self.access.record.doing("send", about=share.about):
            yield
