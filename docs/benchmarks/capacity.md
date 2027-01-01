# Where reading time runs out

Run `python3 -B -m tools.study_capacity`. This offline diagnostic asks if
a different grouping is necessary to clear a review flag. It does not
select subtitles for playback.

| Synthetic set | Requested | Completed | Eligible | Excluded | Already clear | Too little total time | Speech windows block placement | Fixed groups suffice after retiming | Requires regrouping |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Two speakers | 2520 | 2520 | 2520 | 0 | 1220 | 768 | 532 | 0 | 0 |
| One speaker | 896 | 896 | 896 | 0 | 167 | 480 | 242 | 7 | 0 |

The first set repeats 360 mixed exchanges across seven rates. The second
repeats 128 word clocks on the same three invented sentences at those
rates. The second set is exploratory and uses seed 401. Neither set
estimates how often a problem occurs in episodes.

## What each count means

Start with the usual segmentation and timing fit. For flagged runs,
try all contiguous word groups that fit the existing 42-character,
two-line wrapper. Preserve turns and pauses of at least 750 ms.
Keep the earliest finish per prefix because any later finish leaves
the next group with at most the same options.

The first search keeps the earliest permissible opening, picture end,
two-frame gaps, 20 CPS ceiling, seven-second cap and the longer of
840 ms or 20 frames. It ignores all other speech alignment. Failure
means even this generous display budget is insufficient.

The second search restores the two-frame onset window and requires the
end to reach within a rounded two-frame gap of the last word. It allows
up to 500 ms of tail or the 840 ms floor used by the existing fit.
Failure here means placement is blocked under these particular rules.
For successful paths, try the original groups with those same limits.
Check the resulting ASS for readability and verify word order and text.

The seven retiming cases relax the ordinary protection for cues already
at or below 17 CPS. In one 24 fps example the number over 20 CPS drops
from one to zero while the number over 17 rises from one to two.
An earliest finish proves feasibility only. It can waste reading time.
No switches, defaults or real media changed.

These single-shot tests have no protected reveals. They cannot say whether
different breaks improve phrasing. A useful next comparison would hold
speech and readability constant and score breaks inside names, verb
phrases and prepositional phrases on independently reviewed examples.
