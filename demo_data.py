"""Demo data: a community of 100 invented people and a small team, with finished checks, so every trial of Felixa Phantom opens with something to explore. It loads by itself when a trial workspace is created.

The messages are the invented chats in `sample_data/`. They are read by the Word rules engine, which needs no model and sends nothing anywhere, so the
demo works on every deployment and costs nothing. Each workplace is checked several times over growing stretches of its chat, and each check is dated
at the end of its stretch, so the trend, progress, forecast and de-escalation pages have a history to draw. The workplaces carry "(demo)" in their name."""
import datetime
import json
from pathlib import Path

import communities
import demo_community
import pipeline
import rules
import store
from vibe_check import ingest
from vibe_check.common import parse_ts

DATA = Path(__file__).resolve().parent / 'sample_data'
NAME = 'Night Owls Community (demo)'
TEAM = 'Harbour Support Team (demo)'
FORUM = 'Open Forum (demo)'
NAMES = (NAME, TEAM, FORUM)

def newest() -> datetime.date:
    """The day of the newest check of every demo workplace: today, so the demo always looks current."""
    return datetime.date.today()


WORKPLACES = [
    dict(name=NAME, kind='Online community', area='Gaming', channel='Discord', members=100, checks=6, goals=['Is my community healthy?', 'How do people communicate?', 'Why are people leaving?'],
         built=True),
    dict(name=TEAM, kind='Team', area='Customer service', channel='Slack', members=12, checks=3, goals=['How do people communicate?', 'Is my community healthy?'],
         files=['sample_guild_chat.csv', 'sample_team_retro.txt']),
    dict(name=FORUM, kind='Online community', area='Media and creators', channel='Reddit', members=340, checks=4, goals=['Is my community healthy?', 'Are people engaged?'],
         files=['demo_night_owls.csv']),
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


def _stretches(units, n) -> list:
    """The units cut into `n` stretches with as many messages each, oldest first, as (last day, units). A message with no date goes with the last stretch."""
    dated = sorted(((parse_ts(u['timestamp']), u) for u in units if parse_ts(u['timestamp'])), key=lambda x: x[0])
    undated = [u for u in units if not parse_ts(u['timestamp'])]
    out = []
    for i in range(n):
        part = dated[len(dated) * i // n: len(dated) * (i + 1) // n]
        if part:
            out.append((part[-1][0].date(), [u for _, u in part] + (undated if i == n - 1 else [])))
    return out


def _build(spec, newest) -> int:
    aid = store.create_analysis()
    store.update_analysis(aid, subject_type=spec['kind'], person_name=spec['name'], person_role=spec['area'], channel=spec['channel'], platform=communities.from_channel(spec['channel']), user_name='Demo owner',
                          user_role='Owner or founder', members=spec['members'], goals_json=json.dumps(spec['goals']), goal_text='', status='ready')
    if spec.get('built'):
        units = demo_community.build(newest)                                          # 100 invented people, six weeks, one story
    else:
        units = [u for name in spec['files'] for u in ingest.units_from_file(str(DATA / name), label=name, clean=False)]
    parts = _stretches(units, spec['checks'])
    for i, (_, mine) in enumerate(parts):
        end = newest - datetime.timedelta(days=7 * (len(parts) - 1 - i))               # a check a week, every workplace's newest on the same day
        store.new_check(aid)                                                          # a new check starts from nothing; the numbers of earlier ones stay
        store.update_analysis(aid, engine=rules.ENGINE)
        store.add_upload(aid, 'demo community chat' if spec.get('built') else (spec['files'][0] if len(spec['files']) == 1 else 'chat export'), mine, f'demo-{spec["name"]}-{i}')
        jid = store.create_job(aid, 'full')
        pipeline.run_job(jid, aid, 'full')
        _restamp(aid, datetime.datetime.combine(end, datetime.time(18)).isoformat(timespec='seconds'))
    return aid


def loaded() -> bool:
    """Whether this workspace already holds a demo workplace."""
    return any(w['name'] in NAMES for w in store.workplace_names())


def remove() -> int:
    """Deletes the demo workplaces and everything they hold, and returns how many went. A workplace is a demo one by its name alone."""
    return sum(1 for w in store.workplace_names() if w['name'] in NAMES and store.delete_analysis(w['id']))


def load() -> int:
    """Creates the demo workplaces in the current workspace, runs their checks, and returns the id of the first one."""
    ids = [_build(spec, newest()) for spec in WORKPLACES]
    return ids[0]
