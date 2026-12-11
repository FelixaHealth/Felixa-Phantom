"""Names inside message text: replace them with stable pseudonyms (P1, P2 ..., or labels such as MCC-1 for roles). Pseudonymisation, not anonymisation.

Standard library only. The dashboard (owner-dashboard/namepseudo.py) keeps a byte-for-byte copy of this file, because it is built without the engine; a test fails when the two differ.

What it replaces, inside the text of a message:
  a. the names of the people who write: the sender label as a whole, and each part of it that has 3 letters or more ("Anna Berg": "Anna Berg", "Anna", "Berg"; also "anna.berg" and "anna_berg");
  b. a roster the owner keeps in a local file (never committed): extra names, nicknames, call signs and role names, each mapped to a label.
Roster file (JSON), one label with the names that belong to it:
    {"P7": ["Anna Berg", "Annie"], "MCC-1": ["Houston", "Flight Director"], "_note": "keys that start with _ are ignored"}
  A label like P7 is a person: the names are expanded like a sender label (each part of 3 letters or more). Any other label (MCC-1, CREW-2) is a role or call sign: the names are matched exactly as written.
  The roster file is named by the environment variable HERMIT_NAME_ROSTER (or passed as `path`). A sender whose name is in the roster gets the roster label also as the speaker label, so the same person has the same label in every chat and every run.
Matching: case-insensitive, whole words, diacritics folded (Zoe = Zoë), a possessive or a plural s after the name (Anna's, Annas) is covered, punctuation around the name does not matter, @mentions and quoted replies are text like any other.
  A name part inside another word never matches (Anna in Hannah).
Common words: a name part that is also an everyday English word (will, mark, grace, rose, may, bill ...: STOPLIST) is NOT replaced when it is only a part of a sender label. It is replaced when it is the whole sender label or when it is written in the roster.
  A roster entry is the safe way to force it. Such a word is then replaced everywhere, also when it is meant as an ordinary word ("mark my words").
Limits, plainly: names the rules and the roster do not know stay; so do misspellings, nicknames that are not in the roster, names in other scripts, and indirect identification (a role, an event, a unique fact). Use residual_counts to see what is left."""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from collections import Counter
from typing import Any, Iterable, Mapping, Sequence

ROSTER_ENV = "HERMIT_NAME_ROSTER"
NO_SENDER = "(no name)"                                  # a message with no sender still gets a label, as before
AMBIGUOUS = "[name]"                                     # a name that belongs to two different people
MIN_PART = 3                                             # a part of a sender label needs this many letters
_PERSON_LABEL = re.compile(r"P\d+")
_LABEL_OK = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,11}")
_PIECES = re.compile(r"[^\W\d_]+", re.U)
_SPLIT = re.compile(r"[\s._\-]+")
_BRACKETS = re.compile(r"\([^)]*\)|\[[^\]]*\]")

# English words that are also first names. A part of a sender label with one of these is left alone (see the module text).
STOPLIST = frozenset("""will mark grace rose may bill art hope rich joy faith june april august dawn summer autumn winter ray jack pat page major sunny bob dean drew earl frank guy
miles nick penny rob rod sandy sky violet ivy ruby pearl lily robin sage chase chance patience""".split())
# words that are never a name, even as a whole sender label (an export may call the person who made it "You")
NEVER = frozenset("""you your yours me my mine myself i we us our they them their he him his she her it its the a an and or not no yes all any everyone everybody anyone nobody someone
group admin team user unknown system bot mr mrs ms miss dr sir madam boss email phone link address number handle name von van der den de la le du des del dos das bin ibn jr sr""".split())

_SPECIAL = {"ø": "o", "đ": "d", "ł": "l", "ð": "d", "æ": "ae", "œ": "oe", "þ": "th", "ı": "i"}
_FOLD_CACHE: dict[str, str] = {}


def _fold_char(c: str) -> str:
    f = _FOLD_CACHE.get(c)
    if f is None:
        d = "".join(x for x in unicodedata.normalize("NFKD", c) if not unicodedata.combining(x))
        f = "".join(_SPECIAL.get(x, x) for x in d.casefold())
        if len(_FOLD_CACHE) < 50000: _FOLD_CACHE[c] = f
    return f


def fold(s: str) -> str:
    """Lower case, diacritics removed (José = jose, Zoë = zoe)."""
    return s.lower() if s.isascii() else "".join(_fold_char(c) for c in s)


def _fold_map(text: str) -> tuple[str, list[int] | None, list[int] | None]:
    """(folded text, start of each folded character in the original, end of each). None, None for plain ASCII (the positions are the same)."""
    if text.isascii(): return text.lower(), None, None
    out: list[str] = []; starts: list[int] = []; ends: list[int] = []
    for i, c in enumerate(text):
        f = _fold_char(c)
        if not f:                                                   # a combining mark: it belongs to the character before
            if ends: ends[-1] = i + 1
            continue
        for x in f:
            out.append(x); starts.append(i); ends.append(i + 1)
    return "".join(out), starts, ends


def _clean_label(label: Any) -> str | None:
    return label if isinstance(label, str) and _LABEL_OK.fullmatch(label) else None


# ---- the roster ------------------------------------------------------------------------------------------------------------------------------------------------------------------

def load_roster(path: str | None = None) -> dict[str, list[str]]:
    """The roster: {label: [names]}. `path`, else the file named by HERMIT_NAME_ROSTER, else {}. A path that is named but cannot be read is an error (never silently no roster)."""
    p = path or os.environ.get(ROSTER_ENV) or ""
    if not p: return {}
    try:
        with open(p, encoding="utf-8") as f: raw = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f"The name roster could not be read ({type(e).__name__}). Check the file named by {ROSTER_ENV}.") from None
    return clean_roster(raw)


def clean_roster(raw: Any) -> dict[str, list[str]]:
    if not isinstance(raw, Mapping): raise ValueError("The name roster must be a JSON object: {\"P7\": [\"Anna Berg\", \"Annie\"], \"MCC-1\": [\"Houston\"]}.")
    out: dict[str, list[str]] = {}
    for label, names in raw.items():
        if isinstance(label, str) and label.startswith("_"): continue
        if _clean_label(label) is None: raise ValueError("A roster label is a letter followed by up to 11 letters, digits or hyphens (P7, MCC-1).")
        if isinstance(names, str): names = [names]
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names): raise ValueError(f"The names of {label} must be a list of text.")
        good = [" ".join(n.split()) for n in names if 2 <= len(n.strip()) <= 60]
        if good: out.setdefault(label, []).extend(good)
    return out


# ---- names of a sender label ----------------------------------------------------------------------------------------------------------------------------------------------------

def sender_names(sender: str) -> tuple[list[str], list[str], str | None]:
    """(phrases, parts, whole). Phrases: the full name as words ("anna berg"). Parts: each word of 3 letters or more that is not on STOPLIST or NEVER. Whole: the label as one word when
    it is a single word (replaced even when it is on STOPLIST). All folded."""
    if not isinstance(sender, str): return [], [], None
    s = _BRACKETS.sub(" ", sender)
    if "@" in s: s = s.split("@", 1)[0]
    pieces = [fold(x) for x in _PIECES.findall(s)]
    if not pieces: return [], [], None
    phrases = [" ".join(pieces)] if len(pieces) > 1 and len("".join(pieces)) >= MIN_PART else []
    parts = [x for x in dict.fromkeys(pieces) if len(x) >= MIN_PART and x not in STOPLIST and x not in NEVER]
    whole = pieces[0] if len(pieces) == 1 and len(pieces[0]) >= MIN_PART and pieces[0] not in NEVER else None
    return phrases, parts, whole


def _norm_sender(s: Any) -> str: return " ".join(s.split()) if isinstance(s, str) else ""


def _roster_table(roster: Mapping[str, Sequence[str]]) -> dict[str, tuple[int, str]]:
    """folded phrase -> (priority, label). Priority 2: written in the roster. Priority 1: a part of a person's roster name (label P<n>)."""
    table: dict[str, tuple[int, str]] = {}

    def put(k: str, prio: int, label: str) -> None:
        old = table.get(k)
        if old is None or old[0] < prio: table[k] = (prio, label)
        elif old[0] == prio and old[1] != label: table[k] = (prio, AMBIGUOUS)

    for label, names in roster.items():
        person = bool(_PERSON_LABEL.fullmatch(label))
        for n in names:
            words = [fold(w) for w in re.findall(r"[^\s._\-]+", n)]
            if not words: continue
            put(" ".join(words), 2, label)
            if person:
                for p in _PIECES.findall(fold(n)):
                    if len(p) >= MIN_PART and p not in STOPLIST and p not in NEVER: put(p, 1, label)
    return table


def assign_labels(senders: Iterable[str], roster: Mapping[str, Sequence[str]] | None = None) -> dict[str, str]:
    """sender -> speaker label. A sender who is in the roster gets the roster label (the same in every chat). Others get P1, P2 ... in the order they first write, skipping the numbers the roster uses.
    A sender that already is a label (P3, MCC-1) keeps it, so running this again on masked data changes nothing."""
    roster = roster or {}
    table = _roster_table(roster)
    keys = list(dict.fromkeys(k for k in (_norm_sender(s) for s in senders) if k))
    out: dict[str, str] = {}
    for k in keys:
        if _PERSON_LABEL.fullmatch(k) or k in roster: out[k] = k
    used = set(out.values()) | set(roster)
    n = 0
    for k in keys:
        if k in out: continue
        phrases, parts, _ = sender_names(k)
        hit = next((table[p][1] for p in phrases + [fold(" ".join(_PIECES.findall(k)))] if p in table and table[p][1] != AMBIGUOUS), None)
        if hit is None: hit = next((table[p][1] for p in parts if p in table and table[p][1] != AMBIGUOUS), None)
        if hit is None:
            n += 1
            while f"P{n}" in used: n += 1
            hit = f"P{n}"
        out[k] = hit; used.add(hit)
    return out


# ---- the replacer ----------------------------------------------------------------------------------------------------------------------------------------------------------------

class NameReplacer:
    """Replaces the names of a table {folded phrase: label} inside any text. Build it with `build`."""

    def __init__(self, table: Mapping[str, str]):
        self.table = dict(table)
        self._rx = None
        if self.table:
            alts = []
            for k in sorted(self.table, key=len, reverse=True):
                pieces = [re.escape(x) for x in _SPLIT.split(k) if x]
                if pieces: alts.append(r"[\s._\-]+".join(pieces))
            if alts:
                self._rx = re.compile(r"(?<![^\W_])(?P<name>" + "|".join(alts) + r")(?P<sfx>['’]s?|s)?(?![^\W_])")

    def __bool__(self) -> bool: return self._rx is not None

    def replace_count(self, text: str) -> tuple[str, int]:
        """(the text with the names replaced, how many were replaced)."""
        if self._rx is None or not isinstance(text, str) or not text: return text, 0
        folded, starts, ends = _fold_map(text)
        o_start = (lambda i: i) if starts is None else (lambda i: starts[i])
        o_end = (lambda i: i) if ends is None else (lambda i: ends[i - 1])         # `i` is the end of a span in the folded text
        out: list[str] = []; last = n = 0
        for m in self._rx.finditer(folded):
            name = m.group("name"); sfx = m.group("sfx") or ""
            if sfx == "s" and len(name) < 4: continue                              # "Tims" is not Tim's; only a longer name takes a bare s (German "Annas")
            label = self.table.get(_SPLIT.sub(" ", name))
            if label is None: continue
            a, b = m.span("name")
            out.append(text[last:o_start(a)]); out.append(label)
            last = o_end(b)
            if sfx[:1] in ("'", "\u2019"):                                          # Anna's -> P1's
                out.append(text[last:o_end(m.end("sfx"))]); last = o_end(m.end("sfx"))
            elif sfx: last = o_end(m.end("sfx"))                                    # Annas -> P1
            n += 1
        if not n: return text, 0
        out.append(text[last:])
        return "".join(out), n

    def replace(self, text: str) -> str:
        return self.replace_count(text)[0]

    __call__ = replace


def build(senders: Iterable[str] = (), roster: Mapping[str, Sequence[str]] | None = None, labels: Mapping[str, str] | None = None) -> NameReplacer:
    """The replacer for one chat (or for the whole dataset when `senders` is empty and only the roster is used).
    `labels` is sender -> speaker label as assign_labels gave it (pass it so that the text and the speaker labels agree); it is made here when not given."""
    roster = roster or {}
    keys = list(dict.fromkeys(k for k in (_norm_sender(s) for s in senders) if k))
    labels = dict(labels) if labels is not None else assign_labels(keys, roster)
    table: dict[str, tuple[int, str]] = dict(_roster_table(roster))
    explicit = {k for k, (p, _) in table.items() if p == 2}

    def put(k: str, label: str) -> None:
        if k in explicit: return                                                    # what the owner wrote in the roster wins
        old = table.get(k)
        if old is None: table[k] = (1, label)
        elif old[1] != label: table[k] = (1, AMBIGUOUS)

    for s in keys:
        label = labels.get(s)
        if not label or label == s: continue                                         # a sender that already is a label (P3, MCC-1) has no name in it
        phrases, parts, whole = sender_names(s)
        for p in phrases: put(p, label)
        for p in parts: put(p, label)
        if whole: put(whole, label)
    return NameReplacer({k: v[1] for k, v in table.items()})


def mask_messages(messages: Sequence[Mapping], roster: Mapping[str, Sequence[str]] | None = None, key_who: str = "who", key_text: str = "text") -> tuple[list[dict], dict]:
    """Copies of the messages with the speaker as a label and the names inside the text replaced. Returns (messages, {"replacements": n, "labels": {sender: label}}). The input is not changed."""
    who = lambda m: _norm_sender(str(m.get(key_who, ""))) or NO_SENDER
    senders = [who(m) for m in messages if isinstance(m, Mapping)]
    labels = assign_labels(senders, roster)
    rep = build(senders, roster, labels)
    out: list[dict] = []; total = 0
    for m in messages:
        d = dict(m)
        d[key_who] = labels[who(m)]
        t, c = rep.replace_count(m.get(key_text)) if isinstance(m.get(key_text), str) else (m.get(key_text), 0)
        d[key_text] = t; total += c
        out.append(d)
    return out, {"replacements": total, "labels": labels}


# ---- the leak check: counts only --------------------------------------------------------------------------------------------------------------------------------------------------

ENGLISH = frozenset("""the and for are but not you all any can had her was one our out day get has him his how its let may new now old see two way who boy did man she too use
that this with have from they will been said each which their time about would there could other into more some than them these then what when your just like know make over such take only come
good very much also back after work first well even want here need think still every does right going where those never while being both again before under same another because between people thing
things something nothing everything anyone someone everyone really maybe please thanks thank sorry okay yes yeah hello hey hi bye morning evening night today tomorrow yesterday sure fine great nice
monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december god english german french spanish italian
mr mrs ms miss dr ok lol omg btw fyi asap pm am tv uk us eu usa mom dad mum yes no stop wait look listen sir team group chat message messages call meeting update report status task done ready
im ive ill id dont didnt doesnt cant wont wouldnt couldnt shouldnt isnt arent wasnt werent hasnt havent hadnt thats theres heres whats lets youre theyre weve theyve youve youll well""".split())
_PLACEHOLDER = re.compile(r"(?:P\d+|[A-Z]{2,8}-\d+|\[name\])$")
_TOKEN = re.compile(r"[^\W\d_][\w'’\-]*", re.U)
_OPENERS = "\"'“‘([{«>*-•"
_ENDERS = ".!?…:"


def _initial(text: str, start: int) -> bool:
    """True when the word at `start` begins a sentence or a line."""
    j = start
    while True:
        k = j
        while k > 0 and text[k - 1] in " \t": k -= 1
        if k == 0 or text[k - 1] in "\r\n": return True
        c = text[k - 1]
        if c in _ENDERS: return True
        if c in _OPENERS and k - 1 < j: j = k - 1; continue
        return False


def residual_counts(texts: Iterable[str], known: Iterable[str] = ()) -> Counter:
    """Capitalised words that are not at the start of a sentence, not on the English list, not already a label and not in `known`. Returns {folded word: how many times}. Counts only: the text is not kept."""
    skip = {fold(k) for k in known}
    c: Counter = Counter()
    for t in texts:
        if not isinstance(t, str): continue
        for m in _TOKEN.finditer(t):
            w = m.group(0)
            if not w[0].isupper() or _PLACEHOLDER.match(w): continue
            core = re.sub(r"['’]s?$", "", w).strip("-'’")
            f = fold(core)
            if len(f) < 3 or f.replace("'", "").replace("\u2019", "") in ENGLISH or f in skip: continue
            if _initial(t, m.start()): continue
            c[f] += 1
    return c


BANDS = (("1", 1, 1), ("2", 2, 2), ("3-5", 3, 5), ("6-10", 6, 10), ("11+", 11, 10 ** 9))


def band_counts(c: Counter) -> dict[str, int]:
    """How many different candidate words fall in each frequency band. Numbers only."""
    return {name: sum(1 for v in c.values() if lo <= v <= hi) for name, lo, hi in BANDS}


def summary(replacements: int, c: Counter) -> dict:
    """The line after an ingest: counts only."""
    return {"names_replaced": int(replacements), "names_candidates": len(c), "names_candidate_mentions": int(sum(c.values())), "names_bands": band_counts(c)}


def check_messages(messages: Sequence[Mapping], roster: Mapping[str, Sequence[str]] | None = None) -> tuple[dict, Counter]:
    """The leak check of one chat: replace first, then count what is left. Returns (summary, candidate counter)."""
    masked, rep = mask_messages(messages, roster)
    c = residual_counts((m.get("text") for m in masked), known=[])
    return summary(rep["replacements"], c), c


def main(argv: Sequence[str] | None = None) -> int:
    """python namepseudo.py CHAT.json [--roster FILE] [--words]
    CHAT.json: a JSON list of {"who": ..., "text": ...}, or a text file with one "Name: text" per line. Prints counts only. --words also prints each candidate word with its count (words only, never a sentence)."""
    args = list(sys.argv[1:] if argv is None else argv)
    roster_path = None; words = False; path = None
    while args:
        a = args.pop(0)
        if a == "--roster" and args: roster_path = args.pop(0)
        elif a == "--words": words = True
        elif path is None: path = a
        else: print("unknown argument"); return 2
    if not path: print(main.__doc__); return 2
    with open(path, encoding="utf-8") as f: raw = f.read()
    try: msgs = json.loads(raw)
    except ValueError:
        msgs = [{"who": w.strip(), "text": t.strip()} for w, sep, t in (ln.partition(":") for ln in raw.splitlines()) if sep]
    s, c = check_messages(msgs, load_roster(roster_path))
    print(json.dumps(s, indent=1))
    if words:
        for w, n in sorted(c.items(), key=lambda kv: (-kv[1], kv[0])): print(f"{n}\t{w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
