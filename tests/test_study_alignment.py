"""Check the tie diagnostic against all paths on tiny synthetic windows."""

import itertools
import unittest
from collections import Counter

from tests.test_study_ass_terms import TERMS, ass
from tools.study_ass_terms import Token, compare, paired, unique_alignment


def exhaustive(left, right):
    def paths(i, j):
        if not i and not j:
            yield 0, ()
        if i:
            for cost, pairs in paths(i - 1, j):
                yield cost + 1, pairs + (None,)
        if j:
            for cost, pairs in paths(i, j - 1):
                yield cost + 1, pairs
        if i and j:
            a, b = left[i - 1], right[j - 1]
            if a.start < b.end and b.start < a.end:
                for cost, pairs in paths(i - 1, j - 1):
                    yield cost + (a.key() != b.key()), pairs + (j - 1,)

    options = list(paths(len(left), len(right)))
    best = min(cost for cost, _ in options)
    return [pairs for cost, pairs in options if cost == best]


class TieDiagnostic(unittest.TestCase):
    def test_repetition_elsewhere_keeps_the_whole_window_unresolved(self):
        ref = ass((1, 3, "Wait wait Mira"))
        final = ass((1, 3, "Wait Mira"))
        r = compare(final, ref, TERMS)
        self.assertEqual(r["tie_or_limit_detail"], {"same_position": 1})
        self.assertEqual(r["unresolved_by_reason"], {"tie_or_limit": 1})
        self.assertIsNone(r["exact_rate"])
        self.assertEqual(r["ambiguous_output"], 1)

    def test_two_equal_spellings_are_still_different_positions(self):
        ref = ass((1, 3, "Mira"))
        output = ass((1, 3, "Mira Mira"))
        r = paired(ref, output, ref, TERMS)
        self.assertEqual(r["candidate"]["tie_or_limit_detail"], {"ambiguous_position": 1})
        self.assertEqual(r["baseline"]["tie_or_limit_detail"], {})
        self.assertEqual(r["coverage"]["both"], 0)

    def test_limit_is_separate_and_only_counts_terms(self):
        data = ass((1, 3, "wait " * 500 + "Mira"))
        r = compare(data, data, TERMS)
        self.assertEqual(r["tie_or_limit_detail"], {"size_limit": 1})

    def test_all_short_binary_sequences_and_timing_gaps(self):
        words = [seq for n in range(1, 4) for seq in itertools.product("AB", repeat=n)]
        for a, b, gap in itertools.product(words, words, (False, True)):
            left = [Token(t, t, 0, 2) for t in a]
            right = [Token(t, t, int(gap) * j, j + 2) for j, t in enumerate(b)]
            paths = exhaustive(left, right)
            detail = Counter()
            result = unique_alignment(left, right, detail=detail)
            self.assertEqual(result is None, len(paths) > 1)
            if result is not None:
                self.assertEqual(tuple(j for i, j in result if i is not None), paths[0])
                self.assertEqual([j for _, j in result if j is not None], list(range(len(right))))
            expected = Counter()
            if len(paths) > 1:
                for positions in zip(*paths):
                    if len(set(positions)) > 1:
                        expected["ambiguous_position"] += 1
                    elif positions[0] is None:
                        expected["always_deleted"] += 1
                    else:
                        expected["same_position"] += 1
            self.assertEqual(detail, expected, (a, b, gap))
