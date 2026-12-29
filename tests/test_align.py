"""Where each word begins, with a made-up model: it hears a letter in the hundredth where the sound has its number."""

import itertools
import math
import random
import types
import unittest

import numpy

from captionarr import align
from captionarr.align import LABELS, OTHER, Aligner, path, spelled, stretches
from captionarr.recognition import Word

STEP = align.RATE // 50


class Pure(unittest.TestCase):
    def test_letters(self):
        self.assertEqual(spelled(" It’s"), [LABELS.index(c) for c in "IT'S"])
        self.assertEqual(spelled("é7!"), [OTHER, OTHER])
        self.assertEqual((spelled("..."), spelled("'")), ([], []))

    def test_a_stretch_ends_at_the_longest_late_pause(self):
        words = [Word("a", n + (0.5 if n >= 14 else 0), n + (1.4 if n >= 14 else 0.9)) for n in range(30)]
        self.assertEqual(stretches(words), [(0, 14), (14, 30)])
        self.assertEqual(stretches([]), [])
        self.assertEqual(stretches([Word("a", 0.0, 50.0), Word("b", 50.0, 51.0)]), [(0, 1), (1, 2)])
        chance = random.Random(0)
        for _ in range(200):
            at, some = 0.0, []
            for _ in range(chance.randint(1, 80)):
                at += chance.random()
                some.append(Word("a", at, at + chance.random() * 2))
            cut = stretches(some)
            self.assertEqual([n for i, j in cut for n in range(i, j)], list(range(len(some))))
            self.assertTrue(all(j - i == 1 or max(w.end for w in some[i:j]) - some[i].start <= align.MOST for i, j in cut))


class Found(unittest.TestCase):
    def test_the_way_is_the_likeliest_of_all(self):
        chance = numpy.random.default_rng(0)
        for _ in range(60):
            moments, letters = int(chance.integers(1, 7)), [int(x) for x in chance.integers(1, 4, chance.integers(1, 4))]
            chances = numpy.log(chance.dirichlet([1] * 4, moments))
            best, begun = -math.inf, None
            for way in itertools.product(range(4), repeat=moments):
                runs = [(k, [n for n, _ in g]) for k, g in itertools.groupby(enumerate(way), key=lambda x: x[1])]
                if [k for k, _ in runs if k] == letters and (sure := sum(chances[n, k] for n, k in enumerate(way))) > best:
                    best, begun = sure, [at[0] for k, at in runs if k]
            self.assertEqual(path(numpy, chances, letters), begun)

    def aligner(self):
        def run(_, given):
            (sound,) = given.values()
            out = numpy.zeros((1, sound.shape[1] // STEP, len(LABELS) + align.SKIPPED), dtype="float32")
            for n in range(out.shape[1]):
                k = int(sound[0, n * STEP])
                out[0, n, k + align.SKIPPED if k else 0] = 20
            return [out]

        return Aligner(types.SimpleNamespace(run=run, get_inputs=lambda: [types.SimpleNamespace(name="x")]), numpy)

    def sound(self, seconds, *said):
        out = numpy.zeros(int(seconds * align.RATE), dtype="float32")
        for text, at in said:
            for n, letter in enumerate(spelled(text)):
                begin = round(at * 50) * STEP + 2 * n * STEP
                out[begin : begin + STEP] = letter
        return out

    def test_a_word_starts_where_its_first_letter_is_and_nothing_else_changes(self):
        words = [Word(" See", 0.2, 1.4, 0.9), Word(" --", 1.4, 1.5), Word(" the", 1.5, 2.6, 0.8), Word("'re", 2.6, 2.61), Word(" sea", 30.0, 31.0)]
        sound = self.sound(40, ("see", 1.0), ("the're", 2.0), ("sea", 30.4))
        placed = self.aligner().placed(sound, words)
        for word, start in zip(placed, (1.0, 1.4, 2.0, 2.12, 30.4), strict=True):
            self.assertAlmostEqual(word.start, start, delta=0.021)
        self.assertEqual([(w.text, w.confidence) for w in placed], [(w.text, w.confidence) for w in words])
        self.assertEqual([w.end for w in placed][:3], [1.4, 1.5, 2.6])
        self.assertTrue(all(a.start <= b.start for a, b in zip(placed, placed[1:], strict=False)))
        self.assertTrue(all(w.end - w.start > 0.019 for w in placed))
        self.assertEqual(self.aligner().placed(sound, []), [])

    def test_a_word_without_room_for_its_letters_stays(self):
        words = [Word(" " + "abcdefgh" * 40, 1.0, 1.1)]
        self.assertEqual(self.aligner().starts(self.sound(2), words), [None])
        self.assertEqual(self.aligner().placed(self.sound(2), words), words)


if __name__ == "__main__":
    unittest.main()
