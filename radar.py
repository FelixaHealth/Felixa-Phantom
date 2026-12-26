"""What the Radar screen draws: every message with its writer and how hot it is. Nothing new is read by a model; the levels come from the readings the other screens use."""
from __future__ import annotations

import hermit_safety
import measures
import safety_module
import store

LEVELS = ('Calm', 'Heated', 'Very heated', 'Toxic', 'High Risk')
MAX_TEXT = 240


def _toxic_uids(units) -> set:
    if not hermit_safety.AVAILABLE or not units:
        return set()
    try:
        safety = hermit_safety.felixa_safety.analyze_all(hermit_safety._prepared(units))['safety']
    except Exception:                                      # a failure never stops a page
        return set()
    return {int(n) for m in (safety.get('toxic') or {}).get('matches', []) for n in (m.get('messages') or [])}


def build(aid) -> dict:
    """{'people': [names, busiest first], 'messages': [[person index, level 0..4, time, text]], 'rated': bool}."""
    units = store.units_for(aid) or []
    ratings = {u['id']: u['ratings'] for u in store.rated_text_units(aid)}
    flagged = safety_module.flagged_uids(aid) if units else set()
    toxic = _toxic_uids(units)
    names = [str(u.get('sender') or u.get('actor_role') or 'speaker') for u in units]
    count: dict = {}
    for n in names:
        count[n] = count.get(n, 0) + 1
    people = sorted(count, key=lambda n: (-count[n], n))
    place = {n: i for i, n in enumerate(people)}
    messages = []
    for u, name in zip(units, names):
        r = ratings.get(u['id'])
        level = 0
        if r and measures.message_flags(r)['heated']:
            level = 2 if max((r.get(a) or 0) for a in (*measures.OVERT, 'Agitated')) >= 3 else 1
        if u['id'] in toxic:
            level = 3
        if u['id'] in flagged:
            level = 4
        messages.append([place[name], level, str(u.get('timestamp') or '')[11:16], ' '.join(str(u.get('text') or '').split())[:MAX_TEXT]])
    return {'people': people, 'messages': messages, 'rated': bool(ratings)}
