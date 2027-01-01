# Distinguishing lighting changes from cuts

Follow-up to the [picture-cut comparison](picture-cuts.md) at `34cd49b`.
Run from the repository root with Python 3.

```sh
python3 -B -c 'from tools.study_picture_cuts import comparison; import json; print(json.dumps(comparison(), indent=2))'
python3 -B -m unittest tests.test_study_picture_cuts
```

The earlier low-contrast fixture raises every channel by 12. This can also describe
a lighting change. Keep that label and add a second example where a faint vertical
division becomes horizontal with the same mean brightness. Other controls include
a brightness step, a sustained white shot and a deliberate white insert identical
to the existing double flash.

Both methods use two frames on each side. The alternative subtracts the average
brightness change before counting how many channel samples differ by at least 10.
At least one quarter must change. An initial mean residual test mistook a moving
block returning to its starting position for a cut. The area threshold was chosen
after seeing that failure. This is development evidence.

If two near-white frames return to a similar picture, keep both edge timestamps in
`ambiguous` for review and leave them out of `cuts`. These are still misses when
the flash was labelled as an intentional insert. A non-white flash or a longer
flash can still be mistaken for a cut.

## Results

For each method 84 requested sequences, 84 completed, 84 eligible and zero excluded.
Twelve invented sequences repeat under seven clocks. The 77 labelled edges include
intentional white inserts. Ambiguous edges are a separate annotation and overlap
the missed count where appropriate.

| Measure | Original two-frame method | Spatial comparison |
| --- | ---: | ---: |
| Exact edge hits | 63 | 56 |
| Missed edges | 14 | 21 |
| False edges | 21 | 0 |
| Edges set aside for review | 0 | 28 |
| Hits on faint spatial changes | 0 | 7 |
| Hits on original uniform +12 changes | 0 | 0 |
| Hits around brief colored shots | 14 | 14 |

The spatial method trades seven net hits for fewer false suggestions. It cannot
distinguish two different labels on identical pictures. Keep both methods offline.
No actual episodes, model calls, subtitle edits or production defaults are involved.
