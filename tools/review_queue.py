"""Build an offline replay queue. python3 -B -m tools.review_queue input.ass report.html --fps 24"""

import argparse
import hashlib
import json
import re
from pathlib import Path

from tools.score_captions import Card, InvalidInput, milliseconds, read_cards, score_layout, visible
from tools.study_presentation import srt_cues

LABELS = {
    "invalid_times": "Invalid duration",
    "overlapping": "Overlapping dialogue",
    "over_two_lines": "More than two lines",
    "over_42_characters": "Line over 42 characters",
    "over_20_per_second": "Over 20 characters/sec",
    "under_20_frames": "Under 20 frames",
    "under_guide": "Under 5/6 second",
    "over_seven_seconds": "Over seven seconds",
    "gaps_under_two_frames": "Gap under two frames",
}


def read(data, kind, styles=None):
    if kind == "ass":
        return read_cards(data, styles)
    if kind != "srt" or styles is not None:
        raise InvalidInput("invalid_format_or_style")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InvalidInput("not_utf8") from None
    # Reject malformed blocks rather than lose an event or swallow a missing separator.
    text = text.replace("\r\n", "\n").strip()
    text = re.sub(r"\n[ \t]*\n", "\n\n", text)
    for block in re.split(r"\n{2,}", text):
        rows = block.splitlines()
        if rows and rows[0].isdigit():
            rows = rows[1:]
        if len(rows) < 2 or sum("-->" in row for row in rows) != 1 or "-->" not in rows[0]:
            raise InvalidInput("invalid_srt")
        if not re.fullmatch(r"\d{1,3}:[0-5]\d:[0-5]\d[,.]\d{3}\s*-->\s*\d{1,3}:[0-5]\d:[0-5]\d[,.]\d{3}", rows[0]):
            raise InvalidInput("invalid_srt")
    events, skipped = srt_cues(text)
    if skipped:
        raise InvalidInput("invalid_srt")
    cards = [Card(a, b, "", tuple(re.sub(r"</?(?:[ibu]|font)(?:\s[^>]*)?>", "", row, flags=re.I)
                                   for row in lines)) for a, b, lines in events]
    return sorted(cards, key=lambda c: (c.start, c.end)), {"events": 0}


def queue(data, kind, fps=None, styles=None):
    if fps is not None and not 1 <= fps <= 240:
        raise InvalidInput("invalid_fps")
    cards, excluded = read(data, kind, styles)
    if not cards:
        raise InvalidInput("no_dialogue")
    items = []
    active = None
    for i, card in enumerate(cards, 1):
        checks = score_layout([card], fps)
        duration = card.end - card.start
        checks["under_guide"] = 0 < duration * 6 < 5000
        gap = None
        if active:
            gap = card.start - active.end
            checks.update({k: v for k, v in score_layout([active, card], fps).items()
                           if k in ("overlapping", "gaps_under_two_frames")})
        reasons = [label for key, label in LABELS.items() if checks[key]]
        if reasons:
            rank = min(index for index, key in enumerate(LABELS) if checks[key])
            chars = sum(map(len, card.lines))
            items.append(dict(cue=i, start=card.start, end=card.end, reasons=reasons, rank=rank,
                              gap=gap, width=max(map(len, card.lines)), lines=len(card.lines),
                              cps=round(chars * 1000 / duration, 2) if duration > 0 else None,
                              missing=max(0, 50 * chars - duration) if duration > 0 else 0))
        if duration > 0 and (active is None or card.end > active.end):
            active = card
    items.sort(key=lambda item: (item["rank"], -item["missing"], item["start"]))
    return dict(total=len(cards), excluded=excluded["events"], fps=fps, items=items)


def preview_index(data, kind, styles):
    """Match validated cards to source events without embedding any dialogue."""
    cards, _ = read(data, kind, styles)
    if kind == "ass":
        events = (line[9:].split(",", 9) for line in data.decode("utf-8-sig").splitlines()
                  if line.startswith("Dialogue:"))
        positions = sorted((milliseconds(row[1]), milliseconds(row[2]), index)
                           for index, row in enumerate(events)
                           if (styles is None or row[3].strip() in styles) and visible(row[9]))
    else:
        text = data.decode("utf-8-sig").replace("\r\n", "\n").strip()
        events, _ = srt_cues(re.sub(r"\n[ \t]*\n", "\n\n", text))
        positions = sorted((a, b, index) for index, (a, b, _) in enumerate(events))
    if [(a, b) for a, b, _ in positions] != [(c.start, c.end) for c in cards]:
        raise InvalidInput("preview_index_mismatch")
    return dict(kind=kind, size=len(data), digest=hashlib.sha256(data).hexdigest(), positions=positions)


def page(data, kind, fps=None, styles=None):
    payload = queue(data, kind, fps, styles)
    payload["preview"] = preview_index(data, kind, styles)
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    return template.replace("/*REPORT*/", json.dumps(payload, allow_nan=False).replace("<", r"\u003c"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fps", type=float)
    parser.add_argument("--style", action="append")
    args = parser.parse_args()
    try:
        result = page(args.source.read_bytes(), args.source.suffix[1:].lower(), args.fps, args.style)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(result)
    except FileExistsError:
        parser.error("output already exists")
    except InvalidInput as exc:
        parser.error(str(exc))
    except (OSError, ValueError):
        parser.error("could not read or write the report")


if __name__ == "__main__":
    main()
