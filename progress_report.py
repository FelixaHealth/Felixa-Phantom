"""The progress report: a file the person downloads, and the numbers inside it that bring the history back.

The server keeps nothing between visits (see vault.py), so the history of a workplace lives in the workspace on the person's device. The progress report is a second,
portable copy of the numbers: a single HTML file that reads as a report and carries a machine-readable block with the numbers of every check. Adding that file to a workplace
(on this device or another) restores the history, so trends and the forecast keep working after a cleared browser, a new phone or a new computer.

The numbers block holds counts, scores, means and dates, never a message, a name, a file name or the name of the reader. It is checked on the way out and again on the way in:
format and version, exact field types, a limit on the number of records, and a checksum over the canonical JSON that catches accidents. Someone who edits their own file only changes
their own report; nothing is billed or shared from it.

Block v1:  {"format": "felixa-phantom-numbers", "v": 1, "product": "phantom", "exported": ISO time, "records": {"vibe": [...], "measures": [...], "facts": [...]}, "sha256": hex}
  vibe       the scores and counts of each Vibe Check (see vibe_check.forecast.snapshot_from_result); sources only as fingerprints
  measures   the numbers of each check (store.MEASURE_FIELDS) without the model fields
  facts      the fixed per-check record of facts.py
"""
import datetime
import hashlib
import html
import json
import re

import store
from vibe_check import forecast
from vibe_check.common import long_date, run_labels, score_label

FORMAT = 'felixa-phantom-numbers'
VERSION = 1
MAX_RECORDS = 400                    # per kind
MAX_BYTES = 1_500_000               # under the 2 MB a form may hold (config.MAX_FORM_BYTES)
BLOCK = re.compile(r'<script type="application/json" id="phantom-numbers">(.*?)</script>', re.S)
FINGERPRINT = re.compile(r'[0-9a-f]{12}')
STAMP = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?')
SENSITIVITIES = ('low', 'medium', 'high', '')


class ImportError_(ValueError):
    """The file cannot be used; the message says why in plain words."""


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def clean_vibe(raw):
    """A Vibe Check snapshot with only its known fields, or None."""
    if not isinstance(raw, dict) or not isinstance(raw.get('created_at'), str) or not STAMP.match(raw['created_at']) or not _num(raw.get('score')) or not 0 <= raw['score'] <= 10:
        return None
    out = {'created_at': raw['created_at'], 'score': float(raw['score'])}
    for key in ('friendly', 'neutral', 'unfriendly'):
        if _num(raw.get(key)) and 0 <= raw[key] <= 100:
            out[key] = raw[key]
    for key in ('flagged_count', 'analyzed_n'):
        if _int(raw.get(key)):
            out[key] = raw[key]
    types = raw.get('toxicity_types')
    if isinstance(types, dict):
        out['toxicity_types'] = {k: v for k, v in types.items() if isinstance(k, str) and re.fullmatch(r'[a-z_]{1,40}', k) and _int(v)}
    sources = raw.get('sources')
    if isinstance(sources, list):
        out['sources'] = [s for s in sources if isinstance(s, str) and FINGERPRINT.fullmatch(s)][:50]
    if raw.get('sensitivity') in SENSITIVITIES:
        out['sensitivity'] = raw['sensitivity']
    return out


def _canonical(records) -> str:
    return json.dumps(records, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def collect(aid) -> dict:
    """The numbers block of a workplace: every check it has kept, cleaned."""
    vibe = [c for c in (clean_vibe(s) for s in store.vibe_history(aid)) if c][-MAX_RECORDS:]
    measures = []
    for m in store.measure_history(aid):
        measures.append({k: v for k, v in m.items() if k not in ('model', 'model_key')})
    return {'vibe': vibe, 'measures': measures[-MAX_RECORDS:], 'facts': store.facts_history(aid)[-MAX_RECORDS:]}


def block(aid) -> dict:
    records = collect(aid)
    return {'format': FORMAT, 'v': VERSION, 'product': 'phantom',
            'exported': datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat(timespec='seconds'),
            'records': records, 'sha256': hashlib.sha256(_canonical(records).encode()).hexdigest()}


# ---- the file --------------------------------------------------------------------------------
def _fmt(text):
    """Plain text with **emphasis** to safe HTML."""
    return re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', html.escape(str(text)))


def _chart(reports, labels):
    if len(reports) < 2:
        return ''
    w, h, pad = 560, 160, 28
    xs = [pad + i * (w - 2 * pad) / (len(reports) - 1) for i in range(len(reports))]
    ys = [h - pad - (r['score'] / 10) * (h - 2 * pad) for r in reports]
    points = ' '.join(f'{x:.1f},{y:.1f}' for x, y in zip(xs, ys))
    dots = ''.join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4"/>' for x, y in zip(xs, ys))
    ticks = ''.join(f'<text x="{x:.1f}" y="{h - 8}" text-anchor="middle">{html.escape(l)}</text>' for x, l in zip(xs, labels))
    return (f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Environment score over the checks, from {reports[0]["score"]:.1f} to {reports[-1]["score"]:.1f} out of 10">'
            f'<line x1="{pad}" y1="{h - pad}" x2="{w - pad}" y2="{h - pad}" stroke="#c9b99f"/><polyline fill="none" stroke="#a8420a" stroke-width="2.5" points="{points}"/>'
            f'<g fill="#a8420a">{dots}</g><g font-size="11" fill="#6a5b4b">{ticks}</g></svg>')


def render(aid, name='') -> str:
    """The report as one self-contained HTML file with the numbers block inside."""
    data = block(aid)
    reports = data['records']['vibe']
    prog = forecast.build_progress(reports) if reports else None
    labels = [x['short'] for x in run_labels(reports)] if reports else []
    longs = [x['long'] for x in run_labels(reports)] if reports else []
    rows = ''.join(
        f'<tr><td>{html.escape(l)}</td><td>{r["score"]:.1f}</td><td>{html.escape(str(r.get("friendly", "")))}{"%" if "friendly" in r else ""}</td>'
        f'<td>{html.escape(str(r.get("unfriendly", "")))}{"%" if "unfriendly" in r else ""}</td><td>{r.get("flagged_count", "")}</td><td>{r.get("analyzed_n", "")}</td></tr>'
        for l, r in zip(longs, reports))
    body = []
    if prog:
        body.append(f'<h2>How it moved</h2><p>{_fmt(prog["trend"]["text"])}</p>')
        body.append('<ul>' + ''.join(f'<li>{_fmt(x["text"])}</li>' for x in prog['health']) + '</ul>' if prog['health'] else '')
        body.append(_chart(reports, labels))
        f = prog.get('forecast')
        if f:
            body.append(f'<h2>Where it is heading</h2><p><strong>{f["improve"]}%</strong> toward improving, <strong>{f["worsen"]}%</strong> toward getting worse, based on {f["n_reports"]} checks '
                        f'(confidence: {html.escape(f["confidence"])}).</p><ul>' + ''.join(f'<li>{html.escape(x)}</li>' for x in f['factors']) + f'</ul><p class="note">{html.escape(f["caveat"])}</p>')
        if prog['recommendations']:
            body.append('<h2>What to try next</h2><ul>' + ''.join(f'<li>{_fmt(x["text"])}</li>' for x in prog['recommendations']) + '</ul>')
        body.append(f'<h2>The checks</h2><table><thead><tr><th>Check</th><th>Score (of 10)</th><th>Friendly</th><th>Unfriendly</th><th>Flagged</th><th>Messages</th></tr></thead><tbody>{rows}</tbody></table>')
    else:
        body.append('<p>No Vibe Check has been saved for this environment yet, so there is nothing to show. Run a check, then download the report again.</p>')
    title = html.escape(name or 'Environment')
    stamp = long_date(data['exported']) if data['exported'] else ''
    payload = json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True).replace('</', '<\\/')
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Progress report | Felixa Phantom</title>'
            '<style>body{margin:0;background:#fbf6ec;color:#2a2118;font:16px/1.5 system-ui,sans-serif}main{max-width:720px;margin:0 auto;padding:24px 16px}h1{font-size:26px;margin:0}h2{font-size:19px;margin:28px 0 6px}'
            'svg{width:100%;height:auto;background:#fff;border-radius:12px}table{width:100%;border-collapse:collapse;background:#fff}th,td{padding:8px;border-bottom:1px solid #eadfcb;text-align:left;font-size:14px}'
            '.note,.meta{color:#6a5b4b;font-size:14px}@media print{body{background:#fff}}</style></head><body><main>'
            f'<p class="meta">Felixa Phantom</p><h1>Progress report: {title}</h1><p class="meta">Made {html.escape(stamp)}. Keep this file: adding it back to Felixa Phantom restores this history, '
            'on this device or another.</p>' + ''.join(body) +
            '<p class="note">This file holds scores, counts and dates. It holds no messages and no names of people. Anyone you share it with can read the environment name above and these numbers.</p>'
            f'<script type="application/json" id="phantom-numbers">{payload}</script></main></body></html>')


# ---- bringing it back ------------------------------------------------------------------------
def parse(raw: bytes) -> dict:
    """The validated records inside an uploaded report (HTML) or numbers file (JSON). ImportError_ says why a file cannot be used."""
    if len(raw) > MAX_BYTES:
        raise ImportError_('That file is too large to be a progress report.')
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise ImportError_('That is not a Felixa Phantom progress report.') from None
    found = BLOCK.search(text)
    payload = found.group(1).replace('<\\/', '</') if found else text.strip()
    try:
        data = json.loads(payload)
    except ValueError:
        raise ImportError_('That is not a Felixa Phantom progress report.') from None
    if not isinstance(data, dict) or data.get('format') != FORMAT or data.get('product') != 'phantom':
        raise ImportError_('That is not a Felixa Phantom progress report.')
    if data.get('v') != VERSION:
        raise ImportError_('This report was made by a version of Felixa Phantom that this one cannot read.')
    records = data.get('records')
    if not isinstance(records, dict) or any(not isinstance(records.get(k, []), list) for k in ('vibe', 'measures', 'facts')):
        raise ImportError_('That progress report is damaged.')
    if hashlib.sha256(_canonical(records).encode()).hexdigest() != data.get('sha256'):
        raise ImportError_('That progress report was changed or damaged after it was made, so it was not added.')
    if any(len(records.get(k, [])) > MAX_RECORDS for k in ('vibe', 'measures', 'facts')):
        raise ImportError_('That progress report holds too many checks.')
    clean = {'vibe': [c for c in (clean_vibe(s) for s in records.get('vibe', [])) if c],
             'measures': [c for c in (store.clean_measure_snapshot(s) for s in records.get('measures', [])) if c],
             'facts': [c for c in (store.clean_facts(s) for s in records.get('facts', [])) if c]}
    limit = (datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(days=2)).isoformat()[:10]
    if any(r['created_at'][:10] > limit for kind in clean.values() for r in kind):
        raise ImportError_('That progress report holds dates in the future.')
    if not any(clean.values()):
        raise ImportError_('That progress report holds no checks.')
    return clean


def add(aid, raw: bytes) -> dict:
    """Adds the checks of an uploaded report to a workplace, skipping the ones it already has (same date). Returns how many were added of each kind."""
    clean = parse(raw)
    added = {'vibe': 0, 'measures': 0, 'facts': 0}
    have_vibe = {s.get('created_at') for s in store.vibe_history(aid)}
    for rec in clean['vibe']:
        if rec['created_at'] not in have_vibe:
            with store.db() as c:
                c.execute('INSERT INTO vibe_history(analysis_id,created_at,snapshot_json) VALUES(?,?,?)', (aid, rec['created_at'], json.dumps(rec)))
            added['vibe'] += 1
    have_measure = {m['created_at'] for m in store.measure_history(aid)}
    for rec in clean['measures']:
        if rec['created_at'] not in have_measure:
            rec.pop('gen', None)                                   # a set of messages on another device: its number means nothing here
            with store.db() as c:
                c.execute('INSERT INTO measure_history(analysis_id,created_at,snapshot_json,gen) VALUES(?,?,?,?)', (aid, rec['created_at'], json.dumps(rec), None))
            added['measures'] += 1
    have_facts = {f['created_at'] for f in store.facts_history(aid)}
    for rec in clean['facts']:
        if rec['created_at'] not in have_facts:
            with store.db() as c:
                c.execute('INSERT INTO check_facts(analysis_id,created_at,gen,version,facts_json) VALUES(?,?,?,?,?)', (aid, rec['created_at'], None, rec['version'], json.dumps(rec)))
            added['facts'] += 1
    return added
