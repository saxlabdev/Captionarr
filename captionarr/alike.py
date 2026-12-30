"""What the repair is asked about a line: words that sound like one of the translation, and names that only that has.

    pairs   the words of a line that may be misheard, each with the word of the translation
    marks   these and the missing names for every line of an episode

A recogniser writes a word that sounds right, and the translation often has the one that was said. Most of the time it
has not, and the dub leaves many names out. So both are only questions for the model, and nothing is changed here.

The rules are from DubTitlerr (GPL-3.0, SaxxyToo/DubTitlerr at 68154488: pipeline/sound_alikes.py). It compares the
sound by Metaphone, and :func:`_sound` is a short form of that. It knows ordinary words from a dictionary, and here a word
is ordinary if the episode has it written small, or if it is a title.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from . import second

ALIKE = 0.85
SAME = 0.12  # more if both have the same sound
SOUNDS = 3  # signs of a sound at least that is proof by itself
MOST = 3  # for a line. More are another wording and no mishearing
LEAST = 3  # letters
# As DubTitlerr has them, and titles, which are written with a capital before a name.
SMALL = second.COMMON | frozenset("after any before being down some".split())
TITLES = frozenset(
    """captain king queen prince princess lord lady sir master mister miss missus madam doctor professor teacher commander
    general colonel major lieutenant sergeant corporal officer detective inspector chief president minister emperor
    empress duke duchess count countess baron baroness saint father mother brother sister uncle aunt grandpa grandma
    mr mrs ms dr""".split()
)
_WORD = re.compile(r"[^\W\d_][\w'’-]*")
_SOUNDS = [(re.compile(a), b) for a, b in (
    (r"^(?:[gkp]n|wr)", lambda m: m[0][1]), (r"mb$", "m"), (r"sch", "sk"), (r"t?ch|sh|[st]i(?=[ao])", "X"), (r"th", "0"),
    (r"ph|v", "f"), (r"d?g(?=[eiy])|j", "J"), (r"gh(?![aeiou])", ""), (r"c(?=[eiy])|z", "s"), (r"[cqg]", "k"), (r"x", "ks"),
    (r"d", "t"), (r"(?<!^)[hwy](?![aeiou])|(?<=[a-zX0J])h", ""), (r"(.)\1+", r"\1"), (r"(?<!^)[aeiou]", ""),
)]  # fmt: skip


@dataclass(frozen=True)
class Marks:
    pairs: tuple[tuple[str, str], ...] = ()  # what was heard, and the word of the translation
    absent: tuple[str, ...] = ()


def _bare(word: str) -> str:
    return re.sub(r"['’]s$", "", word)


def _key(word: str) -> str:
    return _bare(word.casefold()).replace("’", "'")


def pairs(text: str, meant: str) -> list[tuple[str, str]]:
    """The closest first."""
    line, other = ({_key(w): w for w in _WORD.findall(one)} for one in (text, meant))
    new = [k for k in other if k not in line and _telling(k)]
    found = []
    for heard in line:
        if heard in other or not _telling(heard):
            continue
        best = max(((_likeness(heard, k), k) for k in new if not _same_stem(heard, k)), default=(0.0, ""))
        if best[0] >= ALIKE:
            found.append((-best[0], line[heard], other[best[1]]))
    return [(heard, word) for _, heard, word in sorted(found)] if len(found) <= MOST else []


def marks(lines: Sequence, names: Iterable[str]) -> list[Marks]:
    """For every ``rewrite.Line`` of an episode. ``names`` are those that the second hearing was given."""
    said = [{_key(w) for w in _WORD.findall(one.text)} for one in lines]
    small = {_key(w) for one in lines for text in (one.text, one.meant) for w in _WORD.findall(text) if not w[0].isupper()}
    known = {_key(w) for name in names for w in _WORD.findall(name) if w[0].isupper()} - small - SMALL - TITLES
    out = []
    for n, one in enumerate(lines):
        # The translation often has a name one line earlier or later.
        lacks = known.difference(*said[max(0, n - 1) : n + 2])
        absent = dict.fromkeys(_bare(w) for w in _WORD.findall(one.meant) if w[0].isupper() and _key(w) in lacks)
        out.append(Marks(tuple(pairs(one.text, one.meant)), tuple(absent)[:MOST]))
    return out


def _telling(key: str) -> bool:
    return len(key) >= LEAST and key not in SMALL


def _likeness(a: str, b: str) -> float:
    sound = _sound(a)
    same = bool(sound) and sound == _sound(b)
    if same and len(sound) >= SOUNDS:
        return 1.0
    return _spelled(a, b) + (SAME if same else 0)


def _sound(key: str) -> str:
    """How a word sounds, without the vowels behind its first letter."""
    key = second._key(key)
    for letters, sign in _SOUNDS:
        key = letters.sub(sign, key)
    return key


def _same_stem(a: str, b: str) -> bool:
    """"walk" and "walked" are two wordings and no mishearing."""
    short, long = sorted((a, b), key=len)
    return len(short) >= 4 and len(long) - len(short) <= 3 and long.startswith(short[: max(4, len(short) - 1)])


def _spelled(a: str, b: str) -> float:
    """How alike two words are spelled, from 0 to 1, by Jaro and Winkler: the beginning counts more."""
    reach = max(len(a), len(b)) // 2 - 1
    free, hits = [True] * len(b), []
    for i, letter in enumerate(a):
        for j in range(max(0, i - reach), min(len(b), i + reach + 1)):
            if free[j] and b[j] == letter:
                free[j] = False
                hits.append(letter)
                break
    if not hits:
        return 0.0
    other = [letter for letter, still in zip(b, free, strict=True) if not still]
    moved = sum(x != y for x, y in zip(hits, other, strict=True)) // 2
    score = (len(hits) / len(a) + len(hits) / len(b) + (len(hits) - moved) / len(hits)) / 3
    first = next((n for n, (x, y) in enumerate(zip(a[:4], b[:4], strict=False)) if x != y), min(4, len(a), len(b)))
    return score + first * 0.1 * (1 - score) if score > 0.7 else score
