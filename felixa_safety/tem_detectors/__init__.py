"""TEM detectors: first stand-alone readers for the pattern list. Held, unvalidated, never an alert.

read_chat(rows, hostile_events=None, stops=None, allow=()) returns
  gaming   matches in the shape TEM already accepts, {"gaming_id", "messages", "name"}, plus "stage" and numbers-only
           "evidence": feed them to tem.read(safety, gaming=...)
  stops    numbers of messages that are a stop request or an objection: feed them to tem.read(..., stops=...)
  signals  hostility loops, blame on one person, withdrawal and warmth drain: for FEM, message numbers and counts only
  suppressed  hostile events that look like friendly banter (advisory: TEM may downgrade them)

hostile_events is optional: [{"n": message number, "stage": 2 to 4}] taken from TEM's own matches (a first
tem.read pass without gaming). With it the group detectors (pile-on, loop, banter, blame, withdrawal) run too.
Nothing in the output is a quoted word or a score per person. Behaviour on made-up sentences, not accuracy.
"""
from __future__ import annotations

from . import coercion, flood, phrases, private_data, social, warmth
from .common import NAMES, STAGE, VERSION, find_stops, normalise

__all__ = ["read_chat", "VERSION", "NAMES", "STAGE", "READS"]

READS = ("GM-01", "GM-06", "GM-09", "GM-11", "GM-14", "GM-15", "GM-16", "GM-17", "GM-21", "GM-31", "GM-33", "GM-46", "GM-47", "GM-48", "GM-49")          # the library entries these readers can produce (a test checks it)

LIMITS = [
    "Rules written for made-up chats and checked only on made-up sentences: a miss is expected, and a match is something for a person to check, never a conclusion about anyone.",
    "Names, message numbers and counts only. No quoted word, no writer label, no score per person.",
    "These readers use the library's ids (see common.py): the first drafts proposed GM-20 to GM-26, which were already taken here.",
    "Slurs, hate wording and general insults stay in the word layer (tem_lexicon, the Toxic library). Sarcasm, banter against bullying, contempt in voice and grooming trajectories need a language model and a person.",
]


def _one_per_message(matches: list[dict]) -> list[dict]:
    """TEM shows one message once, at its highest stage: keep the highest single-message match per message."""
    best: dict[int, dict] = {}
    for m in matches:
        if len(m["messages"]) == 1:
            n = m["messages"][0]
            if n not in best or m["stage"] > best[n]["stage"]:
                best[n] = m
    keep = [m for m in matches if len(m["messages"]) != 1 or best[m["messages"][0]] is m]
    return sorted(keep, key=lambda m: (m["messages"][0], m["gaming_id"]))


def read_chat(rows, *, hostile_events=None, stops=None, allow=()) -> dict:
    msgs = normalise(rows)
    found = sorted(set(find_stops(msgs)) | {int(s) for s in (stops or []) if str(s).lstrip("-").isdigit()})
    gaming = (flood.detect(msgs, allow=allow) + private_data.detect(msgs) + coercion.detect(msgs)
              + phrases.detect(msgs, stops=found) + social.calls_to_pile_on(msgs))
    signals: list[dict] = []
    suppressed: set[int] = set()
    events = social.attach(hostile_events or [], msgs)
    if events:
        suppressed = social.banter(events, msgs)
        kept = [e for e in events if e["n"] not in suppressed]
        gaming += social.pile_ons(kept)
        signals += social.loops(kept) + social.scapegoating(kept, msgs) + warmth.withdrawal(kept, msgs)
    signals += warmth.drain(msgs)
    return {"version": VERSION, "gaming": _one_per_message(gaming), "stops": found, "signals": signals,
            "suppressed": sorted(suppressed), "limits": LIMITS}
