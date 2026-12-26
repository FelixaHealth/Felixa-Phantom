"""The organization's numbers: one card for each community, the organization's own score, and the two comparisons (communities side by side, one timeframe
against another).

Everything is read from what the app keeps after each check (`dashboard.all_checks`): the health score, the Vibe Check score and the rates per 100 messages.
No message and no name is read here. A score is judged against the community's *own usual level* (the average of its earlier checks), because a lively
public forum and a calm moderators' group do not share one scale; that reading appears only once a community has at least MIN_HISTORY earlier checks."""
import datetime as _dt

import communities
import dashboard
import store

MIN_HISTORY = 3                      # earlier checks a community needs before "its own usual" means anything
SPARK_POINTS = 12
PERIODS = ((7, '7 days'), (30, '30 days'), (90, '90 days'))
# key, label, icon, higher is better, decimals, suffix
MEASURES = (('health', 'Health score', 'heart-pulse', True, 0, ''),
            ('vibe', 'Vibe Check', 'chart-column', True, 1, ' / 10'),
            ('heated', 'Heated per 100', 'trending-up', False, 1, ''),
            ('empathy', 'Care per 100', 'users', True, 1, ''))


def _wavg(rows, key):
    """The average of `key` over checks, each counted by the messages it rated. None when no check has the number."""
    pairs = [(r[key], r['n']) for r in rows if r.get(key) is not None and r.get('n')]
    total = sum(n for _v, n in pairs)
    return sum(v * n for v, n in pairs) / total if total else None


def _delta(now, before):
    return None if now is None or before is None else now - before


def usual_level(rows):
    """A community's own usual health score from its checks before the latest one: (average, how many checks), or (None, n) while there are too few."""
    earlier = [r for r in rows[:-1] if r['health'] is not None]
    if len(earlier) < MIN_HISTORY:
        return None, len(earlier)
    return _wavg(earlier, 'health'), len(earlier)


def scope_members(aid):
    """How many people write in a community: the distinct senders, else the number it was told."""
    return (store.scope(aid) or {}).get('members')


def cards(rows=None) -> list:
    """One dict for each community, in the order they were made: its name, platform, messages, folders, latest scores and how they sit against its earlier checks."""
    rows = dashboard.all_checks() if rows is None else rows
    by = {}
    for r in rows:
        by.setdefault(r['aid'], []).append(r)
    out = []
    for w in store.workplace_names(limit=500):
        a = store.get_analysis(w['id'])
        mine = by.get(w['id'], [])
        last = mine[-1] if mine else None
        before = mine[-2] if len(mine) > 1 else None
        usual, earlier = usual_level(mine)
        health = last['health'] if last else None
        try:
            members = scope_members(w['id'])
        except Exception:
            members = None
        out.append({'aid': w['id'], 'members': members, 'name': w['name'], 'info': _info(a, w['id'], len(mine)) if a else None, 'platform': (a['platform'] or '') if a else '', 'connection': (a['connection'] or 'upload') if a else 'upload', 'color': w.get('color'), 'icon': w.get('icon'),
                    'messages': store.count_units(w['id']), 'folders': len(store.folder_rows(w['id'])), 'checks': len(mine),
                    'health': health, 'vibe': last['vibe'] if last else None, 'heated': last['heated'] if last else None, 'empathy': last['empathy'] if last else None,
                    'change': _delta(health, before['health'] if before else None), 'usual': usual, 'against_usual': _delta(health, usual), 'earlier': earlier,
                    'spark': [r['health'] for r in mine if r['health'] is not None][-SPARK_POINTS:], 'last_when': last['when'] if last else None, 'n': last['n'] if last else 0})
    return out


def organization_score(items):
    """(score, change) of the whole organization: the latest health score of each community, each counted by the messages it rated; the change is
    against the same figure one check earlier. (None, None) before any check."""
    now = [(c['health'], c['n']) for c in items if c['health'] is not None and c['n']]
    if not now:
        return None, None
    score = sum(h * n for h, n in now) / sum(n for _h, n in now)
    prior = []
    for c in items:
        if c['health'] is not None and c['n']:
            prior.append((c['health'] - (c['change'] or 0), c['n']))
    before = sum(h * n for h, n in prior) / sum(n for _h, n in prior) if prior else None
    return score, (score - before if any(c['change'] is not None for c in items) and before is not None else None)


# ---- the two comparisons -------------------------------------------------------------------
def _window(rows, start, end):
    inside = [r for r in rows if start <= r['when'].date() <= end]
    return {'checks': len(inside), 'messages': sum(r['n'] for r in inside), **{k: _wavg(inside, k) for k, *_ in MEASURES}}


def period_bounds(days, against, today=None):
    """((start, end) of the chosen period, (start, end) of what it is compared with). `against` is 'previous' (the period just before) or 'year' (the same dates a year earlier)."""
    today = today or _dt.date.today()
    end = today
    start = today - _dt.timedelta(days=days - 1)
    if against == 'year':
        shift = lambda d: d.replace(year=d.year - 1) if not (d.month == 2 and d.day == 29) else d.replace(year=d.year - 1, day=28)      # noqa: E731
        return (start, end), (shift(start), shift(end))
    prev_end = start - _dt.timedelta(days=1)
    return (start, end), (prev_end - _dt.timedelta(days=days - 1), prev_end)


def communities_compare(days=30, today=None, rows=None) -> list:
    """Each community's numbers in the last `days` days, plus the change against the period before, for the side-by-side table."""
    rows = dashboard.all_checks() if rows is None else rows
    (s1, e1), (s0, e0) = period_bounds(days, 'previous', today)
    out = []
    for c in cards(rows):
        mine = [r for r in rows if r['aid'] == c['aid']]
        now, before = _window(mine, s1, e1), _window(mine, s0, e0)
        out.append({**c, 'now': now, 'before': before, 'diff': {k: _delta(now[k], before[k]) for k, *_ in MEASURES}})
    return out


def timeframes_compare(days=30, against='previous', aid=None, today=None, rows=None) -> dict:
    """One period against another, for the whole organization or one community (`aid`): the numbers of both and the change."""
    rows = dashboard.all_checks() if rows is None else rows
    if aid:
        rows = [r for r in rows if r['aid'] == aid]
    (s1, e1), (s0, e0) = period_bounds(days, against, today)
    now, before = _window(rows, s1, e1), _window(rows, s0, e0)
    return {'now': now, 'before': before, 'diff': {k: _delta(now[k], before[k]) for k, *_ in MEASURES}, 'now_range': (s1, e1), 'before_range': (s0, e0)}


def tone(measure_key, diff):
    """'good', 'bad' or '' (no change or unknown) for a change of a measure: heated going up is bad, the others going up is good."""
    if diff is None or abs(diff) < 1e-9:
        return ''
    up_good = next(m[3] for m in MEASURES if m[0] == measure_key)
    return 'good' if (diff > 0) == up_good else 'bad'


def spark_points(values, width=260, height=40) -> str:
    """The points of a polyline for a trend line (`values` oldest first), or '' with fewer than two."""
    if len(values) < 2:
        return ''
    lo, hi = min(values), max(values)
    pts = []
    for i, v in enumerate(values):
        x = 2 + i * (width - 4) / (len(values) - 1)
        y = height - 3 - (v - lo) / ((hi - lo) or 1) * (height - 8)
        pts.append(f'{x:.1f},{y:.1f}')
    return ' '.join(pts)


def organization() -> dict:
    """The organization as the pages show it: its name, icon and colour (Settings keeps them)."""
    icon, color = store.look(store.setting('org_icon'), store.setting('org_color'), 'building')
    return {'name': store.org_name(), 'icon': icon, 'color': store.shown_color(color), 'icons_set': True, 'logo': store.setting('org_logo') or ''}


LOGO_TYPES = {'data:image/png;base64,': b'\x89PNG', 'data:image/jpeg;base64,': b'\xff\xd8\xff', 'data:image/webp;base64,': b'RIFF'}
LOGO_MAX = 300_000


def clean_logo(text) -> str:
    """A logo sent as a small picture (the page shrinks it first): only a real PNG, JPEG or WebP of a modest size is kept, else ''."""
    import base64
    text = str(text or '').strip()
    for head, magic in LOGO_TYPES.items():
        if text.startswith(head) and len(text) <= LOGO_MAX * 4 // 3 + 64:
            try:
                raw = base64.b64decode(text[len(head):], validate=True)
            except Exception:
                return ''
            return text if raw.startswith(magic) and len(raw) <= LOGO_MAX else ''
    return ''


def set_organization(name, icon, color, logo=None):
    icon, color = store.look(icon, color, 'building')
    store.set_setting('org_name', ' '.join(str(name or '').split())[:80])
    store.set_setting('org_icon', icon)
    store.set_setting('org_color', color)
    if logo is not None:                                                    # None keeps the logo, '' takes it away
        store.set_setting('org_logo', clean_logo(logo))


def platform_label(key) -> str:
    return communities.get(key)['label'] if key else ''


# ---- true 3D charts (CSS 3D, see static/tilt3d.js) ----
T3D_BAR, T3D_GAP, T3D_GROUP, T3D_MAX = 36, 6, 56, 190


def _layout(groups):
    """Gives every bar its x (centre, px, relative to the middle of the chart) and its height in px, and the whole chart its width. A group is at least two bars wide, so its name has room."""
    groups = [g for g in groups if g['bars']]
    x = 0.0
    slot = T3D_BAR + T3D_GAP
    for g in groups:
        span = max(len(g['bars']), 2) * slot - T3D_GAP
        g['x0'], g['x1'] = x, x + span
        pad = (span - (len(g['bars']) * slot - T3D_GAP)) / 2
        for k, b in enumerate(g['bars']):
            b['x'] = x + pad + k * slot + T3D_BAR / 2
            b['h'] = max(4, round(T3D_MAX * min(max(b['frac'], 0), 1)))
        x += span + T3D_GROUP
    width = max(x - T3D_GROUP, T3D_BAR)
    for g in groups:
        g['cx'] = (g['x0'] + g['x1']) / 2 - width / 2
        for b in g['bars']:
            b['x'] -= width / 2
    return {'groups': groups, 'width': round(width), 'bar': T3D_BAR, 'height': T3D_MAX}


def _info(a, aid, checks):
    """What the open row of a community shows: its details, its goals and when it was last analysed."""
    import json
    goals = [g for g in json.loads(a['goals_json'] or '[]') if g] + ([a['goal_text']] if a['goal_text'] else [])
    job = store.latest_job(aid)
    try:
        when = _dt.datetime.fromisoformat(str(job['created_at'])[:19]).strftime('%b %-d, %Y') if job and job['created_at'] else ''
    except ValueError:
        when = ''
    return {'sub': ' · '.join(x for x in (a['subject_type'], a['person_role'], a['channel']) if x), 'people': a['members'], 'tz': a['time_zone'], 'owner': ', '.join(x for x in (a['user_name'], a['user_role']) if x),
            'goals': goals, 'when': when, 'done': bool(checks)}


PALETTE = ['#1f7a3a', '#d9a441', '#7a5230', '#8a9a5b', '#c2622d', '#6b6b5c']       # one colour for each group: deep for the latest period, its pale tint for the one before


def _tint(hexcolor, k):
    """The colour mixed with white: k = 0 is the colour, 1 is white."""
    h = hexcolor.lstrip('#')
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return '#%02x%02x%02x' % tuple(round(v + (255 - v) * k) for v in (r, g, b))


def _colour_groups(groups):
    for i, g in enumerate(groups):
        base = PALETTE[i % len(PALETTE)]
        for b in g['bars']:
            b['color'] = _tint(base, .55) if b.get('faded') else base
    return groups


def t3d_communities(comp):
    """Health score now and in the period before, one pair of bars for each community. None when no community has a score."""
    groups = []
    for c in comp:
        now, before = c['now'].get('health'), c['before'].get('health')
        if now is None and before is None:
            continue
        color = (communities.get(c['platform'])['color'] if c['platform'] else '#8a5a08')
        bars = [{'frac': before / 100, 'text': str(round(before)), 'tag': 'before', 'color': color, 'faded': True}] if before is not None else []     # a period with no check draws no bar
        if now is not None:
            bars.append({'frac': now / 100, 'text': str(round(now)), 'tag': 'now', 'color': color, 'faded': False})
        groups.append({'name': c['name'], 'bars': bars})
    lay = _layout(_colour_groups(groups)) if groups else None
    return lay if lay and lay['groups'] else None


def t3d_timeframes(tf):
    """Health score and Vibe Check (each on its own scale, shown as a share of it) for the two timeframes."""
    groups = []
    for key, name, scale, dec in (('health', 'Health score', 100, 0), ('vibe', 'Vibe Check', 10, 1)):
        now, before = tf['now'].get(key), tf['before'].get(key)
        if now is None and before is None:
            continue
        fmt = (lambda v: '–' if v is None else (str(round(v)) if dec == 0 else f'{v:.1f}'))
        bars = [{'frac': before / scale, 'text': fmt(before), 'tag': 'before', 'color': '#8a5a08', 'faded': True}] if before is not None else []
        if now is not None:
            bars.append({'frac': now / scale, 'text': fmt(now), 'tag': 'now', 'color': '#8a5a08', 'faded': False})
        groups.append({'name': name, 'bars': bars})
    lay = _layout(_colour_groups(groups)) if groups else None
    return lay if lay and lay['groups'] else None
