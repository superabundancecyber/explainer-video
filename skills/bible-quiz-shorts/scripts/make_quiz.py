#!/usr/bin/env python3
"""Step 3a: turn verified questions into a ready-to-check quiz project (narration timed to <= 90 s).

  python3 make_quiz.py bank.json --pick 8 --out quizzes/quiz-01
  python3 make_quiz.py bank.json --ids jonah-fish,jericho-laps,... --out quizzes/quiz-02
  python3 make_quiz.py banks/david.json --pick 8 --out q          # focused bank: theme chip + "questions about David"
  python3 make_quiz.py bank.json --pick 10 --testament new --out q   # filter a mixed bank; theme "New Testament"
  python3 make_quiz.py bank.json --pick 7 --out q --hook-title "BIBLE QUIZ" --hook-subtitle "Old Testament edition"

What it does:
  1. Takes 7-10 VERIFIED questions (--ids, or --pick N of the unused ones, easy first, hardest last).
  2. Shuffles each question's choices so the right letter varies (seeded, so reruns match).
  3. Sets the countdown from the brand kit (7 -> 5 s, 8 -> 4 s, 9-10 -> 3 s).
  4. Records the narration with Kokoro, line by line (cached), and lays out the timeline:
     hook, then per question: read question, silent countdown, answer, proof card, then the score screen.
  5. If the result is over 90 s it tightens step by step and says which step it needed:
     each step first shortens the answer hold (3.6 s down to that step's floor), then:
     L0 full wording -> L1 drop the "Question N." lead-in -> L2 speak only the answer, longest answers first
     -> L3 short hook/outro -> L4 voice 10% faster. Still too long: it stops and names the longest lines.
  6. Writes <out>/quiz.json, index.html, brand.json, segments.json, out/voice.wav, out/captions.json.
Then run produce.py <out>.
"""
import argparse
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import focus as focus_mod  # noqa: E402
SKILL = os.path.dirname(HERE)
ROOT = os.environ.get("EXPLAINER_ROOT", os.path.expanduser("~/.cache/doorlessai/explainer-video"))
SR = 48000
WORDS = "zero one two three four five six seven eight nine ten".split()
DIFF = {"easy": 0, "medium": 1, "hard": 2}


def load_brand():
    return json.load(open(os.path.join(SKILL, "assets", "brand", "brand.json"), encoding="utf-8"))


def testament(q):
    sys.path.insert(0, HERE)
    from bible import bible, parse_ref  # noqa: E402
    book = parse_ref(q["ref"])[0][0]
    return "new" if bible()["books"].index(book) >= 39 else "old"


def pick_questions(bank, ids, n, seed, where=None):
    verified = [q for q in bank["questions"] if q.get("status") == "verified"]
    by_id = {q["id"]: q for q in bank["questions"]}
    if ids:
        chosen = []
        for i in ids:
            if i not in by_id:
                sys.exit(f"unknown question id: {i}")
            if by_id[i].get("status") != "verified":
                sys.exit(f"{i} is not verified (status {by_id[i].get('status')}); run step 2 first")
            chosen.append(by_id[i])
        return chosen
    fresh = [q for q in verified if not q.get("used_in")]
    where = where or {}
    if where.get("testament"):
        fresh = [q for q in fresh if testament(q) == where["testament"]]
    if where.get("book"):
        fq = focus_mod.normalize({"type": "book", "value": where["book"]})
        fresh = [q for q in fresh if not focus_mod.check(q, "", fq)[0]]
    if where.get("category"):
        fresh = [q for q in fresh if q.get("category") in where["category"]]
    if len(fresh) < n:
        what = " matching the filters" if where else ""
        sys.exit(f"only {len(fresh)} unused verified questions{what}; need {n}. Generate and verify more (steps 1-2).")
    rng = random.Random(seed)
    rng.shuffle(fresh)
    if n >= 9:  # 9-10 questions only fit in 90 s with short questions: prefer the shortest ones
        fresh.sort(key=lambda q: len(q["question"].split()) > 9)
    hard = [q for q in fresh if q.get("difficulty") == "hard"]
    chosen = hard[:1] + [q for q in fresh if q not in hard[:1]][: n - len(hard[:1])]
    return chosen


def order_and_shuffle(chosen, seed, keep_order):
    qs = [dict(q) for q in chosen]
    if not keep_order:
        qs.sort(key=lambda q: DIFF.get(q.get("difficulty", "medium"), 1))
        hardest = max(range(len(qs)), key=lambda i: DIFF.get(qs[i].get("difficulty", "medium"), 1))
        qs.append(qs.pop(hardest))  # finish on the hardest
    rng = random.Random(seed)
    letters = []
    for q in qs:
        right = q["choices"][q["answer"]]
        for _ in range(30):
            order = list(range(3))
            rng.shuffle(order)
            pos = order.index(q["answer"])
            # no letter three times running, and spread the letters out
            if len(letters) >= 2 and letters[-1] == letters[-2] == pos:
                continue
            if letters.count(pos) > len(letters) / 3 + 1:
                continue
            break
        q["choices"] = [q["choices"][i] for i in order]
        q["answer"] = q["choices"].index(right)
        letters.append(q["answer"])
    return qs


def tts(text, voice, rate, cache):
    key = hashlib.sha1(f"{voice}|{rate}|{text}".encode()).hexdigest()[:16]
    wav, js = os.path.join(cache, key + ".wav"), os.path.join(cache, key + ".json")
    if not (os.path.exists(wav) and os.path.exists(js)):
        env = dict(os.environ, HF_HUB_DISABLE_XET="1")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "core/audio/tts_align.py"), "--text", text, "--voice", voice,
                            "--engine", "kokoro", "--rate", rate, "--out-wav", wav, "--out-json", js],
                           capture_output=True, text=True, env=env, timeout=300)
        if r.returncode != 0 or not os.path.exists(js):
            sys.exit(f"TTS failed for {text!r}:\n{r.stderr[-800:]}")
        d = json.load(open(js))
        if d.get("engine") != "kokoro":
            sys.exit(f"TTS fell back to {d.get('engine')} (silent or wrong voice). Check the Kokoro setup; not continuing.")
    d = json.load(open(js))
    w = d["words"]
    return {"wav": wav, "json": js, "start": w[0]["start"], "end": w[-1]["end"], "data": d, "text": text}


def script_lines(qs, n, cd, level, hook, brand, short=()):
    theme = hook.get("theme_spoken")
    first = f"{WORDS[n].capitalize()} questions about {theme}" if theme else f"{WORDS[n].capitalize()} Bible questions"
    if hook.get("spoken"):
        hook_line = hook["spoken"]
    elif level >= 3:
        hook_line = f"{first}. {WORDS[cd].capitalize()} seconds each. Keep score!"
    else:
        hook_line = f"{first} most people get wrong. {WORDS[cd].capitalize()} seconds each. Keep score!"
    lines = [("hook", hook_line)]
    for i, q in enumerate(qs, 1):
        last = i == n
        if level >= 1:
            lead = "Last one. " if last else ""
        else:
            lead = "Last one, and it's the hardest. " if last else f"Question {WORDS[i]}. "
        lines.append((f"q{i}", lead + q["question"]))
        # L2 shortens answers one by one (the ids in `short`); L3+ shortens them all
        brief = level >= 3 or (level == 2 and i in short)
        ans = q["answer_text"].rstrip(".!") + "!" if brief else q["spoken_answer"]
        lines.append((f"a{i}", ans))
    outro = "How many did you get? Comment your score!" if level >= 3 else "How many did you get? Comment your score, and follow for more."
    lines.append(("outro", outro))
    return lines


MIN_HOLD = {0: 3.2, 1: 2.9, 2: 2.6, 3: 2.6}  # shortest hold allowed at each wording level


def layout(clips, n, cd, level, hold):
    """hold = seconds from the clock running out to the next question (the template speeds the
    reveal up when it is short). A spoken answer that runs longer pushes the next question back."""
    tl, place = {}, {}

    def put(k, at):
        c = clips[k]
        place[k] = at - c["start"]
        tl[k] = {"start": round(at, 3), "end": round(at + c["end"] - c["start"], 3)}
        return tl[k]["end"]

    t = put("hook", 0.35)
    nxt = t + 0.5
    for i in range(1, n + 1):
        qe = put(f"q{i}", nxt)
        cd0 = qe + 0.25
        tl[f"cd{i}"] = {"start": round(cd0, 3), "end": round(cd0 + cd, 3)}
        R = cd0 + cd
        ae = put(f"a{i}", R + 0.3)
        nxt = max(ae + 0.8, R + hold)
    oe = put("outro", nxt - 0.2)
    return tl, place, round(oe + 1.3, 2)


def write_audio(clips, place, dur, out_wav):
    sys.path.insert(0, os.path.join(ROOT, "core/audio"))
    from mix_master import read_wav_stereo  # noqa: E402
    import numpy as np  # noqa: E402
    mix = np.zeros((int(dur * SR) + SR, 2), np.float32)
    for k, off in place.items():
        a = read_wav_stereo(clips[k]["wav"])
        i = int(round(off * SR))
        mix[i:i + len(a)] += a[: max(0, len(mix) - i)]
    mix = mix[: int((dur - 0.65) * SR)]  # leave room for the mixer's tail so audio never outlasts video
    pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2")
    with wave.open(out_wav, "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(pcm.tobytes())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bank")
    ap.add_argument("--out", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--ids", help="comma-separated question ids, in play order if --keep-order")
    g.add_argument("--pick", type=int, help="pick this many unused verified questions")
    ap.add_argument("--testament", choices=["old", "new"], help="with --pick: only Old or New Testament questions")
    ap.add_argument("--book", help="with --pick: only questions citing this book (from a mixed bank)")
    ap.add_argument("--category", help="with --pick: only these categories (comma-separated)")
    ap.add_argument("--theme-label", help="theme chip on the first frame (default: the bank's focus label)")
    ap.add_argument("--theme-spoken", help="how the narrator names the theme: 'N questions about <this> ...'")
    ap.add_argument("--no-theme", action="store_true", help="no theme chip or theme in the spoken hook")
    ap.add_argument("--keep-order", action="store_true", help="play --ids in the given order")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--title", help="quiz title (metadata only)")
    ap.add_argument("--hook-title", help="override the first frame's big title")
    ap.add_argument("--hook-subtitle", help="override the first frame's subtitle")
    ap.add_argument("--hook-chips", help="override the first frame's chips, separated by |")
    ap.add_argument("--hook-spoken", help="override the spoken hook line")
    ap.add_argument("--voice", help="Kokoro voice (default from brand kit)")
    ap.add_argument("--max", type=float, help="maximum duration in seconds (default from brand kit, 90)")
    ap.add_argument("--mark-used", action="store_true", help="record the quiz id on each question in the bank")
    a = ap.parse_args()

    brand = load_brand()
    bank = json.load(open(a.bank, encoding="utf-8"))
    ids = [x.strip() for x in a.ids.split(",")] if a.ids else None
    n = len(ids) if ids else a.pick
    if not 7 <= n <= 10:
        sys.exit(f"a quiz has 7-10 questions; got {n}")
    qs = order_and_shuffle(pick_questions(bank, ids, n, a.seed, {k: v for k, v in {
        "testament": a.testament, "book": a.book, "category": a.category.split(",") if a.category else None}.items() if v}),
        a.seed, a.keep_order and bool(ids))
    # Theme: the bank's focus, or the --book / --testament filter used on a mixed bank
    try:
        f = focus_mod.normalize(bank.get("focus"))
    except ValueError as e:
        sys.exit(f"bank focus: {e}")
    if f["type"] == "general" and a.book:
        f = focus_mod.normalize({"type": "book", "value": a.book})
    elif f["type"] == "general" and a.testament:
        f = focus_mod.normalize({"type": "testament", "value": a.testament})
    theme_label = "" if a.no_theme else (a.theme_label or f["label"])
    if theme_label and not a.theme_label and a.hook_subtitle and \
            re.sub(r"^the ", "", re.sub(r"\W+", " ", f.get("value") if isinstance(f.get("value"), str) else theme_label).lower().strip()) \
            in a.hook_subtitle.lower():
        theme_label = ""  # the custom subtitle already names the theme; don't repeat it in a chip
    theme_spoken = "" if a.no_theme else (a.theme_spoken or f["spoken"])
    cd = int(brand["countdown"][str(n)])
    voice = a.voice or brand["voice"]["voice"]
    max_d = a.max or brand["maxDuration"]
    hook = {k: v for k, v in {"title": a.hook_title, "subtitle": a.hook_subtitle,
                              "chips": a.hook_chips.split("|") if a.hook_chips else None,
                              "spoken": a.hook_spoken, "theme_spoken": theme_spoken}.items() if v}

    out = os.path.abspath(a.out)
    os.makedirs(os.path.join(out, "out"), exist_ok=True)
    cache = os.path.join(out, "out", "tts-cache")
    os.makedirs(cache, exist_ok=True)

    rate0 = brand["voice"]["rate"]
    ladder = [(0, rate0), (1, rate0), (2, rate0), (3, rate0), (3, "+10%")]

    def attempt(level, rate, short=()):
        lines = script_lines(qs, n, cd, level, hook, brand, short)
        clips = {k: tts(text, voice, rate, cache) for k, text in lines}
        hold = 3.6
        while True:
            tl, place, dur = layout(clips, n, cd, level, hold)
            if dur <= max_d or hold <= MIN_HOLD[level] + 1e-6:
                return lines, clips, tl, place, dur, hold
            hold = round(hold - 0.1, 2)

    result = None
    for step, (level, rate) in enumerate(ladder):
        short = set()
        lines, clips, tl, place, dur, hold = attempt(level, rate)
        if level == 2:  # drop the spoken twist from the longest answers first, only as many as needed
            while dur > max_d and len(short) < n:
                longest = max((i for i in range(1, n + 1) if i not in short),
                              key=lambda i: clips[f"a{i}"]["end"] - clips[f"a{i}"]["start"])
                short.add(longest)
                lines, clips, tl, place, dur, hold = attempt(level, rate, short)
        note = f", {len(short)} short answers" if level == 2 else ""
        print(f"L{step}: {dur:.1f} s (wording level {level}, voice {rate}, hold {hold:.1f} s{note})")
        if dur <= max_d:
            result = (step, lines, clips, tl, place, dur)
            break
    if not result:
        longest = sorted(((c["end"] - c["start"], k, c["text"]) for k, c in clips.items() if k[0] == "q"), reverse=True)[:4]
        sys.exit(f"Still {dur:.1f} s at the tightest setting (limit {max_d:.0f} s). Shorten these questions or use fewer:\n"
                 + "\n".join(f"  {k}: {d:.1f} s  {t!r}" for d, k, t in longest))
    step, lines, clips, tl, place, dur = result

    quiz_id = os.path.basename(out.rstrip("/"))
    keep = ("id", "question", "choices", "answer", "answer_text", "ref", "quote", "explain", "art", "art_count", "difficulty")
    quiz = {"id": quiz_id, "title": a.title or " · ".join(x for x in ("Bible Quiz", theme_label, f"{n} questions") if x), "countdown": cd,
            "questions": [{k: q[k] for k in keep if k in q} for q in qs]}
    if theme_label:
        quiz["theme"] = theme_label
    if any(k in hook for k in ("title", "subtitle", "chips")):
        quiz["hook"] = {k: v for k, v in hook.items() if k in ("title", "subtitle", "chips")}
    json.dump(quiz, open(os.path.join(out, "quiz.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump([[k, t] for k, t in lines], open(os.path.join(out, "segments.json"), "w"), ensure_ascii=False, indent=1)
    shutil.copy(os.path.join(SKILL, "assets", "template", "index.html"), os.path.join(out, "index.html"))
    shutil.copy(os.path.join(SKILL, "assets", "brand", "brand.json"), os.path.join(out, "brand.json"))

    write_audio(clips, place, dur, os.path.join(out, "out", "voice.wav"))
    words, cues = [], []
    for k, off in place.items():
        d = clips[k]["data"]
        sh = lambda w: {**w, "start": round(w["start"] + off, 3), "end": round(w["end"] + off, 3)}  # noqa: E731
        words += [{**sh(w), "seg": k} for w in d["words"]]
        cues += [{**sh(c), "seg": k, "words": [sh(w) for w in c["words"]]} for c in d["cues"]]
    words.sort(key=lambda w: w["start"])
    cues.sort(key=lambda c: c["start"])
    json.dump({"engine": "kokoro", "voice": voice, "duration": dur, "timeline": tl, "cues": cues, "words": words},
              open(os.path.join(out, "out", "captions.json"), "w"), ensure_ascii=False, indent=1)

    def ts(x):
        h, r = divmod(x, 3600)
        m, s = divmod(r, 60)
        return f"{int(h):02}:{int(m):02}:{s:06.3f}".replace(".", ",")
    with open(os.path.join(out, "out", "captions.srt"), "w", encoding="utf-8") as f:
        f.write("\n".join(f"{i}\n{ts(c['start'])} --> {ts(c['end'])}\n{c['text']}\n" for i, c in enumerate(cues, 1)))

    if a.mark_used:
        for q in bank["questions"]:
            if q["id"] in {x["id"] for x in qs}:
                q.setdefault("used_in", []).append(quiz_id)
        json.dump(bank, open(a.bank, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"\n{quiz_id}: {n} questions · {cd} s countdown · {dur:.1f} s · tightening step L{step}")
    for i, q in enumerate(qs, 1):
        print(f"  {i:>2}. [{'ABC'[q['answer']]}] {q['question']}  ({q['ref']})")
    print(f"next: python3 {os.path.join(HERE, 'produce.py')} {out}")


if __name__ == "__main__":
    main()
