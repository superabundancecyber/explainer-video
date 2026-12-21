"""The focus (theme) of a question bank, shared by verify_bank.py and make_quiz.py.

A bank may carry a top-level "focus" object. Without one, the bank is a general mix.

  {"type": "general"}
  {"type": "book",      "value": "Genesis"}                      # or a list: ["1 Samuel", "2 Samuel"]
  {"type": "testament", "value": "new"}                          # "old" or "new"
  {"type": "event",     "value": "The Exodus", "passages": ["Exodus 1-15"]}
  {"type": "person",    "value": "David", "names": ["David"]}

Optional on every type: "label" (the theme chip on the first frame, at most about 26 characters)
and "spoken" (how the narrator names it: "Eight questions about {spoken} most people get wrong").
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bible import bible, book_name, norm, parse_ref  # noqa: E402

TYPES = ("general", "book", "testament", "event", "person")


def _as_list(v):
    return v if isinstance(v, list) else [v] if v else []


def normalize(focus):
    """Fill in defaults and validate. Returns a dict with type, label, spoken and the scope fields."""
    f = dict(focus or {"type": "general"})
    t = f.get("type", "general")
    if t not in TYPES:
        raise ValueError(f"focus type must be one of {', '.join(TYPES)}; got {t!r}")
    f["type"] = t
    if t == "general":
        f.setdefault("label", "")
        f.setdefault("spoken", "")
    elif t == "book":
        books = [book_name(b) for b in _as_list(f.get("value"))]
        if not books:
            raise ValueError("a book focus needs a value, e.g. \"Genesis\"")
        f["books"] = books
        name = " & ".join(books)
        f.setdefault("label", f"Book of {name}" if len(books) == 1 else name)
        f.setdefault("spoken", f"the book of {name}" if len(books) == 1 else name)
    elif t == "testament":
        v = str(f.get("value", "")).lower()
        v = {"ot": "old", "nt": "new", "old testament": "old", "new testament": "new"}.get(v, v)
        if v not in ("old", "new"):
            raise ValueError("a testament focus needs value \"old\" or \"new\"")
        f["value"] = v
        f.setdefault("label", f"{v.capitalize()} Testament")
        f.setdefault("spoken", f"the {v.capitalize()} Testament")
    elif t == "event":
        if not f.get("value"):
            raise ValueError("an event focus needs a value, e.g. \"The Exodus\"")
        f.setdefault("label", f["value"])
        f.setdefault("spoken", f["value"][0].lower() + f["value"][1:] if f["value"].startswith("The ") else f["value"])
    elif t == "person":
        if not f.get("value"):
            raise ValueError("a person focus needs a value, e.g. \"David\"")
        f["names"] = _as_list(f.get("names")) or [f["value"]]
        f.setdefault("label", f"Life of {f['value']}")
        f.setdefault("spoken", f["value"])
    return f


def testament_of(book):
    return "new" if bible()["books"].index(book) >= 39 else "old"


def _event_scope(f):
    if "_scope" not in f:
        f["_scope"] = {v for p in _as_list(f.get("passages")) for v in parse_ref(p)}
    return f["_scope"]


def check(q, verses_text, f):
    """Return (errors, warnings) for one question against the bank's focus. verses_text: cited verse text."""
    errors, warnings = [], []
    t = f["type"]
    if t == "general":
        return errors, warnings
    try:
        cited = parse_ref(q.get("ref", ""))
    except Exception:  # noqa: BLE001  (the reference error is reported elsewhere)
        return errors, warnings
    books = {b for b, _, _ in cited}
    if t == "book":
        out = sorted(books - set(f["books"]))
        if out:
            errors.append(f"outside the focus ({f['label']}): cites {', '.join(out)}")
    elif t == "testament":
        out = sorted(b for b in books if testament_of(b) != f["value"])
        if out:
            errors.append(f"outside the focus ({f['label']}): cites {', '.join(out)}")
    elif t == "event":
        scope = _event_scope(f)
        if scope and not any(v in scope for v in cited):
            warnings.append(f"cites no verse inside the event passages ({', '.join(_as_list(f.get('passages')))}): "
                            "fine for a parallel account, otherwise replace it")
        elif not scope:
            warnings.append("event focus has no \"passages\": add the chapters it covers so questions can be checked")
    elif t == "person":
        answer = q["choices"][q["answer"]] if isinstance(q.get("answer"), int) and q.get("choices") else ""
        hay = norm(" ".join([q.get("question", ""), answer, q.get("answer_text", ""), q.get("quote", ""),
                             q.get("explain", ""), verses_text]))
        if not any(norm(n) in hay for n in f["names"]):
            warnings.append(f"{' / '.join(f['names'])} is not named in the question, answer or cited verses: "
                            "make sure it is really about this person")
    return errors, warnings


def matches(q, f):
    """True if a question fits a focus (used to filter a mixed bank when picking)."""
    errs, warns = check(q, " ".join(v.get("text") or "" for v in q.get("verify", {}).get("auto", {}).get("verses", [])), f)
    return not errs and not warns
