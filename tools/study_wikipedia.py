"""Extract candidate glossary spellings from saved English Wikipedia pages.

    python3 -B tools/study_wikipedia.py PAGE.json [PAGE.json ...] > titles.json

Use MediaWiki Action API parse responses with formatversion=2 and text|revid.
The output is a titles file for study_terms.py. The input files hold the article
titles and revision IDs for attribution and reproducibility. This tool makes
no requests and needs no captions.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

if __package__:
    from . import study_names, study_terms
else:
    import study_names
    import study_terms

InvalidInput = study_terms.InvalidInput
HEADINGS = {
    "character": {"character", "characters", "main characters", "supporting characters"},
    "setting": {"setting", "settings", "world"},
    "place": {"geography", "location", "locations", "place", "places", "kingdoms"},
    "group": {"organizations", "organisations", "groups", "factions", "affiliations"},
    "phrase": {"terms", "terminology", "glossary", "items", "magic", "spells", "weapons", "abilities"},
}
ROLE = {heading: kind for kind, headings in HEADINGS.items() for heading in headings}
SKIP_HEADING = re.compile(
    r"\b(?:cast|actors?|staff|credits|production|publication|reception|adaptations?|"
    r"media|episodes?|soundtracks?|music|notes|references|biblio\w*|gallery|external links|see also)\b"
)
GROUP = re.compile(r"\b(?:agency|battalion|bureau|clan|company|corps|council|crew|guild|league|regiment|syndicate)$", re.I)
PLACE = re.compile(r"^kingdom of\b|\b(?:bay|city|city-state|continent|district|harbor|islands?|kingdoms?|"
                   r"mountains?|ocean|port|province|quay|region|sea|town|valley|village)$", re.I)
CHARACTER_LIST = re.compile(r"^list of\b.*\bcharacters\b", re.I)
INHABITANTS = re.compile(r"\s+(?:inhabitants|residents)$", re.I)
GENERIC_GROUP = re.compile(r"\b(?:characters|inhabitants|residents|species|other|miscellaneous)\b", re.I)
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
SKIP_TAG = {"aside", "figcaption", "figure", "footer", "nav", "script", "style", "sup", "table"}
SKIP_CLASS = {"hatnote", "mw-editsection", "mw-references-wrap", "navbox", "reference", "toc"}


def name(text):
    """An English spelling, without a Wikipedia disambiguation or pronunciation note."""
    text = " ".join(unicodedata.normalize("NFC", text).split())
    text = re.split(r"\s*\(", text, maxsplit=1)[0].strip(" ,;:.")
    letters = [c for c in text if c.isalpha()]
    if not letters or not any(c.isupper() for c in letters) or len(text.split()) > 6:
        return None
    if any(not (c.isalpha() or c in " -‐–'’") for c in text):
        return None
    if any("LATIN" not in unicodedata.name(c, "") for c in letters):
        return None
    return text


@dataclass
class Block:
    tag: str
    text: list[str] = field(default_factory=list)
    lead: list[str] = field(default_factory=list)


@dataclass
class Frame:
    tag: str
    blocked: bool
    block: Block | None = None
    leading: Block | None = None


class Article(HTMLParser):
    def __init__(self, title):
        super().__init__()
        self.character_list = bool(CHARACTER_LIST.search(title))
        self.frames: list[Frame] = []
        self.sections: list[tuple[int, str | None]] = []
        self.found = {kind: {} for kind in study_terms.KINDS}

    def remember(self, kind, text):
        if spelling := name(text):
            if kind == "setting":
                if GROUP.search(spelling):
                    kind = "group"
                elif PLACE.search(spelling):
                    kind = "place"
                else:
                    kind = "phrase"
            self.found[kind].setdefault(spelling.casefold(), spelling)

    def active_block(self):
        return next((f.block for f in reversed(self.frames) if f.block is not None), None)

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            if tag == "br":
                self.handle_data(" ")
            return
        classes = set((dict(attrs).get("class") or "").split())
        blocked = bool((self.frames and self.frames[-1].blocked) or tag in SKIP_TAG or classes & SKIP_CLASS)
        if blocked:
            self.frames.append(Frame(tag, True))
            return
        block = Block(tag) if tag in {"h1", "h2", "h3", "h4", "h5", "h6", "dt", "li", "p"} else None
        owner = self.active_block() if tag in {"b", "strong"} else None
        leading = owner if owner is not None and not any(part.strip() for part in owner.text) else None
        self.frames.append(Frame(tag, False, block, leading))

    def handle_endtag(self, tag):
        for depth in range(len(self.frames) - 1, -1, -1):
            if self.frames[depth].tag == tag:
                for frame in reversed(self.frames[depth:]):
                    if frame.block:
                        self.finish(frame.block)
                del self.frames[depth:]
                return

    def handle_data(self, data):
        if self.frames and not self.frames[-1].blocked and (block := self.active_block()):
            block.text.append(data)
            if any(frame.leading is block for frame in self.frames):
                block.lead.append(data)

    def heading(self, level, text):
        while self.sections and self.sections[-1][0] >= level:
            self.sections.pop()
        heading = text.casefold()
        parent = self.sections[-1][1] if self.sections else None
        if heading in ROLE:
            kind = ROLE[heading]
        elif SKIP_HEADING.search(heading) or heading in {"contents", "plot", "themes"}:
            kind = None
        elif self.character_list and (not self.sections or parent == "character"):
            kind = "character"
            if INHABITANTS.search(text):
                self.remember("place", INHABITANTS.sub("", text))
            elif level >= 3 and not GENERIC_GROUP.search(heading):
                self.remember("character", text)
        else:
            kind = parent
        self.sections.append((level, kind))

    def finish(self, block):
        text = " ".join("".join(block.text).split())
        if block.tag.startswith("h"):
            self.heading(int(block.tag[1]), text)
            return
        kind = self.sections[-1][1] if self.sections else None
        if kind is None:
            return
        if block.tag == "dt":
            self.remember(kind, text)
        elif kind == "character":
            self.remember(kind, "".join(block.lead))
        else:
            self.remember(kind, "".join(block.lead))
            words = study_names.words_of([text])
            for _, spelling in study_terms.said(words, {}).places:
                self.remember(kind, spelling)


def collect(pages):
    names = {kind: {} for kind in study_terms.KINDS}
    for payload in pages:
        try:
            title = payload["parse"]["title"]
            version = payload["parse"]["revid"]
            html = payload["parse"]["text"]
        except (KeyError, TypeError):
            raise InvalidInput("invalid_wikipedia_page") from None
        if not isinstance(title, str) or type(version) is not int or version < 1 or not isinstance(html, str):
            raise InvalidInput("invalid_wikipedia_page")
        article = Article(title)
        article.feed(html)
        article.close()
        for kind, entries in article.found.items():
            for key, spelling in entries.items():
                names[kind].setdefault(key, spelling)
    return {kind: sorted(entries.values(), key=str.casefold) for kind, entries in names.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pages", nargs="+", type=Path)
    args = parser.parse_args(argv)
    try:
        result = collect(json.loads(file.read_text(encoding="utf-8")) for file in args.pages)
    except (OSError, ValueError):
        print("error: invalid_wikipedia_page", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
