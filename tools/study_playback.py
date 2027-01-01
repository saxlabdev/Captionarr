"""Reproduce one invented exchange. python3 -B -m tools.study_playback [--preview demo.mp4]"""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from captionarr import render
from tools import study_picture_cuts as picture, study_reading_time as reading
from tools import study_segmentation as segments, study_shots as shots


def replay(rate):
    """Use the same two timed turns and picture source for both renderings."""
    fps = float(rate)
    cut = round(2 * rate)
    pts = [int(i*1000/rate) for i in range(round(4.5*rate))]
    frames = [picture.picture(int(i >= cut), abs((t // 100) % 30 - 15)) for i, t in enumerate(pts)]
    markers = picture.detect(zip(pts, frames, strict=True), context=2, spatial=True)
    detected = [index for index, time in markers.cuts]
    cuts = [time//10 for index, time in markers.cuts]
    speech = [(50, 180), (201, 340)]
    lines = ("The bridge is still closed.", "We need to move quickly.")
    words = [render.Shown(text, a/100, b/100, (i,), i)
             for i, ((a, b), text) in enumerate(zip(speech, lines, strict=True))]
    current = render.cues(words, render.Layout(fps=fps), duration=4.5)
    grouped = segments.segment(words, fps, 450, cuts=cuts, reveals={1})
    fitted = segments.fit(grouped, words, fps, 450, cuts=cuts, reveals={1})
    moved = reading.adjust(fitted, words, fps, cuts=cuts)
    candidate, counts = shots.adjust(moved, speech, pts, detected, reveals={1})
    if any([c.words for c in arm] != [(0,), (1,)] for arm in (current, candidate)):
        raise ValueError("fixture needs separate turns")
    return dict(rate=rate, frames=frames, cut=cut, detected=detected, speech=speech,
                current=current, candidate=candidate, conflicts=counts["review"],
                readability={"current": segments.review(current, fps),
                             "candidate": segments.review(candidate, fps)})


def _video(sample, graph, options):
    with tempfile.TemporaryDirectory() as folder:
        for key in ("current", "candidate"):
            Path(folder, key + ".ass").write_bytes(render.ass(sample[key]))
        command = ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "32x18",
                   "-r", str(sample["rate"]), "-i", "-", "-filter_complex_threads", "1",
                   "-filter_complex", graph, *options, "-"]
        return subprocess.run(command, input=b"".join(sample["frames"]), cwd=folder,
                              capture_output=True, check=True, timeout=45).stdout


def pixels(sample, key):
    """Measure the rendered subtitle layer by subtracting the same uncaptioned frames."""
    if key not in ("current", "candidate"):
        raise ValueError("unknown arm")
    cut = sample["cut"]
    graph = (f"trim=start_frame={cut-3}:end_frame={cut+2},scale=640:360:flags=neighbor,format=gray,split[a][b];"
             f"[a]ass={key}.ass[sub];[sub][b]blend=all_mode=difference,format=gray")
    raw = _video(sample, graph, ["-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "gray"])
    size = 640*360
    if len(raw) != 5*size:
        raise ValueError("incomplete playback")
    return [max(raw[i:i+size]) > 60 for i in range(0, len(raw), size)]


def preview(path):
    """Show the 24 fps example at normal speed, then a slow replay."""
    graph = ("scale=960:540:flags=neighbor,format=yuv420p,split[a][b];"
             "[a]ass=current.ass,drawtext=text='CURRENT':x=30:y=25:fontsize=20:fontcolor=white:"
             "box=1:boxcolor=black@0.65:boxborderw=10[top];"
             "[b]ass=candidate.ass,drawtext=text='CANDIDATE':x=30:y=25:fontsize=20:fontcolor=white:"
             "box=1:boxcolor=black@0.65:boxborderw=10[bottom];"
             "[top][bottom]vstack,split[full][slow];"
             "[slow]trim=start_frame=34:end_frame=64,setpts=6*(PTS-STARTPTS),"
             "drawtext=text='6x SLOWER':x=w-tw-28:y=25:fontsize=20:fontcolor=white:"
             "box=1:boxcolor=black@0.65:boxborderw=10[detail];"
             "[full][detail]concat=n=2:v=1:a=0,fps=24")
    data = _video(replay(24), graph, ["-c:v", "libx264", "-preset", "fast", "-crf", "18",
                                      "-movflags", "frag_keyframe+empty_moov", "-f", "mp4"])
    with path.open("xb") as stream:
        stream.write(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", type=Path)
    args = parser.parse_args()
    results = {}
    for rate in shots.RATES:
        sample = replay(rate)
        results[str(rate)] = dict(cut=sample["cut"], detected=sample["detected"],
                                  current=pixels(sample, "current"), candidate=pixels(sample, "candidate"),
                                  conflicts=sample["conflicts"], readability=sample["readability"])
    if args.preview:
        preview(args.preview)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
