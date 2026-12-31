"""Trace term occurrences in two frozen, pre-aligned snapshots. See docs/GLOSSARY.md.

    python3 -B tools/study_occurrences.py evidence.json answers.json characters

Only counts and rates leave the comparison. No model, subtitle edits or database access.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

STAGES = ("first", "second", "repair", "final")
STATES = ("delivered", "reused", "skipped", "held", "failed", "cancelled", "pending")
SELECTION = ("unavailable", "permission", "excluded", "common", "no_translation", "unselected",
             "selected", "budget", "sent", "unknown")
OMISSIONS = ("voice", "opening", "repeat", "stock", "song", "unknown")


def require(condition):
    if not condition:
        raise ValueError("invalid snapshot")


def sequence(items):
    require(isinstance(items, list))
    return items


def identity(item):
    require(isinstance(item, dict))
    key = item["episode"]
    require(isinstance(key, str) and key.strip())
    return key


def rows(item, reference=False):
    items = sequence(item["rows"])
    for row in items:
        require(isinstance(row, dict))
        for field in ("ms", "words"):
            start, end = sequence(row[field])
            require(type(start) is int and type(end) is int and 0 <= start < end)
        if reference:
            forms = sequence(row["forms"])
            require(forms and all(isinstance(f, str) and f.strip() for f in forms))
        else:
            require("final" in row and all(row.get(k) is None or isinstance(row[k], str) for k in STAGES))
            require(row.get("selection", "unknown") in SELECTION)
            require(row.get("omission", "unknown") in OMISSIONS)
            require(type(row.get("mention", False)) is bool)
            if row.get("omission", "unknown") != "unknown":
                require(row["final"] is not None and not row["final"].strip())
            if row.get("mention"):
                require(row["final"] and row["final"].strip())
    return sorted(items, key=lambda row: (row["ms"], row["words"]))


def overlap(a, b):
    return a[0] < b[1] and b[0] < a[1]


def outcome(text, forms):
    if text is None:
        return "unknown"
    text = " ".join(text.split())
    if not text:
        return "absent"
    if text in forms:
        return "exact"
    if any(text.lower() == f.lower() for f in forms):
        return "case_only"
    return "different"


def trace(report, row, ref):
    forms = [" ".join(f.split()) for f in ref["forms"]]
    stages = {s: outcome(row.get(s), forms) for s in STAGES}
    first, final = stages["first"], stages["final"]
    report["outcomes"][final] += 1
    selection = row.get("selection", "unknown")
    report["by_selection"].setdefault(selection, Counter())[final] += 1
    if final == "different":
        report["different_by_selection"][selection] += 1
        path = "/".join(stages[k] for k in ("first", "second", "repair"))
        report["different_paths"].setdefault(selection, Counter())[path] += 1
    if final == "absent":
        report["omissions"][row.get("omission", "unknown")] += 1
    if first == "unknown":
        change = "unknown"
    elif first == "exact":
        change = "preserved" if final == "exact" else "damaged"
    elif final == "exact":
        change = "fixed"
    else:
        change = "still_wrong" if row["first"].split() == row["final"].split() else "changed_wrong"
    report["changes"][change] += 1

    # The second hearing is an alternative, not a replacement until repair accepts it.
    for stage, value in stages.items():
        report["stages"][stage][value] += 1
    history = [(s, stages[s]) for s in ("first", "repair", "final") if stages[s] != "unknown"]
    wrong = [s for s, value in history if value != "exact"]
    if wrong:
        report["first_divergence"][wrong[0]] += 1
    if final != "exact":
        losses = [s for (_, before), (s, after) in zip(history, history[1:])
                  if before == "exact" and after != "exact"]
        report["last_loss"][losses[-1] if losses else "never_observed_exact"] += 1
        if first not in ("unknown", "exact") and stages["repair"] == "exact":
            report["fixes_undone"] += 1


def compare(report, evidence, references):
    # Refuse ties in both directions. Picking the nearest would silently reuse a joined reading.
    matches = [[i for i, candidate in enumerate(evidence)
                if overlap(ref["ms"], candidate["ms"]) and overlap(ref["words"], candidate["words"])]
               for ref in references]
    uses = Counter(i for match in matches for i in match)
    ambiguous = {i for match in matches for i in match if len(match) > 1 or uses[i] > 1}
    report["references"] += len(references)
    for ref, match in zip(references, matches, strict=True):
        if len(match) != 1 or uses[match[0]] != 1 or evidence[match[0]]["final"] is None:
            report["outcomes"]["unresolved"] += 1
        else:
            trace(report, evidence[match[0]], ref)
    for i, candidate in enumerate(evidence):
        if candidate.get("mention"):
            if not uses[i]:
                report["unmatched_output"] += 1
            elif i in ambiguous:
                report["ambiguous_output"] += 1


def study(shows, answers, lens):
    require(lens in ("characters", "proxy"))
    refs = {}
    for item in sequence(answers):
        key = identity(item)
        require(key not in refs)
        refs[key] = rows(item, reference=True)
    seen, results = set(), []
    for show in sequence(shows):
        report = {k: Counter() for k in ("episodes", "outcomes", "changes", "first_divergence", "last_loss",
                                         "omissions", "different_by_selection")}
        report.update(references=0, unmatched_output=0, ambiguous_output=0, missing_reference=0,
                      supplied_references=0, excluded_references=Counter(), different_paths={},
                      fixes_undone=0, by_selection={}, stages={s: Counter() for s in STAGES})
        for item in sequence(show):
            key = identity(item)
            require(key not in seen and item["state"] in STATES)
            seen.add(key)
            report["episodes"][item["state"]] += 1
            supplied = len(refs.get(key, ()))
            report["supplied_references"] += supplied
            if item["state"] not in ("delivered", "reused"):
                require("rows" not in item)
                if supplied:
                    report["excluded_references"][item["state"]] += supplied
                continue
            evidence = rows(item)
            if key not in refs:
                report["missing_reference"] += 1
                continue
            compare(report, evidence, refs[key])
        total = report["references"] - report["outcomes"]["unresolved"]
        report.update(scorable=total, exact_rate=report["outcomes"]["exact"] / total if total else None)
        results.append(report)
    require(refs.keys() <= seen)
    return {"lens": lens, "shows": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("answers", type=Path)
    parser.add_argument("lens", choices=("characters", "proxy"))
    args = parser.parse_args()
    try:
        frozen = json.loads(args.evidence.read_text(encoding="utf-8"))
        answers = json.loads(args.answers.read_text(encoding="utf-8"))
        result = study(frozen, answers, args.lens)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print('{"error":"invalid_or_unreadable_snapshot"}', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
