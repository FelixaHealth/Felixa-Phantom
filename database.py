"""The communities database: every community, folder and check in one place, narrowed by a name, a platform, a folder and a calendar range.

Reads counts and the numbers the app keeps after each check. No message text and no name is read here."""
import datetime as _dt

import communities
import dashboard
import store

TABS = (('communities', 'Communities'), ('folders', 'Folders'), ('checks', 'Checks'))
PRESETS = ((7, 'Last 7 days'), (30, 'Last 30 days'), (90, 'Last 90 days'))


def _date(text):
    try:
        return _dt.date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def parse(args) -> dict:
    """The filters of one request, cleaned: a name search, a platform key, a folder name, two dates (from, to) and the tab."""
    start, end = _date(args.get('from', '')), _date(args.get('to', ''))
    days = args.get('days', '')
    if days.isdigit() and int(days) in dict(PRESETS):
        end = _dt.date.today()
        start = end - _dt.timedelta(days=int(days))
    if start and end and start > end:
        start, end = end, start
    platform = args.get('platform', '')
    tab = args.get('tab', 'communities')
    return {'q': ' '.join(str(args.get('q', '')).split())[:80].lower(), 'platform': platform if platform in communities.BY_KEY else '',
            'folder': ' '.join(str(args.get('folder', '')).split())[:80], 'start': start, 'end': end, 'days': int(days) if days.isdigit() and int(days) in dict(PRESETS) else 0,
            'tab': tab if tab in dict(TABS) else 'communities'}


def _units_where(f, extra_ids=None):
    sql, params = '', []
    if f['start']:
        sql += ' AND substr(timestamp,1,10) >= ?'
        params.append(f['start'].isoformat())
    if f['end']:
        sql += ' AND substr(timestamp,1,10) <= ?'
        params.append(f['end'].isoformat())
    if extra_ids is not None:
        sql += ' AND folder_id IN (%s)' % ','.join('?' * len(extra_ids)) if extra_ids else ' AND 0'
        params += list(extra_ids)
    return sql, params


def _descendants(rows, wanted):
    ids = {r['id'] for r in rows if r['name'].lower() == wanted.lower()}
    grew = True
    while grew:
        grew = False
        for r in rows:
            if r['parent_id'] in ids and r['id'] not in ids:
                ids.add(r['id'])
                grew = True
    return ids


def _path(rows_by_id, fid):
    names = []
    while fid in rows_by_id:
        names.append(rows_by_id[fid]['name'])
        fid = rows_by_id[fid]['parent_id']
    return ' / '.join(reversed(names))


def folder_names() -> list:
    """Every folder name used anywhere, once, for the filter."""
    with store.db() as c:
        return [r['name'] for r in c.execute('SELECT DISTINCT name FROM folders ORDER BY name COLLATE NOCASE')]


def build(f) -> dict:
    """The three tables under the filters `f`: communities (one row each), folders (one row each) and checks (one row each)."""
    checks = dashboard.all_checks()
    by_aid = {}
    for r in checks:
        if f['start'] and r['when'].date() < f['start'] or f['end'] and r['when'].date() > f['end']:
            continue
        by_aid.setdefault(r['aid'], []).append(r)
    comm, fold, chk = [], [], []
    for w in store.workplace_names(limit=500):
        aid = w['id']
        a = store.get_analysis(aid)
        key = (a['platform'] or '') if a else ''
        if f['platform'] and key != f['platform'] or f['q'] and f['q'] not in w['name'].lower():
            continue
        rows = store.folder_rows(aid)
        ids = None
        if f['folder']:
            ids = _descendants(rows, f['folder'])
            if not ids:
                continue
        by_id = {r['id']: r for r in rows}
        where, params = _units_where(f, ids)
        with store.db() as c:
            n = c.execute('SELECT COUNT(*) n FROM communication_units WHERE analysis_id=?' + where, [aid] + params).fetchone()['n']
            per = {r['folder_id']: r['n'] for r in c.execute('SELECT folder_id, COUNT(*) n FROM communication_units WHERE analysis_id=?' + _units_where(f)[0] + ' GROUP BY folder_id', [aid] + _units_where(f)[1])}
        mine = by_aid.get(aid, [])
        last = mine[-1] if mine else None
        comm.append({'aid': aid, 'name': w['name'], 'platform': key, 'connection': (a['connection'] if a and 'connection' in a.keys() else None) or 'upload', 'messages': n,
                     'folders': [r['name'] for r in rows if ids is None or r['id'] in ids], 'checks': len(mine),
                     'health': last['health'] if last else None, 'vibe': last['vibe'] if last else None, 'heated': last['heated'] if last else None,
                     'last_when': last['when'] if last else None})
        for r in rows:
            if ids is not None and r['id'] not in ids:
                continue
            fold.append({'aid': aid, 'community': w['name'], 'platform': key, 'fid': r['id'], 'name': r['name'], 'path': _path(by_id, r['id']), 'messages': per.get(r['id'], 0)})
        for r in mine:
            chk.append({'aid': aid, 'community': w['name'], 'platform': key, **{k: r[k] for k in ('when', 'n', 'health', 'vibe', 'heated', 'empathy')}})
    chk.sort(key=lambda r: r['when'], reverse=True)
    return {'communities': comm, 'folders': fold, 'checks': chk,
            'totals': {'communities': len(comm), 'folders': len(fold), 'checks': len(chk), 'messages': sum(c['messages'] for c in comm)}}
