"""Where a second hearing, which was given names, has other words. Each such place is a doubt for ``repair``.

The first hearing is the subtitle. The second one also writes names that nobody says, so nothing is taken from it but
what stands *in place of* words that the first one heard: one word for one word at a sent name, and anything else only
if the translation speaks for it. Nothing is added where the first heard nothing.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import unicodedata
from collections.abc import Iterable, Sequence

from .names import SMALL, _bare, _tokens
from .recognition import Word
from .repair import Answer, Candidate, Doubt, Question, Reading, Unavailable

REASON = "a second hearing that was given names has a name here"
OTHER = "a second hearing has other words here"
NEAR = "this is nearly a sent name"
NEARLY = 0.70  # as alike as this to one sent name at least
SHORT = 4  # letters of such a name at least
SOUNDS = 3  # signs that are left of a word at least, to compare how it sounds
SPELLED = (("ph", "f"), ("th", "t"), ("sch", "s"), ("sh", "s"), ("ch", "k"), ("ck", "k"), ("c", "k"), ("q", "k"),
           ("x", "ks"), ("w", "v"))  # fmt: skip
VOICED = str.maketrans("dbgvzyj", "tpkfsii")  # letters that are easily heard as each other
REPLACED = 4  # words of the first hearing at most
LONGER = 1  # words more than it replaces at most
HEARD = 2  # words at least, to take the second hearing where the translation says nothing
ALIKE = 0.90  # and the two have to be less alike than this
# Words that two sentences share by chance.
COMMON = frozenset(
    """a an the and or but so if of to in on at for from with by as is are was were be been am do does did have has had
    will would can could should may might must not no yes i you he she it we they me him her us them my your his its our
    their this that these those what who when where why how there here just then than too very up out all one get got go
    going know like well right let come came now oh hey okay about into over back been really gonna wanna it's i'm you're
    don't that's""".split()
)


def _key(text: str) -> str:
    """A word for comparing two hearings: letters and digits, without case, accents or a possessive ending."""
    text = unicodedata.normalize("NFKC", _bare(text)).replace("’", "'").casefold().removesuffix("'s")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if c.isalnum())


def _pieces(texts: Iterable[str]) -> set[str]:
    """The keys of the words, also of those behind a hyphen: a stammer or an ending can stand before or after a name."""
    return {_key(piece) for text in texts for piece in (text, *text.split("-"))}


def doubts(
    first: Sequence[Word], second: Sequence[Word], names: Iterable[str], *, others: bool = False
) -> tuple[Doubt, ...]:
    """The doubts about the words of the ``first`` hearing. ``names`` are those that the second one was given. With
    ``others``, places without a name are doubts too, for :class:`Translated`.

    This is the rule of the test "Name corrections" in docs/benchmarks/README.md. The words come without the marks
    around them, because ``repair`` keeps the marks of the first hearing."""
    parts = _pieces(part for name in names for part in name.split()) - SMALL - {""}
    a, b = _tokens(first), _tokens(second)
    out = []
    matcher = difflib.SequenceMatcher(None, [_key(t.text) for t in a], [_key(t.text) for t in b], autojunk=False)
    for kind, i, i_end, j, j_end in matcher.get_opcodes():
        heard, other = i_end - i, j_end - j
        if kind != "replace" or heard > REPLACED or other > heard + LONGER:
            continue
        # A name that the first one has too is right already. "O-Orrin" is a stammer and stays.
        named = not parts.isdisjoint(_pieces(t.text for t in b[j:j_end]) - _pieces(t.text for t in a[i:i_end]))
        if not (named or others):
            continue
        if not any(_bare(t.text) for t in a[i:i_end]):  # only a mark, so a word would be added
            continue
        text = _bare(" ".join(t.text for t in b[j:j_end]))
        if text:
            out.append(Doubt(a[i].first, a[i_end - 1].last, REASON if named else OTHER, (Candidate(text, "hearing"),)))
    return tuple(out)


class Names:
    """A ``repair.Chooser`` without a model, for the doubts above.

    It takes one word for one word. Everything else stays open for a person, since a name says nothing about the words
    beside it: "no Orange" must not become "yes Orrin"."""

    name = "names of a second hearing 1"

    def choose(self, question: Question) -> Answer:
        options = question.candidates
        if len(options) != 1 or options[0].source != "hearing":
            raise Unavailable
        if len(question.heard.split()) != 1 or len(options[0].text.split()) != 1:  # pieces of a word are one already
            raise Unavailable
        return Answer(0, "a sent name stands here in place of one word")


def _words(text: str) -> list[str]:
    """The words without accents, which one of the two hearings or the translation can leave away."""
    text = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", text).replace("’", "'"))
    return re.findall(r"[A-Za-z0-9']+", "".join(c for c in text if not unicodedata.combining(c)))


def _stem(word: str) -> str:
    """Without a simple ending, so that "ships" and "ship" are the same."""
    word = word.lower()
    return re.sub(r"('s|ing|ed|es|s)$", "", word) if len(word) > 4 else word


def _telling(texts: Iterable[str]) -> set[str]:
    """The different words that say something about the meaning."""
    return {_stem(w) for text in texts for w in _words(text) if w.lower() not in COMMON}


def _unlike(heard: str, other: str) -> bool:
    a, b = ("".join(c for c in text.casefold() if c.isalnum()) for text in (heard, other))
    return len(heard.split()) >= HEARD and difflib.SequenceMatcher(None, a, b).ratio() < ALIKE


class Translated(Names):
    """A ``repair.Chooser`` without a model that also decides by the translated lines of the moment.

    One word for one word at a name is taken as before. Elsewhere the hearing that shares more telling words with the
    lines wins. If neither does, two or more heard words give way to clearly other ones. ``names`` are those that the
    second hearing was given: one that the lines do not have is no evidence, because it was told to that hearing.

    This is rule R of the test "Translation rule" in docs/benchmarks/README.md."""

    def __init__(self, names: Iterable[str]):
        parts = sorted({w for name in names for w in _words(name) if w.lower() not in SMALL})
        self.told = {_stem(w) for w in parts}
        self.name = "translated lines 1 " + hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:16]

    def choose(self, question: Question) -> Answer:
        named = question.reason == REASON
        if named:
            try:
                return super().choose(question)
            except Unavailable:
                pass
        if len(question.candidates) != 1 or question.candidates[0].source != "hearing":
            raise Unavailable
        other, lines = question.candidates[0].text, question.translation
        a, b, meant = _telling([question.heard]), _telling([other]), _telling(lines)
        for_other, for_heard = len((b - a) & meant), len((a - b) & meant)
        take = for_other > for_heard if for_other != for_heard else _unlike(question.heard, other)
        if take and not (lines and self._only_told(question.heard, other, lines)):
            return Answer(0, "the translation speaks for it" if for_other else "clearly other words were heard again")
        if named:  # it stays open for a person, as without a translation
            raise Unavailable
        return Answer(None, "nothing speaks for the second hearing")

    def _only_told(self, heard: str, other: str, lines: Iterable[str]) -> bool:
        """Whether it brings a sent name that the lines do not have. A common word is one if it has a capital."""
        new = {_stem(w) for w in _words(other) if w.lower() not in COMMON or w[0].isupper()}
        known = {_stem(w) for text in (heard, *lines) for w in _words(text)}
        return bool(new & self.told - known)


def _sound(key: str) -> str:
    """Roughly how a word sounds: its consonants, with those that are easily mixed up as one, and whether it begins
    with a vowel."""
    for letters, sign in SPELLED:
        key = key.replace(letters, sign)
    key = re.sub(r"(.)\1+", r"\1", key.translate(VOICED))
    return ("a" if key[:1] in tuple("aeiou") else "") + re.sub("[aeiouh]", "", key)


def near(first: Sequence[Word], names: Iterable[str], taken: Iterable[Reading] = ()) -> tuple[Doubt, ...]:
    """Single words with a capital that are spelled nearly like one of the sent ``names`` or sound like one, for
    :class:`Spelled`. Both hearings can have such a word, and then :func:`doubts` finds nothing. What is ``taken``
    already is left alone."""
    parts = [part for name in names for part in name.split()]
    known = {_key(part) for part in parts}
    whole = {key: part for part in parts if len(key := _key(part)) >= SHORT}
    settled = {n for r in taken for n in range(r.first, r.last + 1)}
    out = []
    for token in _tokens(first):
        text = _bare(token.text)
        key = _key(text)
        if not text[:1].isupper() or key in known or " " in text or "-" in text:
            continue
        if not settled.isdisjoint(range(token.first, token.last + 1)):
            continue
        spelled = [n for n in whole if difflib.SequenceMatcher(None, key, n, autojunk=False).ratio() >= NEARLY]
        sound = _sound(key)
        same = [n for n in whole if _sound(n) == sound] if len(sound) >= SOUNDS else []
        # Each only if it is one name. They can be two, and then the translation decides.
        found = dict.fromkeys(n for one in (spelled, same) if len(one) == 1 for n in one)
        if found:
            ending = "'s" if re.search(r"['’]s$", text) else ""
            options = tuple(Candidate(whole[n] + ending, "glossary") for n in found)
            out.append(Doubt(token.first, token.last, NEAR, options))
    return tuple(out)


class Spelled:
    """A ``repair.Chooser`` without a model, for :func:`near`. It takes the first name that a translated line of the
    moment has, if no line has the heard word. The spelling is the sent one.

    These are the rules of the tests "Near names" and "Same sound" in docs/benchmarks/README.md."""

    name = "near spelling or sound of a sent name 2"

    def choose(self, question: Question) -> Answer:
        if not question.candidates or any(c.source != "glossary" for c in question.candidates):
            raise Unavailable
        said = {_key(w) for line in question.translation for w in _words(line)}
        if _key(question.heard) not in said:
            for n, option in enumerate(question.candidates):
                if _key(option.text) in said:
                    return Answer(n, "a translated line has the name")
        return Answer(None, "no translated line has the name alone")
