"""What the Radar screen draws: for every message, which things were detected in it. The chat's own order is the time axis. Nothing new is read by a model;
the readings are the ones the other screens use."""
from __future__ import annotations

import hermit_safety
import high_risk
import measures
import safety_module
import store

# name, and whether an analysis (the model's ratings) is needed to detect it
KINDS = (('Heated', True), ('Toxic', False), ('High Risk', False))
MAX_TEXT = 240


def _toxic_uids(units) -> set:
    if not hermit_safety.AVAILABLE or not units:
        return set()
    try:
        safety = hermit_safety.felixa_safety.analyze_all(hermit_safety._prepared(units))['safety']
    except Exception:                                      # a failure never stops a page
        return set()
    return {int(n) for m in (safety.get('toxic') or {}).get('matches', []) for n in (m.get('messages') or [])}


def _high_risk_uids(aid) -> set:
    """The messages the High Risk screen lists, so the two screens always agree."""
    return set(high_risk.build(aid, safety_module.build(aid) if safety_module.AVAILABLE else None)['uids'])


def build(aid) -> dict:
    """{'kinds': [names], 'messages': [[found (one bit per kind), when, who, text]], 'rated': bool}."""
    units = store.units_for(aid) or []
    rated = {u['id']: u for u in store.rated_units(aid)}
    flagged = _high_risk_uids(aid) if units else set()
    toxic = _toxic_uids(units)
    messages = []
    for u in units:
        r = rated.get(u['id'])
        f = measures.message_flags(r['ratings'], r.get('tracks')) if r else {}
        found = (f.get('heated'), u['id'] in toxic, u['id'] in flagged)
        messages.append([sum(1 << i for i, x in enumerate(found) if x), str(u.get('timestamp') or '')[:16].replace('T', ' '),
                         str(u.get('sender') or u.get('actor_role') or ''), ' '.join(str(u.get('text') or '').split())[:MAX_TEXT]])
    return {'kinds': [name for name, _ in KINDS], 'messages': messages, 'rated': bool(rated)}
