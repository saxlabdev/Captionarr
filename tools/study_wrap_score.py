"""Separate cue-boundary and line-wrap scores, and rendered line width, on synthetic dialogue.

Run python3 -B -m tools.study_wrap_score.
"""

import json
import subprocess
import tempfile
from collections import Counter
from dataclasses import replace
from pathlib import Path

from captionarr import breaks, render
from tools.study_reading_time import mixed
from tools.study_structure import wrap
from tools.study_timing import RATES

# Lines within the 42-character rule: narrow glyphs, an ordinary sentence, wide glyphs.
LINES = {
    "narrow": "till it fills, it lit; still it tilts. it",
    "mixed": "The bridge is still closed until it ends.",
    "wide": "WOW MOW WOW MOM WOW MOM WOW MOM WOW MOW,",
}


def places(cues):
    """One (word id, cue index, line index) per word in playback order. Single-voice cues only."""
    out = []
    for ci, cue in enumerate(cues):
        sizes = [len(line.split()) for line in cue.lines]
        if sum(sizes) != len(cue.words):
            raise ValueError("cue lines do not match its word ids")
        k = 0
        for li, size in enumerate(sizes):
            for _ in range(size):
                out.append((cue.words[k], ci, li))
                k += 1
    return out


def f1(counts):
    den = 2 * counts["both"] + counts["extra"] + counts["missing"]
    return None if den == 0 else round(200 * counts["both"] / den, 1)


def compare(reference, candidate):
    """Count cue-boundary agreement and line-wrap agreement separately."""
    ref, cand = places(reference), places(candidate)
    if [w for w, _, _ in ref] != [w for w, _, _ in cand]:
        raise ValueError("layouts cover a different word order")
    boundary = Counter(both=0, extra=0, missing=0)
    wrap = Counter(both=0, extra=0, missing=0)
    combined = Counter(both=0, extra=0, missing=0)
    for (_, rc1, rl1), (_, rc2, rl2), (_, cc1, cl1), (_, cc2, cl2) in zip(
            ref[:-1], ref[1:], cand[:-1], cand[1:], strict=True):
        want, have = rc1 != rc2, cc1 != cc2
        if want and have:
            boundary["both"] += 1
        elif have:
            boundary["extra"] += 1
        elif want:
            boundary["missing"] += 1
        if not want and not have:
            rw, hw = rl1 != rl2, cl1 != cl2
            if rw and hw:
                wrap["both"] += 1
            elif hw:
                wrap["extra"] += 1
            elif rw:
                wrap["missing"] += 1
        want_all = want or rl1 != rl2
        have_all = have or cl1 != cl2
        if want_all and have_all:
            combined["both"] += 1
        elif have_all:
            combined["extra"] += 1
        elif want_all:
            combined["missing"] += 1
    out = {"boundary": {**boundary, "f1": f1(boundary)},
           "wrap": {**wrap, "f1": f1(wrap)},
           "combined": {**combined, "f1": f1(combined)}}
    out["incomparable"] = sum(1 for (_, rc1, _), (_, rc2, _), (_, cc1, _), (_, cc2, _) in
                              zip(ref[:-1], ref[1:], cand[:-1], cand[1:], strict=True)
                              if (rc1 != rc2) or (cc1 != cc2))
    return out


def rewrap(cues):
    """Same words, cue groups and times; each cue re-wrapped by the study_structure candidate."""
    out = []
    for cue in cues:
        words = [w for line in cue.lines for w in line.split()]
        rows = wrap([" ".join(words)])
        out.append(cue if rows is None else replace(cue, lines=rows))
    return out


def shift(cues):
    """Move the last word of the first cue into the second cue and re-wrap both."""
    if len(cues) < 2:
        return None
    first, second = cues[0], cues[1]
    a = [w for line in first.lines for w in line.split()]
    b = [w for line in second.lines for w in line.split()]
    if len(a) < 2:
        return None
    left, right = breaks.lines(a[:-1], 42), breaks.lines([a[-1]] + b, 42)
    if left is None or right is None:
        return None
    return [replace(first, lines=left, words=first.words[:-1]),
            replace(second, lines=right, words=(first.words[-1],) + second.words),
            *cues[2:]]


def sweep():
    done = Counter(requested=0, completed=0, eligible=0, excluded=0)
    arms = {name: {part: Counter(both=0, extra=0, missing=0) for part in ("boundary", "wrap", "combined")}
            for name in ("wrap_only", "boundary_only")}
    shifted = 0
    for fps in RATES:
        for dialogue in mixed():
            speech = [replace(item, voice=0) for item in dialogue]
            base = render.cues(speech, render.Layout(fps=fps))
            done["requested"] += 1
            if not base:
                done["excluded"] += 1
                continue
            done.update(completed=1, eligible=1)
            result = compare(base, rewrap(base))
            for part in ("boundary", "wrap", "combined"):
                arms["wrap_only"][part].update({k: result[part][k] for k in ("both", "extra", "missing")})
            moved = shift(base)
            if moved is not None:
                shifted += 1
                result = compare(base, moved)
                for part in ("boundary", "wrap", "combined"):
                    arms["boundary_only"][part].update({k: result[part][k] for k in ("both", "extra", "missing")})
    return {"counts": dict(done), "shifted": shifted,
            "arms": {name: {part: {**dict(c), "f1": f1(c)} for part, c in parts.items()}
                     for name, parts in arms.items()}}


def width_px(line, size=(1280, 720)):
    """Rendered width in pixels of one subtitle line, through FFmpeg/libass."""
    w, h = size
    cue = render.Cue(0, 100, (line,), tuple(range(len(line.split()))))
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "line.ass").write_bytes(render.ass([cue]))
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c=black:s={w}x{h}:r=24:d=2",
             "-vf", "ass=line.ass", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
            cwd=folder, capture_output=True, check=True, timeout=60).stdout
    if len(raw) != w * h:
        raise ValueError("one frame expected")
    left, right = w, -1
    for y in range(h):
        row = raw[y * w:(y + 1) * w]
        if max(row) > 60:
            left = min(left, next(x for x in range(w) if row[x] > 60))
            right = max(right, next(x for x in range(w - 1, -1, -1) if row[x] > 60))
    if right < 0:
        raise ValueError("no visible text")
    return right - left + 1


def glyphs():
    out = {}
    for name, line in LINES.items():
        px = width_px(line)
        out[name] = {"chars": len(line), "px": px, "px_per_char": round(px / len(line), 1)}
    return out


if __name__ == "__main__":
    print(json.dumps({"sweep": sweep(), "glyphs": glyphs()}, indent=2, sort_keys=True))
