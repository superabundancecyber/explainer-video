# Bible quiz: save to Google Drive with logs

`drive_publish.py` is the last step of a scheduled Bible quiz run. It works with the
`bible-quiz-shorts` skill: the skill writes and renders the quiz, and this script
keeps the Drive folder **Bible Quiz Shorts** (`1DLGdbckHqbB8eSZuSdZn_ay6uSJTEJBx`)
and its two logs in step:

- `used_questions.md`: `date | theme | question | answer | ref | id`, one line per question
- `done_themes.md`: `date | theme | quiz number | Drive file name`, one line per quiz

Dates are America/New_York. Standard library Python plus `ffmpeg`/`ffprobe`.

## The repeat rule (from rotation.md)

- A question used in the last 30 days is **blocked**, also when reworded. Reworded
  means: the same bank id, the same proof verse and answer, or near-identical wording.
- A question last used 30 or more days ago is a **repeat**. At most 2 per quiz.
- Everything else is **fresh**.

## Steps in a scheduled run

The cloud container starts empty every run, so the Drive logs are the only memory.
Paths below assume the repo at `~/explainer-video` and a work folder `~/run`.
Stage files under your home folder: the Drive connector cannot send files from `/tmp`.

1. **Read the logs.** Find `used_questions.md` and `done_themes.md` in the folder
   (Drive `search_files` with `parentId = '<folder>'`), note their ids, and download
   both with `download_file_content` (raw text, not `read_file_content`, which adds
   markdown escapes). Copy them to `~/run/used.md` and `~/run/done.md`.
2. **Pick the theme.** `python3 bible-quiz/drive_publish.py status --used ~/run/used.md --done ~/run/done.md`
   lists the last 15 themes (not to reuse) and quizzes per theme. Apply rotation.md.
3. **Pick questions that obey the rule.** After writing and verifying the bank:
   `python3 bible-quiz/drive_publish.py blocked --used ~/run/used.md banks/<theme>.json`
   prints `blocked`, `repeat` and `fresh` ids. Choose 7-10 from `fresh` plus at most 2
   from `repeat` and pass them to `make_quiz.py --ids a,b,c`.
4. **Check before rendering:** `python3 bible-quiz/drive_publish.py check --used ~/run/used.md quizzes/<id>`.
   Exit code 1 means re-pick; never render a quiz that fails.
5. Render with the skill's `produce.py`.
6. **Stage:**
   ```bash
   python3 bible-quiz/drive_publish.py prepare quizzes/<id> \
     --used ~/run/used.md --done ~/run/done.md --theme "The wise men" \
     --stage ~/run/stage --used-id <id of used_questions.md> --done-id <id of done_themes.md>
   ```
   This names the files `YYYY-MM-DD_HHMM_<theme>_<NN>.mp4/.srt` (`NN` is the quiz
   number for that theme), writes the updated logs, and writes `~/run/stage/manifest.json`.
7. **Upload.** `python3 bible-quiz/drive_publish.py upload ~/run/stage/manifest.json`
   - With Drive API credentials (below) it uploads the full-quality MP4 and SRT and
     updates both logs in place. Done.
   - Without them it exits with code 3. Then do `connector_steps` from the manifest
     with the Google Drive connector, in order: `create_file` for each step, passing
     its fields as they are (`base64Content` is already a file reference). For each
     `replace_log` step, create the new file first, check it was created, and only
     then `trash_file` the `old_file_id`. If an upload fails, do not trash the old log.

## Upload size

The Google Drive connector refuses files over about 7 MB. A 90 s render at the
engine's CRF 18 is usually bigger, so `prepare` makes a two-pass copy that fits
(`*.drive.mp4`, about 450-550 kbps video at 1080×1920, which keeps on-screen text
sharp for flat quiz graphics). For the original quality, give the run Drive API
credentials as environment variables: `GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`,
`GDRIVE_REFRESH_TOKEN` (an OAuth client for the Drive API with the
`https://www.googleapis.com/auth/drive.file` scope, or `drive` to update the
existing logs), and allow `oauth2.googleapis.com` and `www.googleapis.com` in the
environment's network policy.

## Tests

```bash
python3 -m unittest bible-quiz/test_drive_publish.py
```
