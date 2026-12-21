# Step 2: Verifying questions and answers

A wrong answer in a Bible quiz is the one mistake the audience will not forgive, and comments will point it out within minutes. So every question passes two checks: the script's checks on the text, then your own reading of the verses. Only questions you mark `verified` can go into a quiz.

## 1. Automatic checks

```bash
python3 SKILL/scripts/verify_bank.py bank.json
python3 SKILL/scripts/verify_bank.py bank.json --only id1,id2   # re-check after fixing
```

For each question the script checks that:
- all fields are present, there are 3 different choices and the answer index is valid
- the lengths fit the screen and the time budget
- there are no duplicate ids or duplicate questions
- the reference parses and every verse exists in the WEB
- the `quote` appears word for word in the cited verses (if not, it says where in the Bible that phrase does appear)
- every `proof_terms` entry appears in the cited verses

It records the result in each question's `verify.auto` field, sets failures to `needs_fix`, and writes `bank.verify.md`: every question with its choices, the answer card, the spoken answer, and **the full text of the cited verses**.

Fix every error (rewrite the quote from the real verse text, correct the reference, shorten the wording) and run it again. Warnings are judgment calls; read them.

## 2. Your reading

Read `bank.verify.md` from top to bottom. For each question ask:

1. **Does the cited text really establish the marked answer?** Read the verse, not your memory of it.
2. **Does it rule out the other two choices?** If a wrong choice is also defensible from the text, it is not a fair question.
3. **Is the question itself accurate?** "How many wise men visited Jesus?" is fair because the text gives no number. "Who killed Goliath?" is fine; "Who killed Goliath's brother?" is Elhanan (2 Samuel 21:19, WEB). Check the parallel passages too (Kings and Chronicles, the four Gospels, Old Testament stories retold in the New).
4. **Does it depend on the translation?** The quiz quotes the WEB. If another common translation would make a different answer look right, reword it or reject it.
5. **Is it disputed between Christian traditions,** or does it rely on tradition rather than the text? Reject it.
6. **Is the spoken answer accurate** in what it adds? Absolute claims ("never", "nowhere", "only") are where mistakes hide: search the whole Bible before keeping one. Example: "It's never called a whale" is false, because Matthew 12:40 in the WEB says "the belly of the whale". "The book of Jonah never calls it a whale" is true.
7. **Is the wording fair**: no trick in the grammar, no ambiguous "how many" (pairs vs animals)?
8. **Is it on the focus?** The script rejects a book or testament question that cites outside it, and warns when an event question cites nothing inside the event's passages or a person question never names the person. Read those: a parallel Gospel account or a verse that says "he" is fine; a question that drifted to another story is not, so replace or reject it.

When you are unsure, look things up instead of guessing:

```bash
python3 SKILL/scripts/bible.py "2 Samuel 21:19"
python3 SKILL/scripts/bible.py --search "whale"
python3 SKILL/scripts/bible.py --search "wise men" --book Matthew
```

## 3. Mark the results

```bash
python3 SKILL/scripts/verify_bank.py bank.json --mark verified jonah-great-fish eve-fruit ...
python3 SKILL/scripts/verify_bank.py bank.json --mark rejected wise-men-names --note "names come from tradition, not the text"
python3 SKILL/scripts/verify_bank.py bank.json --mark needs_fix noah-pairs --note "say clean animals"
```

`--mark verified` is refused for a question that still fails the automatic checks. Fix and re-run those, then mark them.

## 4. Report

Tell the user: how many were verified, which were rejected or fixed and why (one line each). If fewer than about 40 of 50 passed, write replacements and verify those too, so the bank lasts for several quizzes.
