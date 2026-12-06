"""Flooding: the same message, emote, link or ping again and again so others cannot talk (GM-01, S2).

Three rules; any one flags a message. Flagged messages of one writer within 10 messages become one match.
  repeat_in_message  one phrase repeated back to back (5 or more times for one word, 3 or more for a longer phrase)
                     and covering most of the message
  repeats            3 or more near-identical messages from one writer within 10 messages and 30 seconds
  rate               8 or more messages from one writer within 10 seconds that are 80% or more of everything sent
One excited message, a call-out repeated once in a fight and an agreed signal (the allow list) stay clear.
Needs: text, writer, and for the rate rule and the 30-second limit, time. No word list.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable, Sequence

from .common import Msg, jaccard, match, words


def repeat_run(tokens: Sequence[str]) -> tuple[int, int, float]:
    """The back-to-back repeated phrase that covers most of a message: (phrase length, repeats, share covered)."""
    total = len(tokens)
    best = (0, 1, 0.0)
    for size in range(1, min(6, total // 2) + 1):
        for start in range(0, total - 2 * size + 1):
            unit = list(tokens[start:start + size])
            reps = 1
            while list(tokens[start + reps * size:start + (reps + 1) * size]) == unit:
                reps += 1
            if reps >= 2 and reps * size / total > best[2]:
                best = (size, reps, reps * size / total)
    return best


def detect(msgs: Sequence[Msg], *, dup_min: int = 3, window_n: int = 10, window_s: float = 30.0,
           solo_repeat: int = 5, phrase_repeat: int = 3, covered: float = 0.7,
           rate_min: int = 8, rate_s: float = 10.0, gap: int = 10, allow: Iterable[str] = ()) -> list[dict]:
    allowed = {" ".join(words(a)) for a in allow}
    why: dict[int, set[str]] = defaultdict(set)
    by_writer: dict[str, list[tuple[Msg, str, set[str]]]] = defaultdict(list)
    for m in msgs:
        if m.skip:
            continue
        toks = words(m.text)
        s = " ".join(toks)
        if not toks or s in allowed:
            continue
        by_writer[m.who].append((m, s, set(toks)))
        size, reps, share = repeat_run(toks)
        if share >= covered and ((size == 1 and reps >= solo_repeat) or (size >= 2 and reps >= phrase_repeat)):
            why[m.n].add("repeat_in_message")
    for items in by_writer.values():
        for k, (m, s, tk) in enumerate(items):
            run = [m.n]
            for m2, s2, tk2 in items[:k]:
                if m.n - m2.n > window_n:
                    continue
                if m.t is not None and m2.t is not None and m.t - m2.t > window_s:
                    continue
                if s == s2 or (len(tk) >= 3 and len(tk2) >= 3 and jaccard(tk, tk2) >= 0.8):
                    run.append(m2.n)
            if len(run) >= dup_min:
                for n in run:
                    why[n].add("repeats")
    timed = [m for m in msgs if m.t is not None and not m.skip]
    for m in timed:
        window = [x for x in timed if m.t - rate_s <= x.t <= m.t]
        mine = [x for x in window if x.who == m.who]
        if len(mine) >= rate_min and len(mine) / len(window) >= 0.8:
            for x in mine:
                why[x.n].add("rate")
    who_of = {m.n: m.who for m in msgs}
    per_writer: dict[str, list[int]] = defaultdict(list)
    for n in sorted(why):
        per_writer[who_of[n]].append(n)
    out: list[dict] = []
    for ns in per_writer.values():
        cluster = [ns[0]]
        for n in ns[1:] + [None]:
            if n is not None and n - cluster[-1] <= gap:
                cluster.append(n)
                continue
            rules = sorted(set().union(*(why[c] for c in cluster)))
            out.append(match("GM-01", cluster, messages=len(cluster), rules=rules))
            if n is not None:
                cluster = [n]
    return sorted(out, key=lambda x: x["messages"][0])
