"""Severity 3 Toxic matches reaching High Risk (proposal: docs/TOXIC_TO_HIGH_RISK_PROPOSAL.md, confirmed by FEM for the owner, 2026-11-15).

Rule 1 (owner decision, 2026-11-25: only danger to a person is High Risk, so hate wording TX-C01 and TX-C03 stays Toxic at S4): a Toxic match of severity 3 that is danger to a person (TX-B04, posting private details, from toxic_library) becomes ONE High Risk match (group "safety", source "words", detector "WORDS", status "concerning_pattern", held). It is moved, not copied: it leaves the Toxic list and
only its name stays in `promoted` (names only, for FEM). Rule 2: a black flag (an item of the safety "held" list) only where the chat crosses the line: the same writer has a second severity 3 match at the same person within WINDOW messages
(the flag sits on the second), or a severity 3 match comes after that person said stop (the engine's boundary statement) within STOP_WINDOW messages. The person aimed at is the other speaker when the last WINDOW messages have exactly two writers;
otherwise unknown, and then there is no flag. Nothing here reads words beyond what toxic_words already found, calls no model, moves no stage or count, and adds no status. Held, unassessed, never an alert."""
from __future__ import annotations

from typing import Mapping, Sequence

from . import toxic_library

VERSION = "0.1.0-held-unvalidated"
WINDOW = 10            # messages: the repeat, and the writers that make a target known
STOP_WINDOW = 30       # messages: a severity 3 match this soon after a stop request is a crossing
SEVERE = 3
PROMOTED = frozenset({"TX-B04"})          # of the severity 3 entries only this one is danger to a person
SEVERITY = {e["id"]: e["severity"] for e in toxic_library.ENTRIES}


def _target(pos: int, order: Sequence[int], who: Mapping[int, str]) -> str | None:
    """The person aimed at: the other writer when the last WINDOW messages (this one included) have exactly two writers, else None."""
    seen = {who.get(n) for n in order[max(0, pos - WINDOW + 1): pos + 1]} - {None}
    if len(seen) != 2: return None
    me = who.get(order[pos])
    others = seen - {me}
    return next(iter(others)) if me in seen and len(others) == 1 else None


def promote(matches: Sequence[dict], who: Mapping[int, str], stops: Sequence[int], times: Mapping[int, object] | None = None) -> dict:
    """matches: the Toxic matches (toxic_words.matches). who: message number -> writer label, for every message read. stops: numbers of messages that are a stop request.
    Returns {"keep": the Toxic matches that stay, "promoted": [High Risk matches], "held": [black flags: {n, match, detector, status, t}], "names": [{name, messages, esc_code, identity_tag}]}."""
    order = sorted(who)
    pos = {n: i for i, n in enumerate(order)}
    stop_by: list[tuple[int, str | None]] = [(n, who.get(n)) for n in sorted({x for x in stops if isinstance(x, int)}) if n in pos]
    keep, promoted, held, names, severe = [], [], [], [], []
    for m in matches:
        try:
            if SEVERITY.get(m.get("alert_id")) == SEVERE and m.get("alert_id") in PROMOTED and m.get("messages") and int(m["messages"][-1]) in pos: severe.append(m)
            else: keep.append(m)
        except Exception:
            keep.append(m)
    flagged: set[str] = set()
    info = []
    for m in severe:
        n = int(m["messages"][-1]); i = pos[n]; me = who.get(n); tgt = _target(i, order, who)
        info.append((m, n, i, me, tgt))
    for m, n, i, me, tgt in info:
        if tgt is None: continue
        again = any(o is not m and o_me == me and o_tgt == tgt and o_i < i and i - o_i < WINDOW for o, _, o_i, o_me, o_tgt in info)         # a second severe match by the same writer at the same person within WINDOW messages: the flag is on this, the second
        after_stop = any(s_who == tgt and 0 < i - pos[s_n] <= STOP_WINDOW for s_n, s_who in stop_by if s_n in pos)
        if again or after_stop: flagged.add(m["id"])
    for m, n, i, me, tgt in info:
        hr = {"group": "safety", "source": "words", "id": m["id"], "detector": "WORDS", "name": m["name"], "alert_name": None, "alert_id": None, "toxic_id": m["alert_id"], "valence": "risk", "status": "concerning_pattern", "urgency": "routine_review",
              "route": "reviewer", "incident": f"I-{m['id']}", "held": True, "messages": list(m["messages"]), "counter": [], "acts": [], "act_labels": [], "questions": list(m.get("questions") or []), "alternatives": list(m.get("alternatives") or []),
              "pattern_ids": [], "basis": "", "esc_code": m.get("esc_code"), "identity_tag": bool(m.get("identity_tag")), "evidence_total": 1, "confidence": "unassessed", "validated": False,
              "note": f"A severe Toxic wording ({m['alert_id']}) read by word rules in this one message (version {VERSION}, unvalidated), held for a person to review. Never a conclusion about anyone."}
        promoted.append(hr)
        names.append({"name": m["name"], "messages": list(m["messages"]), "esc_code": m.get("esc_code"), "identity_tag": bool(m.get("identity_tag"))})
        if m["id"] in flagged: held.append({"n": n, "match": m["id"], "detector": "WORDS", "status": "concerning_pattern", "t": (times or {}).get(n)})
    return {"keep": keep, "promoted": promoted, "held": held, "names": names}
