"""TEM word layer: the owner's Claude Sheet "Felixa Black Flags" (tabs Black flags, Red flags, Not flagged; claude.ai/artifact/PSEFS716881TUgJurKN8qX) read as word cues. Design: docs/TEM_LEVELS_V3.md, section "Update".

THE WORDS ARE NEVER IN THIS REPO. They live in three CSV files made by the owner (File > Download > CSV of each tab) in the lexicon folder: `black_flags.csv`, `red_flags.csv`, `not_flagged.csv`, columns Term, Category, Note/Why, Source, Match type (Exact or Wildcard).
The folder: env PTB_LEXICON_DIR, else <data dir>/lexicon (data dir: env PTB_DATA_DIR, else the `data` folder of the app). With no folder or no files this layer finds nothing and everything else is identical.
LICENCES OF THE SOURCE LISTS (Surge AI, dsojevic, LDNOOBW) ARE NOT CHECKED: do not ship the files with the app before that is done.

What it reads: whole words and phrases (case-insensitive; a wildcard term `x*` is a prefix), outside quotation marks, in a message nobody else holds (the caller skips messages High Risk holds). The "Not flagged" tab is a guard: those words never match.
Category to TEM stage (CATEGORY_STAGE): 2 mild, 3 Toxic, 4 Very toxic, 5 High Risk (shown by TEM as its own field), None = no stage by itself (context only). Two categories need a second sign in the same message (SECOND_SIGN): extremist references, and identity terms
(an identity word alone describes who someone is; only with another cue from the lists does it count). Sexual / adult content counts only when said to a person (you / your / u).
Names only: the match carries the CATEGORY name, never the word. Held, unvalidated, never an alert, no model."""
from __future__ import annotations

import csv, os, re
from pathlib import Path
from typing import Mapping, Sequence

VERSION = "0.1.0-held-unvalidated"
FILES = (("black_flags.csv", "black"), ("red_flags.csv", "red"), ("not_flagged.csv", "guard"))
CATEGORY_STAGE = {
    "Mild profanity / hostility": 2, "Adult site / spam": 2,
    "Sexual / adult content": 3, "Sexual / strong profanity": 3,
    "Racial / ethnic slur": 4, "Religious offense": 4, "Hate group / extremist reference": 4, "Identity term": 4,
    "Ableist slur": 4, "Homophobic / transphobic slur": 4,
    "Sexual violence / child safety / threat": 5,
    "Anatomy / sexual health": None, "Drugs / alcohol": None, "Bodily / gross-out": None,
}
DEFAULT_STAGE = {"black": 4, "red": None}          # a category not in the table: the Black tab is very toxic, the Red tab gives no stage by itself
NEEDS_YOU = {"Sexual / adult content"}
SECOND_SIGN = {"Hate group / extremist reference", "Identity term"}
_YOU = re.compile(r"\b(?:you|your|you're|u)\b", re.I)
_QUOTED = re.compile(r"\"[^\"]{1,400}\"|“[^”]{1,400}”|‘[^’]{1,400}’|(?m:^>.*$)")
_WORD = re.compile(r"[a-z0-9@$*+'\-]+", re.I)


def folder() -> Path:
    env = (os.environ.get("PTB_LEXICON_DIR") or "").strip()
    if env: return Path(env)
    data = (os.environ.get("PTB_DATA_DIR") or "").strip()
    return (Path(data) if data else Path(__file__).resolve().parents[3] / "data") / "lexicon"


_CACHE: dict = {}


def _read_csv(p: Path):
    with p.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.reader(f):
            if len(row) >= 2 and row[0].strip() and row[0].strip().lower() != "term":
                yield row[0].strip().lower(), row[1].strip(), (row[4].strip().lower() if len(row) > 4 else "exact")


def load(d: Path | None = None) -> dict | None:
    """The lists, or None if the folder or its files are not there. Cached by folder and file times."""
    d = d or folder()
    try:
        stamp = tuple((n, (d / n).stat().st_mtime_ns) for n, _ in FILES if (d / n).is_file())
    except OSError:
        return None
    if not stamp: return None
    if _CACHE.get("key") == (str(d), stamp): return _CACHE["lex"]
    exact: dict[tuple, str] = {}; prefix: list[tuple[str, str]] = []; guard: set[tuple] = set(); gprefix: list[str] = []
    for name, tab in FILES:
        p = d / name
        if not p.is_file(): continue
        for term, cat, mt in _read_csv(p):
            words = tuple(_WORD.findall(term.rstrip("*")))
            if not words: continue
            wild = term.endswith("*") or mt == "wildcard"
            if tab == "guard":
                (gprefix.append(" ".join(words)) if wild else guard.add(words))
            elif wild: prefix.append((" ".join(words), f"{tab}|{cat}"))
            else: exact.setdefault(words, f"{tab}|{cat}")
    lex = {"exact": exact, "prefix": prefix, "guard": guard, "gprefix": gprefix, "maxlen": max([len(k) for k in exact] + [1]), "count": len(exact) + len(prefix)}
    _CACHE.update(key=(str(d), stamp), lex=lex)
    return lex


def _cats(text: str, lex: dict) -> list[tuple[str, str]]:
    """The (tab, category) of each list hit in the text outside quotation marks. Hits that are only guard words are left out."""
    text = _QUOTED.sub(" ", text or "")
    toks = [t.lower().strip("'-") for t in _WORD.findall(text)]
    hits: list[tuple[str, str]] = []; n = len(toks); i = 0
    while i < n:
        got = None
        for k in range(min(lex["maxlen"], n - i), 0, -1):
            g = tuple(toks[i:i + k])
            if g in lex["exact"]:
                got = (k, lex["exact"][g]); break
        if got is None:
            for pre, tc in lex["prefix"]:          # a wildcard term: its last word is a start (x* matches x, xy, xyz); the words before it must match exactly
                pw = pre.split(); k = len(pw)
                if toks[i:i + k - 1] == pw[:-1] and i + k <= n and toks[i + k - 1].startswith(pw[-1]): got = (k, tc); break
        if got:
            k, tc = got
            span = tuple(toks[i:i + k])
            if span in lex["guard"] or any(" ".join(span).startswith(g) for g in lex["gprefix"]): i += k; continue
            tab, _, cat = tc.partition("|"); hits.append((tab, cat)); i += k
        else:
            i += 1
    return hits


def stage_of(tab: str, cat: str) -> int | None:
    return CATEGORY_STAGE[cat] if cat in CATEGORY_STAGE else DEFAULT_STAGE.get(tab)


def matches(rows: Sequence[Mapping], lex: dict | None = None) -> list[dict]:
    """rows: [{"n", "text", "skip"}] as for toxic_words. One match for each message and category that gives a stage, names only. A failure never stops a run."""
    lex = lex if lex is not None else load()
    if not lex: return []
    out: list[dict] = []
    for r in rows:
        if r.get("skip"): continue
        try:
            hits = _cats(str(r.get("text") or ""), lex)
            if not hits: continue
            cats = {c for _, c in hits}
            for tab, cat in sorted(set(hits)):
                st = stage_of(tab, cat)
                if st is None: continue
                if cat in NEEDS_YOU and not _YOU.search(str(r.get("text") or "")): continue
                if cat in SECOND_SIGN and not any(c != cat and (stage_of(t, c) or 0) >= 2 for t, c in hits): continue          # one extremist or identity word alone is not read
                out.append({"group": "toxic", "source": "words", "id": f"W{len(out) + 1:03d}", "detector": "LEXICON", "name": cat, "stage": st, "hr": st == 5, "valence": "toxic", "held": True, "messages": [int(r["n"])],
                            "confidence": "unassessed", "validated": False, "note": f"A word cue from the owner's list (category {cat}, version {VERSION}, unvalidated), in this one message. Names only; for a person to check, never a conclusion about anyone."})
        except Exception:
            continue
    return out
