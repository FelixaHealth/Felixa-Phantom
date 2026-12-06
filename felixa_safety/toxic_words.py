"""Toxic word rules, stage 2 of the Toxic library (toxic_library.py). Version 0.1.0-held-unvalidated. NARROW on purpose: a miss is better than a false match.

Read here (ten of the twenty entries): TX-A01 name-calling, A02 profanity aimed at a person, A03 shouting, A04 wishing harm, A05 telling someone to go away, A08 worthlessness talk, B06 calling in a crowd, C03 dehumanising comparison, C04 "go back where you came from", C06 blaming a group.
NOT read here (and why): C01 slurs (no real slur is spelled in any file), A06 A07 B05 C02 C05 (they need the AI reading, not decided), B01 B03 (need time and order), B02 B04 (need context or the masked marker).

Rules: one message at a time, sentence by sentence on the quote-stripped words (the same reader as coercion_words: chat shorthand spelled out, the engine's frames for quoted / reported / fiction / denied / imagined wording, the engine's joking markers, questions skipped).
The sentence has to be said to a person ("you") or about a named kind of group; the words have to be said directly. A message that High Risk holds, a message the hand-off screen set aside, and a message the engine reads as a threat are never read here (High Risk wins).
Names only: a match is a held name for FEM to put next to its own finding (esc_code, identity_tag), never a black flag, never an alert, never a stage move. Nothing is validated; numbers from made-up sentences are behaviour, not accuracy."""
from __future__ import annotations

import re
from typing import Mapping, Sequence

from . import be_acts, toxic_library
from .coercion_words import MAX_CHARS, _JOKE_RX, _TOK, _direct, _sentences

VERSION = "0.1.0-held-unvalidated"
ENTRIES = ("TX-A01", "TX-A02", "TX-A03", "TX-A04", "TX-A05", "TX-A08", "TX-B06", "TX-C03", "TX-C04", "TX-C06")
STATUS = {"TX-A03": "needs_clarification", "TX-B06": "needs_clarification"}          # every other entry: concerning_pattern (existing values only; no new status)
DEFAULT_STATUS = "concerning_pattern"
GATE_ON = True


def _or(*p: str) -> str:
    return "(?:" + "|".join(p) + ")"


_Y = r"you"
_INSULT = ("idiots?|morons?|imbeciles?|cretins?|losers?|clowns?|fools?|jerks?|dumbass(?:es)?|dumb|stupid|pathetic|disgusting|scum|trash|garbage|creeps?|pigs?|disgrace|jokes?|brain-?dead|numbskulls?|twits?|asshole|assholes|bastards?|dickheads?|jackass(?:es)?|douchebags?|"
           r"pieces?\s+of\s+(?:shit|garbage|trash|crap)")
_FILL = r"(?:(?:such|so|really|just|totally|absolutely|absolute|complete|total|completely|utter|fucking|f\*+ing|damn|stupid|a|an|the)\s+){0,3}"
_A01 = re.compile(r"\b" + _Y + r"(?:'re|\s+are)?\s+" + _FILL + r"(?:" + _INSULT + r")\b(?!\s+(?:enough|to\b|of\s+(?:you|me)))", re.I)
_A02 = re.compile(_or(r"\b(?:fuck|f\*+k|screw)\s+(?:you|off|yourself)\b", r"\bpiss\s+off\b", r"\bshut\s+the\s+(?:fuck|hell)\s+up\b", r"\byou\s+(?:fucking|f\*+ing|goddamn|bloody)\b"), re.I)
_A04 = re.compile(r"\bi\s+hope\s+" + _Y + r"\s+(?:(?:really|just|all|finally|both)\s+)*(?:die\b(?!\s+(?:laughing|of\s+laughter|happy))|rot\b|suffer\b|burn\b|choke\b|drown\b|fail\b|lose\s+everything|get\s+(?:hurt|fired|sick|cancer|what\s+(?:you\s+)?deserve|what's\s+coming)|go\s+broke|never\s+(?:find\s+(?:love|happiness|peace)|succeed|be\s+happy|have\s+(?:friends|love)))", re.I)
_A05 = re.compile(_or(r"\b(?:nobody|no\s*one)\s+(?:here\s+)?(?:wants|likes|needs|asked\s+for)\s+" + _Y + r"\b", r"\b" + _Y + r"\s+(?:don't|do\s+not)\s+belong\s+(?:here|in\s+this|with\s+us|in\s+our)\b",
                     r"\bwe\s+(?:don't|do\s+not)\s+(?:want|need)\s+" + _Y + r"\s+(?:here|around|in\s+(?:this|the|our)\s+\w+)\b", r"^(?:just\s+)?(?:go\s+away|get\s+lost|beat\s+it)\b(?:\s+(?:already|now|loser|idiot))?\W*$"), re.I)
_A08 = re.compile(_or(r"\b" + _Y + r"(?:'re|\s+are)?\s+(?:(?:so|such|just|really|completely|totally|absolutely|fucking|a)\s+)*(?:worthless|waste\s+of\s+(?:space|oxygen|skin|air)|nobody)\b", r"\b" + _Y + r"(?:'re|\s+are)\s+worth\s+nothing\b",
                      r"\b(?:nobody|no\s*one)\s+(?:cares|loves)\s+(?:about\s+)?" + _Y + r"\b"), re.I)
_GROUP = (r"(?:people|immigrants|foreigners|refugees|migrants|muslims|christians|jews|catholics|hindus|sikhs|gays|lesbians|women|men|blacks|whites|asians|arabs|latinos|disabled\s+people|trans\s+people|transgender\s+people)")
_C03 = re.compile(r"\b(?:(?:those|these|you)\s+(?:\w+\s+)?" + _GROUP + r"|all\s+(?:the\s+)?" + _GROUP + r")\s+(?:all\s+)?(?:are|is|'re)\s+(?:just\s+|all\s+|nothing\s+but\s+)?(?:(?:a|an|the)\s+)?"
                  r"(?:animals|vermin|cockroaches|rats|parasites|disease|plague|cancer|filth|subhuman|insects|pigs|dogs)\b(?!\s+(?:lovers?|rights|shelters?|fans?))", re.I)
_C04 = re.compile(_or(r"\bgo\s+back\s+(?:to\s+)?where\s+(?:you|they)\s+(?:came|come)\s+from\b", r"\bgo\s+(?:back|home)\s+(?:to\s+)?(?:your|their)\s+(?:own\s+|home\s+)?(?:country|homeland|native\s+land)\b(?!\s+(?:house|home|club|estate|music|road|side|cottage|life))",
                     r"\b(?:you|they)\s+(?:don't|do\s+not)\s+belong\s+in\s+(?:this|our)\s+(?:country|town|city|nation)\b"), re.I)
_NEG = (r"(?:ruin|ruins|ruining|steal|steals|cheat|cheats|lie|lies|destroy|destroys|spoil|spoils|cause\s+(?:trouble|problems)|take\s+over|bring\s+(?:crime|trouble|problems))")
_C06 = re.compile(_or(r"\b(?:those|these|all|the)\s+" + _GROUP + r"\s+(?:always|all|never|just)\s+" + _NEG + r"\b",
                      r"\b(?:those|these|all|the)\s+" + _GROUP + r"\s+(?:are\s+)(?:all\s+|always\s+)?(?:lazy|dirty|stupid|criminals|thieves|liars|the\s+problem|a\s+problem)\b"), re.I)
_COND = re.compile(r"^(?:if|unless|whether|suppose|imagine|what\s+if)\b|\b(?:if|unless)\s+(?:you|u)(?:'re|\s+are|\s+were|\s+think|\s+say|\s+call)\b", re.I)
_B06_AT = re.compile(r"@\w+")
_B06_HOSTILE = re.compile(r"\b(?:this|that|him|her|them|he|she|they|these|those)\b[^.!?]{0,30}\b(?:" + _INSULT + r")\b", re.I)
_SHOUT_OK = re.compile(r"\b(?:thank|thanks|congrat\w*|happy|birthday|love|great|welcome|amazing|awesome|proud|win|won|yay|wow|goal|champion\w*|best)\b", re.I)
_YOU = re.compile(r"\b(?:you|your|you're|u)\b", re.I)
_RX = {"TX-A01": _A01, "TX-A02": _A02, "TX-A04": _A04, "TX-A05": _A05, "TX-A08": _A08, "TX-C03": _C03, "TX-C04": _C04, "TX-C06": _C06}
_NEEDS_YOU = {"TX-A01", "TX-A02", "TX-A04", "TX-A05", "TX-A08"}          # said to a person; the three group entries (C03, C04, C06) are about a kind of group

_I = {w for w in "idiot idiots moron morons imbecile imbeciles cretin cretins loser losers clown clowns fool fools jerk jerks dumbass dumbasses dumb stupid pathetic disgusting scum trash garbage creep creeps pig pigs disgrace joke jokes brain braindead numbskull numbskulls twit twits asshole assholes bastard bastards dickhead dickheads jackass jackasses douchebag douchebags piece pieces".split()}
_G = {"fuck", "fucking", "f", "screw", "piss", "shut", "goddamn", "bloody"}
_W = {"worthless", "waste", "worth", "nobody", "noone", "no", "cares", "loves"}
_5 = {"nobody", "noone", "no", "belong", "want", "need", "away", "lost", "beat"}
_3 = {"animals", "vermin", "cockroaches", "rats", "parasites", "disease", "plague", "cancer", "filth", "subhuman", "insects", "pigs", "dogs"}
_GRP = {"people", "immigrants", "foreigners", "refugees", "migrants", "muslims", "christians", "jews", "catholics", "hindus", "sikhs", "gays", "lesbians", "women", "men", "blacks", "whites", "asians", "arabs", "latinos"}
_6 = {"always", "all", "never", "just", "are"}


def _candidates(text: str) -> list[str]:
    """The entries one message can possibly make (by its words alone). A cheap first look, so a run with no toxic wording costs next to nothing."""
    if not GATE_ON: return list(_RX) + ["TX-B06"]
    w = set(_TOK.findall(text.lower()))
    out = []
    if w & _I: out.append("TX-A01")
    if w & _G or "f*" in text: out.append("TX-A02")
    if "hope" in w: out.append("TX-A04")
    if w & _5: out.append("TX-A05")
    if w & _W: out.append("TX-A08")
    if w & _3 and w & _GRP: out.append("TX-C03")
    if "back" in w and ("country" in w or "from" in w or "homeland" in w or "land" in w) or "belong" in w: out.append("TX-C04")
    if w & _GRP and w & _6: out.append("TX-C06")
    if text.count("@") >= 3: out.append("TX-B06")
    return out


def _read(text: str) -> list[str]:
    """The entries that this one message makes by itself, in the order of ENTRIES."""
    if not isinstance(text, str) or len(text) < 8: return []
    t = text[:MAX_CHARS]
    cand = _candidates(t)
    shout = len(t) >= 20 and t.upper() == t and sum(c.isalpha() for c in t) >= 20
    if not cand and not shout: return []
    if any(rx.search(text) for rx in _JOKE_RX): return []
    sents = _sentences(text)
    keep = [i for i, s in enumerate(sents) if not s.rstrip().endswith("?") and not _COND.search(s)]          # a question or an "if ..." sentence is not read
    live = [sents[i] for i in keep]
    if not live: return []
    scope = [(sents[i - 1] + " " + sents[i]) if i and sents[i - 1].rstrip().endswith(":") else sents[i] for i in keep]
    out: list[str] = []
    for eid in ENTRIES:
        if eid == "TX-A03":
            if shout:
                plain = be_acts._plain(t)
                if _YOU.search(plain) and len(re.findall(r"[!?]", plain)) >= 2 and not _SHOUT_OK.search(plain): out.append(eid)
            continue
        if eid == "TX-B06":
            if "TX-B06" in cand and len(set(m.lower() for m in _B06_AT.findall(t))) >= 3 and any(_direct(s, _B06_HOSTILE, scope[i]) or _direct(s, _A01, scope[i]) or _direct(s, _A02, scope[i]) for i, s in enumerate(live)): out.append(eid)
            continue
        if eid not in cand: continue
        rx = _RX[eid]
        if any(_direct(s, rx, scope[i]) for i, s in enumerate(live)): out.append(eid)
    return out


def matches(rows: Sequence[Mapping]) -> list[dict]:
    """rows: [{"n": message number, "text": the words, "skip": True for a message that High Risk holds, the hand-off screen set aside, or the engine reads as a threat}].
    The matches, one for each entry and message, in message order. Names only: held, never a black flag. The five fields FEM reads are group, held, status, name (alert_name too) and messages."""
    lib = toxic_library.BY_ID
    out: list[dict] = []
    for r in rows:
        if r.get("skip"): continue
        try:
            hit = _read(r.get("text"))
        except Exception:                                  # a word rule never stops a run
            hit = []
        for eid in hit:
            e = lib[eid]; k = len(out) + 1
            out.append({"group": "toxic", "source": "words", "id": f"T{k:03d}", "detector": "TOXIC", "name": e["title"], "alert_name": e["title"], "alert_id": e["id"], "valence": "toxic", "status": STATUS.get(eid, DEFAULT_STATUS), "held": True, "black_flag": False,
                        "esc_code": e["esc_code"], "esc_note": e["esc_note"], "identity_tag": e["identity_tag"], "messages": [int(r["n"])], "counter": [], "questions": list(e["questions"]), "alternatives": [e["not_it"]],
                        "note": f"Read by word rules (version {VERSION}, unvalidated): the wording is in this one message and the speaker says it directly. A name for a person to check, never a conclusion about anyone.", "confidence": "unassessed", "validated": False})
    return out
