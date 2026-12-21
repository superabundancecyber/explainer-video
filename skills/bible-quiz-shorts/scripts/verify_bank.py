#!/usr/bin/env python3
"""Step 2 helper: check a question bank against the bundled WEB text and the format rules.

  python3 verify_bank.py bank.json                  # check everything, write bank.json + bank.verify.md
  python3 verify_bank.py bank.json --only id1,id2   # re-check some questions
  python3 verify_bank.py bank.json --mark verified id1 id2 ...
  python3 verify_bank.py bank.json --mark rejected id3 --note "Answer depends on translation"

The automatic checks catch what a script can catch: references that do not exist, quotes that are not
in the WEB text, proof terms missing from the cited verses, broken choices, text too long for the screen,
and questions outside the bank's focus (a book, testament, event or person; see focus.py).
They cannot judge meaning. After this runs, read bank.verify.md: every question is printed beside the
full text of its cited verses so you can confirm the answer is what the verses actually say. Then mark
each question verified or rejected. Only verified questions can be used in a quiz.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bible import lookup, norm, search  # noqa: E402
import focus as focus_mod  # noqa: E402

LIMITS = {"question": 80, "choice": 20, "answer_text": 28, "line": 70, "spoken_words": 12}


def check(q, all_q, focus=None):
    errors, warnings, verses = [], [], []
    qid = q.get("id", "?")
    # --- shape
    for field in ("id", "question", "choices", "answer", "answer_text", "ref", "spoken_answer"):
        if field not in q or q[field] in ("", None):
            errors.append(f"missing field: {field}")
    choices = q.get("choices") or []
    if len(choices) != 3:
        errors.append(f"needs exactly 3 choices, has {len(choices)}")
    if len({norm(c) for c in choices}) != len(choices):
        errors.append("choices repeat")
    if not isinstance(q.get("answer"), int) or not 0 <= q.get("answer", -1) < len(choices):
        errors.append("answer must be the index (0, 1 or 2) of the correct choice")
    if len(q.get("question", "")) > LIMITS["question"]:
        errors.append(f"question longer than {LIMITS['question']} characters (won't fit in 3 lines)")
    if not q.get("question", "").rstrip().endswith("?"):
        warnings.append("question does not end with '?'")
    for c in choices:
        if len(c) > LIMITS["choice"]:
            errors.append(f"choice {c!r} longer than {LIMITS['choice']} characters")
    if len(q.get("answer_text", "")) > LIMITS["answer_text"]:
        errors.append(f"answer_text longer than {LIMITS['answer_text']} characters")
    line = q.get("quote") or q.get("explain") or ""
    if len(line) > LIMITS["line"]:
        warnings.append(f"quote/explain longer than {LIMITS['line']} characters: trim to the key phrase")
    if len(q.get("spoken_answer", "").split()) > LIMITS["spoken_words"]:
        errors.append(f"spoken_answer longer than {LIMITS['spoken_words']} words (breaks the 90 s budget)")
    if not q.get("quote") and not q.get("explain"):
        warnings.append("no quote or explain line for the proof card")
    claims = " ".join([q.get("spoken_answer", ""), q.get("explain", ""), q.get("answer_text", "")])
    absolute = re.findall(r"\b(never|nowhere|only|no one|not once|always|doesn't say|does not say|never named)\b", claims, re.I)
    if absolute:
        warnings.append(f"absolute claim ({', '.join(sorted(set(a.lower() for a in absolute)))}): search the whole Bible "
                        "with bible.py --search before verifying (e.g. Matthew 12:40 does say 'whale')")
    # --- duplicates
    same = [o["id"] for o in all_q if o is not q and norm(o.get("question", "")) == norm(q.get("question", ""))]
    if same:
        errors.append(f"same question as {', '.join(same)}")
    ids = [o.get("id") for o in all_q]
    if ids.count(qid) > 1:
        errors.append("id is not unique")
    # --- scripture
    cited = ""
    try:
        verses = lookup(q.get("ref", ""))
        missing = [lab for lab, t in verses if t is None]
        if missing:
            errors.append(f"verse does not exist in the WEB: {', '.join(missing)}")
        if len(verses) > 12:
            warnings.append(f"reference spans {len(verses)} verses: cite the exact verse(s) that prove the answer")
        cited = " ".join(t for _, t in verses if t)
    except Exception as e:  # noqa: BLE001
        errors.append(f"reference does not parse: {e}")
    if q.get("quote") and cited:
        if norm(q["quote"]) not in norm(cited):
            hits, total = search(q["quote"], limit=3)
            hint = f" (found at {', '.join(h[0] for h in hits)})" if hits else " (not found anywhere in the WEB)"
            errors.append("quote is not word-for-word in the cited WEB verses" + hint)
    for term in q.get("proof_terms", []):
        if cited and norm(term) not in norm(cited):
            errors.append(f"proof term {term!r} is not in the cited verses")
    if not q.get("proof_terms") and not q.get("quote"):
        warnings.append("no quote or proof_terms: the script cannot tie the answer to the text")
    # --- the bank's focus (book, testament, event, person)
    if focus:
        fe, fw = focus_mod.check(q, cited, focus)
        errors += fe
        warnings += fw
    return {"pass": not errors, "errors": errors, "warnings": warnings,
            "verses": [{"ref": lab, "text": t} for lab, t in verses]}


def report(bank, path):
    lines = ["# Verification report", "",
             "Auto = format and text checks by verify_bank.py. Review = your reading of the verses.",
             "For each question: does the cited text really establish the marked answer, and rule out the others?",
             "Is anything translation-dependent, disputed between traditions, or a trick that is unfair?", ""]
    counts = {}
    for q in bank["questions"]:
        a = q.get("verify", {}).get("auto", {})
        st = q.get("status", "draft")
        counts[st] = counts.get(st, 0) + 1
        mark = "PASS" if a.get("pass") else "FAIL"
        lines.append(f"## {q.get('id')} · auto {mark} · status {st}")
        lines.append(f"**Q:** {q.get('question')}")
        ch = q.get("choices", [])
        lines.append("**Choices:** " + " / ".join(("**" + c + "** ✓") if i == q.get("answer") else c for i, c in enumerate(ch)))
        lines.append(f"**Answer card:** {q.get('answer_text')} · {q.get('quote') or q.get('explain') or ''} · {q.get('ref')}")
        lines.append(f"**Spoken:** {q.get('spoken_answer')}")
        for v in a.get("verses", []):
            lines.append(f"> {v['ref']}: {v['text'] or '!! NO SUCH VERSE'}")
        for e in a.get("errors", []):
            lines.append(f"- ❌ {e}")
        for w in a.get("warnings", []):
            lines.append(f"- ⚠️ {w}")
        if q.get("verify", {}).get("note"):
            lines.append(f"- 📝 {q['verify']['note']}")
        lines.append("")
    try:
        f = focus_mod.normalize(bank.get("focus"))
        fl = "general mix" if f["type"] == "general" else f"{f['type']}: {f['label']}"
    except ValueError as e:
        fl = f"invalid ({e})"
    lines.insert(1, f"Focus: {fl}. Every question should be about this; a quiz from this bank names it on the first frame.")
    lines.insert(1, "Status counts: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    open(path, "w", encoding="utf-8").write("\n".join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bank")
    ap.add_argument("--only", help="comma-separated ids to re-check")
    ap.add_argument("--mark", nargs="+", metavar=("STATUS", "ID"), help="STATUS id [id ...]: verified | rejected | needs_fix")
    ap.add_argument("--note", help="note stored with --mark")
    a = ap.parse_args()
    bank = json.load(open(a.bank, encoding="utf-8"))
    qs = bank["questions"]
    if a.mark:
        status, ids = a.mark[0], set(a.mark[1:])
        if status not in ("verified", "rejected", "needs_fix", "draft"):
            sys.exit("status must be verified, rejected, needs_fix or draft")
        refused = []
        for q in qs:
            if q["id"] in ids:
                auto = q.get("verify", {}).get("auto", {})
                if status == "verified" and not auto.get("pass"):
                    refused.append(q["id"])
                    ids.discard(q["id"])
                    continue
                q["status"] = status
                if a.note:
                    q.setdefault("verify", {})["note"] = a.note
                ids.discard(q["id"])
        if ids:
            print(f"unknown id(s), skipped: {', '.join(sorted(ids))}")
        if refused:
            print(f"not marked verified (automatic checks fail; fix and re-run first): {', '.join(refused)}")
    else:
        only = set(a.only.split(",")) if a.only else None
        try:
            focus = focus_mod.normalize(bank.get("focus"))
        except ValueError as e:
            sys.exit(f"bank focus: {e}")
        for q in qs:
            if only and q.get("id") not in only:
                continue
            res = check(q, qs, focus)
            q.setdefault("verify", {})["auto"] = res
            if not res["pass"]:
                q["status"] = "needs_fix"
            elif q.get("status") in (None, "", "needs_fix"):
                q["status"] = "draft"
    json.dump(bank, open(a.bank, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    rpt = os.path.splitext(a.bank)[0] + ".verify.md"
    report(bank, rpt)
    total = len(qs)
    fails = sum(1 for q in qs if not q.get("verify", {}).get("auto", {}).get("pass"))
    by = {}
    for q in qs:
        by[q.get("status", "draft")] = by.get(q.get("status", "draft"), 0) + 1
    print(f"{total} questions · auto-check failures: {fails} · status: " + ", ".join(f"{k} {v}" for k, v in sorted(by.items())))
    print(f"report: {rpt}")
    for q in qs:
        for e in q.get("verify", {}).get("auto", {}).get("errors", []):
            print(f"  ✗ {q['id']}: {e}")


if __name__ == "__main__":
    main()
