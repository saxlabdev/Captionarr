"""The fan wiki of a show at Fandom: which one it is, and the names in its lists (decision 0021).

    find    the wiki that has pages for the characters of the show, whatever it is called
    names   its characters, places, groups and terms, with their other spellings

After ``glossary/wiki_discover.py`` and ``glossary/wiki_build.py`` of the owner's DubTitlerr at 6815448 (GPL-3.0). Only the
names of pages are read, and no article. Both functions are given how to ask, so nothing here connects to anything.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from difflib import SequenceMatcher

# ask(wiki, query, read) gives the wiki that answered and what ``read`` makes of it, or None if there is no such wiki.
Ask = Callable[[str, dict, Callable[[dict], object]], "tuple[str, object] | None"]

ADDRESSES = 30  # tried for one show
TITLES = 50  # that a wiki looks up in one request
LEAST, SURE = 3, 7  # characters that prove a wiki, and that end the search in a wiki of some size
FIRST = 6  # that prove it if all are first names alone. Every wiki about people may have an Anna, an Emma and a Leo
FULL = 150  # articles. A smaller one can be a forgotten double
REQUESTS = 150  # for the lists of one wiki
DEEP = 2  # lists below a list
PERSON = "character"
LISTS = {
    PERSON: ("Characters",),
    "place": ("Locations", "Places"),
    "group": ("Organizations", "Groups", "Factions", "Affiliations"),
    "term": ("Terminology", "Terms", "Magic", "Spells", "Items", "Objects", "Weapons", "Techniques", "Abilities", "Races",
             "Species", "Rules"),
}  # fmt: skip
OTHER = re.compile(r"galler|image|file|quote|template|stub|voice|actor|staff|real[ -]", re.IGNORECASE)  # no lists of names
LONG = str.maketrans("āēīōūĀĒĪŌŪ", "aeiouAEIOU")  # a subtitle has no signs for long vowels
ALIKE = 0.8  # from here on, another spelling of the same length is a wrong or an older one


# --- which wiki -----------------------------------------------------------------------------------------------------


def _words(title: str) -> list[str]:
    """The words of a title as an address can have them. A hyphen or an apostrophe inside a word is left out."""
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    return [w for word in plain.split() if (w := re.sub(r"[^a-z0-9]", "", word))]


def _forms(title: str) -> list[str]:
    split = re.sub(r"[-/;:.]", " ", title)
    return ["".join(_words(title)), "-".join(_words(split)), "-".join(_words(title))]


def addresses(titles: Sequence[str]) -> list[str]:
    """What the wiki could be called. The first title is that of the library, and of this one single words count too."""
    titles = [re.sub(r"\s*\((19|20)\d\d\)\s*$", "", t) for t in titles]
    out = [form for title in titles for form in _forms(title)]
    for title in titles:
        before, _, after = title.partition(": ")
        out += [form for part in (before, after) if after for form in _forms(part)]
    if words := _words(re.sub("-", " ", titles[0])) if titles else []:
        out += ["-".join(words[-n:]) for n in (3, 2) if len(words) > n] + [words[0], words[-1]]
    return [one for one in dict.fromkeys(out) if 1 < len(one) < 64][:ADDRESSES]


def _both_ways(cast: Iterable[str]) -> list[str]:
    """The names, and with the family name first, as some wikis have them."""
    names = [name for name in cast if not set(name) & set("|#<>[]{}")]
    return list(dict.fromkeys(way for name in names for way in (name, " ".join(reversed(name.split())))))[:TITLES]


def find(ask: Ask, titles: Sequence[str], cast: Sequence[str], known: str | None = None) -> str | None:
    """The wiki with the most of these characters. A wiki of another subject has none of them, so the address may be a
    guess. ``known`` is the wiki of the last time."""
    asked = _both_ways(cast)
    if not asked:
        return None
    query = {"meta": "siteinfo", "siprop": "statistics", "redirects": 1, "titles": "|".join(asked)}

    def read(answer: dict) -> tuple[int, int]:
        found = answer["query"]
        there = {page["title"] for page in found.get("pages", []) if not page.get("missing") and not page.get("invalid")}
        leads = {one["from"]: one["to"] for one in found.get("redirects", [])}
        full = any(" " in name and leads.get(name, name) in there for name in asked)
        return len(there) if len(there) >= (LEAST if full else FIRST) else 0, int(found["statistics"]["articles"])

    best, seen = (0, 0, ""), set()
    for one in dict.fromkeys([*([known] if known else []), *addresses(titles)]):
        if one in seen or (answer := ask(one, query, read)) is None:
            continue
        wiki, (there, articles) = answer
        seen |= {one, wiki}
        if there:
            best = max(best, (there, articles, wiki))
            if there >= SURE and articles >= FULL or wiki == known:
                break
    return best[2] or None


# --- its names ------------------------------------------------------------------------------------------------------


def _name(title: str) -> str:
    """The title of a page as a name: without what tells two pages apart, and without signs for long vowels."""
    return re.sub(r"\s*\([^()]*\)$", "", unicodedata.normalize("NFC", title)).translate(LONG).strip()


def _fits(name: str, kind: str) -> bool:
    if not name or "/" in name or name.startswith("List of ") or name in {one for of in LISTS.values() for one in of}:
        return False
    return kind == "place" or not re.search(r"['’]s ", name)  # "Mira's Lantern" is about a thing and does not name it


def _own(other: str, name: str) -> bool:
    """Whether another spelling is a name of its own, and not the same one wrong, in another order or a description."""
    words = other.split()
    if len(words) > 3 or not all(word[:1].isupper() for word in words) or sorted(words) == sorted(name.split()):
        return False
    return not _near(other, name)


def _near(other: str, name: str) -> bool:
    """Whether these are two spellings of one name, as far as the letters tell."""
    a, b = other.casefold(), name.casefold()
    return len(a.split()) == len(b.split()) and SequenceMatcher(None, a, b, False).ratio() >= ALIKE


def names(ask: Ask, wiki: str, known: Iterable[str] = ()) -> list[tuple[str, str]]:
    """The names in the lists of a wiki with their kind, the characters first. The lists nearest to the top are read first, so what a very
    large wiki has beyond ``REQUESTS`` is the least of it.

    ``known`` are the names of the other services. A redirect also leads from spellings that the wiki itself does not
    use, so one that is nearly a known name is left out. The title of a page is the wiki's own spelling and stays."""
    known = {name.casefold() for name in known}
    lists = {f"Category:{name}": kind for kind, of in LISTS.items() for name in of}

    def those(answer: dict) -> set[str]:
        # One without a page of its own is "missing", and can have members all the same.
        return {page["title"] for page in answer["query"]["pages"] if "categoryinfo" in page}

    def members(answer: dict):
        pages, more = answer.get("query", {}).get("pages", []), answer.get("continue")
        if "query" not in answer and not answer.get("batchcomplete"):  # which is what an empty list has
            raise ValueError
        found = [(p["ns"], p["title"], [r["title"] for r in p.get("redirects", [])]) for p in pages]
        if not (more is None or isinstance(more, dict) and more) or not all(isinstance(t, str) for _, title, others in found for t in (title, *others)):
            raise ValueError
        return found, more

    def got(query: dict, read):
        answer = ask(wiki, query, read)
        if answer is None:
            raise LookupError("the wiki is gone")
        return answer[1]

    there = got({"prop": "categoryinfo", "titles": "|".join(lists)}, those)
    todo = [(name, kind, DEEP) for name, kind in lists.items() if name in there]
    seen, left = {name for name, *_ in todo}, REQUESTS
    pages: dict[str, tuple[str, dict[str, None]]] = {}
    while todo and left:
        name, kind, deep = todo.pop(0)
        query = {"generator": "categorymembers", "gcmtitle": name, "gcmlimit": 500, "gcmtype": "page|subcat",
                 "prop": "redirects", "rdlimit": 500, "rdnamespace": 0}  # fmt: skip
        more: dict | None = {}
        while more is not None and left:
            left -= 1
            found, more = got(query | more, members)
            for space, title, others in found:
                if space == 0:
                    pages.setdefault(title, (kind, {}))[1].update(dict.fromkeys(others))
                elif space == 14 and deep and title not in seen and not OTHER.search(title):
                    seen.add(title)
                    todo.append((title, kind, deep - 1))
    order, out = list(LISTS), {}
    for title, (kind, others) in sorted(pages.items(), key=lambda one: order.index(one[1][0])):
        if _fits(name := _name(title), kind):
            also = [other for one in others if _fits(other := _name(one), kind) and _own(other, name)
                    and (other.casefold() in known or not any(_near(other, one) for one in known))]  # fmt: skip
            for one in (name, *also):
                out.setdefault(one, kind)
    return [(kind, name) for name, kind in out.items()]
