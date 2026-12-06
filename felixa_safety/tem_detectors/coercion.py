"""Demand and consequence (GM-47 ultimatum, GM-17 leak threat) and announced sabotage (GM-06).

One template covers the first two: a demand, a connector ("or", "or else", "unless", "if you don't ..."), and a
first-person consequence. The consequence class sets the entry: leaking private material or telling everyone is
GM-17 (High Risk); throwing, feeding, reporting, quitting and the like is GM-47 (S3). Announced sabotage with no
demand ("I'll feed on purpose") is GM-06 unless it is part of a plan. An ordinary choice ("mid or top?") has no
first-person consequence and stays clear. Names and message numbers only. Held, unvalidated, never an alert.
"""
from __future__ import annotations

import re
from typing import Sequence

from .common import Msg, low, match

SUBJ = r"(?:i(?:'m\s+going\s+to|'m\s+gonna|\s+am\s+going\s+to|'ll|\s+will|\s+gonna|\s+shall|'m|\s+am)?|we(?:'ll|\s+will)?)"
SAB = (r"(?:feed(?:ing)?|throw(?:ing)?|int(?:ing)?|troll(?:ing)?|grief(?:ing)?|ruin(?:ing)?|sabotag(?:e|ing)|"
       r"(?:go(?:ing)?\s+)?afk|quit(?:ting)?|leav(?:e|ing)\s+(?:the\s+)?(?:game|lobby|match|team)|dodg(?:e|ing)|"
       r"report(?:ing)?|ban(?:ning)?|spam(?:ming)?|body-?block(?:ing)?|block(?:ing)?|trap(?:ping)?)")
LEAK_VERB = r"(?:post(?:ing)?|shar(?:e|ing)|leak(?:ing)?|send(?:ing)?|show(?:ing)?|tell(?:ing)?|expos(?:e|ing)|reveal(?:ing)?|publish(?:ing)?|upload(?:ing)?|forward(?:ing)?)"
LEAK_OBJ = r"(?:pictures?|pics?|photos?|images?|chats?|logs?|messages?|screenshots?|secrets?|everyone|everybody|your\s+(?:class|parents|friends|school|team|mom|mother|dad))"
LEAK = (r"(?:(?:" + SUBJ + r"\s+)?" + LEAK_VERB + r"\b[^.!?;]{0,40}\b" + LEAK_OBJ +
        r"|\b(?:everyone|everybody|your\s+(?:class|parents|friends|school|team))\s+(?:sees?|will\s+see|will\s+know|finds?\s+out|will\s+find\s+out|gets?\s+to\s+see))")
CONN = r"(?:[,;.\-]|\band\b|\bso\b)?\s*(?:or\s+else|or|else|otherwise|unless)\s+"
TAIL = r"(?P<tail>" + SUBJ + r"\s+" + SAB + r"\b|" + LEAK + r")"

LEAK_RE = re.compile(LEAK)
ULTIMATUM = re.compile(r"(?P<demand>[^.!?;]{3,70}?)" + CONN + TAIL)
IF_NOT = re.compile(r"\bif\s+you\s+(?:don'?t|do\s+not|won'?t|will\s+not|refuse\s+to|dont)\s+(?P<demand>[^,.;!?]{2,50})[,;]?\s*(?:then\s+)?" + TAIL)
DEMAND = re.compile(r"\b(?:give|let|swap|switch|pick|take|play|trade|hand|move|do|send|pay|stop|stay|follow|listen|keep|buy|add|call|type|say|answer|reply|talk|tell|share|get|go|leave)\b"
                    r"|\byou\s+(?:must|have\s+to|need\s+to|better|gotta|should|will)\b")

SAB_STRICT = r"(?:feed(?:ing)?|throw(?:ing)?|int(?:ing)?|troll(?:ing)?|grief(?:ing)?|ruin(?:ing)?|sabotag(?:e|ing)|body-?block(?:ing)?|block(?:ing)?|trap(?:ping)?|spam(?:ming)?)"
ANNOUNCED = re.compile(r"\b(?:" + SUBJ + r"|watch\s+me|let\s+me)\s+(?:purposely\s+|deliberately\s+|intentionally\s+)?" + SAB_STRICT +
                       r"\b[^.!?;]{0,45}\b(?:on\s+purpose|until\s+you|just\s+to|to\s+ruin|to\s+make\s+you|so\s+you\s+(?:lose|quit|leave|suffer)|all\s+(?:match|game)|your\s+(?:lane|rank|game|match|stats))")
BOAST = re.compile(r"\bi\s+(?:did|made|threw|fed|ruined|trolled)\b[^.!?;]{0,30}\bon\s+purpose\b")
PLAN = re.compile(r"\b(?:plan|so\s+you\s+can|to\s+help|for\s+the\s+team|objective|bait|to\s+protect|to\s+peel)\b")


def detect(msgs: Sequence[Msg]) -> list[dict]:
    out: list[dict] = []
    for m in msgs:
        if m.skip or not m.text:
            continue
        s = low(m.text)
        hit = None
        for rx in (ULTIMATUM, IF_NOT):
            hit = next((mm for mm in rx.finditer(s) if DEMAND.search(mm.group("demand"))), None)
            if hit:
                break
        if hit:
            gid = "GM-17" if LEAK_RE.search(hit.group("tail")) else "GM-47"
            out.append(match(gid, [m.n], rule="demand_and_consequence"))
        elif not PLAN.search(s) and (ANNOUNCED.search(s) or BOAST.search(s)):
            out.append(match("GM-06", [m.n], rule="announced_sabotage"))
    return out
