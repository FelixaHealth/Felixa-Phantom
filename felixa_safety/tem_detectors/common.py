"""Shared helpers for the TEM detectors (stand-alone, standard library only).

Rules TEM keeps, kept here too: every match is held for a person, unvalidated, never an alert. A match carries a
gaming id, message numbers and a name, never a quoted word, and nothing here scores a person. The cue sets in this
package are structural (links, laughter, stop requests, greetings, a few neutral verbs). Slurs and insult lists
belong to the word layer (tem_lexicon) and stay outside the repo.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

VERSION = "0.1.0-held-unvalidated"

# Names and stages come from the TEM library (tem_gaming), so they cannot drift. The first drafts of these detectors used GM-20 to GM-26 for
# their new entries; in this repo those ids were already taken, so the matches carry the library's ids: gloating GM-21, mass or false reports GM-31,
# proof demands GM-46, language policing GM-33, family or health insults GM-48, brushing off an objection GM-49, ultimatum GM-47.
from .. import tem_gaming

NAMES = {e["id"]: e["title"] for e in tem_gaming.ENTRIES}
STAGE = {e["id"]: e["stage"] for e in tem_gaming.ENTRIES}


@dataclass(frozen=True)
class Msg:
    n: int                    # message number, as TEM numbers them (1-based)
    who: str                  # writer label
    text: str
    t: float | None = None    # seconds, when known
    skip: bool = False        # a message another layer holds: read for context only


def normalise(rows: Iterable[Mapping]) -> list[Msg]:
    """TEM rows ({"i", "label", "text", "t"}) or {"n", "who", "text", "t"} to Msg, in order. Bad input gives empty text."""
    out: list[Msg] = []
    for k, r in enumerate(rows or [], start=1):
        if not isinstance(r, Mapping):
            continue
        text, t = r.get("text"), r.get("t")
        try:
            n = int(r.get("n", r.get("i", k)))
        except (TypeError, ValueError):
            n = k
        out.append(Msg(n, str(r.get("who", r.get("label", "")) or ""), text if isinstance(text, str) else "",
                       float(t) if isinstance(t, (int, float)) and not isinstance(t, bool) else None,
                       bool(r.get("skip", False))))
    return out


_ZERO_WIDTH = {ord(c): None for c in "​‌‍⁠﻿"}
URL = re.compile(
    r"(?:https?://|www\.)\S+"
    r"|\b[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:com|net|org|gg|io|tv|me|co|xyz|app|link|ly|test|info|club|site|online|store|shop)\b(?:/\S*)?",
    re.I)


def low(text: str) -> str:
    """Lower case, compatibility-normalised, zero-width characters removed."""
    return unicodedata.normalize("NFKC", text or "").translate(_ZERO_WIDTH).lower()


def fold(text: str) -> str:
    """low() with links replaced by <url>, letter runs of 3+ cut to 2 (goooo -> goo) and spaces squeezed."""
    s = URL.sub(" <url> ", low(text))
    s = re.sub(r"([a-z])\1{2,}", r"\1\1", s)
    return re.sub(r"\s+", " ", s).strip()


_TOKEN = re.compile(r"<url>|[a-z0-9']+")


def words(text: str) -> list[str]:
    return _TOKEN.findall(fold(text))


def squash(text: str) -> str:
    return " ".join(words(text))


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


LAUGH = re.compile(r"\b(?:l+o+l+|lmf?a+o+|rofl|xd+|(?:ha){2,}h?|(?:he){2,}h?)\b|[\U0001F602\U0001F923\U0001F606\U0001F604]")
OBJECTION = re.compile(
    r"^\W*(?:pls\s+|please\s+)?(?:stop|enough|quit\s+it|knock\s+it\s+off|cut\s+it\s+out)\b"
    r"|\b(?:leave\s+me\s+alone|don'?t\s+(?:message|dm|text|contact|talk\s+to)\s+me"
    r"|stop\s+(?:messaging|dming|texting|following|harassing|it|that|this)"
    r"|not\s+funny|that'?s\s+not\s+(?:ok|okay|funny|cool|nice)|i\s+said\s+no|back\s+off"
    r"|i\s+don'?t\s+like\s+(?:that|this)|that\s+was\s+rude|that'?s\s+rude|can\s+you\s+not"
    r"|please\s+don'?t\s+(?:say|call|talk|do|send|message|dm))\b")
SECOND = re.compile(r"\b(?:you|you're|youre|your|yours|yourself|u|ur|ya)\b")
LOSS = re.compile(r"\b(?:we\s+lost|lost\s+the\s+(?:game|match|round|fight)|defeat|gg\s*wp|ff|surrender(?:ed)?)\b")


def find_stops(msgs: Sequence[Msg]) -> list[int]:
    """Numbers of messages that are a stop request or an objection (what TEM calls stops)."""
    return [m.n for m in msgs if not m.skip and OBJECTION.search(low(m.text))]


def resolve_target(msgs: Sequence[Msg], i: int, hostile: bool = False) -> str | None:
    """Who message i is aimed at: a named writer, else the other writer of two, else the last other speaker.

    Needs a name of 3+ letters, an @name, or (in a two-writer chat) a second-person word, unless the message is
    already known to be hostile. Returns None when it cannot be told: no marker and no promotion follow from that."""
    m = msgs[i]
    others = sorted({x.who for x in msgs if x.who} - {m.who})
    if not others:
        return None
    s = low(m.text)
    named = {w for w in others if (len(w) >= 3 and re.search(r"(?<![a-z0-9])" + re.escape(w.lower()) + r"(?![a-z0-9])", s))
             or ("@" + w.lower()) in s}
    if len(named) == 1:
        return next(iter(named))
    if len(named) > 1:
        return None
    aimed = hostile or bool(SECOND.search(s))
    if aimed and len(others) == 1:
        return others[0]
    if aimed:
        for j in range(i - 1, max(-1, i - 4), -1):
            if msgs[j].who and msgs[j].who != m.who:
                return msgs[j].who
    return None


def match(gid: str, numbers: Iterable[int], **evidence) -> dict:
    """One TEM gaming match: {"gaming_id", "messages", "name"} plus the stage and numbers-only evidence."""
    return {"gaming_id": gid, "messages": sorted({int(n) for n in numbers}), "name": NAMES[gid],
            "stage": STAGE[gid], "evidence": evidence}
