#!/usr/bin/env python3
"""Save a finished Bible quiz Short to the Google Drive folder "Bible Quiz Shorts"
and keep the folder's logs (done_themes.md, used_questions.md) up to date.

Run it after the bible-quiz-shorts skill's make_quiz.py (for the checks) and
produce.py (for the upload). Standard library only.

Subcommands
-----------
  status    Recent themes, quiz counts per theme, and how many questions are
            blocked by the 30-day rule. Use it when choosing the next theme.
  blocked   For a question bank: which ids are blocked (used in the last 30
            days), which are repeats (used before that) and which are fresh.
            Feed the result into make_quiz.py --ids so the pick obeys the rule.
  check     For a made quiz (folder with quiz.json): fail if any question was
            used in the last 30 days, even reworded, or if more than 2
            questions are repeats. Run it BEFORE produce.py, so a bad pick
            never costs a 15-minute render.
  prepare   Runs check, names the Drive files, makes an upload copy of the MP4
            that fits the Drive connector's ~7 MB limit when needed, writes the
            updated log files and a manifest.json listing the Drive steps.
  upload    Does the manifest's Drive steps itself through the Drive API when
            GDRIVE_CLIENT_ID, GDRIVE_CLIENT_SECRET and GDRIVE_REFRESH_TOKEN are
            set (full-quality MP4, logs updated in place). Without them it
            exits with code 3 and the agent does the manifest's steps with the
            Google Drive connector instead.

Log formats (one line per entry, " | " between fields)
  used_questions.md: date | theme | question | answer | ref | id
  done_themes.md:    date | theme | quiz number | Drive file name
Older lines with only "date | theme | question" are understood too.

Dates are America/New_York (the rotation plan's time zone).
"""
import argparse
import datetime as dt
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import uuid
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/New_York")
FOLDER_ID = "1DLGdbckHqbB8eSZuSdZn_ay6uSJTEJBx"  # Drive folder "Bible Quiz Shorts"
NO_REPEAT_DAYS = 30
MAX_REPEATS = 2
RECENT_THEMES = 15
CONNECTOR_LIMIT = 6_800_000  # bytes; the Drive connector refuses uploads over about 7 MB

USED_HEADER = "# Used quiz questions (one line each: date | theme | question | answer | ref | id)"
DONE_HEADER = "# Done themes (one line each: date | theme | quiz number | Drive file name)"


# ---------------------------------------------------------------- log files

def _clean(line):
    """Undo the markdown escaping Drive's text view adds, and trailing spaces."""
    line = line.rstrip().rstrip("\\").rstrip()
    return re.sub(r"\\([\\#*_\[\]()>!|-])", r"\1", line)


def _parse_date(s):
    s = s.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s[:16] if fmt.endswith("%M") else s[:10], fmt).replace(tzinfo=TZ)
        except ValueError:
            continue
    return None


def read_log(path):
    """Return (header_lines, entries); each entry is a list of fields plus a parsed 'when'."""
    header, entries = [], []
    if not path or not os.path.exists(path):
        return header, entries
    for raw in open(path, encoding="utf-8").read().splitlines():
        line = _clean(raw)
        if not line.strip():
            continue
        if line.lstrip().startswith("#"):
            if not entries:
                header.append(line)
            continue
        fields = [f.strip() for f in line.split(" | ")]
        when = _parse_date(fields[0])
        if when is None:
            continue
        entries.append({"when": when, "fields": fields})
    return header, entries


def used_entries(path):
    out = []
    for e in read_log(path)[1]:
        f = e["fields"] + [""] * 6
        out.append({"when": e["when"], "theme": f[1], "question": f[2], "answer": f[3], "ref": f[4], "id": f[5]})
    return out


def done_entries(path):
    out = []
    for e in read_log(path)[1]:
        f = e["fields"] + [""] * 4
        out.append({"when": e["when"], "theme": f[1], "number": f[2], "file": f[3]})
    return out


# ---------------------------------------------------------------- matching

def norm(s):
    s = (s or "").lower().replace("’", "'")
    s = re.sub(r"[^a-z0-9' ]+", " ", s)
    return " ".join(s.split())


STOP = set("a an the of in on at to for from by with and or what which who whom whose how many much did does do "
           "was were is are be been had has have when where why this that these those his her their its he she they "
           "it as into according bible".split())


def norm_ref(s):
    return re.sub(r"\s+", "", (s or "").lower())


def same_question(q, e):
    """True when log entry e is the same question as q, also when reworded."""
    if q.get("id") and e["id"] and q["id"] == e["id"]:
        return True
    a, b = norm(q.get("question")), norm(e["question"])
    if not a or not b:
        return False
    if a == b:
        return True
    # Reworded: same proof verse and same answer.
    if e["ref"] and e["answer"] and norm_ref(q.get("ref")) == norm_ref(e["ref"]) \
            and norm(q.get("answer_text")) == norm(e["answer"]):
        return True
    # Similar wording; when both answers are known they must match too.
    if q.get("answer_text") and e["answer"] and norm(q["answer_text"]) != norm(e["answer"]):
        return False
    if difflib.SequenceMatcher(None, a, b).ratio() >= 0.82:
        return True
    ta, tb = set(a.split()) - STOP, set(b.split()) - STOP
    return bool(ta and tb) and len(ta & tb) / len(ta | tb) >= 0.6


def classify(q, used, now):
    """'blocked' (used within 30 days), 'repeat' (only used before that) or 'fresh'."""
    hits = [e for e in used if same_question(q, e)]
    if not hits:
        return "fresh", None
    last = max(e["when"] for e in hits)
    if now - last < dt.timedelta(days=NO_REPEAT_DAYS):
        return "blocked", last
    return "repeat", last


def now_et(arg=None):
    if arg:
        d = dt.datetime.fromisoformat(arg)
        return d.astimezone(TZ) if d.tzinfo else d.replace(tzinfo=TZ)
    return dt.datetime.now(TZ)


# ---------------------------------------------------------------- subcommands

def cmd_status(a):
    now = now_et(a.now)
    done = done_entries(a.done)
    used = used_entries(a.used)
    recent = [d["theme"] for d in done[-RECENT_THEMES:]]
    counts = {}
    for d in done:
        counts[d["theme"]] = counts.get(d["theme"], 0) + 1
    blocked = sum(1 for e in used if now - e["when"] < dt.timedelta(days=NO_REPEAT_DAYS))
    print(json.dumps({"now": now.strftime("%Y-%m-%d %H:%M %Z"),
                      "quizzes_done": len(done),
                      "last_theme": recent[-1] if recent else None,
                      f"last_{RECENT_THEMES}_themes (do not reuse)": recent,
                      "quizzes_per_theme": counts,
                      "question_lines_in_last_30_days": blocked}, indent=1, ensure_ascii=False))


def cmd_blocked(a):
    now = now_et(a.now)
    used = used_entries(a.used)
    bank = json.load(open(a.bank, encoding="utf-8"))
    res = {"blocked": [], "repeat": [], "fresh": []}
    for q in bank["questions"]:
        if q.get("status") != "verified":
            continue
        kind, last = classify(q, used, now)
        res[kind].append(q["id"])
    res["rule"] = f"use only fresh ids, plus at most {MAX_REPEATS} repeat ids; never blocked ids"
    print(json.dumps(res, indent=1))


def check_quiz(quiz_dir, used_path, now):
    quiz = json.load(open(os.path.join(quiz_dir, "quiz.json"), encoding="utf-8"))
    used = used_entries(used_path)
    problems, repeats, report = [], [], []
    for q in quiz["questions"]:
        kind, last = classify(q, used, now)
        report.append((kind, q["id"], last))
        if kind == "blocked":
            problems.append(f"{q['id']}: used {last:%Y-%m-%d}, under {NO_REPEAT_DAYS} days ago: {q['question']!r}")
        elif kind == "repeat":
            repeats.append(q["id"])
    if len(repeats) > MAX_REPEATS:
        problems.append(f"{len(repeats)} repeated questions ({', '.join(repeats)}); at most {MAX_REPEATS} allowed")
    return quiz, problems, report


def cmd_check(a):
    quiz, problems, report = check_quiz(a.quiz, a.used, now_et(a.now))
    for kind, qid, last in report:
        print(f"  {kind:7} {qid}" + (f"  (last used {last:%Y-%m-%d})" if last else ""))
    if problems:
        print("FAIL: this quiz breaks the repeat rule:\n  " + "\n  ".join(problems), file=sys.stderr)
        sys.exit(1)
    print("ok: repeat rule passed")


def slug(s, n=40):
    s = re.sub(r"[^a-z0-9]+", "-", norm(s).replace("'", "")).strip("-")
    return s[:n].rstrip("-") or "quiz"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def probe_duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def fit_for_connector(src, dst, limit, workdir):
    """Two-pass H.264 encode of src so the result is under `limit` bytes."""
    dur = probe_duration(src)
    audio_k = 96
    total_k = limit * 8 * 0.93 / dur / 1000
    video_k = int(total_k - audio_k)
    if video_k < 250:
        raise SystemExit(f"{dur:.0f} s is too long to fit {limit/1e6:.1f} MB at a usable quality")
    scale = [] if video_k >= 450 else ["-vf", "scale=720:1280:flags=lanczos"]
    log = os.path.join(workdir, "x264pass")
    base = ["ffmpeg", "-y", "-loglevel", "error", "-i", src, *scale, "-c:v", "libx264", "-preset", "slow",
            "-b:v", f"{video_k}k", "-maxrate", f"{int(video_k*1.6)}k", "-bufsize", f"{video_k*2}k",
            "-pix_fmt", "yuv420p", "-passlogfile", log]
    subprocess.run(base + ["-pass", "1", "-an", "-f", "mp4", os.devnull], check=True)
    subprocess.run(base + ["-pass", "2", "-c:a", "aac", "-b:a", f"{audio_k}k", "-movflags", "+faststart", dst],
                   check=True)
    for f in os.listdir(workdir):
        if f.startswith("x264pass"):
            os.remove(os.path.join(workdir, f))
    if os.path.getsize(dst) > limit:
        raise SystemExit(f"upload copy is still {os.path.getsize(dst)/1e6:.1f} MB; lower the limit and retry")
    return video_k


def write_log(path, header_default, old_path, new_lines):
    header, _ = read_log(old_path)
    body = []
    if old_path and os.path.exists(old_path):
        for raw in open(old_path, encoding="utf-8").read().splitlines():
            line = _clean(raw)
            if line.strip() and not line.lstrip().startswith("#"):
                body.append(line)
    # Keep the file's own header unless the default adds columns it lacks.
    head = header[0] if header and header[0].count("|") >= header_default.count("|") else header_default
    text = "\n".join([head, *body, *new_lines]) + "\n"
    open(path, "w", encoding="utf-8").write(text)
    return text


def find_mp4(quiz_dir, quiz_id):
    p = os.path.join(quiz_dir, "out", f"{quiz_id}-9x16.mp4")
    if os.path.exists(p):
        return p
    cands = sorted(f for f in os.listdir(os.path.join(quiz_dir, "out")) if f.endswith("-9x16.mp4"))
    if not cands:
        raise SystemExit(f"no rendered 9:16 MP4 in {quiz_dir}/out; run produce.py first")
    return os.path.join(quiz_dir, "out", cands[-1])


def cmd_prepare(a):
    now = now_et(a.now)
    quiz, problems, _ = check_quiz(a.quiz, a.used, now)
    if problems and not a.force:
        print("FAIL: this quiz breaks the repeat rule:\n  " + "\n  ".join(problems), file=sys.stderr)
        sys.exit(1)
    stage = os.path.abspath(a.stage)
    os.makedirs(stage, exist_ok=True)

    done = done_entries(a.done)
    number = 1 + sum(1 for d in done if norm(d["theme"]) == norm(a.theme))
    stem = f"{now:%Y-%m-%d_%H%M}_{slug(a.theme)}_{number:02d}"
    mp4_src = find_mp4(a.quiz, quiz["id"])
    srt_src = os.path.join(a.quiz, "out", "captions.srt")
    mp4_full = os.path.join(stage, f"{stem}.mp4")
    srt = os.path.join(stage, f"{stem}.srt")
    shutil.copy(mp4_src, mp4_full)
    shutil.copy(srt_src, srt)

    size = os.path.getsize(mp4_full)
    mp4_conn, note = mp4_full, "original render"
    if size > a.limit:
        mp4_conn = os.path.join(stage, f"{stem}.drive.mp4")
        vk = fit_for_connector(mp4_full, mp4_conn, a.limit, stage)
        note = f"re-encoded from {size/1e6:.1f} MB to {os.path.getsize(mp4_conn)/1e6:.1f} MB ({vk} kbps video) for the connector"

    date = f"{now:%Y-%m-%d %H:%M}"
    theme = a.theme.replace("|", "/")
    used_lines = [" | ".join([date, theme, q["question"].replace("|", "/"), q.get("answer_text", "").replace("|", "/"),
                              q.get("ref", ""), q.get("id", "")]) for q in quiz["questions"]]
    done_line = " | ".join([date, theme, str(number), f"{stem}.mp4"])
    used_new = os.path.join(stage, "used_questions.md")
    done_new = os.path.join(stage, "done_themes.md")
    write_log(used_new, USED_HEADER, a.used, used_lines)
    write_log(done_new, DONE_HEADER, a.done, [done_line])

    def ref(p):
        return f"sha256:{sha256(p)}:{p}"

    steps = [
        {"do": "create_file", "title": f"{stem}.mp4", "parentId": FOLDER_ID, "contentMimeType": "video/mp4",
         "disableConversionToGoogleType": True, "base64Content": ref(mp4_conn), "bytes": os.path.getsize(mp4_conn)},
        {"do": "create_file", "title": f"{stem}.srt", "parentId": FOLDER_ID, "contentMimeType": "text/plain",
         "disableConversionToGoogleType": True, "base64Content": ref(srt)},
        {"do": "replace_log", "title": "used_questions.md", "parentId": FOLDER_ID, "contentMimeType": "text/plain",
         "disableConversionToGoogleType": True, "base64Content": ref(used_new), "old_file_id": a.used_id,
         "how": "create the new file first, then trash_file the old one (the connector cannot edit file content)"},
        {"do": "replace_log", "title": "done_themes.md", "parentId": FOLDER_ID, "contentMimeType": "text/plain",
         "disableConversionToGoogleType": True, "base64Content": ref(done_new), "old_file_id": a.done_id,
         "how": "create the new file first, then trash_file the old one"},
    ]
    manifest = {"quiz": quiz["id"], "theme": a.theme, "quiz_number": number, "stem": stem, "when": date,
                "mp4_full": mp4_full, "mp4_connector": mp4_conn, "mp4_note": note, "srt": srt,
                "used_questions": used_new, "done_themes": done_new, "folder_id": FOLDER_ID,
                "new_used_lines": used_lines, "new_done_line": done_line, "connector_steps": steps}
    if problems:
        manifest["forced_despite"] = problems
    path = os.path.join(stage, "manifest.json")
    json.dump(manifest, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"staged {stem}: {note}\nmanifest: {path}")
    if stage.startswith("/tmp"):
        print("note: the Drive connector cannot send files from /tmp; stage under your home folder", file=sys.stderr)


# ---------------------------------------------------------------- Drive API (optional)

class Drive:
    API = "https://www.googleapis.com/drive/v3"
    UPLOAD = "https://www.googleapis.com/upload/drive/v3"

    def __init__(self):
        body = urllib.parse.urlencode({
            "client_id": os.environ["GDRIVE_CLIENT_ID"], "client_secret": os.environ["GDRIVE_CLIENT_SECRET"],
            "refresh_token": os.environ["GDRIVE_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
        r = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", body, timeout=60))
        self.token = r["access_token"]

    def _req(self, method, url, data=None, headers=None):
        h = {"Authorization": f"Bearer {self.token}", **(headers or {})}
        req = urllib.request.Request(url, data=data, method=method, headers=h)
        return urllib.request.urlopen(req, timeout=600)

    def find(self, name, parent):
        q = f"name = '{name}' and '{parent}' in parents and trashed = false"
        url = f"{self.API}/files?" + urllib.parse.urlencode({"q": q, "fields": "files(id,name,modifiedTime)",
                                                             "orderBy": "modifiedTime desc"})
        return json.load(self._req("GET", url))["files"]

    def upload(self, path, name, parent, mime):
        meta = json.dumps({"name": name, "parents": [parent]}).encode()
        r = self._req("POST", f"{self.UPLOAD}/files?uploadType=resumable",
                      meta, {"Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": mime})
        loc = r.headers["Location"]
        data = open(path, "rb").read()
        return json.load(self._req("PUT", loc, data, {"Content-Type": mime}))

    def replace_content(self, file_id, path, mime):
        data = open(path, "rb").read()
        return json.load(self._req("PATCH", f"{self.UPLOAD}/files/{file_id}?uploadType=media", data,
                                   {"Content-Type": mime}))


def cmd_upload(a):
    m = json.load(open(a.manifest, encoding="utf-8"))
    if not all(os.environ.get(k) for k in ("GDRIVE_CLIENT_ID", "GDRIVE_CLIENT_SECRET", "GDRIVE_REFRESH_TOKEN")):
        print("no Drive API credentials; do the manifest's connector_steps with the Google Drive connector",
              file=sys.stderr)
        sys.exit(3)
    d = Drive()
    parent = m["folder_id"]
    done = {}
    for path, name, mime in ((m["mp4_full"], m["stem"] + ".mp4", "video/mp4"),
                             (m["srt"], m["stem"] + ".srt", "text/plain")):
        done[name] = d.upload(path, name, parent, mime)["id"]
    for path, name in ((m["used_questions"], "used_questions.md"), (m["done_themes"], "done_themes.md")):
        found = d.find(name, parent)
        if found:
            d.replace_content(found[0]["id"], path, "text/plain")
            done[name] = found[0]["id"]
        else:
            done[name] = d.upload(path, name, parent, "text/plain")["id"]
    print(json.dumps({"uploaded": done}, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def logs(p, done=True):
        p.add_argument("--used", required=True, help="local copy of used_questions.md (raw text)")
        if done:
            p.add_argument("--done", required=True, help="local copy of done_themes.md (raw text)")
        p.add_argument("--now", help="ISO time to use instead of the clock (tests)")

    p = sub.add_parser("status"); logs(p); p.set_defaults(fn=cmd_status)
    p = sub.add_parser("blocked"); logs(p, done=False); p.add_argument("bank"); p.set_defaults(fn=cmd_blocked)
    p = sub.add_parser("check"); logs(p, done=False); p.add_argument("quiz"); p.set_defaults(fn=cmd_check)
    p = sub.add_parser("prepare"); logs(p); p.add_argument("quiz")
    p.add_argument("--theme", required=True, help="the theme as written in themes.txt / rotation.md")
    p.add_argument("--stage", required=True, help="folder for the files to upload (not under /tmp)")
    p.add_argument("--used-id", help="Drive id of the current used_questions.md (goes into the manifest)")
    p.add_argument("--done-id", help="Drive id of the current done_themes.md")
    p.add_argument("--limit", type=int, default=CONNECTOR_LIMIT, help="max bytes for the connector upload copy")
    p.add_argument("--force", action="store_true", help="stage even if the repeat rule fails (not for scheduled runs)")
    p.set_defaults(fn=cmd_prepare)
    p = sub.add_parser("upload"); p.add_argument("manifest"); p.set_defaults(fn=cmd_upload)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
