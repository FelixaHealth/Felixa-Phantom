"""Demo data: one organization, one environment and two folders, with finished checks, so every trial of Felixa Phantom opens with something to explore. It
loads by itself when a trial workspace is created.

The organization is "Demo Org" and its environment "Env1". The folder "Sample Chat" holds three short chats of invented people from `sample_data/`: 10 to 59
messages each, from at most 10 people, so every writer gets an alias and a Parent ID like in any upload. The folder "Sample Voice" holds one written voice
conversation, with speakers and times and no sound. The chats are read by the Word rules engine, which needs no model and sends nothing anywhere, so the
demo works on every deployment and costs nothing. Env1 is checked once for each chat as they arrive, each check dated a week after the one before, so the
trend, progress, forecast and de-escalation pages have a history to draw."""
import datetime
import json
from pathlib import Path

import communities
import pipeline
import recordings
import rules
import store
from vibe_check import ingest
from vibe_check.common import parse_ts

DATA = Path(__file__).resolve().parent / 'sample_data'
ORG = 'Demo Org'
NAME = 'Env1'
NAMES = (NAME,)
CHAT_FOLDER, VOICE_FOLDER, VOICE = 'Sample Chat', 'Sample Voice', 'Sample Voice 1'

# The environments of demos a workspace may still hold from before.
EVERY_NAME = frozenset({'Night Owls Community (demo)', 'Guild Officers (demo)', 'Harbour Support Team (demo)', 'Open Forum (demo)'})

def newest() -> datetime.date:
    """The day of the newest check of every demo workplace: today, so the demo always looks current."""
    return datetime.date.today()


CHATS = (('Raid night', 'sample_raid_night.csv'), ('Officers', 'sample_officers.csv'), ('Open channel', 'sample_open_channel.csv'))
WORKPLACES = [
    dict(name=NAME, kind='Online community', area='Gaming', channel='Discord', members=15, goals=['Is my community healthy?', 'How do people communicate?', 'Why are people leaving?'],
         chats=CHATS, folder=CHAT_FOLDER, voice=(VOICE_FOLDER, VOICE, 'sample_voice.json')),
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


def _so_far(units, size, end) -> list:
    """The first `size` messages, moved in time so that the last of them is the day before `end`."""
    part = units[:size]
    shift = end - datetime.timedelta(days=1) - parse_ts(part[-1]['timestamp']).date()
    return [dict(u, timestamp=(parse_ts(u['timestamp']) + shift).isoformat(timespec='seconds')) for u in part]


def _build(spec, newest) -> int:
    aid = store.create_analysis()
    store.update_analysis(aid, subject_type=spec['kind'], person_name=spec['name'], person_role=spec['area'], channel=spec['channel'], platform=communities.from_channel(spec['channel']), user_name='Demo owner',
                          user_role='Owner or founder', members=spec['members'], goals_json=json.dumps(spec['goals']), goal_text='', status='ready')
    units, sizes = [], []
    for label, name in spec['chats']:                                                 # the chats arrive one after another, and each arrival is checked
        units += ingest.units_from_file(str(DATA / name), label=label, clean=False)
        sizes.append(len(units))
    for i, size in enumerate(sizes):
        end = newest - datetime.timedelta(days=7 * (len(sizes) - 1 - i))              # a check a week
        store.new_check(aid)                                                          # a new check starts from nothing; the numbers of earlier ones stay
        store.update_analysis(aid, engine=rules.ENGINE)
        store.add_upload(aid, 'sample chats', _so_far(units, size, end), f'demo-{spec["name"]}-{i}')
        jid = store.create_job(aid, 'full')
        pipeline.run_job(jid, aid, 'full')
        _restamp(aid, datetime.datetime.combine(end, datetime.time(18)).isoformat(timespec='seconds'))
    chats = store.add_folder(aid, spec['folder'])
    with store.db() as c:                                                             # the chats and their analytics are kept in their folder
        c.execute('UPDATE communication_units SET folder_id=? WHERE analysis_id=?', (chats, aid))
        c.execute('UPDATE measure_history SET folder_id=? WHERE analysis_id=?', (chats, aid))
    if spec.get('voice'):
        folder, title, name = spec['voice']
        lines = json.loads((DATA / name).read_text(encoding='utf-8'))
        made = newest - datetime.timedelta(days=1)                                    # the day the newest chat ends
        rid = recordings.save(aid, title, store.add_folder(aid, folder), made.isoformat(), lines[-1][0] + 2, '', None, f'demo-{title}', lines)
        with store.db() as c:
            c.execute('UPDATE recordings SET created_at=? WHERE id=?', (f'{made.isoformat()} 17:00:00', rid))
    return aid


def _only_demo(aid) -> bool:
    """Whether the environment holds demo material and nothing the person added."""
    with store.db() as c:
        marks = [r['content_hash'] for r in c.execute('SELECT content_hash FROM sources WHERE analysis_id=?', (aid,))]
        marks += [r['digest'] for r in c.execute('SELECT digest FROM recordings WHERE analysis_id=?', (aid,))]
    return bool(marks) and all(str(m or '').startswith('demo-') for m in marks)


def _demo_ids() -> list:
    return [w['id'] for w in store.workplace_names() if _only_demo(w['id'])]


def loaded() -> bool:
    """Whether this workspace holds the demo, untouched by anything of the person's own."""
    return bool(_demo_ids())


def _name_org():
    if not store.org_name():
        store.set_setting('org_name', ORG)


def remove() -> int:
    """Deletes the demo environments and everything they hold, and returns how many went. One the person added something to is theirs and stays."""
    gone = sum(1 for aid in _demo_ids() if store.delete_analysis(aid))
    if gone and store.org_name() == ORG:
        store.set_setting('org_name', '')
    return gone


def renew() -> int:
    """Puts the current demo in the place of an earlier one that the person has not added anything to, and returns how many environments went."""
    gone = sum(1 for w in store.workplace_names() if w['name'] in EVERY_NAME and _only_demo(w['id']) and store.delete_analysis(w['id']))
    if gone:
        _name_org()
        _build(WORKPLACES[0], newest())
    return gone


def load() -> int:
    """Creates the demo organization in the current workspace, runs its checks, and returns the id of its environment."""
    _name_org()
    return _build(WORKPLACES[0], newest())
