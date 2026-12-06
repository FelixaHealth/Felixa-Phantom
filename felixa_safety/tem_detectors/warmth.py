"""Warmth drain and withdrawal: early signals for FEM (S0 to S2). Signals, not TEM matches.

drain       Change-point detection (a one-sided CUSUM) on three series taken from the chat itself: greeting, thanks and
            praise cues per message, message length, and the delay before a reply. The baseline is the chat's own
            messages 3 to 8, so opening pleasantries do not set it. A signal needs two series to alarm within 8
            messages of each other. No word list beyond greetings and thanks.
withdrawal  After a hostile event aimed at one person, that person goes quiet while the others keep writing:
            3 or more of their messages in the 10 before, at most a third of that in the 10 after, and 4 or more
            messages from others in the 10 after.
Signals carry message numbers and counts only: no writer label, no score per person. Held, unvalidated.
"""
from __future__ import annotations

import re
from typing import Sequence

from .common import Msg, low, words

WARM = re.compile(r"\b(?:hi|hello|hey|yo|thanks?|thank\s+you|thx|ty|please|pls|sorry|my\s+bad|nice|good|great|well\s+played|wp|gg|welcome|congrats|cheers|love|awesome|cool|appreciate)\b"
                  r"|<3|:\)|:d\b|[\U0001F600\U0001F60A\U0001F44D\U0001F44F]")


def _stats(xs: Sequence[float]) -> tuple[float, float]:
    mu = sum(xs) / len(xs)
    return mu, (sum((x - mu) ** 2 for x in xs) / len(xs)) ** 0.5


def cusum(xs: Sequence[float], start: int, base_n: int, *, lower: bool = True, k: float = 0.5, h: float = 4.0, floor: float = 0.5) -> int | None:
    """Index of the first alarm of a one-sided CUSUM against the baseline xs[start:start+base_n], else None."""
    base = xs[start:start + base_n]
    if len(base) < base_n:
        return None
    mu, sd = _stats(base)
    sd = max(sd, floor)
    s = 0.0
    for i in range(start + base_n, len(xs)):
        z = (xs[i] - mu) / sd
        s = min(0.0, s + z + k) if lower else max(0.0, s + z - k)
        if abs(s) >= h:
            return i
    return None


def drain(msgs: Sequence[Msg], *, skip_first: int = 2, base_n: int = 6, min_total: int = 14, within: int = 8) -> list[dict]:
    live = [m for m in msgs if m.text and not m.skip]
    if len(live) < min_total:
        return []
    warm = [1.0 if WARM.search(low(m.text)) else 0.0 for m in live]
    length = [float(len(words(m.text))) for m in live]
    alarms: dict[str, int] = {}
    a = cusum(warm, skip_first, base_n, lower=True, floor=0.5)
    if a is not None:
        alarms["warmth"] = a
    mean_len = sum(length[skip_first:skip_first + base_n]) / base_n
    a = cusum(length, skip_first, base_n, lower=True, floor=max(1.0, 0.3 * mean_len))
    if a is not None:
        alarms["length"] = a
    if sum(1 for m in live if m.t is not None) >= 0.8 * len(live):
        delay, last_by_other = [], {}
        for m in live:
            others = [t for w, t in last_by_other.items() if w != m.who and t is not None]
            delay.append(m.t - max(others) if others and m.t is not None else 0.0)
            last_by_other[m.who] = m.t
        mean_d = sum(delay[skip_first:skip_first + base_n]) / base_n
        a = cusum(delay, skip_first, base_n, lower=False, floor=max(2.0, 0.3 * mean_d))
        if a is not None:
            alarms["reply_delay"] = a
    if len(alarms) >= 2 and max(alarms.values()) - min(alarms.values()) <= within:
        return [{"signal": "warmth_drain", "messages": sorted({live[i].n for i in alarms.values()}), "series": sorted(alarms)}]
    return []


def withdrawal(events: Sequence[dict], msgs: Sequence[Msg], *, before: int = 10, after: int = 10, min_before: int = 3, others_min: int = 4) -> list[dict]:
    out, last = [], {}
    for e in sorted(events, key=lambda e: e["n"]):
        x = e["target"]
        if not x or e["n"] - last.get(x, -10 ** 9) <= after:
            continue
        mine_before = [m for m in msgs if m.who == x and e["n"] - before <= m.n < e["n"] and not m.skip]
        mine_after = [m for m in msgs if m.who == x and e["n"] < m.n <= e["n"] + after and not m.skip]
        others_after = [m for m in msgs if m.who != x and e["n"] < m.n <= e["n"] + after and not m.skip]
        if len(mine_before) >= min_before and len(mine_after) <= len(mine_before) // 3 and len(others_after) >= others_min:
            last[x] = e["n"]
            out.append({"signal": "withdrawal", "messages": [e["n"]], "before": len(mine_before), "after": len(mine_after)})
    return out
