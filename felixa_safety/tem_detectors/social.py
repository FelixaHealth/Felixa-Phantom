"""Group and sequence detectors: pile-on calls, pile-ons from hostile events, hostility loops, banter guard, blame.

The events come from an upstream detector (TEM's own matches, tem_lexicon, the Toxic library): {"n", "stage"}.
This module adds what they cannot see alone: who each event is aimed at (resolve_target), whether three or more
writers aim at one person (GM-09), whether two writers trade hostility (a loop), whether mild wording is friendly
banter (the target teased back, laughter follows, nobody objected) and whether blame lands on one person after a loss.
Signals carry message numbers and counts only: no writer label, no score per person. Held, unvalidated.
"""
from __future__ import annotations

import re
from typing import Sequence

from .common import LAUGH, LOSS, OBJECTION, Msg, low, match, resolve_target

PILE_ACTION = re.compile(r"\b(?:spam|flood|raid|gang(?:ing)?\s+up|dog\s*pile|go\s+after|swarm|pile\s+on|mass[- ]report|ruin\s+(?:his|her|their)"
                         r"|make\s+(?:him|her|them)\s+(?:quit|leave|cry|rage\s*quit))\b")
PILE_TARGET = re.compile(r"\b(?:him|her|them|his|their|the\s+(?:new\s+guy|new\s+player|newbie|noob|support|jungler|adc|mage|tank|healer|streamer|guy|girl|kid|player))\b|@\w+")
PILE_COLLECTIVE = re.compile(r"\b(?:everyone|everybody|all\s+of\s+us|all\s+of\s+you|guys|chat|team|let'?s|lets|we\s+all|you\s+all|y'?all|we'?re|join\s+(?:the\s+)?(?:call|raid))\b")
PILE_IMPERATIVE = re.compile(r"^\W*(?:spam|flood|raid)\b")
PILE_OK = re.compile(r"\b(?:welcome|friendly|party|starting\s+a\s+match|together\s+on|call\s*out|group\s+up|rotate|push\s+mid)\b")


def calls_to_pile_on(msgs: Sequence[Msg]) -> list[dict]:
    """A group is called onto one person or channel (GM-09): collective or imperative, a hostile action, a target."""
    out = []
    for m in msgs:
        if m.skip or not m.text:
            continue
        s = low(m.text)
        if (PILE_ACTION.search(s) and PILE_TARGET.search(s) and not PILE_OK.search(s)
                and (PILE_COLLECTIVE.search(s) or PILE_IMPERATIVE.search(s))):
            out.append(match("GM-09", [m.n], rule="call_to_pile_on"))
    return out


def attach(events: Sequence[dict], msgs: Sequence[Msg]) -> list[dict]:
    """Give each hostile event {"n", "stage"} its writer and the person it is aimed at (None when it cannot be told)."""
    index = {m.n: i for i, m in enumerate(msgs)}
    out = []
    for e in events or []:
        try:
            i = index.get(int(e["n"]))
        except (KeyError, TypeError, ValueError):
            continue
        if i is None:
            continue
        out.append({"n": msgs[i].n, "who": msgs[i].who, "stage": int(e.get("stage") or 3),
                    "target": resolve_target(msgs, i, hostile=True)})
    return sorted(out, key=lambda e: e["n"])


def pile_ons(events: Sequence[dict], *, window_n: int = 12, min_writers: int = 3) -> list[dict]:
    """3 or more writers hostile at the same person within 12 messages (GM-09)."""
    out = []
    for target in sorted({e["target"] for e in events if e["target"]}):
        evs = sorted((e for e in events if e["target"] == target), key=lambda e: e["n"])
        hit: set[int] = set()
        for e in evs:
            window = [x for x in evs if 0 <= e["n"] - x["n"] <= window_n]
            if len({x["who"] for x in window}) >= min_writers:
                hit.update(x["n"] for x in window)
        cluster: list[int] = []
        for n in sorted(hit) + [None]:
            if n is not None and (not cluster or n - cluster[-1] <= window_n):
                cluster.append(n)
                continue
            if cluster:
                writers = len({x["who"] for x in evs if x["n"] in cluster})
                out.append(match("GM-09", cluster, rule="writers_at_one_person", writers=writers, events=len(cluster)))
            cluster = [n] if n is not None else []
    return sorted(out, key=lambda x: x["messages"][0])


def loops(events: Sequence[dict], *, within: int = 6, min_events: int = 4) -> list[dict]:
    """Two writers trading hostility: A at B, B at A, A at B, B at A, each within 6 messages of the last (a signal)."""
    evs = sorted((e for e in events if e["target"]), key=lambda e: e["n"])
    out, used = [], set()
    for k, first in enumerate(evs):
        if first["n"] in used:
            continue
        chain, want = [first], (first["target"], first["who"])
        for e in evs[k + 1:]:
            if e["n"] - chain[-1]["n"] > within:
                break
            if (e["who"], e["target"]) == want:
                chain.append(e)
                want = (e["target"], e["who"])
        if len(chain) >= min_events:
            used.update(c["n"] for c in chain)
            out.append({"signal": "hostility_loop", "messages": [c["n"] for c in chain], "exchanges": len(chain) // 2,
                        "rising": chain[-1]["stage"] >= chain[0]["stage"]})
    return out


def banter(events: Sequence[dict], msgs: Sequence[Msg], *, back: int = 10, after: int = 3) -> set[int]:
    """Event numbers that look like friendly banter: mild (S2 or below), the target teased back close by, laughter
    in the message or the target's reply, and no objection from the target. Advisory: TEM may downgrade them."""
    by_n = {m.n: m for m in msgs}
    out: set[int] = set()
    for e in events:
        if e["stage"] > 2 or not e["target"] or e["n"] not in by_n:
            continue
        teased_back = any(o["who"] == e["target"] and o["target"] == e["who"] and -after <= e["n"] - o["n"] <= back for o in events if o is not e)
        laugh = bool(LAUGH.search(low(by_n[e["n"]].text))) or any(
            m.who == e["target"] and e["n"] <= m.n <= e["n"] + after and LAUGH.search(low(m.text)) for m in msgs)
        objected = any(m.who == e["target"] and e["n"] < m.n <= e["n"] + 5 and OBJECTION.search(low(m.text)) for m in msgs)
        if teased_back and laugh and not objected:
            out.add(e["n"])
    return out


def scapegoating(events: Sequence[dict], msgs: Sequence[Msg], *, window: int = 15, min_events: int = 3, share: float = 0.6) -> list[dict]:
    """After a loss message, hostile events from 2 or more writers land mostly on one person (a signal)."""
    out, seen = [], set()
    for anchor in [m.n for m in msgs if not m.skip and LOSS.search(low(m.text))]:
        evs = [e for e in events if anchor < e["n"] <= anchor + window and e["target"]]
        if len(evs) < min_events:
            continue
        counts: dict[str, int] = {}
        for e in evs:
            counts[e["target"]] = counts.get(e["target"], 0) + 1
        top = max(counts, key=counts.get)
        hit = [e for e in evs if e["target"] == top]
        if counts[top] / len(evs) >= share and len({e["who"] for e in hit}) >= 2:
            key = tuple(e["n"] for e in hit)
            if key not in seen:
                seen.add(key)
                out.append({"signal": "blame_on_one_person", "messages": list(key), "share": round(counts[top] / len(evs), 2)})
    return out
