"""Tests for drive_publish.py: python3 -m unittest bible-quiz/test_drive_publish.py (from the repo root)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "drive_publish.py")
sys.path.insert(0, HERE)
import drive_publish as dp  # noqa: E402

QS = [
    {"id": "wise-men-number", "question": "How many wise men does Matthew name?", "answer_text": "No number given",
     "ref": "Matthew 2:1-11", "status": "verified"},
    {"id": "jonah-fish", "question": "What swallowed Jonah?", "answer_text": "A great fish", "ref": "Jonah 1:17",
     "status": "verified"},
    {"id": "jericho-laps", "question": "How many laps around Jericho in total?", "answer_text": "13 times",
     "ref": "Joshua 6:3-4, 15", "status": "verified"},
    {"id": "eve-fruit", "question": "What fruit did Eve eat?", "answer_text": "It doesn't say", "ref": "Genesis 3:6",
     "status": "verified"},
    {"id": "noah-pairs", "question": "How many clean animals did Noah take?", "answer_text": "Seven pairs",
     "ref": "Genesis 7:2", "status": "verified"},
]

USED = """\\# Used quiz questions (one line each: date | theme | question)
2026-12-10 | Bible myths | What swallowed Jonah?
2026-11-01 | Numbers | How many times did Israel march around Jericho altogether? | 13 times | Joshua 6:3-4, 15 | x1
2026-11-02 | Food | Which fruit did Eve eat in the garden? | It doesn't say | Genesis 3:6 | x2
2026-11-03 | Animals | How many clean animals went on the ark? | Seven pairs | Genesis 7:2 | x3
"""
DONE = """# Done themes (one line each: date | theme | quiz number | Drive file name)
2026-12-20 21:00 | The wise men | 1 | 2026-12-20_2100_the-wise-men_01.mp4
"""


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(dir=os.path.expanduser("~"))
        self.used = os.path.join(self.d, "used.md")
        self.done = os.path.join(self.d, "done.md")
        open(self.used, "w").write(USED)
        open(self.done, "w").write(DONE)
        self.now = "2026-12-21T03:00:00"

    def tearDown(self):
        shutil.rmtree(self.d)

    def quiz(self, qs, video_seconds=None):
        q = os.path.join(self.d, "quiz-01")
        os.makedirs(os.path.join(q, "out"), exist_ok=True)
        json.dump({"id": "quiz-01", "questions": qs}, open(os.path.join(q, "quiz.json"), "w"))
        open(os.path.join(q, "out", "captions.srt"), "w").write("1\n00:00:00,000 --> 00:00:01,000\nHi\n")
        if video_seconds:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                            f"testsrc2=s=1080x1920:r=30:d={video_seconds}", "-f", "lavfi", "-i",
                            f"sine=d={video_seconds}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                            os.path.join(q, "out", "quiz-01-9x16.mp4")], check=True)
        return q

    def run_cli(self, *args):
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)

    def test_classify(self):
        used = dp.used_entries(self.used)
        now = dp.now_et(self.now)
        kinds = {q["id"]: dp.classify(q, used, now)[0] for q in QS}
        self.assertEqual(kinds["jonah-fish"], "blocked")        # exact text, 11 days ago (escaped Drive text)
        self.assertEqual(kinds["jericho-laps"], "repeat")       # reworded, same ref + answer, 50 days ago
        self.assertEqual(kinds["eve-fruit"], "repeat")
        self.assertEqual(kinds["noah-pairs"], "repeat")
        self.assertEqual(kinds["wise-men-number"], "fresh")

    def test_reworded_recent_is_blocked(self):
        used = dp.used_entries(self.used)
        q = {"id": "new-id", "question": "Which animal swallowed Jonah?", "answer_text": "A great fish",
             "ref": "Jonah 1:17"}
        self.assertEqual(dp.classify(q, used, dp.now_et(self.now))[0], "blocked")

    def test_different_question_not_matched(self):
        e = {"id": "", "question": "How many sons did Jacob have?", "answer": "Twelve", "ref": "Genesis 35:22"}
        q = {"id": "y", "question": "How many wives did Jacob have?", "answer_text": "Four", "ref": "Genesis 29"}
        self.assertFalse(dp.same_question(q, e))

    def test_check_limits(self):
        r = self.run_cli("check", "--used", self.used, "--now", self.now, self.quiz([QS[0], QS[2], QS[3]]))
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cli("check", "--used", self.used, "--now", self.now, self.quiz([QS[0], QS[2], QS[3], QS[4]]))
        self.assertEqual(r.returncode, 1)
        self.assertIn("at most 2", r.stderr)
        r = self.run_cli("check", "--used", self.used, "--now", self.now, self.quiz([QS[0], QS[1]]))
        self.assertEqual(r.returncode, 1)
        self.assertIn("jonah-fish", r.stderr)

    def test_blocked(self):
        bank = os.path.join(self.d, "bank.json")
        json.dump({"questions": QS}, open(bank, "w"))
        r = self.run_cli("blocked", "--used", self.used, "--now", self.now, bank)
        out = json.loads(r.stdout)
        self.assertEqual(out["blocked"], ["jonah-fish"])
        self.assertEqual(out["fresh"], ["wise-men-number"])

    def test_prepare_small_and_large(self):
        q = self.quiz([QS[0], QS[2]], video_seconds=20)
        stage = os.path.join(self.d, "stage")
        r = self.run_cli("prepare", "--used", self.used, "--done", self.done, "--now", self.now, q,
                         "--theme", "The wise men", "--stage", stage, "--limit", "1500000")
        self.assertEqual(r.returncode, 0, r.stderr)
        m = json.load(open(os.path.join(stage, "manifest.json")))
        self.assertEqual(m["quiz_number"], 2)
        self.assertEqual(m["stem"], "2026-12-21_0300_the-wise-men_02")
        self.assertLessEqual(os.path.getsize(m["mp4_connector"]), 1500000)
        self.assertNotEqual(m["mp4_connector"], m["mp4_full"])
        used = open(m["used_questions"]).read().splitlines()
        self.assertEqual(used[0], dp.USED_HEADER)
        self.assertEqual(len(used), 1 + 4 + 2)
        self.assertEqual(used[-1], "2026-12-21 03:00 | The wise men | How many laps around Jericho in total? | "
                                   "13 times | Joshua 6:3-4, 15 | jericho-laps")
        done = open(m["done_themes"]).read().splitlines()
        self.assertEqual(done[-1], "2026-12-21 03:00 | The wise men | 2 | 2026-12-21_0300_the-wise-men_02.mp4")
        step = m["connector_steps"][0]
        self.assertTrue(step["base64Content"].startswith("sha256:") and step["base64Content"].endswith(".drive.mp4"))
        # a second prepare reading the new logs now blocks the same questions
        r = self.run_cli("check", "--used", m["used_questions"], "--now", self.now, q)
        self.assertEqual(r.returncode, 1)

    def test_upload_without_credentials(self):
        q = self.quiz([QS[0]], video_seconds=1)
        stage = os.path.join(self.d, "stage")
        self.run_cli("prepare", "--used", self.used, "--done", self.done, "--now", self.now, q,
                     "--theme", "Jonah", "--stage", stage)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GDRIVE_")}
        r = subprocess.run([sys.executable, SCRIPT, "upload", os.path.join(stage, "manifest.json")],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 3)


if __name__ == "__main__":
    unittest.main()
