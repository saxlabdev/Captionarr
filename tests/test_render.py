"""C23: words become a playable ASS file, and no layout changes a word or the time it was spoken. Made-up words only."""

import itertools
import pathlib
import random
import re
import subprocess
import tempfile
import unittest
from dataclasses import replace

from captionarr import breaks, formats, recognition, render, repair
from captionarr.recognition import Chunk, Request, Word
from captionarr.render import Layout, RenderError, Shown, ass, cues, shown
from captionarr.repair import Reading
from captionarr.store import Store
from tests.test_recognition import video

TALK = (
    "I told you already, the bridge is closed until morning. Then how did you get across? Nobody would ever find the "
    "old lighthouse, because the path was washed away years ago. Run! Not now. Mr. Orrin said that it was over."
)


def spoken(text, start=0.0, each=0.25, pause=0.05):
    out = []
    for word in text.split():
        out.append(Word(word, round(start, 3), round(start + each, 3)))
        start += each + pause + (0.5 if breaks.ends_sentence(word) else 0.0)
    return out


def text_of(made):
    return " ".join(line.removeprefix("- ") for cue in made for line in cue.lines).split()


class Layouts(unittest.TestCase):
    def test_another_width_keeps_every_word_and_its_time(self):
        """The first acceptance check, from stored words."""
        with tempfile.TemporaryDirectory() as folder, Store(folder) as store:
            seen = store.record("/synthetic/ep-1.mkv", video(), store.add_item("ep-1"))
            run = recognition.begin(store, seen.source, 1, Request("made-up 1.0", "m", "r", "en", "", {}, {}))
            transcript = recognition.finish(store, run, spoken(TALK), [Chunk(0, 60)])
            before = recognition.words_of(store, transcript)
            made = {width: cues(shown(before), Layout(width=width)) for width in (42, 32, 20)}
            self.assertEqual(recognition.words_of(store, transcript), before)
        for width, result in made.items():
            with self.subTest(width=width):
                self.assertEqual([n for cue in result for n in cue.words], list(range(len(before))))
                self.assertEqual(text_of(result), TALK.split())
                self.assertLessEqual(max(len(line) for cue in result for line in cue.lines), width)
        self.assertGreater(len(made[20]), len(made[42]))

    def test_the_revision_names_the_layout(self):
        self.assertEqual(render.revision(), render.revision(Layout()))
        self.assertNotEqual(render.revision(), render.revision(Layout(width=32)))
        self.assertEqual(render.revision(), "ass-15-7dd4780fb38cbfc0")  # another name makes every finished file again

    def test_a_stock_phrase_before_the_first_line_is_left_out(self):
        first, talk = spoken("Thank you. You!", 0.2), spoken("The bridge is closed.", 30.0)
        words = [*first, *talk, *spoken("Thank you.", 60), *spoken("Run now.", 90), *spoken("Thank you.", 120)]
        self.assertEqual(render.invented(words, 2), {0, 1, 2})  # and none of the later ones
        gap = talk[0].start - first[1].end
        self.assertEqual(render.invented(words, gap), {0, 1})  # the second one is nearer
        self.assertEqual(render.invented(words, 0), set())
        answered = [*spoken("Thank you.", 0.2), *spoken("Run now.", 1.5)]
        self.assertEqual(render.invented(answered, 2), set())
        self.assertEqual(render.invented([*spoken("Thank you, Orrin.", 0.2), *talk], 2), set())
        for only in ([], first):  # never a whole video
            self.assertEqual(render.invented(only, 2), set())
        for unknown in ([Word("You.", None, None), *talk], [*first, Word("Run.", None, None), *talk]):
            self.assertEqual(render.invented(unknown, 2), set())
        made = cues(render.without(shown(words), render.invented(words, Layout().opening)))
        self.assertEqual(text_of(made)[:4], "The bridge is closed.".split())
        self.assertEqual(text_of(made).count("Thank"), 2)
        self.assertNotEqual(render.revision(Layout(opening=5)), render.revision())

    def test_a_translation_is_silent_only_for_long_and_with_enough_lines(self):
        lines = [(n * 2.0, n * 2.0 + 1.5) for n in range(render.ENOUGH)]  # to 99.5
        self.assertEqual(render.silences(reversed(lines)), ((100.5, float("inf")),))
        self.assertEqual(render.silences(lines[1:]), ())
        for start, found in ((119.5, 2), (119.4, 1)):
            self.assertEqual(len(render.silences([*lines, (start, 121.0)])), found)
        late = [(a + 20, b + 20) for a, b in lines]
        self.assertEqual(render.silences([*late, (20.0, 200.0)]), ((1.0, 19.0), (201.0, float("inf"))))

    def test_an_unsure_passage_goes_where_the_translation_is_silent(self):
        def said(start, sure):
            return [replace(w, confidence=sure) for w in spoken("Over the river. Under the moon.", start)]

        def text(words, *silent):
            made, gone = render.finished(words, silent=silent)
            self.assertEqual([n for cue in made for n in cue.words], [n for n in range(len(words)) if n not in gone])
            return [round(words[cue.words[0]].start) for cue in made if cue.words[0] % 6 == 0]

        words = [*said(5, 0.5), *said(40, 0.5), *said(80, 0.9)]
        self.assertEqual(text(words), [5, 40, 80])
        self.assertEqual(text(words, (30.0, 100.0)), [5, 80])  # the last one was heard well
        self.assertEqual(text(words, (0.0, 20.0), (30.0, 100.0)), [80])
        self.assertEqual(text(words, (40.5, 100.0)), [5, 40, 80])  # it begins while somebody speaks there too
        # Without 15 seconds between them they are one passage, and its mean decides
        self.assertEqual(text([*said(40, 0.5), *said(50, 0.95)], (30.0, 100.0)), [40, 50])
        unknown = [replace(w, confidence=None) for w in said(40, None)]
        self.assertEqual(text(unknown, (30.0, 100.0)), [40])
        self.assertNotEqual(render.revision(silent=((30.0, 100.0),)), render.revision())
        self.assertEqual(render.revision(silent=()), render.revision())

    def test_the_translation_says_which_sentences_share_a_subtitle(self):
        words = spoken("Stay down. They have already seen us.", 10)
        apart, one = [("Stay down.",), ("They have already seen us.",)], [("Stay down. They have already seen us.",)]

        def lines(*together):
            made, gone = render.finished(words, together=together)
            self.assertEqual(([n for cue in made for n in cue.words], gone), (list(range(len(words))), frozenset()))
            return [cue.lines for cue in made]

        first, last = words[0].start, words[-1].end
        self.assertEqual(lines(), apart)
        self.assertEqual(lines((first, last)), one)
        self.assertEqual(lines((first, words[1].end), (words[2].start, last)), apart)
        self.assertEqual(lines((first - 9, first - 5)), apart)
        self.assertNotEqual(render.revision(together=((first, last),)), render.revision())
        self.assertEqual(render.revision(together=()), render.revision())

    def test_a_translated_line_of_two_people_puts_nothing_together(self):
        lines = [(n * 2.0, n * 2.0 + 1.5, "Well-known. So - no.") for n in range(render.ENOUGH)]
        every = tuple(x[:2] for x in lines)
        self.assertEqual(render.together(reversed(lines)), every)
        self.assertEqual(render.together(lines[1:]), ())  # too short to say anything
        self.assertEqual(render.together([*lines[1:], (0.0, 1.5, "- Who is it? - Me.")]), every[1:])

    def test_a_text_that_fits_on_one_line_stays_on_one(self):
        self.assertEqual(breaks.lines("I would stay here, but nobody asked me to.".split(), 42),
                         ("I would stay here, but nobody asked me to.",))
        self.assertEqual(len(breaks.lines("I would stay here, but nobody asked me too.".split(), 42)), 2)

    def finished(self, words):
        made, gone = render.finished(words)
        self.assertEqual([n for cue in made for n in cue.words], [n for n in range(len(words)) if n not in gone])
        return text_of(made)

    def test_of_a_phrase_that_is_stuck_only_the_first_is_shown(self):
        before, after = spoken("The bridge is closed."), spoken("Nobody went across.", 90)
        for phrase in ("Open the gate.", "open the gate", "Wait, go back now, please Orrin"):
            for times, left in ((9, 9), (10, 1), (40, 1)):
                with self.subTest(phrase=phrase, times=times):
                    text = self.finished([*before, *spoken(" ".join([phrase] * times), 3, 0.1, 0.02), *after])
                    self.assertEqual(text, ["The", "bridge", "is", "closed.", *phrase.split() * left, "Nobody", "went", "across."])
        # one that begins in the middle of the phrase goes on to the end of a sentence
        text = self.finished(spoken("me. " + "Save me. " * 12))
        self.assertEqual(text, ["me.", "Save", "me."])
        self.assertEqual(self.finished(spoken("Orrin! " * 30)), ["Orrin!"] * 30)  # a name can be shouted

    def test_what_no_dub_says_is_left_out_wherever_it_stands(self):
        before, after = spoken("The bridge is closed."), spoken("Nobody went across.", 90)
        for line in ("Subtitles by somebody.", "Thanks for watching!", "橋は閉まっている。", "See you in the next video."):
            with self.subTest(line=line):
                text = self.finished([*before, *spoken(line, 40), *after])
                self.assertEqual(text, "The bridge is closed. Nobody went across.".split())
        for line in ("Thanks for watching him.", "Awww. Come here.", "It is to be continued by you."):
            with self.subTest(line=line):
                self.assertEqual(self.finished([*before, *spoken(line, 40), *after])[4:-3], line.split())
        self.assertEqual(self.finished(spoken("Please subscribe.")), [])

    def test_sentences_and_pauses_end_a_subtitle(self):
        made = cues(shown(spoken("Hold the door open. Where did everyone go today?")))
        self.assertEqual([cue.lines for cue in made], [("Hold the door open.",), ("Where did everyone go today?",)])

    def test_a_line_does_not_end_in_a_word_that_belongs_to_the_next(self):
        for text, first in (
            ("She walked all the way back to the old harbor with her brother", "She walked all the way back"),
            ("I would stay here, but nobody ever asked me", "I would stay here,"),
        ):
            self.assertEqual(breaks.lines(text.split(), 42)[0], first)

    def test_dialogue_wrap_in_delivered_ass(self):
        cases = [
            ("My brother says we'll leave tomorrow morning.", "My brother says", 235),
            ("The captain thinks we can't stay much longer than planned.", "The captain thinks", 325),
            ("They turned back according to several reliable witnesses.", "They turned back", 285),
            ("We heard you were waiting outside the station.", "We heard you were waiting", 265),
            ("Please contact Ana de Silva tomorrow morning please.", "Please contact Ana de Silva", 265),
        ]
        for text, first, end in cases:
            with self.subTest(text=text):
                made, gone = render.finished(spoken(text))
                self.assertFalse(gone)
                self.assertEqual(len(made), 1)
                cue = made[0]
                self.assertEqual((cue.start, cue.end), (0, end))
                self.assertEqual(cue.words, tuple(range(len(text.split()))))
                self.assertEqual(" ".join(cue.lines), text)
                self.assertEqual(cue.lines[0], first)
                self.assertIn((first + r"\N").encode(), ass(made))

    def test_keep_clause_and_forced_breaks(self):
        for text in ("If you hurry, we can still catch the last train home.",
                     "I thought you were going to drive us there.",
                     "They turned back according to multiple independent observers."):
            self.assertEqual(cues(shown(spoken(text)))[0].lines, breaks.lines(text.split(), 42))

    def test_two_bad_lines_are_worse_than_one_long_line(self):
        self.assertEqual(
            breaks.lines(["Extraordinary", "misunderstandings!!"], 42), ("Extraordinary misunderstandings!!",)
        )
        self.assertEqual(len(breaks.lines(["Extraordinary", "misunderstandings!!"], 20)), 2)

    def test_slow_speech_does_not_leave_two_words_alone(self):
        words = [Word(word, n * 1.5, n * 1.5 + 0.3) for n, word in enumerate("gets dark and nobody can find".split())]
        self.assertEqual(cues(shown(words))[0].lines, ("gets dark and nobody",))

    def test_a_title_does_not_end_a_sentence(self):
        self.assertFalse(breaks.ends_sentence("Mr."))
        self.assertTrue(breaks.ends_sentence('over."'))

    def test_overwide_repair_wraps_inside_one_timed_unit(self):
        text = "We need to reach the old bridge before the storm arrives."
        words = [Word("Broken", 1, 2), Word("reading.", 2, 4)]
        for line in (False, True):
            with self.subTest(line=line):
                made, gone = render.finished(words, [Reading(0, 1, text, line=line)])
                self.assertFalse(gone)
                self.assertEqual(len(made), 1)
                cue = made[0]
                self.assertEqual((cue.start, cue.end, cue.words), (78, 430, (0, 1)))
                self.assertEqual(" ".join(cue.lines), text)
                self.assertEqual(len(cue.lines), 2)
                self.assertLessEqual(max(map(len, cue.lines)), 42)
                self.assertEqual(ass(made).count(rb"\N"), 1)

    def test_overwide_unit_respects_custom_width_and_impossible_wrap(self):
        unit = Shown("Stay here until dark.", 1, 2, (0,))
        self.assertEqual(cues([unit], Layout(width=12))[0].lines, ("Stay here", "until dark."))
        self.assertEqual(cues([unit], Layout(width=8))[0].lines, (unit.text,))
        self.assertEqual(cues([unit])[0].lines, (unit.text,))

    def test_a_word_longer_than_a_line_is_kept(self):
        scream = "N" + "o" * 60 + "!"
        made = cues(shown([Word("Wait.", 0, 0.4), Word(scream, 1, 3), Word("Stop.", 3.2, 3.6)]))
        self.assertIn((scream,), [cue.lines for cue in made])
        self.assertEqual(text_of(made), ["Wait.", scream, "Stop."])


class Voices(unittest.TestCase):
    def test_two_voices_get_a_dash_each(self):
        quick = [Shown("Coming?", 0, 0.25, (0,), "a"), Shown("no", 0.25, 0.5, (1,), "b")]
        self.assertEqual([cue.lines for cue in cues(quick)], [("- Coming?", "- no")])
        same = [Shown(one.text, one.start, one.end, one.words, "a") for one in quick]
        self.assertEqual([cue.lines for cue in cues(same)], [("Coming? no",)])

    def test_a_shared_subtitle_never_joins_two_voices_on_one_line(self):
        rng = random.Random(4)
        shared = 0
        for _ in range(200):
            words = spoken(TALK, pause=0.0)
            who, voice = {}, 0
            for n in range(len(words)):
                voice += rng.random() < 0.2
                who[n] = voice
            for cue in cues(shown(words, who)):
                people = [who[n] for n in cue.words]
                self.assertLessEqual(len(set(people)), 2)
                if len(set(people)) == 2:
                    shared += 1
                    self.assertTrue(all(line.startswith("- ") for line in cue.lines) and len(cue.lines) == 2)
                    self.assertEqual(len(cue.lines[0].split()) - 1, people.count(people[0]))
                else:
                    self.assertFalse(cue.lines[0].startswith("- "))
        self.assertGreater(shared, 20)


class Times(unittest.TestCase):
    def one(self, *words, **options):
        return [(cue.start, cue.end) for cue in cues(shown(words), **options)]

    def test_recover_reading_time_without_moving_past_speech(self):
        words = [Word("We need to reach the bridge by sunset.", .4, 2.1), Word("Okay.", 2.2, 3.6)]
        result, gone = render.finished(words)
        self.assertFalse(gone)
        self.assertEqual([(c.start, c.end, c.words) for c in result], [(18, 208, (0,)), (217, 390, (1,))])
        self.assertIn(b"0:00:00.18,0:00:02.08", ass(result))
        self.assertIn(b"0:00:02.17,0:00:03.90", ass(result))

    def test_no_partial_recovery_or_starving_a_following_cue(self):
        first = Word("We need to reach the bridge by sunset.", .4, 2.1)
        following = Word("Okay.", 2.2, 3.6)
        unchanged = [(18, 199), (208, 390)]
        self.assertEqual(self.one(replace(first, end=2.079), following), unchanged)
        self.assertEqual(self.one(first, following, duration=3), [(18, 199), (208, 300)])
        self.assertEqual(self.one(first, replace(following, text="We have to stick together now.")), unchanged)

    def test_final_output_recovers_available_lead_even_when_still_fast(self):
        text = "I checked the security cameras and the front door was still locked when I got back."
        words = [Word(token, 1 + i * .26, 1.221 + i * .26) for i, token in enumerate(text.split())]
        plan = cues(shown(words))
        self.assertEqual([(c.start, c.end) for c in plan], [(78, 209), (218, 542)])
        for fps in (23.976, 24, 25, 29.97, 30, 50, 60):
            layout = Layout(fps=fps)
            first, second = cues(shown(words), layout)
            made, gone = render.finished(words, layout=layout)
            self.assertFalse(gone)
            self.assertEqual(made, [replace(first, end=230 - layout.frames(2)), replace(second, start=230)])
            self.assertGreaterEqual(made[1].end - made[1].start, 300)
        made, _ = render.finished(words)
        self.assertIn(b"0:00:02.21", ass(made))
        self.assertIn(b"00:00:02,300", formats.srt(made))

    def test_final_lead_recovery_stops_at_reading_reserve_and_speech(self):
        first = Word("We need to reach the bridge by sunset.", .4, 2.079)
        following = Word("Okay.", 2.2, 3.6)
        made, _ = render.finished([first, following])
        self.assertEqual([(c.start, c.end) for c in made], [(18, 207), (216, 390)])
        made, _ = render.finished([first, following], duration=3)
        self.assertEqual([(c.start, c.end) for c in made], [(18, 207), (216, 300)])
        overlap = [replace(first, end=2.21), following]
        self.assertEqual(render.finished(overlap)[0], cues(shown(overlap)))
        # Thirty characters require 177 hundredths at 17 CPS, leaving five to spare.
        busy = replace(following, text="We have to stick together now.")
        made, _ = render.finished([first, busy])
        self.assertEqual([(c.start, c.end) for c in made], [(18, 204), (213, 390)])

    def test_particle_stays_with_its_verb_before_a_time_clause(self):
        for first, second in (
            ("but the kitchen light was still on", "when I came home."),
            ("but the kitchen light was turned on", "when I came home."),
            ("and my brother was still logged in", "when I checked."),
            ("The driver had already checked in", "before I got there."),
        ):
            tokens = (first + " " + second).split()
            self.assertEqual(breaks.particle_lines(breaks.dialogue_lines(tokens, 42), 42), (first, second))
            self.assertEqual(breaks.lines(tokens, 42)[1].split()[0], first.split()[-1])
        for text, width in (
            ("The final decision depends on when the bus arrives.", 42),
            ("but the kitchen light was still on when I came home.", 32),
            ("We were still on the road when the storm reached us.", 42),
        ):
            rows = breaks.dialogue_lines(text.split(), width)
            self.assertEqual(breaks.particle_lines(rows, width), rows)

    def test_particle_wrap_changes_only_final_single_speaker_rows(self):
        words = spoken("but the kitchen light was still on when I came home.")
        plan, = cues(shown(words))
        self.assertEqual(plan.lines, ("but the kitchen light was still", "on when I came home."))
        expected = replace(plan, lines=("but the kitchen light was still on", "when I came home."))
        self.assertEqual(render.finished(words)[0], [expected])
        voices = {i: int(i >= 6) for i in range(len(words))}
        self.assertEqual(render.finished(words, voices=voices)[0], cues(shown(words, voices)))

    def test_particle_wrap_makes_the_spoken_pause_available(self):
        tokens = "We checked every single window but the kitchen light was still on when I came home.".split()
        words = [replace(word, text=token) for word, token in zip(self.camera_words(), tokens, strict=True)]
        self.assertEqual(cues(shown(words))[1].lines, ("but the kitchen light was still", "on when I came home."))
        made, gone = render.finished(words)
        self.assertFalse(gone)
        self.assertEqual(made[0].lines, ("We checked every single window", "but the kitchen light was still on"))
        self.assertEqual(made[1].lines, ("when I came home.",))
        self.assertEqual(made[0].words + made[1].words, tuple(range(len(tokens))))
        self.assertEqual(made[1].start - made[0].end, Layout().frames(2))
        for cue in made:
            self.assertLessEqual(100 * sum(map(len, cue.lines)), 20 * (cue.end - cue.start))

    def camera_words(self, pause=.1):
        text = "I checked the security cameras and the front door was still locked when I got back."
        words = []
        start = 1
        for i, token in enumerate(text.split()):
            step = .24 if i < 10 else .5 if i < 12 else .3
            words.append(Word(token, start, start + step - .03))
            start += step + (pause if i == 11 else 0)
        return words

    def test_keep_continuous_row_with_rushed_first_clause(self):
        words = self.camera_words()
        for fps in (23.976, 24, 25, 29.97, 30, 50, 60):
            layout = Layout(fps=fps)
            first, second = cues(shown(words), layout)
            self.assertEqual(second.lines, ("and the front door was still locked", "when I got back."))
            made, gone = render.finished(words, layout=layout)
            self.assertFalse(gone)
            left, right = made
            self.assertEqual(left.lines, first.lines + second.lines[:1])
            self.assertEqual(right.lines, second.lines[1:])
            self.assertEqual(left.words, tuple(range(12)))
            self.assertEqual(right.words, tuple(range(12, 16)))
            self.assertEqual((left.start, right.end), (first.start, second.end))
            self.assertEqual(right.start - left.end, layout.frames(2))
            self.assertGreaterEqual(left.end, 437)
            self.assertLessEqual(right.start, 450)
            for cue in made:
                self.assertLessEqual(100 * sum(map(len, cue.lines)), 20 * (cue.end - cue.start))

    def test_keep_rows_in_place_without_a_safe_clause_boundary(self):
        words = self.camera_words()
        for trial, voices in (
            (self.camera_words(.0), {}),
            (words[:5] + [replace(words[5], text="And")] + words[6:], {}),
            (words[:11] + [replace(words[11], end=4.92)]
             + [replace(w, start=w.start + .55, end=w.end + .55) for w in words[12:]], {}),
            (words, {i: int(i >= 5) for i in range(len(words))}),
            (words[:7] + [replace(words[7], start=None, end=None)] + words[8:], {}),
            (words[:6] + [replace(words[6], start=words[5].end - .01)] + words[7:], {}),
        ):
            plan = cues(shown(trial, voices))
            self.assertEqual(plan[0].words, tuple(range(5)))
            made, _ = render.finished(trial, voices=voices)
            self.assertEqual([(c.words, c.lines) for c in made], [(c.words, c.lines) for c in plan])

    def rushed_phrase(self):
        text = "I have been trying to reach the department of transportation because the bridge is closed."
        words = []
        start = 1
        for i, token in enumerate(text.split()):
            step = .24 if i < 8 else .5 if i < 10 else .29
            words.append(Word(token, start, start + step - .03))
            start += step + (.1 if i == 9 else 0)
        return words

    def test_fast_phrase_uses_the_pause_before_a_clause(self):
        words = self.rushed_phrase()
        text = " ".join(w.text for w in words)
        plan = cues(shown(words))
        self.assertEqual(plan[1].words[0], 8)
        self.assertGreater(100 * len(plan[0].lines[0]), 20 * (plan[0].end - plan[0].start))
        for fps in (23.976, 24, 25, 29.97, 30, 50, 60):
            layout = Layout(fps=fps)
            made, gone = render.finished(words, layout=layout)
            self.assertFalse(gone)
            if fps >= 50:  # The existing timing pass already gives the phrase enough time.
                self.assertEqual(made, cues(shown(words), layout))
                continue
            left, right = made
            self.assertEqual((left.start, right.end), (plan[0].start, plan[1].end))
            self.assertEqual(left.words, tuple(range(10)))
            self.assertEqual(right.words, tuple(range(10, 15)))
            self.assertEqual(" ".join(left.lines + right.lines), text)
            self.assertEqual(right.start - left.end, layout.frames(2))
            self.assertGreaterEqual(left.end, 389)
            self.assertLessEqual(right.start, 402)
            for cue in made:
                self.assertLessEqual(100 * sum(map(len, cue.lines)), 20 * (cue.end - cue.start))

    def test_clause_move_needs_confirmed_speech_and_room(self):
        words = self.rushed_phrase()
        missing = words[:9] + [replace(words[9], start=None, end=None)] + words[10:]
        no_pause = words[:10] + [replace(w, start=w.start - .1, end=w.end - .1) for w in words[10:]]
        for trial, voices, duration, shift in (
            (missing, {}, None, 0), (no_pause, {}, None, 12), (words, {9: "other"}, None, 12), (words, {}, 5.5, 0),
        ):
            left, right = cues(shown(trial, voices), duration=duration)
            self.assertEqual(right.words[0], 8)
            # Timing may recover unused lead, but no word may change cues.
            expected = [replace(left, end=left.end + shift), replace(right, start=right.start + shift)]
            self.assertEqual(render.finished(trial, voices=voices, duration=duration)[0], expected)

    def test_separate_answer_after_long_silence_starts_with_speech(self):
        for fps in (23.976, 24, 25, 29.97, 30, 50, 60):
            layout = Layout(fps=fps)
            words = [Word("Wait.", 1, 1.6), Word("It", 5, 5.3), Word("was", 5.3, 5.7), Word("me.", 5.7, 6)]
            first, answer = cues(shown(words), layout)
            self.assertEqual(answer.start, 478)
            made, gone = render.finished(words, layout=layout)
            self.assertFalse(gone)
            self.assertEqual(made, [first, replace(answer, start=500)])
            self.assertIn(b"0:00:05.00,0:00:06.30", ass(made))
            self.assertIn(b"00:00:05,000 --> 00:00:06,300", formats.srt(made))

    def test_resumed_dialogue_needs_silence_and_reading_room(self):
        first = Word("Wait.", 1, 1.6)
        answer = Word("It was me.", 3.6, 4.6)
        for trial, duration in (
            ([first, replace(answer, start=3.599)], None),
            ([first, replace(answer, text="The south gate is open.")], None),
            ([first, answer], 4.42),
            ([first, Word("It", 3.6, 4), Word("was", None, None), Word("me.", 4.3, 4.6)], None),
        ):
            self.assertEqual(render.finished(trial, duration=duration)[0], cues(shown(trial), duration=duration))
        self.assertEqual(render.finished([first, answer])[0][-1].start, 360)
        later = replace(answer, start=3.601)
        self.assertEqual(render.finished([first, later])[0][-1].start, 361)

    def test_delayed_answer_in_final_output_only(self):
        words = [Word("The", 1, 1.25), Word("code", 1.25, 1.6), Word("is", 1.6, 2), Word("seven.", 5.001, 5.5)]
        self.assertEqual(cues(shown(words))[0].lines, ("The code is seven.",))
        for fps in (23.976, 24, 25, 29.97, 30, 50, 60):
            made, gone = render.finished(words, layout=Layout(fps=fps))
            self.assertFalse(gone)
            self.assertEqual([(c.start, c.end, c.lines, c.words) for c in made], [
                (78, 230, ("The code is",), (0, 1, 2)), (501, 585, ("seven.",), (3,))])
            self.assertIn(b"0:00:05.01,0:00:05.85", ass(made))
            self.assertIn(b"00:00:05,010 --> 00:00:05,850", formats.srt(made))

    def test_exact_pause_is_independent_of_clock_position(self):
        for onset, count in ((2.279999, 1), (2.28, 2), (2.280001, 2)):
            words = [Word("Wait", 0, .28), Word("stop.", onset, 2.8)]
            self.assertEqual(len(render.finished(words)[0]), count)

    def test_pause_split_requires_room_and_confirmed_word_times(self):
        words = [Word("The code is", 1, 2), Word("seven.", 5, 5.5)]
        for trial, opts in [
            (words, {"duration": 5.8}),
            ([words[0], Word("seven.", 3.99, 4.5)], {}),
            ([words[0], Word("actually", None, None), words[1]], {}),
            ([Word("The code is", 1, 2), Word("seven hundred and twenty five.", 5, 5.4)], {}),
        ]:
            self.assertEqual(render.finished(trial, **opts)[0], cues(shown(trial), **opts))
        self.assertEqual(len(render.finished([words[0], Word("seven.", 4, 4.5)])[0]), 2)

    def test_delayed_answer_respects_repair_ids_voices_and_omissions(self):
        words = [Word("Noise", 0, .2), Word("The code is", 1, 2), Word("sew", 5, 5.2), Word("ven.", 5.2, 5.6)]
        reasons = {}
        made, gone = render.finished(words, [Reading(2, 3, "seven.")], unvoiced=frozenset({0}), omissions=reasons)
        self.assertEqual(gone, {0})
        self.assertEqual(reasons, {0: "voice"})
        self.assertEqual([(c.words, c.lines) for c in made], [((1,), ("The code is",)), ((2, 3), ("seven.",))])
        shared = shown(words[1:], {0: "a", 1: "b", 2: "b"})
        self.assertEqual(render.finished(words[1:], voices={0: "a", 1: "b", 2: "b"})[0], cues(shared))

    def test_pause_split_keeps_following_cue_and_picture_limit(self):
        words = [Word("The code is", 1, 2), Word("seven.", 5, 5.5), Word("Why?", 7, 7.3)]
        plan = cues(shown(words), duration=8)
        final, _ = render.finished(words, duration=8)
        self.assertEqual(len(final), 3)
        self.assertEqual(final[-1], plan[-1])
        self.assertEqual(final[1].start, 500)

    def test_picture_end_keeps_whole_hundredths_after_subtraction(self):
        for start, end, expected in ((0, 4.35, 435), (0.021, 263.931, 26391)):
            word = Word("Exit", end - start - 1, end - start)
            for change, limit in ((-0.001, expected - 1), (0, expected), (0.001, expected)):
                with self.subTest(start=start, change=change):
                    self.assertEqual(self.one(word, duration=end + change - start)[0][1], limit)

    def test_alone_it_leads_lingers_and_lasts_a_second(self):
        self.assertEqual(self.one(Word("Go.", 5.0, 5.2)), [(478, 578)])
        self.assertEqual(self.one(Word("Go.", 5.0, 6.5)), [(478, 680)])
        self.assertEqual(self.one(Word("Go.", 0.1, 0.3)), [(0, 100)])

    def test_fast_speech_stays_up_until_it_can_be_read(self):
        text = "Everyone out of the building right now!"  # 39 characters, so 1.95 seconds
        self.assertEqual(self.one(*spoken(text, start=5, each=0.17, pause=0.0)), [(478, 478 + 195)])
        # But not longer than HOLD after the last word.
        self.assertEqual(self.one(*spoken(text, start=5, each=0.1, pause=0.0)), [(478, 570 + render.HOLD)])

    def test_never_longer_than_seven_seconds(self):
        self.assertEqual(self.one(Word("Aaah!", 5, 25)), [(478, 1178)])
        slow = [Word(f"word{n}", n * 3, n * 3 + 1) for n in range(9)]
        self.assertTrue(all(end - start <= 700 for start, end in self.one(*slow)))

    def test_a_very_slow_sentence_is_split_so_its_last_word_is_seen(self):
        slow = [Word(word, n * 2.4, n * 2.4 + 0.4) for n, word in enumerate("You will never leave".split())]
        last = cues(shown(slow))[-1]
        self.assertTrue(last.start <= 720 and last.end >= 760)

    def test_it_stays_until_the_last_voice_stops(self):
        both = [Word("Nooo", 1.0, 4.0), Word("way!", 1.5, 1.9)]
        self.assertEqual(self.one(*both), [(78, 400 + render.LINGER)])

    def test_a_short_gap_is_closed_and_a_long_one_stays(self):
        for wait, gap in ((0.7, 9), (2.0, 200 - render.LINGER - render.LEAD)):
            with self.subTest(wait=wait):
                made = self.one(Word("Stop right there.", 5, 6), Word("Why?", 6 + wait, 6.3 + wait))
                self.assertEqual(made[1][0] - made[0][1], gap)

    def test_flicker_uses_elapsed_time_but_keeps_two_picture_frames(self):
        for fps in (24000 / 1001, 24, 25, 30000 / 1001, 30, 50, 60):
            layout = Layout(fps=fps)
            for space in (38, 49, 50, 51):
                with self.subTest(fps=fps, space=space):
                    # Speech ends at 6 s. The initial tail lasts 300 ms.
                    next_start = 630 + space
                    made = self.one(Word("Stop right there.", 5, 6),
                                    Word("Why?", (next_start + 22) / 100, 7.5), layout=layout)
                    self.assertEqual(made[0][0], 478)
                    self.assertEqual(made[1][0], next_start)
                    gap = layout.frames(2) if space < max(50, layout.frames(12)) else space
                    self.assertEqual(made[1][0] - made[0][1], gap)

    def test_flicker_does_not_overextend_an_already_long_tail(self):
        layout = Layout(fps=60)
        first, second = self.one(Word("Stop right there.", 5, 5.1), Word("Why?", 6.38, 6.8), layout=layout)
        self.assertEqual(first, (478, 578))
        self.assertEqual(second[0], 616)

    def test_a_short_one_before_quick_speech_is_still_seen(self):
        first, then = self.one(Word("No!", 5.0, 5.1), Word("Get away from her this instant.", 5.5, 7.0))
        self.assertEqual(first, (478, 478 + 84))  # 20 frames
        self.assertEqual(then[0], 478 + 84 + 9)  # a little late, not before the first is gone

    def test_nothing_is_shown_after_the_video(self):
        self.assertEqual(self.one(Word("Bye.", 9.5, 9.9), duration=10.0)[0][1], 1000)
        self.assertEqual(self.one(Word("One.", 1, 1.4), Word("Late.", 11, 12), duration=10.0)[1], (995, 1000))
        with self.assertRaises(RenderError):
            self.one(Word("Late.", 11, 12), Word("Later.", 14, 15), Word("Last.", 17, 18), duration=0.1)

    def test_a_word_without_a_time_shares_out_the_time_around_it(self):
        words = [Word("I", 1.0, 1.2), Word("never", None, None), Word("saw", None, None), Word("it.", 2.0, 2.2)]
        text = shown(words)
        self.assertTrue(1.2 <= text[1].start < text[1].end == text[2].start < text[2].end <= 2.0)
        self.assertEqual(len(cues(text)), 1)
        crossed = shown([Word("Run!", 0, 2), Word("Now", None, None), Word("Go!", 1.5, 1.8)])
        self.assertEqual((crossed[1].start, crossed[1].end), (2, 2))
        for edge in (
            [Word("Um", None, None), *spoken("yes.", start=3)],
            [*spoken("yes.", start=3), Word("Um", None, None)],
        ):
            self.assertEqual(sum(len(cue.words) for cue in cues(shown(edge))), 2)
        with self.assertRaises(RenderError):
            shown([Word("lost", None, None)])
        self.assertEqual(cues(shown([])), [])

    def test_a_reading_keeps_the_numbers_and_times_of_its_words(self):
        words = [Word(" " + w.text, w.start, w.end) for w in spoken("Tell Zif Corl, then hide the zy fur now.")]
        plain = shown(words, {1: "a", 2: "b"})
        got = shown(words, {1: "a", 2: "b"}, [Reading(7, 7, "Zy Fur"), Reading(1, 2, "Zyphquorl,"), Reading(6, 6, "a")])
        self.assertEqual(" ".join(one.text for one in got), "Tell Zyphquorl, then hide the a Zy Fur now.")
        self.assertEqual([one.words for one in got], [(0,), (1, 2), (3,), (4,), (5,), (6,), (7,), (8,)])
        self.assertEqual((got[1].start, got[1].end, got[1].voice), (words[1].start, words[2].end, "a"))
        self.assertEqual((got[6].start, got[6].end), (words[7].start, words[7].end))
        same = shown(words, {1: "a", 2: "b"}, [Reading(1, 2, "Ziff Coral,")])
        self.assertEqual([replace(x, text="") for x in same], [replace(x, text="") for x in plain])
        self.assertEqual([x.text for x in same[1:3]], ["Ziff", "Coral,"])
        crossed = shown([Word("Zif", 0, 2), Word("Corl", 1, 1.5)], None, [Reading(0, 1, "Zyphquorl")])
        self.assertEqual((crossed[0].start, crossed[0].end), (0, 2))

    def test_a_word_the_recogniser_split_is_shown_whole(self):
        said = " We met at 11| a|.m.| in a five|-star| hotel| with a 32|-year|-old| guard,| 3|.5| miles| off.".split("|")
        words = [Word(text, n * 0.3, n * 0.3 + 0.25) for n, text in enumerate(said)]
        whole = "We met at 11 a.m. in a five-star hotel with a 32-year-old guard, 3.5 miles off."
        for width in (42, 32, 20):
            made = cues(shown(words), Layout(width=width))
            self.assertEqual(text_of(made), whole.split())
            self.assertEqual([n for cue in made for n in cue.words], list(range(len(words))))
        self.assertEqual([one.text for one in shown(words)], [text.strip() for text in said])  # each keeps its time

    def test_a_new_word_is_never_joined(self):
        for first, second in ((" Wait.", "-No."), (" so", "Then"), (" so", " -no"), (" so", "-"), (" so", '"Go')):
            with self.subTest(second=second):
                words = [Word(" Oh", 0, 0.2), Word(first, 0.2, 0.4), Word(second, 0.4, 0.6)]
                self.assertEqual(" ".join(text_of(cues(shown(words)))), f"Oh {first.strip()} {second.strip()}")
        unmarked = [Word("so", 0, 0.2), Word("-no", 0.2, 0.4)]  # nothing here says where a word starts
        self.assertEqual(text_of(cues(shown(unmarked))), ["so", "-no"])
        two = [Word(" five", 0, 0.2), Word("-star", 0.2, 0.4)]
        self.assertEqual(text_of(cues(shown(two))), ["five-star"])
        self.assertEqual(text_of(cues(shown(two, {0: "a", 1: "b"}))), ["five", "-star"])  # two people speak

    def test_a_long_chain_still_fits_a_line_and_a_subtitle(self):
        for each in (0.1, 0.9):
            words = [Word("-da" if n else " Da", n * each, n * each + each) for n in range(40)]
            made = cues(shown(words))
            self.assertEqual([n for cue in made for n in cue.words], list(range(40)))
            self.assertLessEqual(max(len(line) for cue in made for line in cue.lines), 42)
            self.assertLessEqual(max(cue.end - cue.start for cue in made), 700)
            self.assertNotIn(" ", "".join(line for cue in made for line in cue.lines))

    def test_a_reading_of_a_split_word(self):
        words = [Word(t, n, n + 0.5) for n, t in enumerate((" a", " five", "-star", " inn"))]
        for reading, expected in (
            (Reading(2, 2, "-stair"), "a five-stair inn"),
            (Reading(2, 2, "stars"), "a five stars inn"),
            (Reading(1, 1, "nine"), "a nine-star inn"),
            (Reading(1, 2, "Fy Vestar"), "a Fy Vestar inn"),
            (Reading(1, 2, "Fyvestar"), "a Fyvestar inn"),
        ):
            with self.subTest(expected=expected):
                self.assertEqual(" ".join(text_of(cues(shown(words, readings=[reading])))), expected)

    def test_from_heard_words_to_a_file_with_the_chosen_name(self):
        class Chooser:
            name = "made-up 1"

            def choose(self, question):
                return repair.Answer(0, "a known name")

        with tempfile.TemporaryDirectory() as folder, Store(folder) as store:
            seen = store.record("/synthetic/ep-1.mkv", video(), store.add_item("ep-1"))
            run = recognition.begin(store, seen.source, 1, Request("made-up 1.0", "m", "r", "en", "", {}, {}))
            heard = recognition.finish(store, run, spoken("Tell Zif Corl, okay? Gonna be f-fine."))
            doubt = repair.Doubt(1, 2, "a name", (repair.Candidate("Zyphquorl", "glossary"),))
            words, files = recognition.words_of(store, heard), {}
            for chooser in (Chooser(), None):
                chosen = repair.readings(store, heard, repair.settle(store, heard, [doubt], chooser))
                made = cues(shown(words, readings=chosen))
                self.assertEqual([n for cue in made for n in cue.words], list(range(len(words))))
                files[chooser is None] = " ".join(text_of(made))
                self.assertIn(files[chooser is None].split()[1].encode(), ass(made))
        self.assertEqual(files[False], "Tell Zyphquorl, okay? Gonna be f-fine.")
        self.assertEqual(files[True], "Tell Zif Corl, okay? Gonna be f-fine.")

    def test_random_speech_always_gives_a_valid_file(self):
        """In order, never two at once, nothing lost, inside the video, however crowded or odd the times."""
        rng = random.Random(23)
        for case in range(400):
            words, t = [], 0.0
            for _ in range(rng.randrange(1, 60)):
                t = max(0.0, t + rng.choice((0, 0, 0.05, 0.4, 3, -0.5)))
                length = rng.choice((0, 0.1, 0.3, 2, 9))
                text = rng.choice(("a", "No!", "well,", "Orrin", "never", "Aa" * 30, "it.", "{x}", "Mr."))
                words.append(Word(text, t, t + length) if rng.random() > 0.1 or not words else Word(text, None, None))
                t += length
            layout = Layout(width=rng.choice((20, 42)), fps=rng.choice((23.976, 25, 60)))
            duration = rng.choice((None, t + 20))
            made = cues(shown(words), layout, duration)
            with self.subTest(case=case):
                self.assertEqual([n for cue in made for n in cue.words], list(range(len(words))))
                self.assertEqual(text_of(made), [w.text for w in words])
                self.assertTrue(all(0 <= cue.start < cue.end <= cue.start + 700 for cue in made))
                self.assertTrue(all(b.start - a.end >= layout.frames(2) for a, b in itertools.pairwise(made)))
                self.assertTrue(all(len(cue.lines) <= 2 for cue in made))
                self.assertTrue(all(len(x) <= layout.width or len(cue.words) == 1 for cue in made for x in cue.lines))
                if duration:
                    self.assertLessEqual(made[-1].end, duration * 100)


class Files(unittest.TestCase):
    def test_words_are_never_commands(self):
        made = ass(cues(shown([Word(r"{\pos(0,0)}C:\Now", 1, 2), Word("a\nb", 2, 2.5)]))).decode()
        line = next(row for row in made.splitlines() if row.startswith("Dialogue:"))
        self.assertNotRegex(line, r"(?<!\\)[{}]")
        self.assertNotIn(r"\N", line)
        self.assertIn("a b", line)

    def picture(self, folder, at):
        """One frame of black video with the file drawn on it: the box of everything that is not black."""
        width, height = 640, 360
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=black:s={width}x{height}:r=25:d=20",
             "-vf", f"ass={folder}/made.ass", "-ss", str(at), "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
            capture_output=True, check=True,
        ).stdout  # fmt: skip
        rows = [y for y in range(height) if max(raw[y * width : (y + 1) * width]) > 60]
        columns = [x for x in range(width) if max(raw[x::width]) > 60]
        return (columns[0], rows[0], columns[-1], rows[-1]) if rows else None

    def test_a_player_shows_it_when_and_where_it_should(self):
        """Fast speech, silence, two speakers and the longest line, drawn by the library that players use."""
        fast = spoken("Everybody get away from the window right now!", start=1, each=0.08, pause=0.0)
        wide = spoken("WWWWWWWW MMMMMMMM WWWWWWWW MMMMMMMM WWWWWW", start=6, each=0.3)
        both = [Word("Ready?", 14, 14.3), Word("Ready.", 14.4, 14.8)]
        words = [*fast, *wide, *both]
        made = cues(shown(words, {len(words) - 2: "a", len(words) - 1: "b"}))
        with tempfile.TemporaryDirectory() as folder:
            pathlib.Path(folder, "made.ass").write_bytes(ass(made))
            found = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "packet=pts_time", "-of", "csv=p=0", f"{folder}/made.ass"],
                capture_output=True, text=True, check=True,
            ).stdout  # fmt: skip
            self.assertEqual([round(float(x) * 100) for x in re.findall(r"[\d.]+", found)], [cue.start for cue in made])
            for silent in (0.2, 4.5, 19):
                self.assertIsNone(self.picture(folder, silent), silent)
            for cue in made:
                left, top, right, bottom = self.picture(folder, (cue.start + cue.end) / 200)
                self.assertTrue(8 < left < right < 632 and 180 < top < bottom < 352, (left, top, right, bottom))


class OmissionReasons(unittest.TestCase):
    def check_reasons(self, words, expected, **options):
        baseline, gone = render.finished(words, **options)
        reasons = {}
        made, missing = render.finished(words, omissions=reasons, **options)
        self.assertEqual((ass(made), made, missing), (ass(baseline), baseline, gone))
        self.assertEqual(set(reasons), gone)
        self.assertEqual(reasons, expected)

    def test_late_first_words_after_voice_filtering(self):
        words = [*spoken("Here.", 1), *spoken("Thank you.", 45), *spoken("Wait!", 48)]
        self.check_reasons(words, {0: "voice", 1: "opening", 2: "opening"}, unvoiced=frozenset({0}))
        self.check_reasons(words, {0: "voice"}, unvoiced=frozenset({0}), readings=[Reading(1, 3, "Wait!")])
        self.check_reasons(words, dict.fromkeys(range(4), "voice"), unvoiced=frozenset(range(4)))
        self.check_reasons([], {})

    def test_each_filter_counts_only_words_it_removed(self):
        self.check_reasons(spoken("Please subscribe."), {0: "stock", 1: "stock"})
        self.check_reasons(spoken("Go back. " * 10), dict.fromkeys(range(2, 20), "repeat"))
        soft = [replace(w, confidence=0.3) for w in spoken("The river is deep.", 5)]
        self.check_reasons(soft, dict.fromkeys(range(4), "song"), silent=((0, 20),))

    def test_every_filter_in_one_episode_sums_to_left_out(self):
        words = [*spoken("Thank you.", 0), *spoken("The bridge is closed.", 5),
                 *spoken("Go back. " * 10, 20), *spoken("Please subscribe.", 60),
                 *(replace(w, confidence=0.3) for w in spoken("The river is deep.", 80))]
        expected = {0: "opening", 1: "opening", 2: "voice", 26: "stock", 27: "stock",
                    **{n: "repeat" for n in range(8, 26)}, **{n: "song" for n in range(28, 32)}}
        reasons = {}
        baseline, gone = render.finished(words, unvoiced=frozenset({2}), silent=((70, 100),))
        made, missing = render.finished(words, unvoiced=frozenset({2}), silent=((70, 100),), omissions=reasons)
        self.assertEqual((ass(made), made, missing), (ass(baseline), baseline, gone))
        self.assertEqual(reasons, expected)
        counts = {}
        for why in reasons.values():
            counts[why] = counts.get(why, 0) + 1
        self.assertEqual(sum(counts.values()), len(gone))
        self.assertEqual(counts, {"opening": 2, "voice": 1, "repeat": 18, "stock": 2, "song": 4})


if __name__ == "__main__":
    unittest.main()
