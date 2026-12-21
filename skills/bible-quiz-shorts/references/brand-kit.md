# Brand kit

The brand keeps every quiz recognisable from its first frame. The tokens live in `assets/brand/brand.json`, which the template reads at render time, so a change there changes every future quiz. `assets/brand/brand-kit.png` (from `brand-kit.html`) shows the whole kit on one sheet; re-render it after a change.

Change the brand kit only when the user asks for a change to the series as a whole. For a single quiz, use the `make_quiz.py` options instead (`--voice`, `--hook-*`).

## Tokens (brand.json)

| key | value | used for |
|---|---|---|
| `series`, `chip` | "Bible Quiz", "BIBLE QUIZ" | first-frame title and the header chip on every screen |
| `tagline` | "{n} questions most people get wrong" | first-frame subtitle |
| colors `paper` / `paperDeep` | #FBF9F5 / #EAE5DC | backdrop gradient |
| `card` | #FFFDF8 | answer rows, proof card, score bands |
| `ink` / `inkSoft` | #14161C / #5A5E6B | headlines / subtitles |
| `navy` | #233E6B | A B C letters |
| `blue` | #2563EB | labels, the countdown dial, references |
| `amber` | #D97706 | last two seconds, accents |
| `green` | #059669 | the correct answer, and nothing else |
| `gold` | #FFBC38 | reveal orb |
| `plinths` | slate, blue, amber | jars A, B, C |
| fonts | Inter 900 display, Inter 700/800 body, Bitstream Charter italic for scripture | |
| `translation` | WEB | every quote, with "(WEB)" after the reference |
| `voice` | Kokoro am_adam (Adam), +4% | narration |
| `music` | bento_warm | music bed, ducked under the voice |
| `sfx` | click ticks, louder last tick, stamp + sub_drop at time's up, whoosh, chime, pop, paper_flip | sound cues |
| `countdown` | 7 → 5 s, 8 → 4 s, 9-10 → 3 s | seconds on the clock |
| `maxDuration` | 90 | seconds |
| `scoreTiers` | Keep reading / Well done / Bible scholar | score screen |
| `outroLine`, `outroCta` | "How many did you get?", "Comment your score ↓", "Follow for more" | score screen |

## Default first frame

`assets/brand/default-first-frame.png`: the "BIBLE QUIZ" chip, the big "BIBLE QUIZ" title, the subtitle "{n} questions most people get wrong", the three jars beside the brass metronome, and two chips, "{s} seconds each" (blue) and "Keep score" (amber). No episode number. Every quiz opens on this frame unless the user asks for something else, for example a different subtitle through `--hook-subtitle`.

A quiz from a focused bank adds one element: a **navy theme chip** under the subtitle ("Book of Genesis", "New Testament", "The Exodus", "Life of David"). It is navy, not green, because green means "correct". Everything else on the frame stays the same.

## Rules

- Green means "correct" and nothing else.
- One idea per screen: a question, its three answers and the clock; then the answer and its proof.
- Questions fit in 3 lines, answers in 3 words.
- Every answer is proved on screen: a WEB quote, or a short note, always with its reference.
- No episode numbers on screen unless asked.
- 9:16 first; 16:9 only when asked.

## Changing the brand

Edit `brand.json` (and `brand-kit.html` to match), then re-render the sheet:

```bash
node -e "const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1600,height:1000}});await p.goto('file://'+process.argv[1]);await p.waitForTimeout(800);await p.screenshot({path:process.argv[2],fullPage:true});await b.close()})()" SKILL/assets/brand/brand-kit.html SKILL/assets/brand/brand-kit.png
```

Colours other than those in `brand.json` are drawn in the template (`assets/template/index.html`); keep the two in step if you change them.
