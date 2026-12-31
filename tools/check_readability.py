"""Locate dialogue layout problems without a reference track.

    python3 tools/check_readability.py finished.ass --style Dialogue --fps 23.976

Use the picture rate. Without it the two frame checks are null. Repeat --style
for multiple dialogue styles. As in score_captions, song lines, descriptions
and labels are excluded. Cue numbers start at one in filtered playback order.
Gaps and overlaps refer to the previous cue. Times are milliseconds.
A successful read returns 0 even with findings. Input errors return 2.
"""

import argparse
import json
import sys
from pathlib import Path

if __package__:
    from .score_captions import InvalidInput, read_cards, score_layout
else:
    from score_captions import InvalidInput, read_cards, score_layout


def report(data, *, fps=None, styles=None):
    """Apply the benchmark's layout rules to the file and locate each finding."""
    if fps is not None and not 1 <= fps <= 240:
        raise InvalidInput("invalid_fps")
    cards, excluded = read_cards(data, styles)
    if not cards:
        raise InvalidInput("no_dialogue")
    counts = score_layout(cards, fps)
    counts.pop("characters_per_second")
    findings = []
    for i, card in enumerate(cards):
        # Use the same unrounded thresholds and time tolerance as the benchmark.
        checks = score_layout([card], fps)
        if i:
            pair = score_layout(cards[i - 1:i + 1], fps)
            for key in ("overlapping", "gaps_under_two_frames"):
                checks[key] = pair[key]
        speeds = checks["characters_per_second"]
        reasons = [key for key in counts if key != "cards" and checks[key]]
        if reasons:
            findings.append({"cue": i + 1, "start_ms": card.start, "end_ms": card.end,
                             "cps": speeds[0] if speeds else None, "reasons": reasons})
    return {"fps": fps, "excluded": excluded, "counts": counts, "findings": findings}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--fps", type=float)
    parser.add_argument("--style", action="append")
    args = parser.parse_args()
    try:
        result = report(args.candidate.read_bytes(), fps=args.fps, styles=args.style)
    except (InvalidInput, OSError) as problem:
        code = str(problem) if isinstance(problem, InvalidInput) else "unreadable_input"
        print(json.dumps({"error": code}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
