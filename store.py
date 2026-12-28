"""SQLite storage for Felixa Phantom.

The schema is the original FELIXA schema (analyses, sources, communication_units, unit_ratings,
behavior_metrics, findings) plus `jobs`, `vibe_runs`, `alongside_runs` (what Ollama found while reading alongside) and the two tables of earlier checks, `vibe_history` and `measure_history`. An existing
felixa.db opens as is: missing tables and columns are added, nothing is dropped.

What outlives the messages. Delete evidence and results (`clear_evidence`) and New check (`new_check`) remove the messages and every result built from
them, and keep the analysis details (name, role, goals) and the numbers of earlier checks (scores and counts, never messages, names or file names), so the next
check can show what moved:
  vibe_history      the scores and counts of each Vibe Check; every source only as a fingerprint (see fingerprint_history and vibe_check.forecast.source_key)
  measure_history   the scores and counts of Measures over time for each check, and the names of the settings used (model, sensitivity, review period);
                    a record is checked against the allow-list MEASURE_FIELDS when it is written and again when it is read
  check_facts       the fixed, versioned numbers of each check (see facts.py): volume per day, tone counts and means, first/second half means; no text at all
A table added later that could hold a message, a person's name or a file name has to be cleared in `clear_evidence`.
"""
import contextlib
import datetime
import json
import math
import os
import re
import secrets
import time
import sqlite3
import threading

import communities
import config
from vibe_check.common import parse_ts
from vibe_check.forecast import source_key

SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  subject_type TEXT,
  goals_json TEXT DEFAULT '[]',
  goal_text TEXT,
  person_name TEXT,
  person_role TEXT,
  organization TEXT,
  profile_url TEXT,
  success_metric TEXT,
  success_unit TEXT,
  current_value REAL,
  target_value REAL,
  direction TEXT DEFAULT 'increase',
  period_start TEXT,
  period_end TEXT,
  public_discovery INTEGER DEFAULT 0,
  audience_analysis INTEGER DEFAULT 0,
  status TEXT DEFAULT 'draft',
  ai_summary TEXT,
  ai_recommendations TEXT,
  model_used TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS folders(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  analysis_id INTEGER NOT NULL,
  parent_id INTEGER,
  name TEXT NOT NULL,
  icon TEXT,
  color TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sources(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  analysis_id INTEGER NOT NULL,
  source_type TEXT NOT NULL,
  label TEXT,
  value TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS recordings(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  analysis_id INTEGER NOT NULL,
  folder_id INTEGER,
  name TEXT NOT NULL,
  recorded TEXT,
  seconds REAL,
  mime TEXT,
  audio BLOB,
  digest TEXT,
  lines TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS communication_units(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  analysis_id INTEGER NOT NULL,
  external_id TEXT,
  actor_role TEXT,
  source_type TEXT DEFAULT 'UPLOAD',
  source_label TEXT,
  timestamp TEXT,
  text TEXT NOT NULL,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS unit_ratings(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  unit_id INTEGER NOT NULL,
  attribute TEXT NOT NULL,
  rating INTEGER NOT NULL,
  rationale TEXT,
  UNIQUE(unit_id, attribute)
);
CREATE TABLE IF NOT EXISTS behavior_metrics(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  analysis_id INTEGER NOT NULL,
  attribute TEXT NOT NULL,
  n INTEGER NOT NULL,
  sum_rating REAL NOT NULL,
  detected_n INTEGER NOT NULL,
  present_sum REAL NOT NULL,
  fas REAL,
  detection_rate REAL,
  expression_strength REAL,
  UNIQUE(analysis_id, attribute)
);
CREATE TABLE IF NOT EXISTS findings(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  analysis_id INTEGER NOT NULL,
  finding_type TEXT,
  title TEXT,
  body TEXT,
  confidence_label TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS jobs(
  id INTEGER PRIMARY KEY,
  analysis_id INTEGER,
  kind TEXT,
  status TEXT,
  message TEXT,
  result TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS vibe_runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  analysis_id INTEGER NOT NULL,
  job_id INTEGER,
  status TEXT,
  result_json TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS alongside_runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  analysis_id INTEGER NOT NULL,
  job_id INTEGER,
  result_json TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS vibe_history(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  analysis_id INTEGER NOT NULL,
  created_at TEXT,
  snapshot_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS measure_history(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  analysis_id INTEGER NOT NULL,
  created_at TEXT,
  snapshot_json TEXT NOT NULL,
  gen INTEGER
);
CREATE TABLE IF NOT EXISTS check_facts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  analysis_id INTEGER NOT NULL,
  created_at TEXT,
  gen INTEGER,
  version INTEGER NOT NULL,
  facts_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_checkfacts_analysis ON check_facts(analysis_id);
CREATE TABLE IF NOT EXISTS offences(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  analysis_id INTEGER NOT NULL,
  person TEXT NOT NULL,
  code TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT '',
  day TEXT NOT NULL,
  ref TEXT NOT NULL,
  confirmed_at TEXT DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(analysis_id, ref)
);
CREATE TABLE IF NOT EXISTS app_settings(
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS web_sessions(
  key TEXT PRIMARY KEY,
  ends REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_measurehist_analysis ON measure_history(analysis_id);
CREATE INDEX IF NOT EXISTS idx_units_analysis ON communication_units(analysis_id);
CREATE TABLE IF NOT EXISTS unit_tracks(
  unit_id INTEGER NOT NULL,
  track TEXT NOT NULL,
  flag INTEGER NOT NULL,
  UNIQUE(unit_id, track)
);
CREATE INDEX IF NOT EXISTS idx_ratings_unit ON unit_ratings(unit_id);
CREATE INDEX IF NOT EXISTS idx_jobs_analysis ON jobs(analysis_id);
CREATE INDEX IF NOT EXISTS idx_vibe_analysis ON vibe_runs(analysis_id);
CREATE INDEX IF NOT EXISTS idx_alongside_analysis ON alongside_runs(analysis_id);
CREATE INDEX IF NOT EXISTS idx_vibehist_analysis ON vibe_history(analysis_id);
"""

# Columns added after the original schema. Older databases gain them on start.
ADDED_COLUMNS = {'analyses': [('vibe_sensitivity', "TEXT DEFAULT 'medium'"), ('rated_units_total', 'INTEGER'), ('channel', 'TEXT'), ('user_name', 'TEXT'),
                              ('user_role', 'TEXT'), ('check_volume', 'INTEGER'), ('incognito', 'INTEGER DEFAULT 0'), ('engine', 'TEXT'), ('period_tz', 'INTEGER'), ('cloud_ok', 'INTEGER DEFAULT 0'), ('ollama_alongside', 'INTEGER'),
                              ('members', 'INTEGER'), ('time_zone', 'TEXT'), ('skip_sources', 'TEXT'), ('wid', 'TEXT'), ('icon', 'TEXT'), ('color', 'TEXT'), ('platform', 'TEXT'), ('connection', "TEXT DEFAULT 'upload'"), ('age_group', 'TEXT'), ('env_type', 'TEXT'), ('sens_reason', 'TEXT'),
                              ('policies_json', 'TEXT'), ('setup_json', 'TEXT'), ('research_json', 'TEXT'),
                              ('run_json', 'TEXT'), ('verdicts_json', 'TEXT'), ('run_folder', 'INTEGER')], 'jobs': [('cancel_requested', 'INTEGER DEFAULT 0')],
                 'sources': [('content_hash', 'TEXT')], 'measure_history': [('gen', 'INTEGER'), ('folder_id', 'INTEGER')],
                 'communication_units': [('sender', 'TEXT'), ('reply_to', 'TEXT'), ('reading', 'TEXT'), ('folder_id', 'INTEGER'), ('person', 'TEXT')]}


@contextlib.contextmanager
def db():
    """One connection per unit of work: commits on success, rolls back on error, always closes.
    secure_delete makes SQLite overwrite what is deleted with zeros. Without it, a build that is not compiled with it on (Ubuntu's is)
    only marks the space free, and the text of a deleted message stays in the file."""
    c = sqlite3.connect(config.db_path(), timeout=15)
    c.row_factory = sqlite3.Row
    try:
        c.execute('PRAGMA secure_delete=ON')
        c.execute('PRAGMA journal_mode=WAL')
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()


def init_db():
    with db() as c:
        c.executescript(SCHEMA)
        for table, cols in ADDED_COLUMNS.items():
            have = {r['name'] for r in c.execute(f'PRAGMA table_info({table})')}
            for name, decl in cols:
                if name not in have:
                    c.execute(f'ALTER TABLE {table} ADD COLUMN {name} {decl}')
        for r in c.execute('SELECT id FROM analyses WHERE wid IS NULL').fetchall():       # a workplace made before the id existed gets one, for good
            c.execute('UPDATE analyses SET wid=? WHERE id=?', (new_wid(), r['id']))
        for r in c.execute("SELECT id, channel FROM analyses WHERE platform IS NULL OR platform = ''").fetchall():   # a workplace made before communities has its platform worked out from where its people talk
            c.execute('UPDATE analyses SET platform=? WHERE id=?', (communities.from_channel(r['channel']), r['id']))
        c.execute('UPDATE analyses SET incognito=0 WHERE incognito')           # there is no Incognito switch any more: names are always replaced
        fingerprint_history(c)
    with contextlib.suppress(OSError):          # the file holds the messages: owner only. The -wal and -shm files beside it take its mode
        os.chmod(config.db_path(), 0o600)


def fingerprint_history(c):
    """A snapshot saved by an earlier build names its sources, and the name would outlive a delete of the evidence: rewrites those rows with
    fingerprints (see vibe_check.forecast.source_key). A row that is not a snapshot is left as it is."""
    for row in c.execute('SELECT id, snapshot_json FROM vibe_history').fetchall():
        try:
            snap = json.loads(row['snapshot_json'])
            kept = [source_key(x) for x in snap['sources']]
        except (ValueError, KeyError, TypeError):
            continue
        if kept != snap['sources']:
            c.execute('UPDATE vibe_history SET snapshot_json=? WHERE id=?', (json.dumps({**snap, 'sources': kept}), row['id']))


def empty_log():
    """Moves the write-ahead log into the database file and truncates it. A deleted message can still sit in the log, in the page as it
    was before the delete, while another connection keeps the log from being reset (a page being served, a tool that has the file
    open). Waits two seconds at most for a reader; the log goes anyway when the last connection to the file closes."""
    with db() as c:
        c.execute('PRAGMA busy_timeout=2000')
        c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchall()


def now() -> str:
    return datetime.datetime.now().isoformat(timespec='seconds')


# ---- analyses --------------------------------------------------------------------
def analysis_columns() -> set:
    with db() as c:
        return {r['name'] for r in c.execute('PRAGMA table_info(analyses)')}


SENSITIVITIES = ('low', 'medium', 'high')


def setting(key, default=''):
    """One app-wide setting (Settings page), or `default` when it was never set."""
    with db() as c:
        row = c.execute('SELECT value FROM app_settings WHERE key=?', (key,)).fetchone()
    return row['value'] if row else default


def set_setting(key, value):
    with db() as c:
        c.execute('INSERT INTO app_settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, str(value)))


def new_wid() -> str:
    """The id the Felixa master knows a workplace by: random, 17 characters, the same for the workplace's whole life, and different on every device."""
    return 'w' + secrets.token_hex(8)


def wid_exists(wid) -> bool:
    with db() as c:
        return c.execute('SELECT 1 FROM analyses WHERE wid=?', (wid,)).fetchone() is not None


def create_analysis() -> int:
    """A new workplace, with the app-wide defaults of the Settings page: how strict the check is and whether names are removed."""
    sens = setting('default_sensitivity')
    with db() as c:
        aid = c.execute('INSERT INTO analyses(wid) VALUES(?)', (new_wid(),)).lastrowid
        if sens in SENSITIVITIES:
            c.execute('UPDATE analyses SET vibe_sensitivity=? WHERE id=?', (sens, aid))
    return aid


def create_community(name, platform, icon='', color='', connection='upload') -> int:
    """A new community of the organization: a ready workplace of the chosen platform, named by the person, with the app-wide defaults and nothing else asked.
    Returns its id; messages are added afterwards."""
    key = platform if platform in communities.BY_KEY else 'other'
    aid = create_analysis()
    ic, col = look(icon, color, 'building')
    update_analysis(aid, person_name=' '.join(str(name or '').split())[:200], platform=key, connection='live' if connection == 'live' else 'upload', channel=communities.get(key)['label'], subject_type='Online community',
                    goals_json=json.dumps(['Is my community healthy?']), goal_text='', icon=ic, color=col, status='ready')
    return aid


def get_analysis(aid):
    with db() as c:
        return c.execute('SELECT * FROM analyses WHERE id=?', (aid,)).fetchone()


def update_analysis(aid, **fields):
    """Updates named columns. Column names come from code, and are checked against the table anyway."""
    if not fields:
        return
    allowed = analysis_columns() - {'id'}
    bad = set(fields) - allowed
    if bad:
        raise ValueError('Unknown analysis column: ' + ', '.join(sorted(bad)))
    if 'channel' in fields and 'platform' not in fields and communities.from_channel(fields['channel']):       # where people talk decides the platform the pages draw
        fields['platform'] = communities.from_channel(fields['channel'])
    fields['updated_at'] = now()
    keys = list(fields)
    with db() as c:
        c.execute('UPDATE analyses SET ' + ','.join(f'{k}=?' for k in keys) + ' WHERE id=?', [fields[k] for k in keys] + [aid])


def run_record(a) -> dict | None:
    """The settings the last check of `a` ran with (see runsettings), or None for a check made before they were kept."""
    try:
        rec = json.loads(a['run_json'] or 'null') if a else None
    except (ValueError, TypeError, IndexError, KeyError):
        return None
    return rec if isinstance(rec, dict) and isinstance(rec.get('policies'), dict) else None


def run_level(a) -> str:
    """The sensitivity the tone ratings on show were read with: the record of their check, else the level set now."""
    return (run_record(a) or {}).get('tones_level') or (a['vibe_sensitivity'] if a else None) or 'medium'


def workplace_names(limit=50) -> list:
    """The workplaces that have been set up, for the side tab and the Workplaces list: id, name, icon and colour, in the order they were created."""
    with db() as c:
        return [dict(r) for r in c.execute("SELECT id, person_name AS name, icon, color FROM analyses WHERE status != 'draft' AND person_name IS NOT NULL AND person_name != '' "
                                           "ORDER BY id LIMIT ?", (limit,)).fetchall()]


def workplaces(limit=50) -> list:
    """The workplaces that have been set up, most recently touched first, each with the score of its latest Vibe Check (None before one)."""
    with db() as c:
        rows = c.execute("SELECT id, person_name, subject_type, person_role, channel, updated_at FROM analyses "
                         "WHERE status != 'draft' AND person_name IS NOT NULL AND person_name != '' ORDER BY updated_at DESC, id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for row in rows:
        vibe = latest_vibe(row['id'])
        out.append({**dict(row), 'score': vibe.get('score') if vibe and vibe.get('status') == 'ok' else None})
    return out


# ---- review period ---------------------------------------------------------------
def parse_day(value):
    """The date in a 'YYYY-MM-DD' form field, or None when it is blank. Raises ValueError for anything else."""
    text = str(value or '').strip()
    return datetime.date.fromisoformat(text) if text else None


def parse_bound(value):
    """One end of a review period as saved: 'YYYY-MM-DD' (a whole day) gives a date, 'YYYY-MM-DDTHH:MM' (a minute, in UTC) gives a datetime,
    and blank gives None. Raises ValueError for anything else."""
    text = str(value or '').strip()
    if not text:
        return None
    return datetime.date.fromisoformat(text) if len(text) == 10 else datetime.datetime.strptime(text, '%Y-%m-%dT%H:%M')


def _starts(bound):
    """The first moment a bound lets in."""
    return bound if isinstance(bound, datetime.datetime) else datetime.datetime.combine(bound, datetime.time.min)


def _ends(bound):
    """The first moment after a bound: the end of its day, or the end of its minute."""
    return bound + datetime.timedelta(minutes=1) if isinstance(bound, datetime.datetime) else datetime.datetime.combine(bound, datetime.time.min) + datetime.timedelta(days=1)


def period_of(a):
    """The review period of an analysis as (start, end), each None when not set and each a date (a whole day) or a datetime (a minute, UTC).
    Text that is not a date, and an end before its start, count as not set: older databases kept whatever the form sent, and no run
    ever used it."""
    def bound(value):
        try:
            return parse_bound(value)
        except ValueError:
            return None
    start, end = (bound(a['period_start']), bound(a['period_end'])) if a else (None, None)
    return (None, None) if start and end and _ends(end) <= _starts(start) else (start, end)


def outside_period(timestamp, period) -> bool:
    """True when a unit is dated (as UTC) before the period's start or after its end. A unit with no readable date is never outside."""
    start, end = period
    stamp = parse_ts(timestamp)
    return stamp is not None and bool((start and stamp < _starts(start)) or (end and stamp >= _ends(end)))


def skipped_sources(a) -> set:
    """The (label, type) of every source the person left unticked for this analysis. Empty means all of them are read."""
    try:
        kept = a['skip_sources'] if a else None
        return {(str(label), str(kind)) for label, kind in json.loads(kept)} if kept else set()
    except (ValueError, TypeError, KeyError, IndexError):
        return set()


def chosen_only(units, a, skip=None) -> list:
    """`units` without the unticked sources. A choice that would leave nothing (the ticked ones were removed since) counts as no choice."""
    skip = skipped_sources(a) if skip is None else skip
    if not skip:
        return units
    left = [u for u in units if (u['source_label'], u['source_type']) not in skip]
    return left or units


def count_chosen(aid) -> int:
    """How many messages the ticked sources hold."""
    a = get_analysis(aid)
    if not skipped_sources(a):
        return count_units(aid)
    return len(chosen_only(units_for(aid), a))


def period_coverage(a):
    """How the review period of analysis `a` splits its units: {'start', 'end', 'total', 'outside', 'undated', 'kept'}, or None when no
    period is set. `kept` is what an analysis reads: the units dated inside the period plus the undated ones."""
    period = period_of(a)
    if not any(period):
        return None
    with db() as c:
        rows = [dict(r) for r in c.execute('SELECT timestamp, source_label, source_type FROM communication_units WHERE analysis_id=?', (a['id'],))]
    stamps = [r['timestamp'] for r in chosen_only(rows, a)]
    outside = sum(outside_period(s, period) for s in stamps)
    return {'start': period[0], 'end': period[1], 'total': len(stamps), 'outside': outside,
            'undated': sum(parse_ts(s) is None for s in stamps), 'kept': len(stamps) - outside}


# ---- communication units ---------------------------------------------------------
UPLOAD_LOCK = threading.Lock()      # held while an uploaded file is checked against the earlier ones and stored


def units_for(aid, in_period=False) -> list:
    """The communication units of an analysis, oldest first. `in_period` leaves out what a check does not read: unticked sources and
    messages dated outside its review period."""
    with db() as c:
        units = [dict(r) for r in c.execute('SELECT * FROM communication_units WHERE analysis_id=? ORDER BY id', (aid,))]
    for u in units:
        u.pop('person', None)                    # the Parent ID goes to no engine, share or export: `people` is the one place it is read
    if in_period:
        a = get_analysis(aid)
        units = chosen_only(units, a)
        period = period_of(a)
        if any(period):
            units = [u for u in units if not outside_period(u['timestamp'], period)]
    return units


def timestamp_span(aid, skip=None):
    """(oldest, newest) of the dated messages of the ticked sources as UTC datetimes, or None when none has a readable date."""
    with db() as c:
        rows = [dict(r) for r in c.execute('SELECT timestamp, source_label, source_type FROM communication_units WHERE analysis_id=?', (aid,))]
    stamps = [parse_ts(r['timestamp']) for r in chosen_only(rows, get_analysis(aid), skip)]
    stamps = [x for x in stamps if x]
    return (min(stamps), max(stamps)) if stamps else None


def scope(aid) -> dict:
    """What an analysis covers, for the top of the results pages: {'platform', 'sources': [{'name', 'n'}], 'source_count', 'comments', 'rated', 'members', 'first', 'last', 'span', 'dated'}.
    Only the messages inside the review period count. Anything that is not known is None (members when no message names its writer, the time frame when no message has a date).
    """
    a = get_analysis(aid)
    units = units_for(aid, in_period=True)
    hidden = False                                              # names are replaced when messages are imported, so the aliases may be counted and shown
    senders = {str(u['sender']).strip() for u in units if u.get('sender')}
    by_source: dict = {}
    for u in units:
        name = u.get('source_label') or 'Upload'
        by_source[name] = by_source.get(name, 0) + 1
    stamps = [x for x in (parse_ts(u.get('timestamp')) for u in units) if x]
    first, last = (min(stamps), max(stamps)) if stamps else (None, None)
    span = ''
    if first:
        days = (last.date() - first.date()).days + 1
        span = '1 day' if days == 1 else f'{days} days' if days < 14 else f'{round(days / 7)} weeks' if days < 60 else f'{round(days / 30.4)} months'
    rated = a['rated_units_total'] if a and a['rated_units_total'] is not None else None
    sources = [] if hidden else [{'name': n, 'n': c} for n, c in sorted(by_source.items(), key=lambda kv: -kv[1])]
    members = len(senders) if senders else (a['members'] if a and a['members'] else None)
    return {'name': (a['person_name'] if a else '') or '', 'platform': (a['channel'] if a else '') or '', 'sources': sources, 'source_count': len(by_source), 'comments': len(units), 'rated': rated, 'members': members, 'members_known': bool(senders),
            'first': first.date() if first else None, 'last': last.date() if last else None, 'span': span, 'dated': len(stamps), 'hidden': hidden}


def ensure_readings(aid):
    """Reads the wording of every message of the analysis that has not been read yet, once, and saves the labels of the context rules (`context_rules`): 'mention', 'self',
    'fake_apology', or '-' for none. Only these labels leave this function: the measures still never see a message text."""
    import context_rules
    with db() as c:
        todo = c.execute('SELECT id, text FROM communication_units WHERE analysis_id=? AND reading IS NULL', (aid,)).fetchall()
        for row in todo:
            c.execute('UPDATE communication_units SET reading=? WHERE id=?', (context_rules.encode(context_rules.classify(row['text'])), row['id']))


def rated_units(aid) -> list:
    """The units of an analysis that have at least one signal rating, in upload order: [{'id', 'timestamp', 'ratings': {signal: 0..3}}].
    A unit with no rating at all is left out. A unit with only some of its 13 ratings is returned with the ones it has, and `measures.analyse` leaves out
    the incomplete ones and counts them (`m['incomplete']`). No message text is read here: a message that only mentions an insult, or aims it at the speaker, comes back with its
    open-hostility tones at 0 (the context rules were read from its wording when it was first seen; see `ensure_readings`)."""
    import context_rules
    ensure_readings(aid)
    with db() as c:
        rows = c.execute('SELECT cu.id, cu.timestamp, cu.reading, ur.attribute, ur.rating FROM communication_units cu '
                         'JOIN unit_ratings ur ON ur.unit_id=cu.id WHERE cu.analysis_id=? ORDER BY cu.id', (aid,)).fetchall()
    units, by_id, labels = [], {}, {}
    for row in rows:
        unit = by_id.get(row['id'])
        if unit is None:
            unit = by_id[row['id']] = {'id': row['id'], 'timestamp': row['timestamp'] or '', 'ratings': {}}
            units.append(unit)
            labels[row['id']] = context_rules.labels_from(row['reading'])
        unit['ratings'][row['attribute']] = row['rating']
    for unit in units:                                          # a unit stays an id, a date and ratings: the labels are used here and not handed on
        unit['ratings'] = context_rules.apply(unit['ratings'], labels[unit['id']])
    with db() as c:                                             # the yes or no of Conflict, Empathy and Passive-aggressive (felixa_tracks), when the check read them: flags only, never text
        for row in c.execute('SELECT ut.unit_id, ut.track, ut.flag FROM unit_tracks ut JOIN communication_units cu ON cu.id=ut.unit_id WHERE cu.analysis_id=?', (aid,)):
            if row['unit_id'] in by_id:
                by_id[row['unit_id']].setdefault('tracks', {})[row['track']] = bool(row['flag'])
    return units


def save_tracks(aid, flags):
    """Keeps {unit id: {track: True/False}} for the units of an analysis, in place of what an earlier check kept."""
    with db() as c:
        c.execute('DELETE FROM unit_tracks WHERE unit_id IN (SELECT id FROM communication_units WHERE analysis_id=?)', (aid,))
        c.executemany('INSERT INTO unit_tracks(unit_id,track,flag) VALUES(?,?,?)', [(uid, k, int(bool(v))) for uid, tr in flags.items() for k, v in tr.items()])


def average_chars(aid, in_period=False):
    """The average length in characters of the messages of an analysis (each counted up to 2,500, the most that is sent to a model), or None when it has none."""
    texts = [min(len(u['text']), 2500) for u in units_for(aid, in_period)]
    return sum(texts) / len(texts) if texts else None


def count_units(aid) -> int:
    with db() as c:
        return c.execute('SELECT COUNT(*) n FROM communication_units WHERE analysis_id=?', (aid,)).fetchone()['n']


def add_units(aid, units, source_type: str) -> int:
    """Inserts vibe_check-style units ({'text','source','timestamp','role','external_id'}). Every unit is made confidential first (confidential.protect): speakers and
    names become aliases (P1, P2 ...), contact details are masked and the IDs are new. Returns how many were stored, never exceeding the per-analysis cap."""
    import confidential
    import parentid
    import timestamps
    room = max(0, config.max_units() - count_units(aid))
    units = timestamps.normalize(units[:room])['units']        # dates such as 25/03/2026 10:15 become ISO, so the time views can read them
    before = timestamp_span(aid)
    with db() as c:
        senders = [r['sender'] for r in c.execute('SELECT DISTINCT sender FROM communication_units WHERE analysis_id=?', (aid,))]
        ids = [r['external_id'] for r in c.execute('SELECT external_id FROM communication_units WHERE analysis_id=?', (aid,))]
    first_label, first_id = confidential.next_numbers(senders, ids)
    rows = []
    for u in confidential.protect(units, first_label, first_id, parentid.maker(chat=units)):
        role = str(u.get('role') or '').upper()   # no role stays NULL: a chat with many authors is not 'the person'
        rows.append((aid, u['external_id'], role if role in ('SUBJECT', 'AUDIENCE') else None,
                     source_type, str(u.get('source') or 'Upload')[:200], str(u.get('timestamp') or ''), u['text'], u['sender'], u['reply_to'], u['person']))
    if rows:
        with db() as c:
            c.executemany('INSERT INTO communication_units(analysis_id,external_id,actor_role,source_type,source_label,timestamp,text,sender,reply_to,person) '
                          'VALUES(?,?,?,?,?,?,?,?,?,?)', rows)
        follow_newest(aid, before)
    return len(rows)


def follow_newest(aid, before) -> None:
    """A review period such as "Last 30 days" is kept as two moments that end at the newest message. When newer messages arrive it moves with them,
    or they would be left out of the next check without a word. Dates a person typed do not end on that exact minute and stay as they are."""
    a, after = get_analysis(aid), timestamp_span(aid)
    if not (a and before and after) or after[1] <= before[1]:
        return
    stamp = '%Y-%m-%dT%H:%M'
    start, end = a['period_start'] or '', a['period_end'] or ''
    if end != before[1].strftime(stamp):
        return
    try:
        begin = datetime.datetime.strptime(start, stamp)
    except ValueError:
        return
    moved = after[1].replace(second=0, microsecond=0) - before[1].replace(second=0, microsecond=0)
    update_analysis(aid, period_start=(begin + moved).strftime(stamp), period_end=after[1].strftime(stamp))


def has_upload(aid, digest: str) -> bool:
    """True when a file with this content (the SHA-256 of its bytes) was already imported into the analysis. Only whole files are compared:
    the units hold no author, so a message that repeats (a chat is full of them) cannot be told from a copy."""
    with db() as c:
        return c.execute("SELECT 1 FROM sources WHERE analysis_id=? AND source_type='upload_units' AND content_hash=?", (aid, digest)).fetchone() is not None


def add_upload(aid, name: str, units, digest: str):
    """Stores the units of one uploaded file and notes the file among the sources of the analysis. Returns how many units were stored, or None,
    with nothing stored, when a file with this digest was imported before. The check and the store are one step: two requests that carry the
    same file at the same moment would both pass a separate check. The digest is kept only when some units were stored: a file that found no
    room was not imported, so it can be sent again once there is."""
    with UPLOAD_LOCK:
        if has_upload(aid, digest):
            return None
        stored = add_units(aid, units, 'UPLOAD')
        with db() as c:
            c.execute('INSERT INTO sources(analysis_id,source_type,label,value,content_hash) VALUES(?,?,?,?,?)',
                      (aid, 'upload_units', name, f'{stored} communication units', digest if stored else None))
    return stored


def rated_text_units(aid) -> list:
    """The rated messages with their text, for the flags: [{'id', 'text', 'source', 'timestamp', 'labels', 'ratings': {signal: 0..3}}], in upload order. The ratings are read through the
    context rules, as in `rated_units`; `labels` says which rules applied."""
    import context_rules
    ensure_readings(aid)
    with db() as c:
        rows = c.execute('SELECT cu.id, cu.text, cu.reading, cu.source_label, cu.timestamp, ur.attribute, ur.rating FROM communication_units cu '
                         'JOIN unit_ratings ur ON ur.unit_id=cu.id WHERE cu.analysis_id=? ORDER BY cu.id', (aid,)).fetchall()
    units, by_id = [], {}
    for row in rows:
        unit = by_id.get(row['id'])
        if unit is None:
            unit = by_id[row['id']] = {'id': row['id'], 'aid': aid, 'text': row['text'] or '', 'source': row['source_label'] or '', 'timestamp': row['timestamp'] or '', 'labels': sorted(context_rules.labels_from(row['reading'])), 'ratings': {}}
            units.append(unit)
        unit['ratings'][row['attribute']] = row['rating']
    for unit in units:
        unit['ratings'] = context_rules.apply(unit['ratings'], unit['labels'])
    return units


def evidence_by_source(aid) -> list:
    with db() as c:
        return [dict(r) for r in c.execute(
            "SELECT source_label, source_type, MAX(folder_id) folder_id, COUNT(*) n, MIN(NULLIF(timestamp, '')) first_ts, MAX(NULLIF(timestamp, '')) last_ts "
            "FROM communication_units WHERE analysis_id=? GROUP BY source_label, source_type ORDER BY MIN(id)", (aid,))]


def clear_evidence(aid, recordings=True):
    """Removes the messages and every result that quotes them, including full Vibe Check runs, and overwrites them in the database file.
    The analysis itself (name, role, goals) and the numbers of earlier checks (scores and counts, never messages, names or file names) stay, so trends
    survive a re-upload: `vibe_history` (every source only as a fingerprint, see vibe_check.forecast.source_key) and `measure_history` (which also names
    the settings used, see MEASURE_FIELDS).
    The records of the imported files go with the messages (see has_upload), so a file can be uploaded again.
    Finished tasks go too: their message ("Your report is ready: ...") describes results that no longer exist.
    A queued or running task is never touched, so its worker still finds its row.
    Confirmed records (`offences`) stay: they hold a Parent ID, a code and a day, no message, name or file name, and go after their own 180 days."""
    with UPLOAD_LOCK, db() as c:                                                    # not between the storing of a file and the note about it (see add_upload)
        c.execute('DELETE FROM unit_ratings WHERE unit_id IN (SELECT id FROM communication_units WHERE analysis_id=?)', (aid,))
        c.execute('DELETE FROM unit_tracks WHERE unit_id IN (SELECT id FROM communication_units WHERE analysis_id=?)', (aid,))
        for table in ('communication_units', 'behavior_metrics', 'findings', 'vibe_runs', 'alongside_runs'):
            c.execute(f'DELETE FROM {table} WHERE analysis_id=?', (aid,))
        c.execute("DELETE FROM sources WHERE analysis_id=? AND source_type IN ('raw_csv','upload_units')", (aid,))
        c.execute("DELETE FROM jobs WHERE analysis_id=? AND status NOT IN ('queued','running')", (aid,))
        if recordings:
            c.execute('DELETE FROM recordings WHERE analysis_id=?', (aid,))
    update_analysis(aid, ai_summary=None, ai_recommendations=None, rated_units_total=None, status='ready', run_json=None, verdicts_json=None)
    empty_log()


def _reskip(c, aid, label, source_type, new):
    """Keeps the unticked list true when a source is renamed (`new`) or removed (None)."""
    row = c.execute('SELECT skip_sources FROM analyses WHERE id=?', (aid,)).fetchone()
    skip = skipped_sources(row)
    if (label, source_type) in skip:
        skip.discard((label, source_type))
        if new:
            skip.add((new, source_type))
        c.execute('UPDATE analyses SET skip_sources=? WHERE id=?', (json.dumps(sorted(skip)) if skip else '', aid))


def remove_source(aid, label, source_type) -> int:
    """Takes one uploaded file, pasted text or recording out of the analysis: its messages, and the record of the file, so it can be added again.
    Every result quotes the messages it was made from, so the results of this check go too (the numbers of earlier checks stay). Returns how many
    messages were removed; 0 when nothing matched."""
    with UPLOAD_LOCK, db() as c:
        ids = [r[0] for r in c.execute('SELECT id FROM communication_units WHERE analysis_id=? AND source_label=? AND source_type=?', (aid, label, source_type))]
        if not ids:
            return 0
        marks = ','.join('?' * len(ids))
        c.execute(f'DELETE FROM unit_ratings WHERE unit_id IN ({marks})', ids)
        c.execute(f'DELETE FROM unit_tracks WHERE unit_id IN ({marks})', ids)
        c.execute(f'DELETE FROM communication_units WHERE id IN ({marks})', ids)
        c.execute("DELETE FROM sources WHERE analysis_id=? AND label=? AND source_type IN ('raw_csv','upload_units')", (aid, label))
        _reskip(c, aid, label, source_type, None)                    # a source added later under the same name starts ticked
        for table in ('behavior_metrics', 'findings', 'vibe_runs', 'alongside_runs'):
            c.execute(f'DELETE FROM {table} WHERE analysis_id=?', (aid,))
        c.execute("DELETE FROM jobs WHERE analysis_id=? AND status NOT IN ('queued','running')", (aid,))
    update_analysis(aid, ai_summary=None, ai_recommendations=None, rated_units_total=None, status='ready')
    empty_log()
    return len(ids)


def search_messages(text, limit=40) -> list:
    """Stored messages that contain `text` (any case), newest workplace first: [{'analysis_id', 'workplace', 'text', 'timestamp'}]."""
    like = '%' + str(text).replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
    with db() as c:
        rows = c.execute("SELECT cu.analysis_id, a.person_name, cu.text, cu.timestamp FROM communication_units cu JOIN analyses a ON a.id=cu.analysis_id "
                         "WHERE a.status != 'draft' AND cu.text LIKE ? ESCAPE '\\' ORDER BY cu.analysis_id DESC, cu.id LIMIT ?", (like, limit)).fetchall()
    return [{'analysis_id': r['analysis_id'], 'workplace': r['person_name'] or 'Environment', 'text': r['text'], 'timestamp': r['timestamp'] or ''} for r in rows]


def people(aid) -> dict:
    """{message number: Parent ID} for the messages whose writer has one."""
    with db() as c:
        return {r['id']: r['person'] for r in c.execute("SELECT id, person FROM communication_units WHERE analysis_id=? AND person != ''", (aid,))}


def add_offence(aid, person, code, kind, day, ref) -> None:
    with db() as c:
        c.execute('INSERT OR IGNORE INTO offences(analysis_id, person, code, kind, day, ref) VALUES(?,?,?,?,?,?)', (aid, person, code, kind, day, ref))


def remove_offence(aid, ref) -> None:
    with db() as c:
        c.execute('DELETE FROM offences WHERE analysis_id=? AND ref=?', (aid, ref))


def offence_people() -> list:
    """The confirmed records of the whole workspace, one entry for each person, the newest first: {'person', 'n', 'codes', 'last'}."""
    out = {}
    with db() as c:
        for r in c.execute('SELECT person, code, day FROM offences ORDER BY day DESC, id DESC'):
            p = out.setdefault(r['person'], {'person': r['person'], 'n': 0, 'codes': [], 'last': r['day']})
            p['n'] += 1
            if r['code'] not in p['codes']:
                p['codes'].append(r['code'])
    return list(out.values())


def forget_person(person) -> None:
    """Deletes every record of one Parent ID."""
    with db() as c:
        c.execute('DELETE FROM offences WHERE person=?', (person,))
    empty_log()


def expire_offences(days, now=None) -> int:
    now = now or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    cutoff = (now - datetime.timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
    with db() as c:
        return c.execute('DELETE FROM offences WHERE confirmed_at < ?', (cutoff,)).rowcount


def delete_everything() -> tuple:
    """Deletes every workplace with everything saved for it. Returns (workplaces deleted, workplaces left because a task was running for them)."""
    with db() as c:
        ids = [r['id'] for r in c.execute('SELECT id FROM analyses')]
    done = sum(1 for aid in ids if delete_analysis(aid))
    return done, len(ids) - done


def delete_analysis(aid) -> bool:
    """Deletes a workplace for good: its messages, ratings, results, tasks, the numbers of every earlier check and the workplace itself, and overwrites them in
    the database file. Returns False, deleting nothing, while a task is queued or running (its worker still needs its rows)."""
    with UPLOAD_LOCK, db() as c:
        if c.execute("SELECT 1 FROM jobs WHERE analysis_id=? AND status IN ('queued','running')", (aid,)).fetchone():
            return False
        c.execute('DELETE FROM unit_ratings WHERE unit_id IN (SELECT id FROM communication_units WHERE analysis_id=?)', (aid,))
        c.execute('DELETE FROM unit_tracks WHERE unit_id IN (SELECT id FROM communication_units WHERE analysis_id=?)', (aid,))
        for table in ('communication_units', 'behavior_metrics', 'findings', 'vibe_runs', 'alongside_runs', 'vibe_history', 'measure_history', 'check_facts', 'sources', 'jobs', 'folders', 'recordings', 'offences'):
            c.execute(f'DELETE FROM {table} WHERE analysis_id=?', (aid,))
        c.execute('DELETE FROM analyses WHERE id=?', (aid,))
    empty_log()
    return True


def new_check(aid):
    """Starts a check from nothing: the messages and results of the last one go, its settings reset. The workplace and the numbers of earlier checks
    (scores and counts, never messages, names or file names; see `clear_evidence`) stay."""
    clear_evidence(aid, recordings=False)                            # the recordings stay in their folders until a person deletes them
    update_analysis(aid, check_volume=None, engine=None, cloud_ok=0, ollama_alongside=None, skip_sources='', period_start='', period_end='', period_tz=None)


# ---- jobs ------------------------------------------------------------------------
def interrupt_stale_jobs():
    with db() as c:
        c.execute("UPDATE jobs SET status='interrupted', message='The service restarted. Please run this task again.' "
                  "WHERE status IN ('queued','running')")


def create_job(aid, kind: str, message: str = 'Waiting for the analysis engine…') -> int:
    with db() as c:
        return c.execute("INSERT INTO jobs(analysis_id,kind,status,message) VALUES(?,?,'queued',?)", (aid, kind, message)).lastrowid


def job(jid):
    with db() as c:
        row = c.execute('SELECT * FROM jobs WHERE id=?', (jid,)).fetchone()
    return dict(row) if row else None


def latest_job(aid):
    with db() as c:
        row = c.execute('SELECT * FROM jobs WHERE analysis_id=? ORDER BY id DESC LIMIT 1', (aid,)).fetchone()
    return dict(row) if row else None


def active_job(aid):
    job = latest_job(aid)
    return job if job and job['status'] in ('queued', 'running') else None


def count_active_jobs() -> int:
    with db() as c:
        return c.execute("SELECT COUNT(*) n FROM jobs WHERE status IN ('queued','running')").fetchone()['n']


def request_cancel(aid) -> bool:
    """Asks the queued or running task of an analysis to stop; the worker reads the flag between model calls. False when none is active."""
    with db() as c:
        return c.execute("UPDATE jobs SET cancel_requested=1, message='Cancelling…' WHERE analysis_id=? AND status IN ('queued','running')",
                         (aid,)).rowcount > 0


def cancel_requested(jid) -> bool:
    with db() as c:
        row = c.execute('SELECT cancel_requested FROM jobs WHERE id=?', (jid,)).fetchone()
    return bool(row and row['cancel_requested'])


def job_update(jid, status: str, message: str, result=None):
    with db() as c:
        c.execute('UPDATE jobs SET status=?, message=?, result=COALESCE(?,result) WHERE id=?',
                  (status, message, json.dumps(result) if result is not None else None, jid))


# ---- sign-in sessions ------------------------------------------------------------
# A session is kept only as the sha256 of its token and the time it ends (wall-clock seconds): the record cannot be turned back into a cookie, and a restart of the
# app no longer signs everyone out.
def session_save(key, ends):
    with db() as c:
        c.execute('DELETE FROM web_sessions WHERE ends<=?', (time.time(),))
        c.execute('INSERT OR REPLACE INTO web_sessions(key, ends) VALUES(?,?)', (key, ends))


def session_ends(key):
    """When the session ends (wall-clock seconds), or None when it is unknown or already over."""
    with db() as c:
        row = c.execute('SELECT ends FROM web_sessions WHERE key=?', (key,)).fetchone()
    return row['ends'] if row and row['ends'] > time.time() else None


def session_drop(*keys):
    with db() as c:
        c.executemany('DELETE FROM web_sessions WHERE key=?', [(k,) for k in keys])


# ---- Vibe Check runs -------------------------------------------------------------
def save_vibe_run(aid, jid, result: dict) -> int:
    """Stores the full result and, when the run succeeded, its snapshot in `vibe_history`: scores and counts, with each source only as a fingerprint."""
    with db() as c:
        rid = c.execute('INSERT INTO vibe_runs(analysis_id,job_id,status,result_json) VALUES(?,?,?,?)',
                        (aid, jid, result.get('status'), json.dumps(result))).lastrowid
        snap = result.get('snapshot')
        if result.get('status') == 'ok' and snap:
            c.execute('INSERT INTO vibe_history(analysis_id,created_at,snapshot_json) VALUES(?,?,?)',
                      (aid, snap.get('created_at'), json.dumps(snap)))
    return rid


def save_alongside(aid, jid, result: dict):
    """Keeps what Ollama found while reading alongside (alongside.py), in place of what an earlier check kept. It quotes messages, so it goes when they go."""
    with db() as c:
        c.execute('DELETE FROM alongside_runs WHERE analysis_id=?', (aid,))
        c.execute('INSERT INTO alongside_runs(analysis_id,job_id,result_json) VALUES(?,?,?)', (aid, jid, json.dumps(result)))


def clear_alongside(aid):
    with db() as c:
        c.execute('DELETE FROM alongside_runs WHERE analysis_id=?', (aid,))


def latest_alongside(aid):
    with db() as c:
        row = c.execute('SELECT result_json FROM alongside_runs WHERE analysis_id=? ORDER BY id DESC LIMIT 1', (aid,)).fetchone()
    return json.loads(row['result_json']) if row else None


def texts_rated_hostile(aid, signals, at_least=2) -> list:
    """The texts of the messages that have one of `signals` rated `at_least` or higher."""
    marks = ','.join('?' * len(signals))
    with db() as c:
        return [r['text'] for r in c.execute(f'SELECT DISTINCT cu.text FROM communication_units cu JOIN unit_ratings ur ON ur.unit_id=cu.id '
                                             f'WHERE cu.analysis_id=? AND ur.rating>=? AND ur.attribute IN ({marks})', (aid, at_least, *signals))]


def latest_vibe(aid):
    """The Vibe Check result a report shows: the newest run that succeeded, so a failed re-run never replaces a good result.
    When no run has succeeded, the newest attempt, whose reason explains why the section is missing. None when nothing ran."""
    with db() as c:
        row = c.execute("SELECT result_json FROM vibe_runs WHERE analysis_id=? ORDER BY status='ok' DESC, id DESC LIMIT 1", (aid,)).fetchone()
    return json.loads(row['result_json']) if row else None


def failed_vibe_attempt(aid):
    """The newest run's result when that run did not succeed, so a report can say that the result it shows is an earlier one. Else None."""
    with db() as c:
        row = c.execute('SELECT status, result_json FROM vibe_runs WHERE analysis_id=? ORDER BY id DESC LIMIT 1', (aid,)).fetchone()
    return json.loads(row['result_json']) if row and row['status'] != 'ok' else None


def vibe_history(aid) -> list:
    """Snapshots of every earlier successful run, oldest first."""
    with db() as c:
        rows = c.execute('SELECT snapshot_json FROM vibe_history WHERE analysis_id=? ORDER BY id', (aid,)).fetchall()
    return [json.loads(r['snapshot_json']) for r in rows]


# ---- measure history -------------------------------------------------------------
# One record per check: the numbers of that check and the names of its settings. A record is checked against this list when it is saved and
# again when it is read, so a field that is not on it (a message, a name, a file name) can never be kept, whatever calls these functions.
_NUMBER = (int, float)
MEASURE_FIELDS = {
    'created_at': re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?'), 'basis': ('time', 'order'), 'sensitivity': ('low', 'medium', 'high', ''),
    'model': re.compile(r'[A-Za-z0-9._:/ ()+@-]{0,120}'), 'model_key': re.compile(r'(?:[0-9a-f]{12})?'), 'period_start': re.compile(r'(?:\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2})?)?'),
    'period_end': re.compile(r'(?:\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2})?)?'), 'sig': re.compile(r'\d+(?::\d+){0,6}'),
    'gen': int, 'n': int, 'total': int, 'members': int, 'sampled': int, 'stretches': int, 'hostile_n': int, 'care_n': int, 'dig_n': int, 'heated_n': int, 'episodes': int,
    'health': float, 'health_sd': float, 'peak': float,
}


def clean_measure_snapshot(raw):
    """The record with only the fields of MEASURE_FIELDS, each coerced to its type and dropped when it does not fit. A count of hostile, care, dig or heated
    messages above `n` is dropped too. None when it has no date, no message count or no health score, because the comparison cannot read such a record."""
    if not isinstance(raw, dict):
        return None
    out = {}
    for key, rule in MEASURE_FIELDS.items():
        value = raw.get(key)
        if value is None:
            continue
        try:
            if rule is int:
                if isinstance(value, bool) or not isinstance(value, _NUMBER) or not math.isfinite(value) or not 0 <= value < 2 ** 53:
                    continue
                out[key] = int(value)
            elif rule is float:
                if isinstance(value, bool) or not isinstance(value, _NUMBER) or not math.isfinite(value) or abs(value) > 1e9:
                    continue
                out[key] = round(float(value), 3)
            elif isinstance(rule, tuple):
                if value in rule:
                    out[key] = value
            elif isinstance(value, str) and rule.fullmatch(value):
                out[key] = value
        except (TypeError, ValueError, OverflowError):
            continue
    if 'created_at' not in out or 'n' not in out or 'health' not in out:
        return None                                       # a record the comparison cannot read is dropped like any other bad row
    if not 0 <= out['health'] <= 100:
        return None                                       # a health score off its own scale is damage
    for key in ('hostile_n', 'care_n', 'dig_n', 'heated_n'):
        if key in out and out[key] > out['n']:
            del out[key]                                  # a count above its own total is damage, never a number to compare
    return out


def evidence_generation(aid):
    """A number that names the set of messages behind a check: the lowest id among the analysis's messages. Ids are never reused, so every New check gets
    a larger one, while more files added to the same check leave it as it is. None when there are no messages."""
    with db() as c:
        return c.execute('SELECT MIN(id) m FROM communication_units WHERE analysis_id=?', (aid,)).fetchone()['m']


def save_measure_snapshot(aid, snapshot) -> bool:
    """Keeps the record of one check. A second record for the same set of messages replaces the first (a re-run is not a new check). False when the
    record has nothing a record needs."""
    clean = clean_measure_snapshot(snapshot)
    if not clean:
        return False
    with db() as c:
        gen = clean.get('gen')
        if gen is not None and c.execute('UPDATE measure_history SET created_at=?, snapshot_json=? WHERE analysis_id=? AND gen=?',
                                        (clean['created_at'], json.dumps(clean), aid, gen)).rowcount:
            return True
        c.execute('INSERT INTO measure_history(analysis_id,created_at,snapshot_json,gen) VALUES(?,?,?,?)', (aid, clean['created_at'], json.dumps(clean), gen))
    return True


def clean_facts(raw):
    """The record with only the fields of facts.py, each coerced to its type. Day keys must be dates and signal names must be the 13 signals, so no text can be kept
    in them whatever calls this. None when it is not a record of a known version."""
    import facts
    if not isinstance(raw, dict) or raw.get('version') != facts.VERSION:
        return None
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)          # noqa: E731
    out = {'version': facts.VERSION}
    created = raw.get('created_at')
    if isinstance(created, str) and MEASURE_FIELDS['created_at'].fullmatch(created):
        out['created_at'] = created
    for key in ('n_messages', 'n_rated', 'members', 'span_days'):
        if isinstance(raw.get(key), int) and not isinstance(raw.get(key), bool) and raw[key] >= 0:
            out[key] = raw[key]
    for key in ('first_day', 'last_day'):
        if isinstance(raw.get(key), str) and facts.DAY.fullmatch(raw[key]):
            out[key] = raw[key]
    daily = raw.get('daily')
    if isinstance(daily, dict):
        out['daily'] = {k: v for k, v in sorted(daily.items())[-facts.DAILY_CAP:] if isinstance(k, str) and facts.DAY.fullmatch(k) and isinstance(v, int) and v >= 0}
    tones = raw.get('tones')
    if isinstance(tones, dict):
        out['tones'] = {k: {'n': v['n'], 'detected': v['detected'], 'mean': float(v['mean'])} for k, v in tones.items()
                        if k in facts.SIGNALS and isinstance(v, dict) and isinstance(v.get('n'), int) and isinstance(v.get('detected'), int) and number(v.get('mean'))}
    halves = raw.get('tone_halves')
    if isinstance(halves, dict):
        out['tone_halves'] = {k: [float(x) for x in v] for k, v in halves.items()
                              if k in facts.SIGNALS and isinstance(v, list) and len(v) == 2 and all(number(x) for x in v)}
    if 'created_at' not in out or 'n_messages' not in out:
        return None
    return out


def save_facts(aid, data, gen) -> bool:
    """Keeps the numbers of one check; a second record for the same set of messages replaces the first (a re-run is not a new check)."""
    clean = clean_facts(data)
    if not clean:
        return False
    with db() as c:
        if gen is not None and c.execute('UPDATE check_facts SET created_at=?, facts_json=?, version=? WHERE analysis_id=? AND gen=?',
                                        (clean['created_at'], json.dumps(clean), clean['version'], aid, gen)).rowcount:
            return True
        c.execute('INSERT INTO check_facts(analysis_id,created_at,gen,version,facts_json) VALUES(?,?,?,?,?)', (aid, clean['created_at'], gen, clean['version'], json.dumps(clean)))
    return True


def facts_history(aid) -> list:
    """The saved numbers of every check, oldest first. A row that cannot be read is skipped."""
    with db() as c:
        rows = c.execute('SELECT facts_json FROM check_facts WHERE analysis_id=? ORDER BY COALESCE(gen, 0), id', (aid,)).fetchall()
    out = []
    for row in rows:
        try:
            rec = clean_facts(json.loads(row['facts_json']))
        except ValueError:
            continue
        if rec:
            out.append(rec)
    return out


# ---- how long messages are kept -----------------------------------------------------
DEFAULT_RETENTION_DAYS = 30
RETENTION_CHOICES = (7, 14, 30, 90, 365, 0)          # days; 0 keeps messages until a person deletes them


def retention_days() -> int:
    """Days the messages and everything that quotes them are kept after the last upload or check: the Settings choice, else FELIXA_RETENTION_DAYS, else 30. 0 = keep."""
    for raw in (setting('retention_days'), os.getenv('FELIXA_RETENTION_DAYS', '')):
        try:
            days = int(str(raw).strip())
        except ValueError:
            continue
        if days >= 0:
            return days
    return DEFAULT_RETENTION_DAYS


def _stamp(text):
    try:
        return datetime.datetime.fromisoformat(str(text).replace('Z', ''))
    except ValueError:
        return None


def expirable(days, now=None) -> list:
    """Ids of workplaces whose messages (or results quoting them) are older than `days` since the last upload, check or Vibe Check run, and that have no task
    queued or running. `now` is UTC (SQLite's CURRENT_TIMESTAMP is UTC)."""
    if not days or days < 0:
        return []
    now = now or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    cutoff = now - datetime.timedelta(days=days)
    out = []
    with db() as c:
        for row in c.execute('SELECT id FROM analyses').fetchall():
            aid = row['id']
            if c.execute("SELECT 1 FROM jobs WHERE analysis_id=? AND status IN ('queued','running')", (aid,)).fetchone():
                continue
            holds = c.execute('SELECT (SELECT COUNT(*) FROM communication_units WHERE analysis_id=?) + (SELECT COUNT(*) FROM findings WHERE analysis_id=?) '
                              '+ (SELECT COUNT(*) FROM vibe_runs WHERE analysis_id=?) + (SELECT COUNT(*) FROM recordings WHERE analysis_id=?) n', (aid, aid, aid, aid)).fetchone()['n']
            if not holds:
                continue
            last = c.execute('SELECT MAX(t) m FROM (SELECT MAX(created_at) t FROM communication_units WHERE analysis_id=? UNION ALL '
                             'SELECT MAX(created_at) FROM jobs WHERE analysis_id=? UNION ALL SELECT MAX(created_at) FROM vibe_runs WHERE analysis_id=? UNION ALL '
                             'SELECT MAX(created_at) FROM findings WHERE analysis_id=? UNION ALL SELECT MAX(created_at) FROM recordings WHERE analysis_id=?)', (aid, aid, aid, aid, aid)).fetchone()['m']
            moment = _stamp(last) if last else None
            if moment is None or moment < cutoff:
                out.append(aid)
    return out


def compact() -> bool:
    """Gives the space of deleted rows back to the disk: a VACUUM, then an empty write-ahead log. SQLite keeps deleted space inside the file until then. Needs
    about as much free disk as the database. False (and nothing changed) when the file is busy: the next run tries again."""
    try:
        conn = sqlite3.connect(config.db_path(), timeout=30, isolation_level=None)
        try:
            conn.execute('PRAGMA secure_delete=ON')
            conn.execute('VACUUM')
            conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchall()
        finally:
            conn.close()
        return True
    except sqlite3.Error:
        return False


def measure_history(aid) -> list:
    """The saved records of every check, oldest first. A row that cannot be read is skipped."""
    with db() as c:
        rows = c.execute('SELECT snapshot_json FROM measure_history WHERE analysis_id=? ORDER BY COALESCE(gen, 0), id', (aid,)).fetchall()
    out = []
    for row in rows:
        try:
            snap = clean_measure_snapshot(json.loads(row['snapshot_json']))
        except ValueError:
            continue
        if snap:
            out.append(snap)
    return out


# ---- names, icons, colours and folders ---------------------------------------------------
ICONS = ('building', 'users', 'chat', 'folder', 'heart', 'shield', 'award', 'spark', 'home', 'target', 'chart', 'layers')
COLORS = ('#242e22', '#4a6b45', '#1f7a3a', '#7a5230', '#c2410c', '#b91c1c', '#b7791f', '#6b6b5c')
# Blue, purple and teal are no longer offered. A value saved before is still accepted and kept; the pages show the colour on the right.
RETIRED_COLORS = {'#2d6cdf': '#1f7a3a', '#7c4dbd': '#7a5230', '#0e7490': '#6b6b5c'}
MAX_DEPTH = 4


def shown_color(color):
    """The colour a saved value is drawn in: a retired one as its replacement."""
    return RETIRED_COLORS.get(color, color)


def look(icon, color, default_icon='building'):
    """An icon and a colour as picked on a form: only the ones on offer are kept, anything else falls back to the default."""
    return (icon if icon in ICONS else default_icon), (color if color in COLORS or color in RETIRED_COLORS else COLORS[0])


def org_name() -> str:
    """The name of the organisation the whole account belongs to (Settings). Blank until it is set."""
    return setting('org_name').strip()


def folder_rows(aid) -> list:
    with db() as c:
        return [dict(r) for r in c.execute('SELECT id, parent_id, name, icon, color FROM folders WHERE analysis_id=? ORDER BY id', (aid,))]


def folder_tree(aid) -> list:
    """The folders of one workplace, depth first, each with its depth and how many sources sit directly in it."""
    rows = folder_rows(aid)
    counts = {}
    for e in evidence_by_source(aid):
        counts[e['folder_id']] = counts.get(e['folder_id'], 0) + 1
    kids = {}
    for r in rows:
        kids.setdefault(r['parent_id'], []).append(r)
    out = []

    def walk(parent, depth):
        for r in kids.get(parent, []):
            out.append({**r, 'depth': depth, 'sources': counts.get(r['id'], 0)})
            walk(r['id'], depth + 1)
    walk(None, 0)
    return out


def folder_depth(aid, fid) -> int:
    by_id = {r['id']: r for r in folder_rows(aid)}
    depth = 0
    while fid in by_id and depth < 50:
        fid = by_id[fid]['parent_id']
        depth += 1
    return depth


def add_folder(aid, name, parent_id=None, icon='', color=''):
    """A new folder in a workplace, at the top or inside another folder of the same workplace. Returns its id, or None when the name is blank,
    the parent is not in this workplace, or the folders would nest deeper than MAX_DEPTH."""
    name = ' '.join(str(name or '').split())[:80]
    parent_id = parent_id or None
    if not name:
        return None
    if parent_id is not None and (parent_id not in {r['id'] for r in folder_rows(aid)} or folder_depth(aid, parent_id) >= MAX_DEPTH):
        return None
    icon, color = look(icon, color, 'folder')
    with db() as c:
        return c.execute('INSERT INTO folders(analysis_id, parent_id, name, icon, color) VALUES(?,?,?,?,?)', (aid, parent_id, name, icon, color)).lastrowid


def edit_folder(aid, fid, name, icon, color) -> bool:
    name = ' '.join(str(name or '').split())[:80]
    if not name or fid not in {r['id'] for r in folder_rows(aid)}:
        return False
    icon, color = look(icon, color, 'folder')
    with db() as c:
        c.execute('UPDATE folders SET name=?, icon=?, color=? WHERE id=? AND analysis_id=?', (name, icon, color, fid, aid))
    return True


def delete_folder(aid, fid) -> bool:
    """Removes a folder. What was inside (folders and sources) moves up to the folder's own parent; no message is deleted."""
    by_id = {r['id']: r for r in folder_rows(aid)}
    if fid not in by_id:
        return False
    up = by_id[fid]['parent_id']
    with db() as c:
        c.execute('UPDATE folders SET parent_id=? WHERE parent_id=? AND analysis_id=?', (up, fid, aid))
        c.execute('UPDATE communication_units SET folder_id=? WHERE folder_id=? AND analysis_id=?', (up, fid, aid))
        c.execute('UPDATE recordings SET folder_id=? WHERE folder_id=? AND analysis_id=?', (up, fid, aid))
        c.execute('UPDATE measure_history SET folder_id=? WHERE folder_id=? AND analysis_id=?', (up, fid, aid))
        c.execute('DELETE FROM folders WHERE id=? AND analysis_id=?', (fid, aid))
    return True


def file_run(aid):
    """Puts the analytic just saved into the folder chosen on the Run step: `run_folder` is a folder id, 0 for a new folder, or None for no folder. A re-run of
    the same messages replaces its analytic, so one that is already filed keeps its folder when "new" was chosen."""
    a = get_analysis(aid)
    want = a['run_folder'] if a else None
    if want is None:
        return
    with db() as c:
        row = c.execute('SELECT id, created_at, folder_id FROM measure_history WHERE analysis_id=? ORDER BY created_at DESC, id DESC LIMIT 1', (aid,)).fetchone()
    if not row:
        return
    have = {r['id'] for r in folder_rows(aid)}
    if want == 0:
        if row['folder_id'] in have:
            return
        want = add_folder(aid, 'Run ' + str(row['created_at'] or '')[:16].replace('T', ' '))
    if want and (a['run_folder'] == 0 or want in have):
        with db() as c:
            c.execute('UPDATE measure_history SET folder_id=? WHERE id=?', (want, row['id']))


def run_folders(aid) -> dict:
    """The folder of each filed analytic of a community, by the time it was made."""
    with db() as c:
        return {r['created_at']: r['folder_id'] for r in c.execute('SELECT created_at, folder_id FROM measure_history WHERE analysis_id=? AND folder_id IS NOT NULL', (aid,))}


def delete_check(aid, created) -> bool:
    """Removes one saved check (one analytic) of a community: its numbers, its mood snapshot and its facts. Messages stay."""
    created = str(created or '')
    if not created:
        return False
    gone = 0
    with db() as c:
        for table, col in (('measure_history', 'snapshot_json'), ('vibe_history', 'snapshot_json'), ('check_facts', 'facts_json')):
            for r in c.execute(f'SELECT id, created_at, {col} AS j FROM {table} WHERE analysis_id=?', (aid,)).fetchall():
                at = r['created_at']
                if at is None:
                    try:
                        at = json.loads(r['j']).get('created_at')
                    except (ValueError, AttributeError):
                        at = None
                if str(at or '') == created:
                    c.execute(f'DELETE FROM {table} WHERE id=?', (r['id'],))
                    gone += 1
    return gone > 0


def move_source(aid, label, folder_id) -> bool:
    """Puts one source (an uploaded file or chat, by its label) in a folder of the workplace, or back at the top when `folder_id` is None."""
    if folder_id is not None and folder_id not in {r['id'] for r in folder_rows(aid)}:
        return False
    with db() as c:
        c.execute('UPDATE communication_units SET folder_id=? WHERE analysis_id=? AND source_label IS ?', (folder_id, aid, label))
        c.execute('UPDATE recordings SET folder_id=? WHERE analysis_id=? AND name IS ?', (folder_id, aid, label))
    return True
