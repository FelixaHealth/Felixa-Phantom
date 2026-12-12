"""Hermit's High Risk word rules, read on the messages of a workplace, next to the FBSI detectors.

The package `felixa_safety/` is copied from Felixa-Hermit (engine/server/ptb_app/felixa_safety) unchanged. This file only feeds it the messages of one workplace and turns what it finds into
the behaviours of the High Risk page. It adds to what the page finds and takes nothing away. It runs on this computer, in memory, and keeps nothing (the AI reading of Hermit is not part of it:
only the literal word rules run). Held, never live; questions, never verdicts; unvalidated."""
from __future__ import annotations

import config
import store
from vibe_check.common import parse_ts

try:
    import felixa_safety
    AVAILABLE = True
except Exception:                       # pragma: no cover - depends on the machine
    AVAILABLE = False

# what a finding is called on the High Risk page: the title Hermit gives it -> the behaviour of the 45
BEHAVIOUR = {
    'Explicit intimidation for compliance': 'Intimidation', 'Blackmail or exposure threat': 'Blackmail', 'Compromising disclosure used as leverage': 'Blackmail',
    'Punishment for refusal': 'Coercion', 'Conditional acceptance or affection': 'Manipulation', 'Isolation from trusted support': 'Social Exclusion',
    'Monitoring and ownership demands': 'Coercion', 'Debt used as coercive leverage': 'Coercion', 'Pressure escalates after boundary': 'Coercion',
    'Restricted ability to exit': 'Coercion', 'Humiliation to enforce obedience': 'Public Humiliation', 'Forced secrecy around a harmful request': 'Manipulation',
    'Name-calling': 'Personal Attacks', 'Profanity aimed at a person': 'Profanity', 'Shouting and flooding': 'Aggression', 'Wishing someone harm': 'Aggression',
    'Telling someone to go away': 'Personal Attacks', 'Mocking looks, voice, age, accent or health': 'Bullying', 'Mocking a mistake or a loss': 'Bullying', 'Worthlessness talk': 'Bullying',
    'Contact continues after "stop"': 'Harassment', 'Sexual remarks': 'Sexual Harassment', 'One person targeted over time': 'Bullying', "Posting someone's private details": 'Doxxing',
    "Throwing someone's own words back": 'Personal Attacks', 'Calling in a crowd': 'Coordinated Attacks', 'Slurs and demeaning group labels': 'Hate Speech', 'Stereotype jokes': 'Hate Speech',
    'Dehumanising comparison': 'Dehumanization', '"Go back where you came from"': 'Xenophobia', 'Mocking language or accent': 'Xenophobia', 'Blaming a group': 'Hate Speech',
}
DETECTOR = {'D01': 'Threats'}          # a direct threat
READS = set(BEHAVIOUR.values()) | set(DETECTOR.values())
_CACHE: dict = {}


def _prepared(units):
    timed = bool(units) and all(parse_ts(u.get('timestamp')) is not None for u in units)
    return [{'i': int(u['id']), 'label': str(u.get('sender') or u.get('actor_role') or 'speaker'), 'text': u.get('text') or '',
             't': parse_ts(u.get('timestamp')).replace(tzinfo=__import__('datetime').timezone.utc).timestamp() if timed else None} for u in units]


def build(aid) -> dict:
    """{'items': [{'behaviour', 'name', 'held', 'uids'}], 'by_behaviour': {behaviour: [uid]}}. Empty when the rules are not installed."""
    out = {'items': [], 'by_behaviour': {}, 'available': AVAILABLE}
    if not AVAILABLE:
        return out
    units = store.units_for(aid) or []
    key = (str(config.db_path()), aid, len(units), units[-1]['id'] if units else 0, store.evidence_generation(aid))     # the workspace too: another visit can have the same numbers
    if key in _CACHE:
        return _CACHE[key]
    if units:
        try:
            safety = felixa_safety.analyze_all(_prepared(units))['safety']
        except Exception:                                          # a failure never stops a page
            safety = {'matches': [], 'toxic': {'matches': []}}
        found = [x for x in safety.get('matches', []) if x.get('valence') == 'risk'] + list((safety.get('toxic') or {}).get('matches', []))
        for x in found:
            name = x.get('alert_name') or x.get('name') or ''
            beh = DETECTOR.get(x.get('detector')) or BEHAVIOUR.get(name)
            uids = sorted(set(x.get('messages') or []))
            if beh and uids:
                out['items'].append({'behaviour': beh, 'name': name, 'held': bool(x.get('held')), 'status': x.get('status') or '', 'uids': uids, 'id': x.get('id') or ''})
                out['by_behaviour'].setdefault(beh, [])
                out['by_behaviour'][beh] = sorted(set(out['by_behaviour'][beh]) | set(uids))
    _CACHE.clear() if len(_CACHE) > 20 else None
    _CACHE[key] = out
    return out
