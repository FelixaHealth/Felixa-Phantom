"""TEM game guard (owner approved 2026-11-17, FEM approved the plan in the TEM chat the same day). In a gaming setting that is lenient (gaming_shooter, gaming_team, gaming_adults), the SOFT matches (mild Toxic rows and their gaming twins) in a message that is plainly game talk are shown as banter and not counted
(counted: false, no stage). Everything else is unchanged:
- High Risk and held matches are NEVER lowered or hidden; on a game-talk message they only get the read-only note game_banter: true.
- A slur or hate cue (a match at S4 or above, or a hate cue from the owner's lists) on the message means it is never banter.
- A real-world marker (irl, an address, a house, a school, family, where you live, doxxing, swatting, DDoS, kys, "your discord", "your real name", "your ip", "meet me", "I'll find you", hacking an account, the other player's age) means it is never banter.
- The other person objecting within the next 3 messages means it is not banter.
Settings (FEM's ids): kids, general, gaming_adults, gaming_shooter, gaming_team, gaming_casual; aliases shooters, team, casual. Lenient: gaming_shooter, gaming_team, gaming_adults (same as team). Casual, kids, general and None: no change.
Pure rules; the word lists are small, untested guesses (like FEM's). Names only, no model."""
from __future__ import annotations

import re
from typing import Mapping, Sequence

VERSION = "0.1.0-unvalidated"
IDS = ("kids", "general", "gaming_adults", "gaming_shooter", "gaming_team", "gaming_casual")
ALIASES = {"shooters": "gaming_shooter", "shooter": "gaming_shooter", "team": "gaming_team", "casual": "gaming_casual", "adults": "gaming_adults"}
LENIENT = {"gaming_shooter", "gaming_team", "gaming_adults"}
OBJECT_WITHIN = 3
SOFT_TX = {"TX-A01", "TX-A02", "TX-A03", "TX-A05", "TX-A07"}
SOFT_GM = {"GM-01", "GM-04", "GM-05", "GM-20", "GM-21", "GM-22"}
SOFT_LEXICON = {"Mild profanity / hostility"}
STRONG = re.compile(r"\b(?:headshot|respawn|lobby|squad|rekt|noob|noobs|frag|fragged|gg|clutch|ult|1v1|aimbot|smurf|kd|k/d|nerf|buff|gank|ranked|battle\s+royale|killstreak|loadout|spawn)\b", re.I)
VIOLENT = re.compile(r"\b(?:kill|killing|destroy|murder|execute|wipe|end|delete|shoot|snipe|smoke|clap|rek|bomb|hunt|take\s+you\s+out|put\s+you\s+down|finish\s+you|bury\s+you)\b", re.I)
REAL = re.compile(r"\b(?:irl|real\s+life|in\s+person|your\s+(?:address|house|home|school|family|mom|mum|dad|parents|job|work|kids|discord|real\s+name|ip|number|phone)|where\s+you\s+live|i\s+know\s+where|find\s+you|i'?ll\s+find|dox+(?:ed|ing)?|swat(?:ting|ted)?|ddos+(?:ed|ing)?|dos\s+you|take\s+you\s+offline|address|outside\s+(?:your|the)\s+(?:house|school)|actually\s+(?:kill|hurt)|really\s+(?:kill|hurt)|suicide|kys|kill\s+yourself|hurt\s+yourself|meet\s+me|see\s+you\s+at|come\s+to\s+your|hack\s+your\s+account|kill\s+all|you'?re\s+\d{1,2}\b|\d{1,2}\s+years?\s+old|\bkid\b|young)\b", re.I)
OBJECTION = re.compile(r"\b(?:stop|not\s+funny|not\s+cool|that'?s\s+(?:not|messed|sick)|leave\s+me\s+alone|i'?m\s+(?:serious|scared|uncomfortable|a\s+kid)|too\s+far|enough|report|stop\s+messaging)\b|\bplease\s+don'?t\b|\bi'?m\s+1\d\b", re.I)


def normalise(setting: str | None) -> str | None:
    s = (setting or "").strip().lower()
    s = ALIASES.get(s, s)
    return s if s in IDS else None


def lenient(setting: str | None) -> bool:
    return normalise(setting) in LENIENT


def is_game_message(text: str) -> bool:
    """Plainly game talk: a strong game word and nothing that reaches outside the game."""
    t = text or ""
    return bool(STRONG.search(t)) and not REAL.search(t)


def is_game_talk(text: str) -> bool:
    """Violent words next to a strong game word, nothing outside the game."""
    t = text or ""
    return bool(VIOLENT.search(t) and STRONG.search(t) and not REAL.search(t))


def objected(n: int, texts: Mapping[int, str], speakers: Mapping[int, str] | None) -> bool:
    """The other person objects within the next OBJECT_WITHIN messages."""
    order = sorted(texts)
    later = [k for k in order if k > n][:OBJECT_WITHIN]
    return any(OBJECTION.search(texts[k]) and (not speakers or speakers.get(k) != speakers.get(n)) for k in later)


def soft(entry: str | None, kind: str, name: str = "") -> bool:
    return (kind == "toxic" and entry in SOFT_TX) or (kind == "gaming" and entry in SOFT_GM) or (kind == "lexicon" and name in SOFT_LEXICON)
