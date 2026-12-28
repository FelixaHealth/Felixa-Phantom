"""Demo data: three short chats of invented people with finished checks, so every trial of Felixa Phantom opens with something to explore. It loads by itself
when a trial workspace is created.

The chats are in `sample_data/`: 10 to 59 messages each, from at most 10 invented people, so every writer gets an alias and a Parent ID like in any upload.
They are read by the Word rules engine, which needs no model and sends nothing anywhere, so the demo works on every deployment and costs nothing. Each
environment is checked several times as its chat grows, and each check is dated a week after the one before, so the trend, progress, forecast and
de-escalation pages have a history to draw. The environments carry "(demo)" in their name."""
import datetime
import json
from pathlib import Path

import communities
import pipeline
import rules
import store
from vibe_check import ingest
from vibe_check.common import parse_ts

DATA = Path(__file__).resolve().parent / 'sample_data'
NAME = 'Night Owls Community (demo)'
TEAM = 'Guild Officers (demo)'
FORUM = 'Open Forum (demo)'
NAMES = (NAME, TEAM, FORUM)

# The demo a workspace may still hold from before: its name, its member count, and the environment that takes its place.
EARLIER = {NAME: (100, NAME), 'Harbour Support Team (demo)': (12, TEAM), FORUM: (340, FORUM)}
EVERY_NAME = frozenset(NAMES) | frozenset(EARLIER)

def newest() -> datetime.date:
    """The day of the newest check of every demo workplace: today, so the demo always looks current."""
    return datetime.date.today()


WORKPLACES = [
    dict(name=NAME, kind='Online community', area='Gaming', channel='Discord', members=8, checks=5, goals=['Is my community healthy?', 'How do people communicate?', 'Why are people leaving?'],
         file='sample_raid_night.csv'),
    dict(name=TEAM, kind='Team', area='Gaming', channel='Discord', members=5, checks=3, goals=['How do people communicate?', 'Is my community healthy?'],
         file='sample_officers.csv'),
    dict(name=FORUM, kind='Online community', area='Gaming', channel='Reddit', members=10, checks=4, goals=['Is my community healthy?', 'Are people engaged?'],
         file='sample_open_channel.csv'),
]


def _restamp(aid, when: str):
    """Dates the newest record of each kind to `when`: a check keeps the day its messages end, as if it had been run then."""
    with store.db() as c:
        for table in ('vibe_history', 'measure_history', 'check_facts'):
            row = c.execute(f'SELECT id, {"snapshot_json" if table != "check_facts" else "facts_json"} AS j FROM {table} WHERE analysis_id=? ORDER BY id DESC LIMIT 1', (aid,)).fetchone()
            if row:
                data = json.loads(row['j'])
                data['created_at'] = when
                c.execute(f'UPDATE {table} SET created_at=?, {"snapshot_json" if table != "check_facts" else "facts_json"}=? WHERE id=?', (when, json.dumps(data), row['id']))
        row = c.execute('SELECT id, result_json FROM vibe_runs WHERE analysis_id=? ORDER BY id DESC LIMIT 1', (aid,)).fetchone()
        if row:
            data = json.loads(row['result_json'])
            for part in (data, data.get('snapshot')):
                if isinstance(part, dict):
                    part['created_at'] = when
            c.execute('UPDATE vibe_runs SET created_at=?, result_json=? WHERE id=?', (when, json.dumps(data), row['id']))
        c.execute('UPDATE jobs SET created_at=? WHERE id=(SELECT MAX(id) FROM jobs WHERE analysis_id=?)', (when, aid))


def _so_far(units, n, i, end) -> list:
    """The chat as it stood at check `i` of `n` (the first i+1 parts of n), moved in time so that its last message is the day before `end`."""
    part = units[:-(-len(units) * (i + 1) // n)]
    shift = end - datetime.timedelta(days=1) - parse_ts(part[-1]['timestamp']).date()
    return [dict(u, timestamp=(parse_ts(u['timestamp']) + shift).isoformat(timespec='seconds')) for u in part]


def _build(spec, newest) -> int:
    aid = store.create_analysis()
    store.update_analysis(aid, subject_type=spec['kind'], person_name=spec['name'], person_role=spec['area'], channel=spec['channel'], platform=communities.from_channel(spec['channel']), user_name='Demo owner',
                          user_role='Owner or founder', members=spec['members'], goals_json=json.dumps(spec['goals']), goal_text='', status='ready')
    units = ingest.units_from_file(str(DATA / spec['file']), label=spec['file'], clean=False)
    for i in range(spec['checks']):
        end = newest - datetime.timedelta(days=7 * (spec['checks'] - 1 - i))           # a check a week, every environment's newest on the same day
        store.new_check(aid)                                                          # a new check starts from nothing; the numbers of earlier ones stay
        store.update_analysis(aid, engine=rules.ENGINE)
        store.add_upload(aid, 'sample chat', _so_far(units, spec['checks'], i, end), f'demo-{spec["name"]}-{i}')
        jid = store.create_job(aid, 'full')
        pipeline.run_job(jid, aid, 'full')
        _restamp(aid, datetime.datetime.combine(end, datetime.time(18)).isoformat(timespec='seconds'))
    return aid


def _only_demo(aid) -> bool:
    """Whether nothing but the demo was ever added to this environment."""
    with store.db() as c:
        rows = c.execute('SELECT content_hash FROM sources WHERE analysis_id=?', (aid,)).fetchall()
    return bool(rows) and all(str(r['content_hash'] or '').startswith('demo-') for r in rows)


def renew() -> int:
    """Puts the current demo in the place of an earlier one that the person has not added anything to, and returns how many environments were replaced."""
    done = 0
    for w in store.workplace_names():
        members, name = EARLIER.get(w['name'], (None, None))
        if name and store.get_analysis(w['id'])['members'] == members and _only_demo(w['id']) and store.delete_analysis(w['id']):
            _build(next(s for s in WORKPLACES if s['name'] == name), newest())
            done += 1
    return done


def loaded() -> bool:
    """Whether this workspace already holds a demo workplace."""
    return any(w['name'] in EVERY_NAME for w in store.workplace_names())


def remove() -> int:
    """Deletes the demo workplaces and everything they hold, and returns how many went. A workplace is a demo one by its name alone."""
    return sum(1 for w in store.workplace_names() if w['name'] in EVERY_NAME and store.delete_analysis(w['id']))


def load() -> int:
    """Creates the demo environments in the current workspace, runs their checks, and returns the id of the first one."""
    ids = [_build(spec, newest()) for spec in WORKPLACES]
    return ids[0]
