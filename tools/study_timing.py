"""Measure the timing rule at different frame rates on fixed synthetic words. See docs/GLOSSARY.md.

    python3 -B tools/study_timing.py

Counts and hundredths of a second only. No file, transcript or state is read or written.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from captionarr.render import FLICKER, Layout, Shown, cues

RATES = (23.976, 24, 25, 29.97, 30, 50, 60)
DEFAULT_RATE = 23.976  # Layout() without fps
GUIDE = 83  # hundredths: the general guide's 5/6 of a second


def words(n: int, step: float, dur: float, text: str = "hello there", at: float = 0.0) -> list[Shown]:
    return [Shown(text=text, start=at + i * step, end=at + i * step + dur, words=(i,)) for i in range(n)]


def scenarios() -> dict[str, list[Shown]]:
    return {
        "dense": words(24, 0.25, 0.20),
        "roomy": [Shown(text="Hi.", start=0.5, end=0.7, words=(0,)),
                  Shown(text="Yo.", start=6.0, end=6.2, words=(1,))],
        "crowded_end": words(4, 0.25, 0.20, at=8.8),
        "long": [Shown(text="hello there", start=1.0, end=9.5, words=(0,))],
        "rounding": [Shown(text="hello there", start=0.005, end=0.015, words=(0,)),
                     Shown(text="goodbye now", start=1.005, end=1.015, words=(1,))],
    }


def measure(text: list[Shown], layout: Layout, *, duration: float | None = None) -> dict:
    got = cues(text, layout, duration=duration)
    durs = [c.end - c.start for c in got]
    gaps = sorted({got[i + 1].start - got[i].end for i in range(len(got) - 1)})
    return dict(cues=len(got), shortest=min(durs, default=None), longest=max(durs, default=None),
                gaps=gaps, under_guide=sum(d < GUIDE for d in durs),
                under_least=sum(d < layout.frames(20) for d in durs),
                first=(got[0].start, got[0].end) if got else None)


def sweep() -> dict:
    out = {"guide": GUIDE, "variable_rate": "not modelled: one rate per layout",
           "rates": {}, "default": {}}
    for rate in RATES:
        layout = Layout(fps=rate)
        out["rates"][str(rate)] = dict(
            gap=layout.frames(2), least=layout.frames(20), near=layout.frames(12), flicker=FLICKER,
            **{name: measure(text, layout, duration=9.8 if name == "crowded_end" else None)
               for name, text in scenarios().items()})
    layout = Layout()  # no fps given: the default rate
    out["default"] = dict(fps=layout.fps, gap=layout.frames(2), least=layout.frames(20),
                          near=layout.frames(12), flicker=FLICKER, **{name: measure(text, layout) for name, text in scenarios().items()})
    return out


def main() -> int:
    print(json.dumps(sweep(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
