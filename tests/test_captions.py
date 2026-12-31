"""C20: episodes that already have captions of the dub (decision 0006). Made-up words only."""

import contextlib
import pathlib
import random
import subprocess
import tempfile
import unittest
import unittest.mock

from captionarr import captions
from captionarr.captions import Track, compare, judge
from captionarr.observe import Unusable
from captionarr.recognition import Word
from captionarr.publish import digest_bytes
from captionarr.store import Store
from tools import package_inputs

LENGTH = 1440.0
SPANS = captions.windows(LENGTH)
LINE = 8  # words
rnd = random.Random(20)
VOCABULARY = ["".join(rnd.choices("abcdefghijklmnop", k=5)) for _ in range(900)]
OTHERS = ["".join(rnd.choices("qrstuvwxyz", k=5)) for _ in range(900)]
DUB = [(4.0 * n, [rnd.choice(VOCABULARY) for _ in range(LINE)]) for n in range(int(LENGTH / 4))]


def spoken(lines, seconds=3.0):
    return [(t + seconds * (n + 0.5) / LINE, w) for t, words in lines for n, w in enumerate(words)]


HEARD = [Word(w.upper() + ",", t - 0.1, t + 0.1) for t, w in spoken(DUB)]


def alike(share):
    """The dub with this share of its lines, evenly spread, and the others worded in another way."""
    return [
        (t, w if int((n + 1) * share) > int(n * share) else [rnd.choice(OTHERS) for _ in w])
        for n, (t, w) in enumerate(DUB)
    ]


# As close as a real translation came to the captions: 73% of the wording in runs, but few lines word for word.
CLOSE = [
    (t, w if n % 10 in (0, 4, 7) else [*w[:7], "other"] if n % 10 in (1, 3, 5, 8, 9) else rnd.choices(OTHERS, k=LINE))
    for n, (t, w) in enumerate(DUB)
]


def meant(lines, share=4):
    """Another wording, in which one word of ``share`` is the same, as names and rare words are."""
    return [(t, [x if n % share == 1 else rnd.choice(OTHERS) for n, x in enumerate(w)]) for t, w in lines]


def track(lines, place="inside", **more):
    return Track(place, 0, tuple(spoken(lines)), **more)


class Judging(unittest.TestCase):
    def judge(self, *tracks, heard=HEARD, **more):
        return judge(heard, tracks, SPANS, **more)

    def outcome(self, *tracks, **more):
        got = self.judge(*tracks, **more)
        return got.action, got.reason

    def test_which_text_beside_can_be_the_translation(self):
        whole = lambda lines: captions.whole(HEARD, track(lines, "beside"), SPANS)
        for name, lines in (("closest", CLOSE), ("half the wording", alike(0.5)), ("far", meant(DUB)),
                            ("one word a line", meant(DUB, 8)), ("3 s late", [(t + 3, w) for t, w in meant(DUB)]),
                            ("terse", [line for n, line in enumerate(meant(DUB)) if n % 4])):  # fmt: skip
            self.assertTrue(whole(lines), name)
        # Captions of the dub that compare calls different, because they have other times or are not all there
        for name, lines in (("late", [(t + 20, w) for t, w in DUB]), ("faster", [(t * 0.959, w) for t, w in DUB]),
                            ("a part", DUB[: len(DUB) * 2 // 5]), ("every second", DUB[::2]), ("forced", DUB[::15])):  # fmt: skip
            self.assertEqual(self.judge(track(lines, "beside")).verdicts[0].result, "different", name)
            self.assertFalse(whole(lines), name)
        self.assertFalse(whole(meant(DUB)[::4]))  # signs, or a part of a translation
        # A sign that moves is one event for each picture, and a text with an outline is there twice
        moving = [(t + n / 24, w) for t, w in meant(DUB)[::12] for n in range(40)]
        self.assertGreater(len(moving), len(DUB))
        self.assertFalse(whole(moving), "moving")
        twice = tuple(sorted(spoken([(t + 20, w) for t, w in DUB]) * 2))
        self.assertFalse(captions.whole(HEARD, Track("beside", 0, twice), SPANS))
        self.assertFalse(captions.whole(HEARD[:150], track(CLOSE, "beside"), SPANS))

    def test_text_must_reach_half_of_the_two_minute_parts(self):
        words = tuple(spoken(meant(DUB)))
        self.assertGreaterEqual(captions.spread(words, LENGTH), captions.SPREAD)
        early = tuple((t, w) for t, w in words if t < 5 * captions.PART)
        self.assertLess(captions.spread(early, LENGTH), captions.SPREAD)
        self.assertTrue(captions.whole(HEARD, track(meant(DUB)), SPANS))
        with unittest.mock.patch.object(captions, "spread", return_value=0.42):
            self.assertFalse(captions.whole(HEARD, track(meant(DUB)), SPANS))

    def test_parts_are_whole_and_words_outside_the_video_do_not_count(self):
        pair = ((0.0, "a"), (130.0, "b"))
        self.assertEqual(captions.spread(pair, 240.0), 1.0)
        self.assertEqual(captions.spread(((-5.0, "a"), (300.0, "b")), 240.0), 0.0)
        self.assertEqual(captions.spread((*pair, (250.0, "c")), 240.0), 1.0)

    def test_a_translation_has_to_belong_to_this_episode(self):
        whole = lambda lines: captions.whole(HEARD, track(lines, "beside"), SPANS)
        # The names of a show are in all its episodes, but not at the same moments
        names = ["orrin", "vess", "quillon"]
        name = lambda n, k, x, seed: names[(n * n + seed) % 3] if n % 5 == 0 and k == 3 else x
        cast = lambda lines, seed: [(t, [name(n, k, x, seed) for k, x in enumerate(w)])
                                    for n, (t, w) in enumerate(lines)]  # fmt: skip
        heard = [Word(w, t - 0.1, t + 0.1) for t, w in spoken(cast(DUB, 0))]
        another = [(t, [rnd.choice(VOCABULARY + OTHERS) for _ in w]) for t, w in DUB]
        self.assertTrue(captions.whole(heard, track(cast(meant(DUB), 0)), SPANS))
        self.assertFalse(captions.whole(heard, track(cast(another, 1)), SPANS))
        # Usual words are everywhere, so they say little about the place
        usual = lambda lines: [(t, [rnd.choice(names) if k % 2 else x for k, x in enumerate(w)]) for t, w in lines]
        heard = [Word(w, t - 0.1, t + 0.1) for t, w in spoken(usual(DUB))]
        few = [(t, [w[2] if k == 2 and n % 3 == 0 else rnd.choice(OTHERS) for k in range(LINE)])
               for n, (t, w) in enumerate(DUB)]  # fmt: skip
        self.assertTrue(captions.whole(heard, track(usual(few)), SPANS))
        for late in (-59, -20, -7, 7, 12, 59):
            self.assertFalse(whole([(t + late, w) for t, w in meant(DUB)]), late)
        self.assertFalse(whole([(t * 0.959, w) for t, w in meant(DUB)]))
        # A sign that moves is an event for each picture, but it is there only once
        moving = lambda at, words: tuple((at + n / 24, w) for n in range(96) for w in words)
        shown = lambda lines, *signs: Track("beside", 0, tuple(sorted((*spoken(lines), *sum(signs, ())))))
        start, said = DUB[15]
        self.assertFalse(captions.whole(HEARD, shown(another, moving(start, said[:2])), SPANS))
        signs = [moving(t + 100, w[:3]) for t, w in DUB[10:300:30]]
        self.assertTrue(captions.whole(HEARD, shown(meant(DUB, 8), *signs), SPANS))
        self.assertFalse(whole(alike(0)))  # nothing tells which episode it is

    def test_the_right_place_has_to_fit_clearly_better(self):
        # Every line has a word of its own, and in the text some of them stand a minute later
        said = [(4.0 * n, f"word{n}") for n in range(360)]
        fits = lambda here: captions._in_place(
            said, [(t + 60 * (n % 20 >= here), w) for n, (t, w) in enumerate(said)], [(0, LENGTH)])  # fmt: skip
        self.assertEqual([fits(here) for here in (11, 13)], [False, True])

    def test_captions_inside_the_video_are_skipped(self):
        self.assertEqual(self.outcome(track(DUB)), ("skip", "official_captions"))
        self.assertEqual(self.outcome(track(alike(0.9))), ("skip", "official_captions"))

    def test_the_same_captions_beside_the_video_are_a_question(self):
        self.assertEqual(self.outcome(track(DUB, "beside")), ("ask", "captions_beside"))
        self.assertEqual(self.outcome(track(DUB, "beside"), track(DUB)), ("skip", "official_captions"))

    def test_a_translation_is_processed_even_a_close_one(self):
        for share in (0.1, 0.5, 0.73):
            self.assertEqual(self.outcome(track(alike(share))), ("process", "no_captions"))
        self.assertEqual(self.outcome(track(CLOSE)), ("process", "no_captions"))

    def test_single_shared_words_do_not_count(self):
        loose = [(t, [w if n % 4 else "other" for n, w in enumerate(words)]) for t, words in DUB]
        self.assertEqual(self.judge(track(loose)).verdicts[0].share, 0.0)

    def test_between_the_limits_is_a_question(self):
        # Every line ends in another word, and every eighth is another line.
        near = [(t, w[:7] + ["other"] if n % 8 else ["other"] * LINE) for n, (t, w) in enumerate(DUB)]
        got = self.judge(track(near))
        self.assertTrue(captions.DIFFERENT < got.verdicts[0].share < captions.SAME)
        self.assertEqual((got.action, got.verdicts[0].reason), ("ask", "close"))

    def test_captions_for_another_cut_are_a_question(self):
        for late in (6.5, -6.5):
            got = self.judge(track([(t + late, w) for t, w in DUB]))
            self.assertEqual((got.action, got.verdicts[0].reason), ("ask", "other_times"))
        self.assertEqual(self.outcome(track([(t + 1, w) for t, w in DUB]))[0], "skip")

    def test_signs_and_parts_do_not_cause_a_skip(self):
        self.assertEqual(self.outcome(track(DUB[::40]))[0], "process")
        self.assertEqual(self.outcome(track(()))[0], "process")
        self.assertEqual(self.outcome(track(DUB[: len(DUB) // 3]))[0], "process")
        self.assertEqual(self.outcome(track(DUB[::2]))[0], "process")

    def test_much_more_text_than_speech_is_not_the_captions(self):
        both = sorted(DUB + [(t + 0.01, ["note"] * LINE * 2) for t, _ in DUB], key=lambda x: x[0])
        self.assertNotEqual(self.outcome(track(both))[0], "skip")

    def test_a_recognizer_that_missed_much_is_a_question(self):
        heard = [w for n, w in enumerate(HEARD) if n // LINE % 5 not in (1, 3)]
        got = self.judge(track(DUB), heard=heard)
        self.assertEqual((got.action, got.verdicts[0].reason), ("ask", "heard_less"))

    def test_a_short_video_needs_enough_words(self):
        spans = captions.windows(300)
        for words, reason in ((90, "too_little_speech"), (110, "words")):
            got = judge(HEARD[:words], [track(alike(0.0)[: words // LINE + 1])], spans)
            self.assertEqual(got.verdicts[0].reason, reason)

    def test_captions_of_another_dub_do_not_cause_a_skip(self):
        self.assertEqual(self.outcome(track(alike(0.0)))[0], "process")

    def test_songs_in_a_few_windows_do_not_matter(self):
        song = [(t, w) for t, w in DUB if not any(a - 4 <= t < b for a, b in SPANS[:4])]
        self.assertEqual(self.outcome(track(song))[0], "skip")

    def test_generated_tracks_never_count_and_each_track_is_judged_alone(self):
        made = track(DUB, generated=True)
        self.assertEqual(self.outcome(made), ("process", "no_captions"))
        self.assertEqual(self.outcome(made, track(DUB)), ("skip", "official_captions"))
        self.assertEqual([v.result for v in self.judge(made, track(DUB)).verdicts], ["generated", "same"])

    def test_what_cannot_be_compared_is_a_question(self):
        picture = Track("inside", 0, None)
        self.assertEqual(self.outcome(picture), ("ask", "captions_doubtful"))
        self.assertEqual(self.outcome(picture, track(DUB)), ("skip", "official_captions"))
        self.assertEqual(self.outcome(track(DUB), heard=None), ("ask", "captions_doubtful"))
        self.assertEqual(self.outcome(track(DUB), heard=HEARD[:400]), ("ask", "captions_doubtful"))
        # Without a speech model, only what holds words is a question.
        self.assertEqual(self.outcome(track(()), heard=None), ("process", "no_captions"))
        self.assertEqual(self.outcome(heard=None), ("process", "no_captions"))

    def test_words_without_a_time_are_left_out(self):
        self.assertEqual(self.outcome(track(DUB), heard=[*HEARD, Word("lost", None, None)])[0], "skip")

    def test_the_users_choice_wins(self):
        self.assertEqual(self.outcome(track(DUB), choice=True), ("process", "chosen"))
        self.assertEqual(self.outcome(Track("beside", 0, None), choice=True), ("process", "chosen"))
        self.assertEqual(self.outcome(choice=False), ("skip", "chosen"))

    def test_text_is_not_printed(self):
        self.assertNotIn(DUB[0][1][0], repr(self.judge(track(DUB))))

    def test_where_to_listen(self):
        self.assertEqual(len(SPANS), 12)
        self.assertTrue(all(abs(b - a - 30) < 1e-6 and 0 <= a and b <= LENGTH for a, b in SPANS))
        self.assertTrue(all(b[0] > a[1] for a, b in zip(SPANS, SPANS[1:])))
        self.assertEqual(captions.windows(200), ((0.0, 200),))
        self.assertEqual(captions.windows(0), ())
        self.assertEqual(compare(HEARD, track(DUB), ()).reason, "too_little_speech")


def ass(lines):
    clock = lambda s: f"{int(s // 3600)}:{int(s // 60) % 60:02}:{s % 60:05.2f}"
    top = "[Script Info]\nScriptType: v4.00+\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize\nStyle: a,Arial,20\n"
    top += "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    return top + "".join(f"Dialogue: 0,{clock(a)},{clock(b)},a,,0,0,0,,{t}\n" for a, b, t in lines)


class Reading(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name) / "library"
        self.folder.mkdir()
        self.video = self.folder / "Re: made. S01E01.mkv"
        self.store = Store(pathlib.Path(folder.name) / "state")
        self.addCleanup(self.store.close)

    def make(self, *subtitles):
        """A video with these subtitle streams: a language, a title and the lines."""
        run, maps = ["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "color=s=16x16:d=5"], ["-map", "0"]
        for n, (spoken_in, title, lines) in enumerate(subtitles):
            text = self.folder.parent / f"{n}.ass"
            text.write_text(ass(lines))
            run += ["-i", str(text)]
            maps += ["-map", str(n + 1), f"-metadata:s:s:{n}", f"title={title}"]
            maps += [f"-metadata:s:s:{n}", f"language={spoken_in}"]
        subprocess.run([*run, *maps, "-c:v", "ffv1", "-c:s", "ass", f"file:{self.video}"], check=True)

    def test_streams_of_the_video(self):
        line = [(1, 3, r"{\an8}Hold, the\N[door] lantern"), (3, 4, r"{\p1}m 0 0 l 5 5{\p0}")]
        self.make(
            ("eng", "English", line),
            ("ger", "German", line),
            ("eng", "Dubtitles", line),
            ("und", "", line),
        )
        got = captions.inside(self.video)
        self.assertEqual([(t.number, t.generated) for t in got], [(0, False), (2, True), (3, False)])
        self.assertEqual([w for _, w in got[0].words], ["hold", "the", "lantern"])
        self.assertEqual([round(t, 1) for t, _ in got[0].words], [1.3, 2.0, 2.7])
        self.assertIsNone(got[1].words)
        # The picture may start later than the file.
        self.assertEqual(round(captions.inside(self.video, 0.5)[0].words[0][0], 1), 0.8)

    def test_a_text_that_was_read_only_in_part_is_not_compared(self):
        self.make(("eng", "", [(1, 3, "Hold the lantern")]))
        real = subprocess.run

        def stopped(args, **more):
            done = real(args, **more)
            done.returncode = done.returncode or int(args[0] == "ffmpeg")
            return done

        with unittest.mock.patch("captionarr.observe.subprocess.run", stopped):
            self.assertIsNone(captions.inside(self.video)[0].words)

    def test_an_episode_packaged_for_a_quality_test_is_processed(self):
        lines = lambda track: [(t, t + 3, " ".join(w)) for t, w in track]
        made = ["-f", "lavfi", "-i", f"color=s=16x16:r=2:d={LENGTH}", "-f", "lavfi", "-i", f"sine=r=8000:d={LENGTH}"]
        maps = ["-map", "0", "-map", "1", "-map", "2", "-map", "3", "-metadata:s:s:0", "title=English Dub"]
        for n, wording in enumerate((CLOSE, DUB)):
            text = self.folder.parent / f"{n}.ass"
            text.write_text(ass(lines(wording)))
            made += ["-i", str(text)]
        codecs = ["-c:v", "ffv1", "-c:a", "pcm_s16le", "-c:s", "ass", "-metadata:s:s", "language=eng"]
        run = ["ffmpeg", "-v", "error", "-nostdin", *made, *maps, *codecs, f"file:{self.video}"]
        subprocess.run(run, check=True)
        whole = judge(HEARD, captions.inside(self.video), SPANS)
        self.assertEqual([v.result for v in whole.verdicts], ["different", "same"])
        self.assertEqual(whole.action, "skip")
        lines_of = [package_inputs.lines(self.video, n) for n in (2, 3)]
        self.assertAlmostEqual(package_inputs.likeness(*lines_of)["shared"], 0.73, delta=0.02)
        given, withheld = self.folder.parent / "input", self.folder.parent / "withheld"
        package_inputs.package(self.video, [1], 2, 3, given, withheld)
        got = judge(HEARD, captions.inside(given / "episode.mkv"), SPANS)
        self.assertEqual((got.action, len(got.verdicts)), ("process", 1))

    def test_a_video_that_cannot_be_read(self):
        self.video.write_bytes(b"not a video")
        with self.assertRaises(Unusable) as caught:
            captions.inside(self.video)
        self.assertNotIn("made", str(caught.exception))

    def test_files_beside_the_video(self):
        text = "1\n00:00:01,000 --> 00:00:03,000\nHold the lantern\n"
        stem = self.video.stem
        for name in (".srt", ".eng.srt", ".EN.forced.SRT", ".ger.srt", ".eng.dubtitles.srt", ".eng.txt", " 2.srt"):
            (self.folder / (stem + name)).write_text(text)
        (self.folder / "Another.srt").write_text(text)
        (self.folder / (stem + ".eng.sup")).write_bytes(b"PG")
        (self.folder / (stem + ".en.srt")).write_bytes(b"\xff\xfe\x00broken")
        got = captions.beside(self.store, self.video)
        self.assertEqual([t.number for t in got], list(range(6)))
        self.assertEqual({t.place for t in got}, {"beside"})
        self.assertEqual(sum(t.generated for t in got), 1)
        self.assertEqual(sum(t.words is not None and len(t.words) == 3 for t in got), 3)

    def test_the_translations_beside_the_video(self):
        said = "What have you done with the lantern"
        srt = "1\n00:00:01,000 --> 00:00:03,000\n{}\n".format
        stem = self.video.stem
        for name, text in ((".eng.srt", said), (".srt", "This is not what they said"), (".eng.dubtitles.srt", said),
                           (".ger.srt", said), (".signs.srt", "Was habt ihr mit der Laterne gemacht")):  # fmt: skip
            (self.folder / (stem + name)).write_text(srt(text))
        (self.folder / (stem + ".eng.sup")).write_bytes(b"PG")
        for name in ("forced", "Signs & Songs", "dubtitlerr", "dubtitles-1", "dub"):
            (self.folder / f"{stem}.eng.{name}.srt").write_text(srt(said))
        texts = captions.written(self.store, self.video)
        self.assertEqual(sorted(("lantern" in t, "they said" in t) for t in texts), [(False, True), (True, False)])
        seen = [captions.Verdict(t, "different", "words") for t in captions.beside(self.store, self.video)]
        self.assertEqual(captions.written(self.store, self.video, seen), texts)
        for other in ("same", "doubtful", "generated"):
            with self.subTest(other):
                verdicts = [captions.Verdict(v.track, other, "words") for v in seen]
                self.assertEqual(captions.written(self.store, self.video, verdicts), [])
        # A track inside has a number of its own, which can be that of a file.
        inside = [captions.Verdict(captions.Track("inside", v.track.number, v.track.words), "different", "") for v in seen]
        self.assertEqual(captions.written(self.store, self.video, inside), [])
        # One that is no longer what was compared is never taken for a translation.
        (self.folder / (stem + ".eng.srt")).write_text(srt("What have you done with the anchor"))
        with self.assertRaises(Unusable):
            captions.written(self.store, self.video, seen)
        (self.folder / (stem + ".eng.srt")).unlink()
        with self.assertRaises(Unusable):
            captions.written(self.store, self.video, seen)

    def test_a_file_without_a_language_has_to_be_english(self):
        file = self.folder / f"{self.video.stem}.srt"
        for usual, count in ((0, 0), (3, 0), (8, 1)):  # of a hundred words
            words = ["the"] * usual + ["lamp"] * (100 - usual)
            file.write_text(f"1\n00:00:01,000 --> 00:00:03,000\n{' '.join(words)}\n")
            self.assertEqual(len(captions.written(self.store, self.video)), count, usual)

    def test_a_file_that_captionarr_published_is_its_own(self):
        data = b"1\n00:00:01,000 --> 00:00:03,000\nHold the lantern\n"
        ours = self.folder / f"{self.video.stem}.eng.srt"
        ours.write_bytes(data)
        self.assertFalse(captions.beside(self.store, self.video)[0].generated)
        with contextlib.closing(Store(self.folder.parent / "state")) as store:
            store.db.execute("PRAGMA foreign_keys = OFF")
            store.db.execute(
                "INSERT INTO delivery (publication, destination, state, intended_digest, installed_digest, created, updated)"
                " VALUES (1, 'elsewhere', 'verified', ?, ?, 0, 0)",
                (digest_bytes(data),) * 2,
            )
        self.assertTrue(captions.beside(self.store, self.video)[0].generated)
        ours.write_bytes(data + b"\n2\n00:00:04,000 --> 00:00:05,000\nEdited\n")
        self.assertFalse(captions.beside(self.store, self.video)[0].generated)


if __name__ == "__main__":
    unittest.main()
