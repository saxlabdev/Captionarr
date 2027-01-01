"""Replay pre-approved capitalization in memory for one show. See docs/GLOSSARY.md.

    python3 -B tools/study_case.py plan.json withheld.json

Only aggregate counts leave the tool. There is no output subtitle or automatic approval.
"""

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

if __package__:
    from . import score_captions as scorer, study_ass_terms as terms
    from .study_occurrences import require, sequence
else:
    import score_captions as scorer
    import study_ass_terms as terms
    from study_occurrences import require, sequence


# These examples are always ambiguous. The manifest must supply the show's other ordinary words.
COMMON = {"rose", "hope", "king", "light"}
UNSAFE = re.compile(r"[{}\[\]()♩-♬_:：]|\\(?!N)")
BOUNDARY = re.compile(r"[.?!…:。！？]")


def key(word):
    folded = unicodedata.normalize("NFKC", word).replace("’", "'").casefold()
    return folded.removesuffix("'s")


def words(text):
    return tuple(key(m[0]) for m in terms.WORD.finditer(text))


def contains_acronym(name):
    # Keep the original whole-token guard for forms like A-B and R2.
    return any(len(part) > 1 and part.isupper()
               for token in name.split() for part in (token, *re.findall(r"[^\W_]+", token)))


def rules(plan):
    approved = defaultdict(list)
    blocked = set(COMMON)
    for field in ("approved", "excluded", "ambiguous"):
        for name in sequence(plan[field]):
            require(isinstance(name, str) and name.strip() == name and words(name))
            if field == "approved":
                approved[words(name)].append(name)
            else:
                blocked.update(words(name))
    for spelling, forms in approved.items():
        if len(forms) != 1 or contains_acronym(forms[0]):
            blocked.update(spelling)
    return {k: v[0] for k, v in approved.items()}, blocked


def safe_case(old, new):
    return len(old) == len(new) and all(
        a == b or (a.islower() and a.upper() == b and b.lower() == a)
        for a, b in zip(old, new)
    )


def change_line(line, approved, blocked, counts):
    tokens = list(terms.WORD.finditer(line))
    keys = tuple(key(m[0]) for m in tokens)
    matches = []
    sizes = sorted({len(k) for k in approved}, reverse=True)
    for i in range(len(keys)):
        for size in sizes:
            end = i + size
            if end <= len(keys) and keys[i:end] in approved:
                matches.append((i, end, approved[keys[i:end]]))
                break
    pieces, cursor, consumed = [], 0, 0
    for i, end, wanted in matches:
        if i < consumed:
            continue
        consumed = end  # longest match wins, even if it is protected
        start, stop = tokens[i].start(), tokens[end - 1].end()
        if re.search("['’][sS]$", line[start:stop]):
            stop -= 2
        old = line[start:stop]
        # Protect each component even when the rest of the excluded name is in a different cue.
        if not blocked.isdisjoint(keys[i:end]):
            counts["protected"] += 1
        elif old == wanted:
            counts["already_exact"] += 1
        elif i == 0 or BOUNDARY.search(line[tokens[i - 1].end():start]):
            counts["uncertain_start"] += 1
        elif not safe_case(old, wanted):
            counts["unsafe_form"] += 1
        else:
            counts["changed"] += 1
            pieces.extend((line[cursor:start], wanted))
            cursor = stop
    return "".join([*pieces, line[cursor:]])


def events(data):
    return data.decode("utf-8").splitlines(keepends=True)


def check_bytes(before, after, styles):
    """Verify all headers, metadata, line endings, punctuation and non-dialogue bytes independently."""
    for left, right in zip(events(before), events(after), strict=True):
        if left == right:
            continue
        require(left.startswith("Dialogue:"))
        a, b = left.split(",", 9), right.split(",", 9)
        require(len(a) == len(b) == 10 and a[:9] == b[:9])
        require(not styles or a[3].strip() in styles)
        require(not UNSAFE.search(a[-1]) and safe_case(a[-1], b[-1]))


def replay(data, plan, styles=None):
    """Only plain dialogue, preserving every original byte outside the chosen letters."""
    cards, _ = scorer.read_cards(data, styles)
    require(cards)
    approved, blocked = rules(plan)
    counts, result = Counter(), []
    for line in events(data):
        fields = line.split(",", 9)
        if line.startswith("Dialogue:") and (not styles or fields[3].strip() in styles):
            require(styles or fields[3].strip() in ("Default", "Dialogue"))
            text = fields[-1]
            parts = text.split(r"\N")
            if (UNSAFE.search(text) or not unicodedata.is_normalized("NFKC", text)
                    or any(scorer.LABEL.match(p) for p in parts)):
                counts["skipped_events"] += 1
            else:
                fields[-1] = r"\N".join(change_line(p, approved, blocked, counts) for p in parts)
                line = ",".join(fields)
        result.append(line)
    trial = "".join(result).encode("utf-8")
    check_bytes(data, trial, styles)
    changed, _ = scorer.read_cards(trial, styles)
    require([w.text for w in scorer.read_words(cards)] == [w.text for w in scorer.read_words(changed)])
    return trial, counts


def evaluate(data, trial, reference, names, styles=None, reference_styles=None):
    """One fixed word alignment since the case-insensitive sequences must agree exactly."""
    check_bytes(data, trial, styles)
    before, after, ref = [scorer.read_words(scorer.read_cards(blob, style)[0])
                          for blob, style in ((data, styles), (trial, styles), (reference, reference_styles))]
    require(ref and before)
    baseline = [w.text for w in before]
    require(baseline == [w.text for w in after])
    pairs = scorer.align([w.text for w in ref], baseline)
    counts = Counter(reference_words=len(ref), episodes=1)
    for i, j in pairs:
        changed = j is not None and before[j].raw != after[j].raw
        if i is None or j is None or ref[i].text != before[j].text:
            counts["word_errors"] += 1
            counts["changed_unaligned"] += changed
            continue
        was, now = before[j].raw == ref[i].raw, after[j].raw == ref[i].raw
        counts.update(aligned=1, case_before=was, case_after=now, words_fixed=now and not was,
                      words_damaged=was and not now, changed_still_wrong=changed and not was and not now)
    report = terms.compare(trial, reference, names, first=data, styles=styles, first_styles=styles,
                           reference_styles=reference_styles)
    changes = report["changes"]
    require(not changes["unknown"])
    counts.update(terms_scored=report["scorable"], terms_unresolved=report["outcomes"]["unresolved"],
                  terms_fixed=changes["fixed"], terms_damaged=changes["damaged"],
                  terms_changed_wrong=changes["changed_wrong"],
                  exact_before=report["stages"]["first"]["exact"], exact_after=report["outcomes"]["exact"],
                  extra_mentions=report["unmatched_output"], ambiguous_mentions=report["ambiguous_output"])
    helped = counts["words_fixed"] > 0
    harmed = counts["words_damaged"] > 0
    uncertain = any(counts[k] for k in ("changed_unaligned", "changed_still_wrong", "terms_changed_wrong"))
    counts.update(episodes_helped=int(helped), episodes_harmed=int(harmed), episodes_both=int(helped and harmed),
                  episodes_with_damage=int(harmed or counts["terms_damaged"] > 0),
                  episodes_with_uncertain_edits=int(uncertain))
    return counts


def read_styles(item):
    styles = item.get("styles")
    if styles is not None:
        require(sequence(styles) and all(isinstance(s, str) and s for s in styles))
    return styles


def _review(item, active, fixed):
    """Only decisions supplied by the fixture can update the next episode's spelling list."""
    withdrawn = set()
    for name in sequence(item.get("withdraw_after", [])):
        require(isinstance(name, str) and name in active)
        withdrawn.add(words(name))
        active.remove(name)
    for name in sequence(item.get("approve_after", [])):
        require(isinstance(name, str) and name.strip() == name and words(name))
        spelling = words(name)
        # A new longest match must never suppress or alter a baseline edit.
        require(fixed.isdisjoint(spelling) and spelling not in withdrawn)
        require(all(words(other) != spelling for other in active))
        active.append(name)


def freeze(plan_path):
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    chronological = plan.get("chronological", False)
    require(type(chronological) is bool)
    active, previous = [], 0
    starting = Counter()
    fixed = {word for spelling in rules(plan)[0] for word in spelling}
    frozen, counts = {}, Counter()
    for item in sequence(plan["episodes"]):
        data = (plan_path.parent / item["file"]).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        require(digest == item["sha256"] and digest not in frozen)
        styles = read_styles(item)
        if chronological:
            require(type(item["episode"]) is int and item["episode"] > previous)
            previous = item["episode"]
        else:
            require("approve_after" not in item and "withdraw_after" not in item)
        baseline, decisions = replay(data, plan, styles)
        if chronological:
            starting.update(decisions)
        trial = baseline
        if active:
            trial, decisions = replay(data, dict(plan, approved=plan["approved"] + active), styles)
        frozen[digest] = data, baseline, trial, styles
        if chronological:
            _review(item, active, fixed)
        counts.update(decisions)
    require(frozen)

    return frozen, counts, starting, chronological


def score(key_path, frozen, counts, starting, chronological):
    delta = Counter()
    # Nothing in the withheld file participates in choosing spellings.
    key = json.loads(key_path.read_text(encoding="utf-8"))
    for item in sequence(key["references"]):
        data, baseline, trial, styles = frozen.pop(item["sha256"])
        reference = (key_path.parent / item["file"]).read_bytes()
        scoring = (reference, key["names"], styles, read_styles(item))
        overall = evaluate(data, trial, *scoring)
        counts.update(overall)
        if chronological:
            # A multiword term can be partially corrected at the first step.
            # Its intermediate outcome cannot be inferred by subtracting totals.
            starting.update(overall if baseline == trial else evaluate(data, baseline, *scoring))
            delta.update(overall if baseline == data else evaluate(baseline, trial, *scoring))
    require(not frozen)

    def rate(n, d):
        return counts[n] / counts[d] if counts[d] else None

    report = {
        "counts": counts, "wer_before": rate("word_errors", "reference_words"),
        "wer_after": rate("word_errors", "reference_words"),
        "capitalization": {k: rate("case_" + k, "aligned") for k in ("before", "after")},
        "exact_terms": {k: rate("exact_" + k, "terms_scored") for k in ("before", "after")},
    }

    if chronological:
        report["starting_choices"] = starting
        report["after_review"] = delta
    return report


def run(plan_path, key_path):
    return score(key_path, *freeze(plan_path))


def pooled(reports):
    totals = {}
    for section in ("counts", "starting_choices", "after_review"):
        total = Counter()
        for report in reports:
            row = report[section]
            total.update(row)
            total["shows_with_net_exact_gain"] += row["exact_after"] > row["exact_before"]
        totals[section] = total
    return totals


def four_shows(paths):
    """Freeze every show before opening any answer key. Input order fixes show 4."""
    require(len(paths) == 8)
    seen, trials = set(), []
    for plan in paths[::2]:
        trial = freeze(plan)
        frozen, _, _, chronological = trial
        require(chronological and seen.isdisjoint(frozen))
        seen.update(frozen)
        trials.append(trial)
    reports = [score(key, *trial) for key, trial in zip(paths[1::2], trials, strict=True)]
    return {"shows": reports, "all_shows": pooled(reports), "without_show_4": pooled(reports[:3])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--four-shows", action="store_true", help="supply four chronological plan/key pairs in order")
    parser.add_argument("paths", nargs="*", type=Path, metavar="FILE")
    args = parser.parse_args()
    try:
        if args.four_shows:
            report = four_shows(args.paths)
        else:
            require(len(args.paths) == 2)
            report = run(*args.paths)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, RecursionError):
        print('{"error":"invalid_or_unreadable_trial"}', file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
