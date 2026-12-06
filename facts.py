"""The numbers of one check that outlive its messages: what progress reports and forecasts are built from.

A record holds only counts, means and dates, never a message, a name or a file name. The fields are fixed by VERSION: a field is never renamed or
given another meaning inside a version, so records from different months stay comparable. A new field means a new VERSION (the reader of the
history takes what a record has). Anything a later forecast may need has to be a field here before the messages are deleted: a number that was not
kept cannot be rebuilt.

VERSION 1
  n_messages, n_rated   messages stored / messages with signal ratings
  members               distinct writers (a count; no names)
  first_day, last_day, span_days   the dated part of the conversation, UTC days (YYYY-MM-DD)
  daily                 {day: messages that day}, the most recent DAILY_CAP days
  tones                 {signal: {n, detected, mean}} for the 13 signals: rated messages, messages with a rating above 0, mean rating (0..3)
  tone_halves           {signal: [mean in the first half, mean in the second half]} of the rated messages in time order (id order without dates)
"""
import datetime
import logging
import re

import rules
import store
from vibe_check.common import parse_ts

log = logging.getLogger('bei')
VERSION = 1
DAILY_CAP = 400
SIGNALS = tuple(rules.ATTRIBUTES)
DAY = re.compile(r'\d{4}-\d{2}-\d{2}')


def _mean(values):
    return round(sum(values) / len(values), 3) if values else None


def compute(aid) -> dict:
    """The record for the messages an analysis holds now. Reads message dates and ratings, never message text."""
    with store.db() as c:
        senders = c.execute("SELECT COUNT(DISTINCT sender) n FROM communication_units WHERE analysis_id=? AND sender IS NOT NULL AND sender != ''", (aid,)).fetchone()['n']
        stamps = [r['timestamp'] for r in c.execute('SELECT timestamp FROM communication_units WHERE analysis_id=?', (aid,))]
    days = {}
    for raw in stamps:
        moment = parse_ts(raw)
        if moment:
            key = moment.strftime('%Y-%m-%d')
            days[key] = days.get(key, 0) + 1
    recent = dict(sorted(days.items())[-DAILY_CAP:])
    rated = store.rated_units(aid)

    def order(u):
        moment = parse_ts(u['timestamp'])
        return (0, moment.timestamp(), u['id']) if moment else (1, 0, u['id'])
    ordered = sorted(rated, key=order) if rated and all(parse_ts(u['timestamp']) for u in rated) else rated
    middle = len(ordered) // 2
    tones, halves = {}, {}
    for signal in SIGNALS:
        values = [u['ratings'][signal] for u in rated if signal in u['ratings']]
        if not values:
            continue
        tones[signal] = {'n': len(values), 'detected': sum(1 for v in values if v > 0), 'mean': _mean(values)}
        first = [u['ratings'][signal] for u in ordered[:middle] if signal in u['ratings']]
        second = [u['ratings'][signal] for u in ordered[middle:] if signal in u['ratings']]
        if first and second:
            halves[signal] = [_mean(first), _mean(second)]
    record = {'version': VERSION, 'created_at': datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat(timespec='seconds'),
              'n_messages': len(stamps), 'n_rated': len(rated), 'members': senders, 'daily': recent, 'tones': tones, 'tone_halves': halves}
    if recent:
        record.update(first_day=min(days), last_day=max(days), span_days=(datetime.date.fromisoformat(max(days)) - datetime.date.fromisoformat(min(days))).days + 1)
    return record


def record(aid) -> bool:
    """Keeps the numbers of this check. One record per set of messages: a re-run replaces it. Never raises, and keeps nothing when no message is rated."""
    try:
        if not store.count_units(aid):
            return False
        data = compute(aid)
        if not data['n_rated']:
            return False
        return store.save_facts(aid, data, store.evidence_generation(aid))
    except Exception:
        log.exception('could not save the numbers of the check (analysis %s)', aid)
        return False
