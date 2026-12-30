"""Words with no voice behind them, on made-up sound: noise in place of music, and tones in place of voices."""

import unittest
from types import SimpleNamespace as Some

import numpy as np

from captionarr import render, voice
from captionarr.recognition import Word
from captionarr.render import finished, shown
from captionarr.repair import Reading

RATE = voice.RATE
WORDS = [Word(f"word{n}", n * 2 + 1.0, n * 2 + 1.5, 0.9) for n in range(40)]
ONLY_MUSIC = {5, 6, 30}


def sounds(seconds=82, late=0, gain=1.0):
    """The dub speaks at every word but three. The Japanese sound has the same music and speaks at other moments."""
    chance = np.random.default_rng(1)
    music = np.convolve(chance.normal(0, 0.05, seconds * RATE), [0.5, 0.3, 0.2], "same").astype("f4")
    dub, japanese = music.copy(), music * gain
    for n, w in enumerate(WORDS):
        t = np.arange(int(0.5 * RATE)) / RATE
        if n not in ONLY_MUSIC:
            dub[int(w.start * RATE) :][: len(t)] += (0.2 * np.sin(2 * np.pi * (400 + 37 * n) * t)).astype("f4")
        japanese[int((w.start + 0.8) * RATE) :][: len(t)] += (0.2 * np.sin(2 * np.pi * (900 + 11 * n) * t)).astype("f4")
    return dub, np.roll(japanese, late)


class Heard(unittest.TestCase):
    def test_words_behind_which_only_the_shared_sound_is_go(self):
        for late, gain in ((0, 1.0), (4321, 0.6), (-70000, 1.4)):
            levels = voice.measured(np, *sounds(late=late, gain=gain))
            self.assertEqual(voice.unvoiced(levels, WORDS), ONLY_MUSIC, (late, gain))

    def test_the_words_keep_their_own_clock(self):
        levels = voice.measured(np, *sounds())
        moved = [Word(w.text, w.start + 3, w.end + 3) for w in WORDS]
        self.assertEqual(voice.unvoiced(levels, moved, 3.0), ONLY_MUSIC)

    def test_two_that_are_the_same_speech_leave_nothing_out(self):
        dub, _ = sounds()
        self.assertEqual(voice.unvoiced(voice.measured(np, dub, dub), WORDS), frozenset())

    def test_another_sound_leaves_nothing_out(self):
        dub, _ = sounds()
        noise = np.random.default_rng(9).normal(0, 0.05, len(dub)).astype("f4")
        for other in (noise, noise[: RATE * 5], np.zeros(len(dub), "f4"), np.zeros(0, "f4")):
            self.assertEqual(voice.unvoiced(voice.measured(np, dub, other), WORDS), frozenset())

    def test_words_without_a_time_and_silence_stay(self):
        levels = voice.measured(np, *sounds())
        self.assertEqual(voice.unvoiced(levels, [Word("a", None, None), Word("b", 500.0, 501.0)]), frozenset())
        self.assertEqual(len(voice.measured(np, np.zeros(10, "f4"), np.zeros(10, "f4"))), 0)


class Chosen(unittest.TestCase):
    def test_which_sound_is_compared(self):
        def sound(n, language, comment=False):
            return Some(position=n, language=language, comment=comment, descriptive=False, fingerprint=f"f{n}", start=n / 10)

        seen = Some(audio=[sound(0, "eng"), sound(1, "jpn", True), sound(2, None), sound(3, "jpn")])
        self.assertEqual(voice.other(seen, 0).position, 3)
        self.assertEqual(voice.revision(seen, 0)[0], "f3")
        alone = Some(audio=seen.audio[:3])
        self.assertIsNone(voice.other(alone, 0))
        self.assertEqual(voice.revision(alone, 0), ())
        self.assertIsNone(voice.find("nothing is read", alone, 0, WORDS))


class LeftOut(unittest.TestCase):
    def test_every_other_word_keeps_its_number_and_the_rest_is_as_if_never_heard(self):
        gone = frozenset({0, 5, 6, 39})
        some = [w for n, w in enumerate(WORDS) if n not in gone]
        made, left = finished(WORDS, unvoiced=gone)
        self.assertEqual(left, gone)
        self.assertEqual([n for c in made for n in c.words], [n for n in range(40) if n not in gone])
        self.assertEqual(render.ass(made), render.ass(finished(some)[0]))
        self.assertEqual(finished(WORDS, unvoiced=frozenset()), finished(WORDS))
        self.assertEqual(finished(WORDS, unvoiced=frozenset(range(40))), ([], frozenset(range(40))))

    def test_corrections_of_words_that_go(self):
        def text(*readings):
            return [one.text for one in shown(WORDS[:6], readings=readings, unvoiced=frozenset({2, 3}))]

        self.assertEqual(text(), ["word0", "word1", "word4", "word5"])
        self.assertEqual(text(Reading(4, 4, "Orrin")), ["word0", "word1", "Orrin", "word5"])
        self.assertEqual(text(Reading(1, 2, "Orrin")), text())  # it stands for a word that goes
        self.assertEqual(text(Reading(2, 3, "a line", True)), text())  # nothing of this line is left
        self.assertEqual(" ".join(text(Reading(1, 5, "Orrin word4 word5", True))), "word0 Orrin word4 word5")

    def test_a_video_without_a_japanese_sound_keeps_its_file(self):
        self.assertEqual(render.revision(voice=()), render.revision())
        self.assertNotEqual(render.revision(voice=("f3", 0.0)), render.revision())


if __name__ == "__main__":
    unittest.main()
