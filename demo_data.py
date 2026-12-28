"""Demo data: one organization, "Demo Org", with one environment, "Env1", so every trial of Felixa Phantom opens with something to explore. It loads by itself
when a trial workspace is created.

Env1 holds two folders. "Sample Chat" has three short chats of invented people with finished checks; "Sample Voice" is where voice recordings go.
The chats are in `sample_data/`: 10 to 59 messages each, from at most 10 invented people, so every writer gets an alias and a Parent ID like in any upload.
They are read by the Word rules engine, which needs no model and sends nothing anywhere, so the demo works on every deployment and costs nothing. The
environment is checked several times as its chats grow, and each check is dated a week after the one before, so the trend, progress, forecast and
de-escalation pages have a history to draw."""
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
ORG = 'Demo Org'
NAME = 'Env1'
NAMES = (NAME,)
CHAT_FOLDER, VOICE_FOLDER = 'Sample Chat', 'Sample Voice'

# The demo environments a workspace may still hold from before, each with its member count. The current demo takes their place.
EARLIER = {'Night Owls Community (demo)': (100, 8), 'Guild Officers (demo)': (5,), 'Harbour Support Team (demo)': (12,), 'Open Forum (demo)': (340, 10)}
EVERY_NAME = frozenset(NAMES) | frozenset(EARLIER)

def newest() -> datetime.date:
    """The day of the newest check of every demo workplace: today, so the demo always looks current."""
    return datetime.date.today()


WORKPLACES = [
    dict(name=NAME, kind='Online community', area='Gaming', channel='Discord', checks=5,
         goals=['Is my community healthy?', 'How do people communicate?', 'Why are people leaving?'],
         files=['sample_raid_night.csv', 'sample_officers.csv', 'sample_open_channel.csv']),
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
                          user_role='Owner or founder', goals_json=json.dumps(spec['goals']), goal_text='', status='ready')
    chats = [ingest.units_from_file(str(DATA / name), label=f'Sample chat {k}', clean=False) for k, name in enumerate(spec['files'], 1)]
    for i in range(spec['checks']):
        end = newest - datetime.timedelta(days=7 * (spec['checks'] - 1 - i))           # a check a week, the newest on the day of loading
        store.new_check(aid)                                                          # a new check starts from nothing; the numbers of earlier ones stay
        store.update_analysis(aid, engine=rules.ENGINE)
        units = [u for k, chat in enumerate(chats) for u in _so_far(chat, spec['checks'], i, end - datetime.timedelta(days=len(chats) - 1 - k))]
        store.add_upload(aid, 'Sample chats', units, f'demo-{spec["name"]}-{i}')        # one import, so a person in two chats has one alias
        store.update_analysis(aid, members=len(set(store.people(aid).values())))
        jid = store.create_job(aid, 'full')
        pipeline.run_job(jid, aid, 'full')
        _restamp(aid, datetime.datetime.combine(end, datetime.time(18)).isoformat(timespec='seconds'))
    folder = store.add_folder(aid, CHAT_FOLDER)
    store.add_folder(aid, VOICE_FOLDER)
    for k in range(len(chats)):
        store.move_source(aid, f'Sample chat {k + 1}', folder)
    if not store.org_name():                                                           # a name the person gave stays
        store.set_setting('org_name', ORG)
    return aid


def _only_demo(aid) -> bool:
    """Whether nothing but the demo was ever added to this environment."""
    with store.db() as c:
        rows = c.execute('SELECT content_hash FROM sources WHERE analysis_id=?', (aid,)).fetchall()
    return bool(rows) and all(str(r['content_hash'] or '').startswith('demo-') for r in rows)


def _is_demo(w) -> bool:
    """Whether a workplace is a demo one. An earlier demo is known by its name; "Env1" is a name a person may use too, so it also has to hold nothing but the demo."""
    return w['name'] in EARLIER or (w['name'] == NAME and _only_demo(w['id']))


def renew() -> int:
    """Puts the current demo in the place of earlier ones that the person has not added anything to, and returns how many environments were replaced."""
    done = 0
    for w in store.workplace_names():
        members = EARLIER.get(w['name'])
        if members and store.get_analysis(w['id'])['members'] in members and _only_demo(w['id']) and store.delete_analysis(w['id']):
            done += 1
    if done and not any(w['name'] == NAME for w in store.workplace_names()):
        load()
    return done


def loaded() -> bool:
    """Whether this workspace already holds a demo workplace."""
    return any(_is_demo(w) for w in store.workplace_names())


def remove() -> int:
    """Deletes the demo workplaces and everything they hold, and returns how many went."""
    gone = sum(1 for w in store.workplace_names() if _is_demo(w) and store.delete_analysis(w['id']))
    if gone and not store.workplace_names() and store.org_name() == ORG:
        store.set_setting('org_name', '')
    return gone


def load() -> int:
    """Creates the demo environments in the current workspace, runs their checks, and returns the id of the first one."""
    ids = [_build(spec, newest()) for spec in WORKPLACES]
    return ids[0]
