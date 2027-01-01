"""Count repeated term errors within one frozen show and dub. See docs/GLOSSARY.md.

    python3 -B tools/study_concentration.py plan.json withheld.json [--state closed-copy]

Only aggregate counts leave this diagnostic. No names, identifiers or ranked lists.
"""

import argparse
import hashlib
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

if __package__:
    from . import study_ass_terms as ass
    from .study_case import read_styles
else:
    import study_ass_terms as ass
    from study_case import read_styles

from tools.study_occurrences import outcome, require, sequence


def _distribution(counts, episodes):
    total = sum(counts.values())
    largest = max(counts.values(), default=0)
    return dict(mentions=total, distinct=len(counts), largest=largest,
                largest_share=largest / total if total else None,
                singletons=sum(n == 1 for n in counts.values()),
                recurring_across_episodes=sum(n > 1 for n in episodes.values()))


def summarize(names, episodes, *, styles=None, chronological=False):
    """Each episode supplies final, reference, first and repair bytes in that order."""
    forms, terms = ass.vocabulary(names)
    cases, losses, case_episodes, loss_episodes = Counter(), Counter(), Counter(), Counter()
    previous_forms = set()
    timing = dict(first_episode=0, new_form=0, repeated_form=0)
    repair_outcomes, loss_outcomes = Counter(), Counter()
    references = unresolved = unknown = first_exact = both = count = 0
    for count, (final, reference, first, repaired) in enumerate(episodes, 1):
        output_style, reference_style = styles[count - 1] if styles is not None else (None, None)
        refs = ass.stream(reference, reference_style, terms)[0]

        def aligned(data, selected=None):
            if data is None:
                return {}
            return ass.extract(refs, ass.stream(data, selected, terms)[0])[0]

        observed = aligned(final, output_style)
        early, corrected = aligned(first), aligned(repaired)
        here_case, here_loss, here_forms = set(), set(), set()
        for i, token in enumerate(word for cue in refs for word in cue):
            identity = token.term
            if identity is None:
                continue
            references += 1
            if i not in observed:
                unresolved += 1
                continue
            last = outcome(observed[i], forms[identity])
            initial = outcome(early.get(i), forms[identity])
            unknown += initial == "unknown"
            first_exact += initial == "exact"
            if last == "case_only":
                cases[identity] += 1
                here_case.add(identity)
                if chronological:
                    form = (identity, observed[i].lower())
                    if identity not in case_episodes:
                        timing["first_episode"] += 1
                    elif form not in previous_forms:
                        timing["new_form"] += 1
                    else:
                        timing["repeated_form"] += 1
                    here_forms.add(form)
            if initial == "exact" and last != "exact":
                losses[identity] += 1
                here_loss.add(identity)
                both += last == "case_only"
                loss_outcomes[last] += 1
                repair_outcomes[outcome(corrected.get(i), forms[identity])] += 1
        # Review can only happen after all mentions in this episode.
        previous_forms.update(here_forms)
        case_episodes.update(here_case)
        loss_episodes.update(here_loss)
    require(count)
    report = dict(episodes=count, references=references, scorable=references - unresolved,
                unresolved=unresolved, first_unknown=unknown, first_exact=first_exact, case_and_damaged=both,
                damage_rate=sum(losses.values()) / first_exact if first_exact else None,
                case_only=_distribution(cases, case_episodes), damaged=_distribution(losses, loss_episodes),
                final_when_damaged=loss_outcomes, repair_when_damaged=repair_outcomes)
    if chronological:
        report["case_timing"] = timing
    return report


def run(plan_path, key_path, state=None):
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    ass.vocabulary(plan["names"])
    chronological = plan.get("chronological", False)
    require(type(chronological) is bool)
    frozen, previous = {}, 0
    for item in sequence(plan["episodes"]):
        if chronological:
            require(type(item["episode"]) is int and item["episode"] > previous)
            previous = item["episode"]
        data = (plan_path.parent / item["file"]).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        require(digest == item["sha256"] and digest not in frozen)
        first, repair = ass.stored_stages(state, data) if state else (None, None)
        frozen[digest] = data, first, repair, read_styles(item)
    key = json.loads(key_path.read_text(encoding="utf-8"))
    answers = {}
    for item in sequence(key["references"]):
        digest = item["sha256"]
        require(digest in frozen and digest not in answers)
        answers[digest] = item
    require(answers.keys() == frozen.keys())
    episodes, styles = [], []
    for digest, (data, first, repair, selected) in frozen.items():
        item = answers[digest]
        reference = (key_path.parent / item["file"]).read_bytes()
        episodes.append((data, reference, first, repair))
        styles.append((selected, read_styles(item)))
    report = summarize(plan["names"], episodes, styles=styles, chronological=chronological)
    return dict(report, reconstructed=state is not None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("withheld", type=Path)
    parser.add_argument("--state", type=Path)
    args = parser.parse_args()
    try:
        result = run(args.plan, args.withheld, args.state)
    except (OSError, ValueError, RecursionError, sqlite3.Error, ass.StoreError, ass.render.RenderError,
            AttributeError, TypeError, KeyError, IndexError, OverflowError):
        print('{"error":"invalid_or_unreadable_input"}', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
