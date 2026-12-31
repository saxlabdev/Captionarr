"""Synthetic #411 history for one frozen transcript. No files or provider access."""

from dataclasses import dataclass, replace
from textwrap import fill


@dataclass(frozen=True)
class Identity:
    show: str
    dub: str
    first: int
    last: int
    number: int
    spelling: str


@dataclass(frozen=True)
class Selection:
    transcript: str
    indices: tuple[int, ...]
    heard: str


@dataclass(frozen=True)
class Revision:
    actor: str
    reason: str
    action: str
    choices: frozenset = frozenset()
    links: frozenset = frozenset()
    edits: frozenset = frozenset()


def require(ok):
    if not ok:
        raise ValueError("invalid synthetic revision")


class History:
    """Each human decision adds a snapshot. Permissions are always supplied afresh."""

    def __init__(self, identities, show, dub, episode, transcript, words):
        self._terms = frozenset(identities)
        require(len({t.number for t in self._terms}) == len(identities))
        require(all(t.show == show and t.dub == dub and 1 <= t.first <= episode <= t.last
                    and t.spelling.strip() for t in self._terms))
        require(transcript and words)
        self._transcript = transcript
        self._words = tuple(words)
        self._log = (Revision("fixture", "original words", "start"),)

    @property
    def revisions(self):
        return self._log

    @property
    def head(self):
        return len(self._log) - 1

    def state(self, term):
        require(term in self._terms)
        return dict(self._log[-1].choices).get(term, "proposed")

    def group(self, term):
        require(term in self._terms)
        return next((pair for pair in self._log[-1].links if term in pair), frozenset({term}))

    def _append(self, head, actor, reason, action, snapshot):
        require(head == self.head and actor.strip() and reason.strip())
        self._log += (replace(snapshot, actor=actor, reason=reason, action=action),)

    def restore(self, head, target, actor, reason):
        require(type(target) is int and 0 <= target < self.head)
        self._append(head, actor, reason, f"restore {target}", self._log[target])

    def change(self, head, actor, reason, action, term, *, other=None, selection=None):
        current = self._log[-1]
        require(term in self._terms)
        require((action in ("merge", "split")) == (other is not None))
        require((action in ("correct", "take_back")) == (selection is not None))
        if action in ("approve", "exclude"):
            choices = dict(current.choices)
            choices[term] = "approved" if action == "approve" else "excluded"
            new = replace(current, choices=frozenset(choices.items()))
        elif action in ("merge", "split"):
            # Explicit pairs only. Joining never transfers permission or edits.
            require(other in self._terms and term != other)
            require((term.first, term.last) == (other.first, other.last))
            pair = frozenset({term, other})
            if action == "merge":
                require(len(self.group(term)) == len(self.group(other)) == 1)
                new = replace(current, links=current.links | {pair})
            else:
                require(pair in current.links)
                new = replace(current, links=current.links - {pair})
        elif action in ("correct", "take_back"):
            require(action == "take_back" or self.state(term) == "approved")
            require(selection.transcript == self._transcript)
            indices = selection.indices
            require(indices and len(set(indices)) == len(indices))
            edits = dict(current.edits)
            for i in indices:
                require(type(i) is int and 0 <= i < len(self._words))
                require(self._words[i] == selection.heard)
                if action == "correct":
                    require(i not in edits)
                    edits[i] = term
                else:
                    require(edits.get(i) == term)
                    del edits[i]
            new = replace(current, edits=frozenset(edits.items()))
        else:
            raise ValueError("unknown action")
        self._append(head, actor, reason, action, new)

    def _active(self, live):
        for i, term in sorted(self._log[-1].edits):
            if term in live and self.state(term) == "approved":
                yield i, term.spelling

    def readings(self, transcript, words, live):
        """Adapt the fixture to the ASS renderer only for the original transcript."""
        from captionarr.repair import Reading

        require(transcript == self._transcript and tuple(w.text for w in words) == self._words)
        return [Reading(i, i, spelling) for i, spelling in self._active(live)]

    def render(self, live, width):
        """Reflow the fixture after applying choices at original word positions."""
        words = list(self._words)
        for i, spelling in self._active(live):
            words[i] = spelling
        return fill(" ".join(words), width, break_long_words=False, break_on_hyphens=False).encode()
