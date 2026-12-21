#!/usr/bin/env python3
"""Step 3b: check, mix and render a quiz project made by make_quiz.py.

  python3 produce.py quizzes/quiz-01                 # QA + mix + render 9:16 (about 1 min of CPU per 7 s of video)
  python3 produce.py quizzes/quiz-01 --aspect both   # also render 16:9
  python3 produce.py quizzes/quiz-01 --qa-only       # layout checks + contact sheet, no render

Stops at the first failed check. Output: <dir>/out/<id>-9x16.mp4, poster, contact-9x16.png (frames to look at).
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("EXPLAINER_ROOT", os.path.expanduser("~/.cache/doorlessai/explainer-video"))


def run(cmd, **kw):
    print("$ " + " ".join(cmd[:4]) + (" ..." if len(cmd) > 4 else ""), flush=True)
    r = subprocess.run(cmd, text=True, capture_output=True, **kw)
    if r.returncode != 0:
        sys.stdout.write(r.stdout[-3000:])
        sys.stderr.write(r.stderr[-3000:])
        sys.exit(f"step failed: {' '.join(cmd[:3])}")
    return r.stdout


def key_times(d):
    cap = json.load(open(os.path.join(d, "out", "captions.json")))
    tl = cap["timeline"]
    n = sum(1 for k in tl if k.startswith("cd"))
    mid = (n + 1) // 2
    def card(i):  # the proof card fully shown: fades in by ~R+1.25 (sooner with short holds), out ~0.9 s before the next block
        R = tl[f"cd{i}"]["end"]
        nxt = tl[f"q{i + 1}"]["start"] if i < n else tl["outro"]["start"]
        return R + min(2.0, max(1.0, (nxt - R) - 1.25))

    times = [tl["q1"]["start"] - 0.9,                      # first frame (hook, fully built)
             tl["cd1"]["start"] + 1.2,                     # question 1 with the clock running
             tl["cd1"]["end"] + 0.4,                       # reveal: green row
             card(1),                                      # proof card
             card(mid),
             tl[f"cd{n}"]["start"] + 0.5,                  # final question
             card(n),
             tl["outro"]["end"] - 0.3]                     # score screen
    return [round(max(0.1, t), 2) for t in times]


def contact(d, aspect, times):
    shots = os.path.join(d, "out", "frames")
    out = run(["node", os.path.join(HERE, "page_tools.mjs"), "snap", os.path.join(d, "index.html"), shots, aspect, *map(str, times)])
    files = [l for l in out.splitlines() if l.endswith(".png")]
    sheet = os.path.join(d, "out", f"contact-{aspect.replace(':', 'x')}.png")
    args = ["ffmpeg", "-loglevel", "error", "-y"]
    for f in files:
        args += ["-i", f]
    args += ["-filter_complex", f"hstack={len(files)},scale=2400:-1", sheet]
    run(args)
    return sheet


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "both"])
    ap.add_argument("--qa-only", action="store_true")
    a = ap.parse_args()
    d = os.path.abspath(a.dir)
    html = os.path.join(d, "index.html")
    quiz = json.load(open(os.path.join(d, "quiz.json")))
    qid = quiz["id"]

    # 1. Engine readcheck, both aspects (text clipping, overlaps, blank or frozen frames)
    rc = run(["node", os.path.join(ROOT, "core/render/readcheck.mjs"), html, "--aspect", "both"], cwd=d)
    rep = json.loads(rc[rc.index("{"):])
    if not rep.get("passed"):
        print(json.dumps(rep, indent=1))
        sys.exit("readcheck failed: fix the layout (usually a question or answer that is too long)")
    print("readcheck: passed (16:9 and 9:16)")
    # 2. The same rules every 0.2 s, so short-lived overlaps are caught too
    print(run(["node", os.path.join(HERE, "page_tools.mjs"), "dense", html]).strip())

    aspects = ["9:16", "16:9"] if a.aspect == "both" else [a.aspect]
    times = key_times(d)
    for asp in aspects:
        print(f"contact sheet: {contact(d, asp, times)}")
    if a.qa_only:
        return

    # 3. Mix: voice (already timed) + music + sound effects, mastered to -14 LUFS
    meta_path = os.path.join(d, "out", "meta.json")
    print(run(["node", os.path.join(HERE, "page_tools.mjs"), "meta", html, meta_path]).strip())
    sys.path.insert(0, os.path.join(ROOT, "core/audio"))
    from mix_master import build_master_mix  # noqa: E402
    m = json.load(open(meta_path))
    build_master_mix(duration=m["duration"], out_wav=os.path.join(d, "out", "mix.wav"), bgm_style=m["bgm"], bgm_gain=0.24,
                     events=m["events"], voice_path=os.path.join(d, "out", "voice.wav"), voice_offset=0.0)
    lufs = subprocess.run(["ffmpeg", "-hide_banner", "-i", os.path.join(d, "out", "mix.wav"), "-af", "ebur128", "-f", "null", "-"],
                          capture_output=True, text=True).stderr
    integ = [l.strip() for l in lufs.splitlines() if l.strip().startswith("I:")]
    print(f"mix: {m['duration']} s, loudness {integ[-1] if integ else '?'}")

    # 4. Render
    for asp in aspects:
        tag = asp.replace(":", "x")
        mp4 = os.path.join(d, "out", f"{qid}-{tag}.mp4")
        print(f"rendering {asp} (slow: roughly 9x the video length on this machine)...", flush=True)
        run(["node", os.path.join(ROOT, "core/render/render-video.mjs"), html, "--aspect", asp, "--fps", "30",
             "--audio", os.path.join(d, "out", "mix.wav"), "--out", mp4,
             "--poster", os.path.join(d, "out", f"poster-{tag}.webp"), "--poster-time", str(times[0])], cwd=d)
        probe = run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_name,width,height",
                     "-of", "compact=p=0", mp4])
        print(f"done: {mp4}\n{probe.strip()}")


if __name__ == "__main__":
    main()
