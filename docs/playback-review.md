# Review subtitle timing locally

Run from the checkout with Python 3.12 or newer. Choose a new output path.

```sh
python3 -B -m tools.review_queue finished.ass review.html --style Dialogue --fps 23.976
python3 -B -m tools.review_queue finished.srt review-srt.html --fps 25
```

Open the generated HTML in a browser. The list works without a video.
For playback, choose a matching browser-compatible local video. Select a
finding to seek, then Replay for about one second of context on each side.
Use half or quarter speed to inspect a transition. Browser seeking and
automatic stopping are approximate. Confirm exact frames in an editor.

For clean video, choose the same ASS or SRT file under Subtitles. The page
checks its size and SHA-256 digest locally before loading a browser text
track. Even a line ending change requires a fresh report. Choosing another
file clears the old cues. Unload removes the track contents. Skip this step
if the video already shows captions. The page cannot verify the video.

The preview follows the selected ASS events, strips drawing commands and
formatting, and preserves explicit line breaks. It can show labels within
a selected event that the scorer ignores. Nonpositive durations are skipped.
Browser captions can wrap or position text differently from libass.
Use the final player to judge exact appearance. If local file verification
or native captions are unavailable, the findings list still works.

## Reading the list

- Priority puts invalid durations and overlaps first, then line count,
  width, speed, exposure and gaps. Within the same first reason, larger
  reading-time deficits come first. Switch to Time for a playback pass.
- A negative gap measures overlap with the furthest end of earlier valid
  cues. This catches a long cue that spans several shorter ones. A new
  overlap can be intentional. Inspect speaker turns before editing.
- Extra milliseconds are the shortfall at 20 characters per second.
  Check speech, cuts and adjacent cues before extending anything.
- Frame tests use the benchmark's five-millisecond rounding allowance.
  Omit the rate for variable or unknown frame rates. The separate
  five-sixths-second check still runs. No audio or cuts are analyzed.

ASS uses the benchmark dialogue filter. Repeat `--style` to include
multiple styles. Cue numbers follow filtered playback order. SRT uses
all blocks including signs and descriptions, strips basic formatting,
and expects UTF-8 with millisecond timestamps and blank separators.
The two formats can yield different counts. Bad input or an existing
output path returns exit code 2.

The HTML contains a subtitle file digest, event positions, times and measurements, which can still be identifying.
Keep it local. No dialogue, speaker names, paths or media are written into
the report. The page uses a local video object URL and has no network
dependencies. It never edits subtitles, publishes results or saves progress.
