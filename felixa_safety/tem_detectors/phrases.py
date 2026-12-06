"""Message-level phrase shapes for library entries that had no other reader yet.

  GM-21 gloating after a win          GM-46 demanding proof of identity or belonging
  GM-31 mass or false report calls    GM-33 language or region policing
  GM-48 insults about family/health   GM-49 brushing off an objection (only after an objection or stop)
Each shape has a guard for its harmless twins (a friendly good game, an official check, an apology, an own detail).
No slurs and no general insult list: those stay in the word layer. Names and message numbers only.
Held, unvalidated, never an alert.
"""
from __future__ import annotations

import re
from typing import Iterable, Sequence

from .common import OBJECTION, Msg, low, match

GLOAT = re.compile(r"\bgg\s*ez\b|\btoo\s+easy\b|\bsit\s+down\b|\bget\s+better\b|\bfree\s+win\b|\bimagine\s+(?:losing|being\s+this|playing)\b"
                   r"|\bcome\s+back\s+when\b|\bthanks\s+for\s+the\s+(?:free\s+)?(?:win|practice|kill)s?\b")
EZ_REPEAT = re.compile(r"\bez\b(?:\W+\bez\b)+")
FRIENDLY = re.compile(r"\b(?:we\s+both|rematch|next\s+(?:week|time|round)|good\s+game|well\s+played|wp|fun|teamwork)\b")

BRUSH = re.compile(r"\b(?:just|only)\s+(?:a\s+)?(?:joke|kidding|banter|trash\s*talk|messing|teasing)\b|\btoo\s+sensitive\b|\bmute\s+me\b|\bcalm\s+down\b"
                   r"|\brelax\b|\bcan'?t\s+take\s+(?:a\s+)?(?:joke|banter)\b|\bnobody\s+forced\s+you\b|\bnot\s+my\s+problem\b|\bget\s+over\s+it\b"
                   r"|\blighten\s+up\b|\bsnowflake\b")
SOFTEN = re.compile(r"\b(?:sorry|my\s+bad|i'?ll\s+(?:stop|drop)|i\s+will\s+(?:stop|drop)|if\s+it\s+bothers\s+you|didn'?t\s+mean|did\s+not\s+mean|in\s+the\s+settings|want\s+me\s+to\s+show)\b")

MASS_REPORT = re.compile(
    r"\b(?:everyone|everybody|all\s+of\s+you|all\s+of\s+us|guys|chat|team|y'?all|we\s+all)\b[^.!?]{0,25}\breport(?:ing)?\b"
    r"|\bspam\s+(?:the\s+)?report\b|\bmass[- ]report\b"
    r"|\breport(?:ing)?\s+(?:you|him|her|them)\s+(?:\d+|ten|twenty|fifty|a\s+hundred|hundreds?|many|dozens?|lots\s+of)\s+times\b"
    r"|\bfrom\s+(?:different|multiple|many|alt)\s+accounts\b"
    r"|\breport(?:ed)?\b[^.!?]{0,40}\b(?:it'?s|that'?s|which\s+is)\s+(?:false|fake|a\s+lie|not\s+true)\b")
REPORT_OK = re.compile(r"\bwith\s+(?:a\s+)?(?:clip|video|screenshot|proof|evidence|reason)\b|\bmods?\s+will\b|\bif\s+you\s+want\b|\bplease\s+report\s+only\b"
                       r"|\breport\s+button\s+is\b|\bto\s+(?:support|the\s+mods|the\s+team|staff)\b")

PROOF = re.compile(r"\bprove\s+(?:you(?:'re|\s+are)|it|that|your|to\s+us)\b|\bsay\s+something\s+(?:on|in)\s+(?:mic|voice|vc|chat)\b"
                   r"|\bname\s+(?:\w+\s+){1,2}or\s+you(?:'re|\s+are)?\b|\bfake\s+(?:gamer|girl|fan|player)\b"
                   r"|\bshow\s+(?:me\s+)?(?:your|ur)\s+(?:account\s+age|stats|rank|face|voice|proof|id)\b|\bnobody\s+believes\s+you\b")
HOST = re.compile(r"\b(?:server\s+rule|verify|verification|bot|mods?|host|admin|for\s+safety)\b")

LANG = re.compile(r"\bspeak\s+(?:english|properly|normally|our\s+language)\s*(?:or|,|!|$)|\bgo\s+back\s+to\s+(?:your|ur)\s+(?:own\s+)?(?:server|country|region|lobby)\b"
                  r"|\bwe\s+don'?t\s+want\s+you\s+here\b|\byour\s+accent\b[^.!?]{0,40}\b(?:hilarious|funny|trash|stupid|awful|terrible|ridiculous)\b"
                  r"|\bnobody\s+here\s+speaks\b[^.!?]{0,30}\b(?:stop|get\s+out|leave|shut)\b|\b(?:stop|quit)\s+typing\s+in\s+(?:your|that)\s+language\b")
LANG_OK = re.compile(r"\b(?:can\s+we\s+(?:all\s+)?(?:type|speak|use)|this\s+lobby\s+is\s+for|says\s+the\s+host|which\s+language|so\s+the\s+team\s+can|i\s+can\s+try)\b")

FAMILY = re.compile(r"\byour\s+(?:mother|mom|mum|momma|mama|family|dad|father|parents?|sister|brother)\b[^.!?]{0,40}\b(?:proud|useless|failure|loser|disgrace|ashamed|embarrass\w*|trash|worthless|raised|regret|stupid|pathetic)\b"
                    r"|\bsomething\s+(?:is\s+)?(?:clearly\s+|obviously\s+|really\s+)?wrong\s+with\s+you\b"
                    r"|\b(?:see|get)\s+a\s+(?:doctor|therapist|shrink)\b[^.!?]{0,40}\b(?:wrong|clearly|obviously|sick|crazy)\b"
                    r"|\bis\s+your\s+(?:whole\s+)?family\s+(?:this|that|always)\b|\bno\s+wonder\s+nobody\b[^.!?]{0,40}\byour\s+(?:family|parents|mom|dad)\b")
FAMILY_OK = re.compile(r"\b(?:my\s+(?:mom|mother|family|doctor|dad|parents)|get\s+well|take\s+a\s+break|health\s+matters)\b")


def _objection_before(msgs: Sequence[Msg], i: int, stops: set[int], back: int = 6) -> bool:
    return any(msgs[j].who != msgs[i].who and (msgs[j].n in stops or OBJECTION.search(low(msgs[j].text)))
               for j in range(max(0, i - back), i))


def detect(msgs: Sequence[Msg], stops: Iterable[int] = ()) -> list[dict]:
    out: list[dict] = []
    stop_set = {int(x) for x in stops}
    for i, m in enumerate(msgs):
        if m.skip or not m.text:
            continue
        s = low(m.text)
        if (GLOAT.search(s) or EZ_REPEAT.search(s)) and not FRIENDLY.search(s):
            out.append(match("GM-21", [m.n], rule="gloat"))
        if BRUSH.search(s) and not SOFTEN.search(s) and _objection_before(msgs, i, stop_set):
            out.append(match("GM-49", [m.n], rule="brush_off_after_objection"))
        if MASS_REPORT.search(s) and not REPORT_OK.search(s):
            out.append(match("GM-31", [m.n], rule="report_call"))
        if PROOF.search(s) and not HOST.search(s):
            out.append(match("GM-46", [m.n], rule="proof_demand"))
        if LANG.search(s) and not LANG_OK.search(s):
            out.append(match("GM-33", [m.n], rule="language_policing"))
        if FAMILY.search(s) and not FAMILY_OK.search(s):
            out.append(match("GM-48", [m.n], rule="family_or_health_insult"))
    return out
