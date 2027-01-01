"""Independent check of a serialized ASS or SRT dialogue file — counts only.

    python3 -B tools/study_presentation.py file.ass [--duration SECONDS] [--fps FPS]

Reads the text directly and never imports the renderer: line count, width, exposure, gaps, overlap, bounds,
fast runs, empty output, an unmeasured frame rate, skipped events and threshold rounding. No dialogue text
and no event text leave the tool: skipped events are counted by reason only.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

WIDTH = 42  # characters a line
FAST = 20.0  # characters a second
CHILD = 17.0  # the children's threshold
SHORT_MS = 833  # the general guide's 5/6 s
LONGEST_MS = 7000  # seven seconds
TIME = re.compile(r"^\s*(\d+):(\d{2}):(\d{2})[.,](\d{2,3})\s*$")
TAGS = re.compile(r"\{[^}]*\}")


def ms(text: str) -> int:
    """H:MM:SS.cc (ASS) or H:MM:SS,mmm (SRT) to milliseconds; ValueError when it is not a time."""
    m = TIME.match(text)
    if not m:
        raise ValueError(text)
    h, mi, s, frac = m.groups()
    return (int(h) * 3600 + int(mi) * 60 + int(s)) * 1000 + int(frac.ljust(3, "0")[:3])


def _plain(text: str) -> str:
    return TAGS.sub("", text).replace("\\h", " ")


def ass_cues(text: str):
    cues, skipped = [], Counter()
    for line in text.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        parts = line.split(":", 1)[1].strip().split(",", 9)
        if len(parts) < 10:
            skipped["fields"] += 1
            continue
        try:
            start, end = ms(parts[1]), ms(parts[2])
        except ValueError:
            skipped["time"] += 1
            continue
        cues.append((start, end, re.split(r"\\N", _plain(parts[9]))))
    return cues, skipped


def srt_cues(text: str):
    cues, skipped = [], Counter()
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.splitlines()
        if not lines:
            continue
        for i, line in enumerate(lines):
            if "-->" in line:
                left, right = line.split("-->", 1)
                try:
                    cues.append((ms(left), ms(right), lines[i + 1:] or [""]))
                except ValueError:
                    skipped["time"] += 1
                break
        else:
            skipped["no_arrow"] += 1
    return cues, skipped


def measure(cues, skipped, *, duration: float | None = None, fps: float | None = None) -> dict:
    if fps is not None and fps <= 0:
        raise ValueError("fps must be positive")
    ordered = sorted(cues, key=lambda c: (c[0], c[1]))
    durs = [end - start for start, end, _ in ordered]
    gaps = [ordered[i + 1][0] - ordered[i][1] for i in range(len(ordered) - 1)]
    widths = [len(line) for _, _, lines in ordered for line in lines]
    rates = []
    for start, end, lines in ordered:
        if end > start:
            rates.append(sum(len(x) for x in lines) * 1000.0 / (end - start))
    least_ms = None if fps is None else math.ceil(20 * 1000 / fps)
    reasons = dict(skipped) if isinstance(skipped, dict) else {}
    total_skipped = sum(reasons.values()) if reasons else len(skipped)
    return {
        "cues": len(ordered), "empty": not ordered,
        "skipped": total_skipped, "skipped_reasons": reasons,
        "max_lines": max((len(x) for _, _, x in ordered), default=0), "max_width": max(widths, default=0),
        "over_width": sum(1 for w in widths if w > WIDTH),
        "short_ms": min(durs, default=None), "long_ms": max(durs, default=None),
        "under_short": sum(1 for d in durs if d < SHORT_MS), "over_longest": sum(1 for d in durs if d > LONGEST_MS),
        "gap_min": min(gaps, default=None), "overlaps": sum(1 for g in gaps if g < 0), "gap_zero": sum(1 for g in gaps if g == 0),
        "before_zero": sum(1 for s, _, _ in ordered if s < 0),
        "past_duration": None if duration is None else sum(1 for _, e, _ in ordered if e > duration * 1000),
        "fast": sum(1 for r in rates if r > FAST), "fast_child": sum(1 for r in rates if r > CHILD),
        "max_cps": round(max(rates), 1) if rates else None,
        "fps": fps, "least_ms": least_ms,
        "frame_thresholds": "applied" if least_ms is not None else "not applied",
        "under_least": None if least_ms is None else sum(1 for d in durs if d < least_ms),
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    p.add_argument("--duration", type=float, default=None)
    p.add_argument("--fps", type=float, default=None)
    p.add_argument("--format", choices=("ass", "srt"), default=None)
    a = p.parse_args()
    if a.fps is not None and a.fps <= 0:
        p.error("--fps must be positive")
    text = a.file.read_text(encoding="utf-8-sig", errors="replace")
    if a.format:
        kind = a.format
    else:
        kind = "ass" if ("[Events]" in text or "Dialogue:" in text) else "srt"
    cues, skipped = srt_cues(text) if kind == "srt" else ass_cues(text)
    print(json.dumps({"format": kind, **measure(cues, skipped, duration=a.duration, fps=a.fps)}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
