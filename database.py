"""The communities database: a month calendar with a dot on every day that has an analytic, and one folder for each community that lists its analytics.

Reads counts, the dates the app keeps after each check, and the names people gave their recordings. No message text is shown here."""
import calendar
import datetime as _dt

import dashboard
import recordings
import store

WEEKDAYS = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')


def _day(text):
    try:
        return _dt.date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def _month(text):
    try:
        y, m = str(text)[:7].split('-')
        return _dt.date(int(y), int(m), 1)
    except (ValueError, TypeError):
        return None


def _shift(first, by):
    n = first.year * 12 + first.month - 1 + by
    return _dt.date(n // 12, n % 12 + 1, 1)


def view(args, today=None) -> dict:
    """What the page shows. `d` is the chosen day, `m` the month on show (the chosen day's month by default), `open` the community whose folder is open."""
    today = today or _dt.date.today()
    checks = dashboard.all_checks()
    by_day, by_aid = {}, {}
    for r in checks:
        by_day.setdefault(r['when'].date(), []).append(r)
        by_aid.setdefault(r['aid'], []).append(r)
    latest = max(by_day) if by_day else None
    chosen = _day(args.get('d', ''))
    if chosen is None:
        chosen = latest
    first = _month(args.get('m', '')) or (chosen.replace(day=1) if chosen else today.replace(day=1))
    weeks = []
    for week in calendar.Calendar(firstweekday=0).monthdatescalendar(first.year, first.month):
        weeks.append([{'day': d.day, 'iso': d.isoformat(), 'dots': len(by_day.get(d, [])), 'chosen': d == chosen} if d.month == first.month else None for d in week])
    folders = []
    for w in store.workplace_names(limit=500):
        a = store.get_analysis(w['id'])
        mine = sorted(by_aid.get(w['id'], []), key=lambda r: r['when'], reverse=True)
        tree = store.folder_tree(w['id'])
        names = {fo['id']: fo['name'] for fo in tree}
        kept = recordings.listing(w['id'])
        filed = store.run_folders(w['id'])
        for r in kept:
            r['when'] = _day(r['created_at'])
            r['length'] = f"{int(r['seconds'] or 0) // 60}:{int(r['seconds'] or 0) % 60:02d}"
        folders.append({'recordings': [r for r in kept if r['folder_id'] not in names], 'all_recordings': len(kept), 'subfolders': [{'recordings': [r for r in kept if r['folder_id'] == fo['id']], 'id': fo['id'], 'name': fo['name'], 'icon': fo['icon'], 'color': fo['color'], 'depth': fo['depth'], 'sources': fo['sources'], 'parent': names.get(fo['parent_id']) or w['name'], 'analytics': [{'when': r['when'], 'iso': r['when'].date().isoformat(), 'created': r.get('created'), 'n': r['n'], 'chosen': r['when'].date() == chosen} for r in mine if filed.get(r.get('created')) == fo['id']]} for fo in tree], 'aid': w['id'], 'name': w['name'], 'platform': (a['platform'] or '') if a else '',
                        'analytics': [{'when': r['when'], 'iso': r['when'].date().isoformat(), 'created': r.get('created'), 'n': r['n'], 'chosen': r['when'].date() == chosen, 'filed': filed.get(r.get('created')) in names} for r in mine]})
    want = args.get('open', '')
    opened = next((f['aid'] for f in folders if str(f['aid']) == want), None)
    if opened is None and chosen:
        opened = next((f['aid'] for f in folders if any(a['chosen'] for a in f['analytics'])), None)
    if opened is None:
        opened = next((f['aid'] for f in folders if f['analytics']), None)
    return {'month': first, 'prev': _shift(first, -1), 'next': _shift(first, 1), 'weekdays': WEEKDAYS, 'weeks': weeks, 'chosen': chosen,
            'latest': latest, 'folders': folders, 'open': opened}
