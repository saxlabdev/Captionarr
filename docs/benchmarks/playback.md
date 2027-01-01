# Synthetic playback across one hard cut

Run `python3 -B -m tools.study_playback` with FFmpeg and libass. Add
`--preview demo.mp4` for a silent 24 fps comparison using drawtext and libx264.
Choose a new filename. Current appears above candidate at normal speed,
then the same cut plays six times slower.

The detector sees uncaptioned moving blocks. Both arms use the same invented
turns at 0.50–1.80 and 2.01–3.40 seconds. The candidate uses segmentation,
timing fit, reading time adjustment and shot checks with the second turn
marked as a protected reveal. Detector timestamps use integer milliseconds,
cue times use centiseconds and playback uses the input frame rate.

## Observations

Seven rates requested, seven completed, seven eligible, zero excluded
(24000/1001, 24, 25, 30000/1001, 30, 50 and 60 fps). Each run detected
the single intended cut. These are repeats of one scene.

Subtracting uncaptioned frames from libass output measures visible text
pixels. At every rate the current subtitles were visible two frames before
the cut through one frame after it. The candidate showed text three frames
before the cut, cleared both intervening frames and the cut frame, then
showed text one frame later. At 24 fps the second cue moved from 1.89 to
2.01 seconds. Both arms still had one cue above 17 characters per second.

The tests compare cue text and source indices separately. Pixel presence
cannot establish wording, listening accuracy or viewer preference. No
episode, audio, hidden reference or production setting was used or changed.
