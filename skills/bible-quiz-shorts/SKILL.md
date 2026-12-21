---
name: bible-quiz-shorts
description: Make branded Bible quiz Shorts (9:16, 7-10 multiple-choice questions, at most 90 s) end to end. It first asks for the quiz focus (a book, an event, the Old or New Testament, a person, or a general mix), then step 1 writes a bank of about 50 trick questions on that focus, step 2 checks every question and answer against the World English Bible text, and step 3 turns verified questions into rendered quiz videos with Kokoro narration, a countdown clock, a 3D A/B/C reveal, proof cards with verse quotes and a score screen, all in one fixed brand kit. Use this skill whenever the user asks for a Bible quiz, Bible trivia, a scripture quiz Short or Reel, "Bible questions most people get wrong", a quiz about a book, story, testament or Bible character, a new quiz episode, more quiz questions, or to check or fact-check Bible quiz answers, even if they don't say "skill", "Short" or "video".
---

# Bible Quiz Shorts

Branded vertical quiz videos: a hook frame, then 7-10 questions, each read aloud, a silent countdown, the answer revealed from one of three 3D jars, a proof card quoting the verse, and a score screen at the end. Every quiz looks and sounds the same because the brand kit is fixed. Only the questions change.

The work always runs in three steps, in this order, after one question to the user. Each step has its own reference file; read it when you reach that step.

0. **Ask for the focus** of the questions (below), before writing any
1. **Generate** about 50 questions on that focus into a bank file → `references/question-writing.md`
2. **Verify** every question against the Bible text → `references/verification.md`
3. **Produce** quizzes of 7-10 verified questions, ≤ 90 s each → `references/production.md`

If the user already has a bank, start at the step it needs: unverified questions go to step 2, verified ones to step 3. If they ask for "a quiz" with no bank, do all three: a 50-question bank pays for about six quizzes, so the extra questions are not wasted.

## Requirements

- The explainer-video engine at `$EXPLAINER_ROOT` (default `~/.cache/doorlessai/explainer-video`), with Kokoro TTS working (`--engine kokoro`). If it is missing, set it up with the explainer-video skill first. The scripts here call the engine's `tts_align.py`, `mix_master.py`, readcheck and `render-video.mjs`.
- Python 3 with numpy, Node, and Chromium/Playwright (the engine's own needs).
- No network is needed for the Bible text: the World English Bible (public domain) is bundled in `assets/web-bible.json.gz`. Kokoro voices other than the defaults are downloaded from huggingface.co on first use.

`SKILL` below means this skill's folder. Put the user's work in a project folder of theirs (for example `~/bible-quiz/`), never inside the skill.

## Brand kit (fixed unless the user asks to change it)

`assets/brand/brand.json` holds the tokens; `assets/brand/brand-kit.png` shows them. Read `references/brand-kit.md` before changing anything visual. In short:

- Warm paper background, ink headlines in Inter 900, blue labels, amber for the last two seconds, **green only for the correct answer**, gold reveal orb.
- Scripture in Bitstream Charter italic, always with its reference and "(WEB)".
- Default first frame: the "BIBLE QUIZ" chip and title, "{n} questions most people get wrong", the three jars, and the chips "{s} seconds each" and "Keep score" (`assets/brand/default-first-frame.png`). No episode numbers on screen unless the user asks for them. Use this frame unless the user asks for a different one (`--hook-title`, `--hook-subtitle`, `--hook-chips`).
- Voice: Kokoro **am_adam** (Adam) at +4%. Music bed bento_warm. Clock ticks, a louder last tick, then a stamp with a low thump at time's up. Mastered by the engine toward -14 LUFS (quizzes measure about -15 to -16, because the countdowns are quiet).
- Countdown adapts to the question count so the quiz fits 90 s: 7 → 5 s, 8 → 4 s, 9-10 → 3 s. The hook chip shows the same number.

## Before step 1: ask for the focus

A quiz is more watchable, and easier to make into a series, when it has one theme. So before writing any questions, ask the user what the questions should focus on, unless their request already says (for example "a quiz on Genesis", "Moses questions", "something on Easter", or "any topic, mixed").

Ask with the question tool if this session has one, otherwise in plain words, and wait for the answer. Offer these options:

| focus | example answers | what the questions draw on |
|---|---|---|
| **A book** | Genesis, Psalms, Acts, 1 & 2 Samuel | only that book (or those books) |
| **An event** | the Exodus, the flood, the birth of Jesus, Easter week, Paul's shipwreck | the chapters that tell it, plus parallel accounts |
| **A testament** | Old Testament, New Testament | any book in it |
| **A person** | David, Moses, Esther, Peter, Mary | the passages about that person |
| **General mix** | (no theme) | the whole Bible, the default |

If they choose a type without naming it ("a person"), ask which one. Then write the focus into the bank as its `focus` object (format in `references/question-writing.md`), and name the bank after it: `banks/david.json`, `banks/genesis.json`, `banks/general.json`.

The focus then carries through: verify_bank.py flags questions outside it, and make_quiz.py adds a navy theme chip ("Life of David", "Book of Genesis", "New Testament") under the subtitle of the default first frame and has the narrator say "Eight questions about David most people get wrong".

A small book or a short story cannot give 50 good questions (Jude, Ruth, the healing of one blind man). Write as many as the text supports without padding (at least about 12, enough for one quiz plus spares), and tell the user how many and why.

## Step 1: Generate (about 50 questions)

Read `references/question-writing.md` for the bank format and for what makes a good question. Write the bank as JSON with its `focus`, all questions with `"status": "draft"`, and keep every question on the focus. Look up every reference while writing instead of quoting from memory:

```bash
python3 SKILL/scripts/bible.py "Jonah 1:17"
python3 SKILL/scripts/bible.py --search "great fish"
```

The WEB wording differs from other translations ("Yahweh" for "the LORD", "seven pairs" in Genesis 7:2), and quotes must match it word for word.

## Step 2: Verify

```bash
python3 SKILL/scripts/verify_bank.py banks/david.json
```

This checks format, length, duplicates and that each verse exists, that each quote appears word for word in the cited verses, that each proof term is there, and that each question stays on the bank's focus (an error for a book or testament outside it, a warning for an event or person, since parallel passages and pronouns are fine). It writes `<bank>.verify.md` (here `banks/david.verify.md`) with the full verse text under every question. The script cannot judge meaning, so then read that report yourself, question by question, as described in `references/verification.md`, and mark the results:

```bash
python3 SKILL/scripts/verify_bank.py banks/david.json --mark verified id1 id2 ...
python3 SKILL/scripts/verify_bank.py banks/david.json --mark rejected id3 --note "depends on translation"
```

A warning about an absolute claim ("never", "only", "doesn't say") means: search the whole Bible with `bible.py --search` before keeping it. For example, "Jonah's fish is never called a whale" is false because Matthew 12:40 says "whale" in the WEB, and that also makes "Whale" a defensible choice unless the question says "in the book of Jonah".

Fix or reject failures, then re-run until every question is `verified` or `rejected`. Only verified questions can go into a quiz. Tell the user how many passed, and what you rejected and why.

## Step 3: Produce

Read `references/production.md`. Then:

```bash
python3 SKILL/scripts/make_quiz.py banks/david.json --pick 8 --out quizzes/david-01 --mark-used
python3 SKILL/scripts/produce.py quizzes/david-01     # run in the background
```

`make_quiz.py` picks the questions (easy first, the hardest last), shuffles the A/B/C letters, records the narration and fits it into 90 s, tightening step by step if needed; it prints the duration and the step it used. Recording takes several minutes on a CPU (each wording step records new lines; they are cached).

`produce.py` runs the layout checks (about 5 minutes), writes `out/contact-9x16.png` (eight key frames), then mixes and renders `out/<id>-9x16.mp4`. Rendering takes about 9 s of CPU per second of video (13-15 minutes for 90 s), so run it in the background and tell the user it is rendering. As soon as the log says `contact sheet:`, look at the sheet while the render runs: check that the text fits and that each proof card shows the right letter, answer and verse. If something is wrong, stop the render, fix it, and run make_quiz.py and produce.py again. (`--qa-only` stops after the contact sheet, for a check without a render.)

Then send the MP4 with a short list of the questions, their answers and references, and the duration.

## When the user asks for something else

- **Another voice:** `--voice bf_emma` (any Kokoro voice). The default stays Adam unless they ask to change the brand kit.
- **A themed quiz from a general bank:** `--pick N --book Genesis` or `--testament new` (the theme chip follows), `--category people,miracles`, or hand-picked `--ids`. For a person or event, a focused bank is better than filtering. If too few questions match, write and verify more first.
- **Theme wording:** `--theme-label "1 & 2 Samuel"` for the chip, `--theme-spoken "King David"` for the narration, or `--no-theme` for neither.
- **16:9 too:** `produce.py <dir> --aspect both`.
- **More than 90 s, or fewer than 7 or more than 10 questions:** these limits come from the brand rules. Say so, and only change them if the user insists (`--max`).
