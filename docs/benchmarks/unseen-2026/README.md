# Four-show benchmark results · 1 January 2027

This counts-only replacement for PR #458 records the
[#292 comparison](https://github.com/saxlabdev/Captionarr/issues/292#issuecomment-8249779775)
and the [#403 occurrence counts](https://github.com/saxlabdev/Captionarr/issues/403#issuecomment-8283571871).
Each condition had 43 episodes requested, 43 completed, 43 eligible and
0 excluded. These are the same four shows and episodes in every condition.
They were unused for this test when selected. Three shows had been seen
by the predecessor. Reusing this cohort cannot establish fresh unseen performance.

## What ran

| Condition | Build | Recorded setup |
| --- | --- | --- |
| without | `ea84497` | #292 comparison with lookup disabled |
| translation | `bbb55b5` | Second hearing with translation, no lookup or repair |
| names | `bbb55b5` | Second hearing with translation and lookup, no repair |
| whole | `ea84497` | Translation, names and repair enabled |

The original #292 description says the comparison copy lacked a translation.
The [#403 correction](https://github.com/saxlabdev/Captionarr/issues/403#issuecomment-8272880615)
reports that the writer read translated lines and applied the silence and
sentence-grouping rules. We retain the label “without” and leave the precise
track exposure unresolved pending verification of the original inputs.
This comparison cannot isolate the effect of translation.

## Caption agreement

| Metric | Without | Whole |
| --- | ---: | ---: |
| Word error (%) | 7.49 | 6.63 |
| Missing (%) | 3.39 | 3.39 |
| Extra (%) | 1.64 | 1.42 |
| Wrong (%) | 2.47 | 1.82 |
| Names right (%) | 62.31 | 85.66 |
| Sentence ends (%) | 85.00 | 84.91 |
| Commas (%) | 79.83 | 79.70 |
| Starts (%) | 75.01 | 74.41 |
| Ends (%) | 65.10 | 64.30 |
| Breaks (%) | 84.75 | 83.27 |
| Fast subtitles (%) | 5.90 | 5.21 |
| Extra names (count) | 25 | 46 |

The first three limits passed. Extra names rose by 21 against a limit of 20.
Starts, ends and breaks fell by 0.60, 0.80 and 1.48 percentage points,
exceeding the 0.5-point allowance. The [fallback](https://github.com/saxlabdev/Captionarr/pull/406)
remains in place. These results measure agreement with captions, not listening accuracy.

## Occurrences

The [aggregate CSV](counts.csv) contains 13 measures per condition plus the
reference count. Rows marked all sum the four anonymous show rows. Use one
level at a time. Occurrence scoring used `bbb55b5`. The recognizer was
Whisper large-v3-turbo with faster-whisper 1.2.1.

| Condition | Exact | Scorable | Unresolved | Total references |
| --- | ---: | ---: | ---: | ---: |
| without | 1,244 | 1,877 | 426 | 2,303 |
| translation | 1,217 | 1,874 | 429 | 2,303 |
| names | 1,573 | 1,913 | 390 | 2,303 |
| whole | 1,704 | 1,929 | 374 | 2,303 |

Scorable equals exact plus case-only, different and absent. Add unresolved
to recover the reference total. Scorable sets vary across conditions.
Subtracting exact counts cannot identify which individual occurrences improved.
The change counts describe stages within a condition.

For verification, sum each metric over the four show rows and compare it
with the corresponding all row. The source was the count tables and opaque
show mapping at `e2db44f`. Only aggregates are included. Re-scoring requires
authorized private inputs and the original judging lists. Keep references
isolated from generation, repair, name selection and tuning.
