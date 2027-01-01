"""Offline English dialogue wrap candidate. Inputs are pre-separated speaker turns."""

from captionarr import breaks


def wrap(turns, *, phrases=(), width=42, blocked=()):
    """Return None when the cue needs resegmentation. Phrase inputs are exact token groups."""
    if not 1 <= len(turns) <= 2 or any(not line.strip() for line in turns):
        return None
    if len(turns) == 2:
        rows = tuple("-" + " ".join(line.split()) for line in turns)
        return rows if max(map(len, rows)) <= width else None
    words = turns[0].split()
    text = " ".join(words)
    if len(text) <= width:
        return (text,)
    protected = set(blocked)
    for phrase in phrases:
        group = phrase.split()
        for i in range(len(words)-len(group)+1):
            if words[i:i+len(group)] == group:
                protected.update(range(i+1, i+len(group)))
    options = []
    for i in range(1, len(words)):
        if i in protected:
            continue
        pair = " ".join(words[:i]), " ".join(words[i:])
        if max(map(len, pair)) > width:
            continue
        grammar = breaks._line_score(words[:i], words[i:])
        # Keep strong grammatical penalties ahead of shape preferences.
        rank = (grammar > -200, i >= 3, grammar, -i)
        options.append((rank, pair))
    return max(options)[1] if options else None
