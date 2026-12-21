# Step 3: Producing a quiz Short

## Contents
- The quiz format, second by second
- make_quiz.py
- Fitting 90 seconds
- produce.py
- What to look at before delivering
- Several quizzes from one bank
- Troubleshooting

## The quiz format, second by second

1. **Hook (about 5 s):** the default first frame. The narrator says "{N} Bible questions most people get wrong. {S} seconds each. Keep score!" For a focused bank, a navy theme chip ("Life of David") appears under the subtitle and the narrator says "{N} questions about David most people get wrong..."
2. **Each question (8-11 s):** the question header with progress dots, the question read aloud, A/B/C rows, then a silent countdown dial over the ticking metronome (the last tick is louder, the last two seconds turn amber). At zero: a stamp and a low thump, the right row turns green, its jar lifts and opens and a gold orb rises, the narrator says the answer, and the proof card appears (answer, picture, WEB quote or note, reference).
3. The last question is labelled "Final question" and is the hardest one.
4. **Score screen (about 4 s):** "How many did you get?", three score bands (Keep reading / Well done / Bible scholar), "Comment your score ↓" and "Follow for more".

Countdown by question count: 7 → 5 s, 8 → 4 s, 9-10 → 3 s (in `brand.json`).

## make_quiz.py

```bash
python3 SKILL/scripts/make_quiz.py bank.json --pick 8 --out quizzes/quiz-01 --mark-used
python3 SKILL/scripts/make_quiz.py bank.json --ids jonah-great-fish,eve-fruit,... --out quizzes/easter --keep-order
```

| option | use |
|---|---|
| `--pick N` | choose N (7-10) unused verified questions; one hard question goes last, easy ones first |
| `--testament old\|new`, `--book NAME`, `--category a,b` | with `--pick` on a general bank: only questions from that testament or book (by the book of `ref`; the theme chip follows) or those categories |
| `--theme-label`, `--theme-spoken`, `--no-theme` | change the theme chip text and how the narrator names the theme, or leave both out (defaults come from the bank's `focus`) |
| `--ids a,b,c` | choose exact questions (verified only); add `--keep-order` to play them in that order |
| `--seed` | change the question pick and the A/B/C shuffle (default 7) |
| `--mark-used` | record the quiz name on each question in the bank, so `--pick` never repeats them |
| `--hook-title`, `--hook-subtitle`, `--hook-chips "A\|B"`, `--hook-spoken` | change the first frame and the spoken hook (only when the user asks) |
| `--voice` | another Kokoro voice for this quiz (default am_adam) |
| `--title` | name stored in the metadata |
| `--max` | duration limit (default 90 s; change only if the user insists) |

It writes into the output folder: `quiz.json` (questions with shuffled choices), `index.html` and `brand.json` (copies of the template and brand kit), `segments.json` (the narration script), `out/voice.wav`, `out/captions.json` (timeline and word timings) and `out/captions.srt` (captions for upload).

Use `--mark-used` for quizzes you will deliver; leave it off for trial runs.

## Fitting 90 seconds

`make_quiz.py` prints one line per attempt, for example:

```
L0: 96.6 s (wording level 0, voice +4%, hold 3.2 s)
L1: 89.3 s (wording level 1, voice +4%, hold 3.6 s)
```

At each step it first shortens the hold after time's up (3.6 s down to that step's minimum; the template speeds the reveal up to match), and then moves to the next wording step:

| step | change |
|---|---|
| L0 | full wording: "Question two. ..." and the full spoken answer |
| L1 | drops "Question N." ("Last one." before the final question) |
| L2 | speaks only the answer ("Thirteen times!"), no twist |
| L3 | shorter hook and score-screen lines |
| L4 | voice 10% faster |

L0 or L1 is normal for 7-8 questions; 9-10 questions usually need L2 or L3. If even L4 is over 90 s, the script stops and lists the longest questions: swap them for shorter ones (`--ids`) or use fewer questions. Report the step to the user only if it is L3 or L4, since those change the brand's wording or pace.

## produce.py

```bash
python3 SKILL/scripts/produce.py quizzes/quiz-01 --qa-only   # checks + contact sheet only (about 5 min)
python3 SKILL/scripts/produce.py quizzes/quiz-01             # checks, then mix and render 9:16
python3 SKILL/scripts/produce.py quizzes/quiz-01 --aspect both
```

In order, it:
1. runs the engine's readcheck in 9:16 and 16:9 (text inside the safe area, no overlaps, no blank frames)
2. runs a dense check that steps through every 0.5 s of the quiz looking for page errors and broken frames
3. writes `out/contact-9x16.png`, eight key frames side by side: hook, question 1 with the clock running, the reveal, the proof card, a middle proof card, the final question, its proof card and the score screen
4. mixes the voice, the bento_warm music bed and the sound effects, mastered by the engine toward -14 LUFS (expect about -15 to -16: the quiet countdowns pull the average down, which is fine)
5. renders `out/<quiz>-9x16.mp4` (1080×1920, 30 fps) and a poster frame

It stops at the first failed check and prints why. The render needs about 9 s of CPU per second of video, so 90 s takes roughly 13-15 minutes: run it in the background and tell the user.

## What to look at before delivering

Open `out/contact-9x16.png` and check:

- The first frame says the right number of questions and seconds.
- No text runs off a card or overlaps the 3D jars.
- Each proof card shows the right letter and answer, and its quote and reference fit inside the card.
- The score bands add up (for example 0-2 / 3-5 / 6-7 for 7 questions).

To look at a particular moment, take snapshots:

```bash
node SKILL/scripts/page_tools.mjs snap quizzes/quiz-01/index.html /tmp/snaps 9:16 14.1 15.7
```

Times are in `out/captions.json` → `timeline` (`cdN.end` is the moment the clock hits zero for question N).

Then deliver: the MP4, the duration, and the list of questions with their answers and references. Mention `out/captions.srt` for platforms that take caption files.

## Several quizzes from one bank

With `--mark-used`, each `--pick` takes fresh questions:

```bash
python3 SKILL/scripts/make_quiz.py bank.json --pick 8 --out quizzes/quiz-01 --mark-used
python3 SKILL/scripts/make_quiz.py bank.json --pick 7 --out quizzes/quiz-02 --mark-used
```

Render them one after another rather than in parallel: each render uses all the CPU.

## Troubleshooting

- **Kokoro voice download hangs:** delete the `*.incomplete` files in `~/.cache/huggingface/hub/models--hexgrad--Kokoro-82M/blobs/` and run again (the engine sets `HF_HUB_DISABLE_XET=1`; huggingface.co must be allowed).
- **"not verified":** go back to step 2 for those ids.
- **"only N unused verified questions":** write and verify more (steps 1-2), or drop `--mark-used` history by passing `--ids`.
- **Readcheck failure on a long word or answer:** shorten the question, choice or `answer_text` in the bank, re-verify it, and run make_quiz.py again.
