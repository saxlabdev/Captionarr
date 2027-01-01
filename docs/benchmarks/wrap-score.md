# Cue boundaries, line wraps and rendered width

Synthetic experiment for [#401](https://github.com/saxlabdev/Captionarr/issues/401).
Run `python3 -B -m tools.study_wrap_score` and
`python3 -B -m unittest tests.test_study_wrap_score`.

The [tool](../../tools/study_wrap_score.py) counts two things separately on the same
layouts: a cue boundary, where two neighbouring words fall in different cues, and a
line wrap, where they fall on different lines of the same cue. It also measures how
wide a line within the 42-character rule is once rendered.

## Separate scores

The [mixed dialogue](reading-time.md) corpus is used with one voice at the seven
rates: 2,520 requested exchanges, 2,520 completed, 2,520 eligible, 0 excluded.
Two constructed edits are scored against the rendered baseline:

- **re-wrap**: each cue keeps its words, boundaries and times, and its lines come
  from the [wrap candidate](../../tools/study_structure.py);
- **shift a boundary**: the last word of the first cue moves into the second cue
  and both are wrapped again; 1,890 of the 2,520 exchanges allow it.

| Edit | Cue-boundary F1 | Line-wrap F1 |
| --- | ---: | ---: |
| Re-wrap every cue | 100.0 | 42.9 |
| Shift one boundary | 0.0 | 100.0 |

The re-wrap edit changes no boundary (2,184 boundary pairs, all agree) and moves
wraps both ways (840 moved pairs each way over 2,310 comparable pairs). The shift
changes no wrap among the pairs it leaves comparable (1,260 pairs, all agree) and
loses one boundary and adds another (1,890 each way). Counting every change of cue
or line as one "break" score gives 77.0 for the re-wrap edit and 40.0 for the
boundary shift; it cannot say which of the two dimensions moved.

## Rendered width

Three invented lines, each within the 42-character rule, rendered at 1280 by 720
through FFmpeg/libass with the repository's ASS header:

| Glyph class | Characters | Width | Per character |
| --- | ---: | ---: | ---: |
| narrow (`i`, `l`, `t`) | 41 | 398 px | 9.7 px |
| mixed sentence | 41 | 552 px | 13.5 px |
| wide (`W`, `M`) | 40 | 884 px | 22.1 px |

The 42-character limit counts characters, not rendered width: the wide line is 2.2
times as wide as the narrow line, and all three pass the same width check. Widths
depend on the font fallback of the host that renders them.

## Limits

Both edits are constructed to exercise the two scores; neither is a proposed rule.
No episodes, reference captions, listening test or viewer preference were used. The
widths come from one host; other fonts and players differ. No production limit
changed.
