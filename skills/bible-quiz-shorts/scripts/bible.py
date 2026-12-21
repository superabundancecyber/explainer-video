#!/usr/bin/env python3
"""Look up and search the World English Bible (WEB, public domain) bundled with this skill.

Works offline: the text lives in ../assets/web-bible.json.gz.

  python3 bible.py "Jonah 1:17"                 # print a verse
  python3 bible.py "Joshua 6:3-4, 15"           # ranges and lists
  python3 bible.py "1 Sam 17:4-7"               # common abbreviations
  python3 bible.py --search "great fish"        # every verse containing a phrase
  python3 bible.py --search "fish" --book Jonah # limit a search to one book
  python3 bible.py --count "Joshua 6"           # how many verses in a chapter
  python3 bible.py --chapters Ruth              # a book's chapters and verse counts

Import it from other scripts: from bible import lookup, search, parse_ref
"""
import argparse
import gzip
import json
import os
import re
import sys
from functools import lru_cache

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "web-bible.json.gz")

ALIASES = {
    "gen": "Genesis", "ge": "Genesis", "gn": "Genesis", "ex": "Exodus", "exo": "Exodus", "exod": "Exodus",
    "lev": "Leviticus", "lv": "Leviticus", "num": "Numbers", "nm": "Numbers", "deut": "Deuteronomy", "dt": "Deuteronomy",
    "josh": "Joshua", "jos": "Joshua", "judg": "Judges", "jdg": "Judges", "jg": "Judges", "ru": "Ruth", "rth": "Ruth",
    "1sam": "1 Samuel", "1sa": "1 Samuel", "2sam": "2 Samuel", "2sa": "2 Samuel", "1kgs": "1 Kings", "1ki": "1 Kings",
    "2kgs": "2 Kings", "2ki": "2 Kings", "1chr": "1 Chronicles", "1ch": "1 Chronicles", "2chr": "2 Chronicles",
    "2ch": "2 Chronicles", "ezr": "Ezra", "neh": "Nehemiah", "est": "Esther", "esth": "Esther", "jb": "Job",
    "ps": "Psalms", "psa": "Psalms", "psalm": "Psalms", "pss": "Psalms", "prov": "Proverbs", "pr": "Proverbs",
    "prv": "Proverbs", "eccl": "Ecclesiastes", "ecc": "Ecclesiastes", "qoh": "Ecclesiastes", "song": "Song of Solomon",
    "sos": "Song of Solomon", "songofsongs": "Song of Solomon", "canticles": "Song of Solomon", "isa": "Isaiah",
    "jer": "Jeremiah", "lam": "Lamentations", "ezek": "Ezekiel", "eze": "Ezekiel", "dan": "Daniel", "dn": "Daniel",
    "hos": "Hosea", "jl": "Joel", "am": "Amos", "obad": "Obadiah", "ob": "Obadiah", "jon": "Jonah", "jnh": "Jonah",
    "mic": "Micah", "nah": "Nahum", "hab": "Habakkuk", "zeph": "Zephaniah", "zep": "Zephaniah", "hag": "Haggai",
    "zech": "Zechariah", "zec": "Zechariah", "mal": "Malachi", "matt": "Matthew", "mt": "Matthew", "mk": "Mark",
    "mrk": "Mark", "lk": "Luke", "luk": "Luke", "jn": "John", "jhn": "John", "ac": "Acts", "rom": "Romans",
    "ro": "Romans", "1cor": "1 Corinthians", "1co": "1 Corinthians", "2cor": "2 Corinthians", "2co": "2 Corinthians",
    "gal": "Galatians", "eph": "Ephesians", "phil": "Philippians", "php": "Philippians", "col": "Colossians",
    "1thess": "1 Thessalonians", "1th": "1 Thessalonians", "2thess": "2 Thessalonians", "2th": "2 Thessalonians",
    "1tim": "1 Timothy", "1ti": "1 Timothy", "2tim": "2 Timothy", "2ti": "2 Timothy", "tit": "Titus",
    "phlm": "Philemon", "phm": "Philemon", "heb": "Hebrews", "jas": "James", "jm": "James", "1pet": "1 Peter",
    "1pe": "1 Peter", "2pet": "2 Peter", "2pe": "2 Peter", "1jn": "1 John", "1jo": "1 John", "2jn": "2 John",
    "3jn": "3 John", "jud": "Jude", "rev": "Revelation", "re": "Revelation", "revelations": "Revelation",
    "first samuel": "1 Samuel", "second samuel": "2 Samuel", "first kings": "1 Kings", "second kings": "2 Kings",
}


@lru_cache(maxsize=1)
def bible():
    with gzip.open(DATA, "rt", encoding="utf-8") as f:
        return json.load(f)


def book_name(raw):
    """Resolve 'Jon', '1 sam', 'Psalm', 'Song of Songs' to a canonical WEB book name."""
    key = re.sub(r"[\s.]+", "", raw.lower())
    roman = {"i": "1", "ii": "2", "iii": "3"}
    m = re.match(r"^(iii|ii|i)(?=[a-z])", key)
    if m:
        key = roman[m.group(1)] + key[len(m.group(1)):]
    for b in bible()["books"]:
        if re.sub(r"\s+", "", b.lower()) == key:
            return b
    if key in ALIASES:
        return ALIASES[key]
    spaced = raw.lower().strip()
    if spaced in ALIASES:
        return ALIASES[spaced]
    starts = [b for b in bible()["books"] if re.sub(r"\s+", "", b.lower()).startswith(key)]
    if len(starts) == 1:
        return starts[0]
    raise ValueError(f"Unknown book: {raw!r}")


def parse_ref(ref):
    """'Joshua 6:3-4, 15' -> [('Joshua', 6, 3), ('Joshua', 6, 4), ('Joshua', 6, 15)].
    Also accepts 'Genesis 7' (whole chapter), '1 Kings 18:20-19:2', and ';' between references."""
    out = []
    for part in re.split(r";", ref):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^\s*((?:[1-3]|i{1,3})?\s*[A-Za-z][A-Za-z .]*?)\s+(\d.*)$", part, re.I)
        if not m:
            raise ValueError(f"Cannot parse reference: {part!r}")
        book = book_name(m.group(1))
        rest = m.group(2).replace("–", "-").replace("—", "-").replace(" ", "")
        chap = None
        for piece in rest.split(","):
            if not piece:
                continue
            if ":" in piece:
                left, right = piece.split("-", 1) if "-" in piece else (piece, None)
                c, v = left.split(":")
                chap = int(c)
                v1 = int(v)
                if right is None:
                    out.append((book, chap, v1))
                elif ":" in right:  # cross-chapter range
                    c2, v2 = (int(x) for x in right.split(":"))
                    for cc in range(chap, c2 + 1):
                        verses = sorted(int(x) for x in bible()["text"][book].get(str(cc), {}))
                        for vv in verses:
                            if (cc > chap or vv >= v1) and (cc < c2 or vv <= int(v2)):
                                out.append((book, cc, vv))
                    chap = c2
                else:
                    out.extend((book, chap, vv) for vv in range(v1, int(right) + 1))
            elif chap is not None:  # bare verse numbers after a chapter: "15" or "3-4"
                a, b = (piece.split("-") + [None])[:2]
                out.extend((book, chap, vv) for vv in range(int(a), int(b or a) + 1))
            else:  # whole chapter(s)
                a, b = (piece.split("-") + [None])[:2]
                for cc in range(int(a), int(b or a) + 1):
                    verses = sorted(int(x) for x in bible()["text"][book].get(str(cc), {}))
                    out.extend((book, cc, vv) for vv in verses)
    return out


def lookup(ref):
    """Return [(label, text_or_None)] for every verse a reference names. None means the verse does not exist."""
    res = []
    for book, c, v in parse_ref(ref):
        res.append((f"{book} {c}:{v}", bible()["text"][book].get(str(c), {}).get(str(v))))
    return res


def norm(s):
    s = s.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"[^a-z0-9' ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def search(phrase, book=None, limit=50):
    """Every verse whose text contains the phrase (case and punctuation ignored)."""
    p = norm(phrase)
    books = [book_name(book)] if book else bible()["books"]
    hits = []
    for b in books:
        for c, vs in bible()["text"][b].items():
            for v, t in vs.items():
                if p in norm(t):
                    hits.append((f"{b} {c}:{v}", t))
    hits.sort(key=lambda h: (bible()["books"].index(h[0].rsplit(" ", 1)[0]), [int(x) for x in h[0].rsplit(" ", 1)[1].split(":")]))
    return hits[:limit], len(hits)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref", nargs="?", help='Reference, e.g. "Jonah 1:17" or "Joshua 6:3-4, 15"')
    ap.add_argument("--search", help="Find verses containing this phrase")
    ap.add_argument("--book", help="Limit --search to one book")
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--count", help='Count verses in a chapter, e.g. "Joshua 6"')
    ap.add_argument("--chapters", help='List a book\'s chapters with their verse counts, e.g. "Ruth"')
    a = ap.parse_args()
    if a.search:
        hits, total = search(a.search, a.book, a.limit)
        for label, t in hits:
            print(f"{label}  {t}")
        print(f"-- {total} verse(s) contain {a.search!r}" + (f" (showing {len(hits)})" if total > len(hits) else ""))
    elif a.count:
        print(len(lookup(a.count)))
    elif a.chapters:
        b = book_name(a.chapters)
        ch = bible()["text"][b]
        print(f"{b}: {len(ch)} chapters, {sum(len(v) for v in ch.values())} verses")
        print("  " + "  ".join(f"{c}:{len(ch[c])}" for c in sorted(ch, key=int)))
    elif a.ref:
        bad = False
        for label, t in lookup(a.ref):
            print(f"{label}  {t if t is not None else '!! NO SUCH VERSE'}")
            bad |= t is None
        sys.exit(1 if bad else 0)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
