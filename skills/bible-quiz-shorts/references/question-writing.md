# Step 1: Writing the question bank

## Contents
- The bank file
- The focus
- Writing to a focus
- Fields
- What makes a good quiz question
- Keep it short (the 90 s budget)
- What to avoid
- Spread across a bank of 50
- Example

## The bank file

One JSON file per focus, named after it, in the user's quiz folder: `banks/david.json`, `banks/genesis.json`, `banks/general.json`. A new batch on the same focus goes into the same file (append, keep ids unique).

```json
{
  "translation": "WEB",
  "focus": { "type": "person", "value": "David" },
  "questions": [ { ...question... }, ... ]
}
```

## The focus

The `focus` object records what the user chose before step 1. Leave it out, or use `{"type": "general"}`, for a general mix.

| type | fields | example |
|---|---|---|
| `book` | `value`: a book, or a list of books | `{"type": "book", "value": "Genesis"}`, `{"type": "book", "value": ["1 Samuel", "2 Samuel"], "label": "1 & 2 Samuel"}` |
| `testament` | `value`: `"old"` or `"new"` | `{"type": "testament", "value": "new"}` |
| `event` | `value`: its name; `passages`: the chapters that tell it | `{"type": "event", "value": "The Exodus", "passages": ["Exodus 1-15"]}` |
| `person` | `value`: the name; `names`: other names or titles to accept | `{"type": "person", "value": "Peter", "names": ["Peter", "Simon", "Cephas"]}` |

Two optional fields on any type:
- `label`: the theme chip on the first frame, at most about 26 characters. Defaults: "Book of Genesis", "New Testament", the event name, "Life of David".
- `spoken`: how the narrator names it in "Eight questions about {spoken} most people get wrong". Defaults: "the book of Genesis", "the New Testament", the event name, "David". Set it when the default reads badly ("the women of the Bible", "Easter week").

For an event, `passages` uses the reference format of `bible.py` ("Exodus 1-15", "Matthew 26:1-28:20", "Luke 2:1-20; Matthew 2"). For a group of people ("women of the Bible", "the twelve apostles"), use `person` with a list of `names` and a `label`.

## Writing to a focus

Every question must be about the focus, with the answer proved by a verse inside it. Within that, spread the questions out so a quiz never feels like ten questions on one chapter:

- **Book:** cover the book from start to end (early, middle and late chapters), mixing its people, places, numbers and turning points. Use `bible.py --chapters Genesis` to see its length and skim chapters with `bible.py "Genesis 37"` to find material beyond the famous stories.
- **Event:** the lead-up, the event itself and what came after; who, where, how many, what was said. Parallel accounts are fair (the Gospels, Kings and Chronicles) but check they agree with the answer.
- **Testament:** spread across its sections (for the Old: Law, history, poetry, prophets; for the New: Gospels, Acts, letters, Revelation), not only the best-known books.
- **Person:** their whole life: family and origins, calling, key moments, relationships, failures, words they said, how their story ends. Use `bible.py --search "Name"` to find every passage. Name the person in the question when the verse only says "he".
- **General mix:** the spread below.

The usual quality bar still applies: "most people get it wrong" answers, plausible wrong choices, short wording.

## Fields

| field | required | what it is | limit |
|---|---|---|---|
| `id` | yes | short kebab-case slug, unique and stable: `jonah-great-fish` | |
| `question` | yes | the question as shown and read aloud, ending with "?" | 80 characters, aim for ≤ 9 words |
| `choices` | yes | exactly 3 short options; the order is shuffled later | 20 characters each |
| `answer` | yes | index (0-2) of the right choice | |
| `answer_text` | yes | big green line on the proof card: "A great fish", "13 times" | 28 characters |
| `ref` | yes | the verse(s) that prove it: "Jonah 1:17", "Joshua 6:3-4, 15" | as few verses as possible |
| `quote` | one of these two | the exact WEB words that prove it, a short phrase from the cited verses | ≤ 70 characters |
| `explain` | one of these two | a plain note when no single phrase proves it: "Three gifts. No number of men." | ≤ 70 characters |
| `spoken_answer` | yes | what the narrator says after time's up: the answer plus a short twist | ≤ 12 words |
| `proof_terms` | recommended | words that must appear in the cited verses for the answer to hold | |
| `difficulty` | yes | `easy`, `medium` or `hard` | |
| `category` | recommended | `old-testament`, `gospels`, `people`, `numbers`, `animals`, `places`, `miracles`, `misconceptions`... | |
| `art` | optional | proof-card picture: `fish`, `gifts`, `fruit`, `sheep`, `noah-pairs`, `count`, `scroll` | |
| `art_count` | optional | how many to draw for `count` or `sheep` (count art otherwise uses the number in `answer_text`) | ≤ 14 |
| `status` | yes | `draft` when written; step 2 changes it | |

Art defaults: when `answer_text` starts with a number up to 99, the card counts it out in dots; otherwise it shows a scroll. Only set `art` when one of the named pictures really fits.

Use `quote` whenever a phrase of the verse states the answer, because a visible quote is what makes the viewer trust the answer. Use `explain` when the answer is an absence ("the Bible doesn't say") or a sum across verses (13 laps around Jericho), and put the key words in `proof_terms`.

## What makes a good quiz question

The format is "questions most people get wrong", so the best questions have an answer the text settles clearly while a popular belief points elsewhere:

- **Popular picture vs the text:** a "great fish" in the book of Jonah (Jonah 1:17; Matthew 12:40 does say "whale"); the fruit is never named (Genesis 3:6); the wise men are never counted (Matthew 2:11).
- **Careful reading:** seven pairs of each clean animal (Genesis 7:2); thirteen laps around Jericho (Joshua 6:3-4, 15); five stones (1 Samuel 17:40).
- **Numbers and names people half-remember:** Methuselah's 969 years (Genesis 5:27), who was thrown in the lions' den, who climbed the sycamore tree.
- **Easy openers:** start every quiz with one or two well-known facts so the viewer feels smart before the traps.

Wrong choices should be the popular mistake plus one other plausible option. Avoid jokes as choices; every option should look possible to someone who half-remembers the story.

## Keep it short (the 90 s budget)

A quiz of 7-10 questions must fit in 90 s, and every word is read aloud. Roughly: a 9-word question takes 2.2 s to read; the clock then runs 3-5 s; the answer and card take about 3 s.

- Ask the question in one plain sentence. Cut "According to the Bible" or "In the story of...": the context is already in the format.
- `spoken_answer`: the answer, an exclamation mark, then one short twist: "A great fish! Jonah never says whale." Aim for 6-10 words.
- Write about a third of the bank with very short questions (≤ 7 words), so 9- and 10-question quizzes can be made; `make_quiz.py` picks the shortest for those.

## What to avoid

These make a question unfair or start arguments in the comments, so leave them out (step 2 rejects them anyway):

- Answers that depend on the translation (the WEB says "Yahweh", "great fish", "seven pairs"; other translations differ: say "according to the text", or quote the WEB).
- Questions disputed between traditions or denominations: the number of books in the Bible, the canon, dates of creation, doctrine, end-times interpretation, who wrote an anonymous book.
- Extra-biblical tradition stated as Bible fact (the names of the wise men, Mary Magdalene as a prostitute, the "apple").
- Questions that hinge on a long reference range, or whose answer needs a paragraph to justify.
- Absolute claims ("never", "only", "nowhere") you have not searched the whole Bible for.
- Anything mocking a faith, a church, or people.

## Spread across a bank of 50

(For a focused bank, apply the same mix of difficulty and short questions within the focus.)


- About 15 easy, 20 medium and 15 hard.
- Mix the Old Testament (about 60%) and the New Testament (about 40%), and a range of books, not just Genesis and the Gospels.
- No two questions about the same fact; at most two about the same story.
- About 15 with very short questions for 9- and 10-question quizzes.

## Example

```json
{
  "id": "jericho-laps",
  "question": "In total, how many times did Israel march around Jericho?",
  "choices": ["13", "7", "49"],
  "answer": 0,
  "answer_text": "13 times",
  "ref": "Joshua 6:3-4, 15",
  "explain": "Once a day for six days, then seven times",
  "spoken_answer": "Thirteen! Once a day for six days, then seven times.",
  "proof_terms": ["six days", "seven times"],
  "difficulty": "hard",
  "category": "numbers",
  "status": "draft"
}
```
