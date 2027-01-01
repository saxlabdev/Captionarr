# Reading time with fixed dialogue groups

Run `python3 -B -m tools.study_comfort`. The offline comparison uses the
existing mixed synthetic exchanges at seven frame rates. Both arms use
the same segmentation and picture limit. After ordinary timing fit, the
optional second pass minimizes the number of cues above 17 characters per
second, then moved edges, then total movement. It cannot advance a start
relative to the first pass or enlarge a cue's reading-time deficit.
The ordinary fit still applies its own two-frame onset tolerance.

## Results on serialized ASS

2,520 requested, 2,520 completed, 2,520 eligible, zero excluded.
Among 5,046 cues, the count above 17 CPS fell from 1,833 to 1,829.
Four starts moved later by 10 ms each. Both arms flagged 1,300 exchanges
for review. No exchange gained a review flag or more cues above 17 CPS.
A 10 ms change can fall inside the same video frame.

This small gain gives little reason to change defaults. The experiment
keeps dialogue groups fixed. Next, separate cases where a different break
could help from those where the spoken pace leaves too little time.
These repeated synthetic exchanges provide no listening or episode evidence.
