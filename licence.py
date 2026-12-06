"""Felixa Phantom as a client of the licence server.

Everything here is OFF until FELIXA_MASTER_URL names the licence server. With it off, no page, route or test changes.

Phantom runs on a server, so the server holds the licence: one install token for the whole deployment, kept in the
database (app_settings). A browser never sees the token. Before any page opens, the app asks whether this deployment
may be used: no token yet -> a setup page (enter a code, or ask for access); a locked licence -> a plain screen that
says why; Felixa Phantom not in the plan -> a plain screen that says so. Nothing already saved is ever deleted.

No message text, name or result is ever sent to the licence server: only the organisation's code, the access request
(name, e-mail, organisation, short note) and a count of one per check.
"""
import json
import os
import secrets
import time
import urllib.error
import urllib.request

import store

SETTING = 'licence'                   # {"token", "org_id", "org_name", "status", "checked"}
REQUEST_SETTING = 'licence_request'   # {"request_id", "poll_secret"} while an access request is waiting
GRACE_SECONDS = 72 * 3600             # how long the last answer is trusted when the licence server cannot be reached
TIMEOUT = 10
DEFAULT_RECHECK = 3600

REASONS = {
    'trial_ended': 'The free trial has ended.',
    'payment_overdue': 'The plan has not been paid in time.',
    'suspended': 'This plan is paused.',
    'limit_week': 'The limit for the last 7 days is reached.',
    'limit_month': 'The limit for the last 30 days is reached.',
    'limit_year': 'The limit for the last 12 months is reached.',
}
NOT_IN_PLAN = 'Felixa Phantom is not part of your plan. Ask us to add it.'
UNREACHABLE = 'The licence cannot be checked right now. Check the connection and try again.'


class Unreachable(Exception):
    pass


def master_url() -> str:
    return os.getenv('FELIXA_MASTER_URL', '').strip().rstrip('/')


def enabled() -> bool:
    return bool(master_url())


def _call(method, path, body=None, token=None):
    """One request to the licence server. Returns (http status, parsed JSON or {}). Raises Unreachable when there is no answer."""
    headers = {'Accept': 'application/json'}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    request = urllib.request.Request(master_url() + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            code, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        code, raw = error.code, error.read()
    except (OSError, ValueError) as error:
        raise Unreachable(str(error))
    try:
        parsed = json.loads(raw.decode() or '{}')
    except ValueError:
        parsed = {}
    return code, parsed if isinstance(parsed, dict) else {}


def _load() -> dict:
    try:
        saved = json.loads(store.setting(SETTING) or '{}')
    except ValueError:
        saved = {}
    return saved if isinstance(saved, dict) else {}


def _save(saved: dict):
    store.set_setting(SETTING, json.dumps(saved))


def _forget():
    store.set_setting(SETTING, '')


def _keep_status(saved: dict, status: dict) -> dict:
    saved['status'] = {k: v for k, v in status.items() if k != 'token'}
    saved['checked'] = time.time()
    if status.get('org_name'):
        saved['org_name'] = status['org_name']
    _save(saved)
    return saved


def _in_plan(status: dict) -> bool:
    """Phantom is opt-in: a missing `features`, or a missing `phantom` inside it, means it is not in the plan."""
    features = status.get('features')
    return isinstance(features, dict) and features.get('phantom') is True


def _locked_reason(status: dict):
    if status.get('state') == 'locked':
        return status.get('reason') or 'suspended'
    return None


def current() -> dict:
    """The saved licence with a status that is fresh enough: asks the server again when the last answer is older than the server said.
    Returns {} when there is no token. Adds 'stale' when the server could not be reached (the last answer is still inside the grace time)
    and 'unreachable' when it could not be reached and the last answer is too old to trust."""
    saved = _load()
    if not saved.get('token'):
        return {}
    status = saved.get('status') or {}
    age = time.time() - float(saved.get('checked') or 0)
    if status and age < int(status.get('check_again_s') or DEFAULT_RECHECK):
        return saved
    try:
        code, answer = _call('GET', '/api/license/status', token=saved['token'])
    except Unreachable:
        if status and age < GRACE_SECONDS:
            return {**saved, 'stale': True}
        return {**saved, 'unreachable': True}
    if code == 401:                                      # the device was revoked or the token is unknown: back to the setup page
        _forget()
        return {}
    if code == 200:
        return _keep_status(saved, answer)
    return {**saved, 'unreachable': True} if not status or age >= GRACE_SECONDS else {**saved, 'stale': True}


def gate():
    """None when this deployment may be used. Otherwise {'kind': 'setup'|'locked'|'plan'|'unreachable', 'message': ...}."""
    if not enabled():
        return None
    saved = current()
    if not saved:
        return {'kind': 'setup', 'message': ''}
    if saved.get('unreachable'):
        return {'kind': 'unreachable', 'message': UNREACHABLE}
    status = saved.get('status') or {}
    reason = _locked_reason(status)
    if reason:
        return {'kind': 'locked', 'message': REASONS.get(reason, REASONS['suspended']), 'pay_note': status.get('pay_note') or ''}
    if not _in_plan(status):
        return {'kind': 'plan', 'message': NOT_IN_PLAN}
    return None


def check_now():
    """Forgets how old the last answer is, so the next look asks the server."""
    saved = _load()
    if saved.get('token'):
        saved['checked'] = 0
        _save(saved)
    return gate()


def activate(code: str):
    """Route: activate with a code. Returns (ok, message)."""
    code = (code or '').strip().upper().replace(' ', '')
    if not code:
        return False, 'Enter the code you were sent.'
    try:
        status_code, answer = _call('POST', '/api/license/activate', {'code': code})
    except Unreachable:
        return False, UNREACHABLE
    if status_code == 429:
        return False, 'Too many tries. Please try again in an hour.'
    if status_code != 200 or not answer.get('token'):
        return False, 'That code is not valid, or it has been used up.'
    saved = {'token': answer['token'], 'org_id': answer.get('org_id'), 'org_name': answer.get('org_name', '')}
    _keep_status(saved, answer)
    store.set_setting(REQUEST_SETTING, '')
    return True, ''


def request_access(name: str, email: str, org_name: str, note: str):
    """Route: ask for access. Returns (ok, message). The answer is kept so the page can wait for the decision."""
    name, email, org_name, note = (name or '').strip(), (email or '').strip(), (org_name or '').strip(), (note or '').strip()[:300]
    if not name or not org_name or '@' not in email:
        return False, 'Fill in your name, your organisation and a valid e-mail address.'
    body = {'name': name, 'email': email, 'org_name': org_name, 'note': note, 'options': ['phantom']}
    try:
        code, answer = _call('POST', '/api/license/request', body)
    except Unreachable:
        return False, UNREACHABLE
    if code == 429:
        return False, 'Too many requests. Please try again in an hour.'
    if code != 201 or not answer.get('request_id'):
        return False, 'The request could not be sent. Check the details and try again.'
    store.set_setting(REQUEST_SETTING, json.dumps({'request_id': answer['request_id'], 'poll_secret': answer.get('poll_secret', '')}))
    return True, ''


def pending_request() -> bool:
    try:
        saved = json.loads(store.setting(REQUEST_SETTING) or '{}')
    except ValueError:
        return False
    return bool(isinstance(saved, dict) and saved.get('request_id'))


def poll_request():
    """Asks whether the waiting request was decided. Returns 'none' | 'pending' | 'denied' | 'approved' (the code is then used at once) | 'error'."""
    try:
        saved = json.loads(store.setting(REQUEST_SETTING) or '{}')
    except ValueError:
        saved = {}
    if not isinstance(saved, dict) or not saved.get('request_id'):
        return 'none'
    from urllib.parse import quote
    try:
        code, answer = _call('GET', f"/api/license/request/{quote(str(saved['request_id']), safe='')}?secret={quote(str(saved.get('poll_secret', '')), safe='')}")
    except Unreachable:
        return 'error'
    if code == 404:
        store.set_setting(REQUEST_SETTING, '')
        return 'none'
    if code != 200:
        return 'error'
    state = answer.get('status')
    if state == 'denied':
        store.set_setting(REQUEST_SETTING, '')
        return 'denied'
    if state == 'approved' and answer.get('code'):
        ok, _message = activate(answer['code'])
        return 'approved' if ok else 'error'
    return 'pending'


def cancel_request():
    store.set_setting(REQUEST_SETTING, '')


def leave():
    """Forgets the token on this deployment. Saved workplaces and results stay as they are."""
    _forget()


def use(n: int = 1):
    """Asks the licence server before a check starts. Returns (allowed, message). With the licence layer off it always allows."""
    if not enabled():
        return True, ''
    saved = current()
    if not saved:
        return False, 'Set up the licence first.'
    if saved.get('unreachable'):
        return False, UNREACHABLE
    try:
        code, answer = _call('POST', '/api/license/use', {'n': n, 'ref': 'phantom:' + secrets.token_hex(12)}, token=saved['token'])
    except Unreachable:
        status = saved.get('status') or {}
        if _locked_reason(status):
            return False, REASONS.get(_locked_reason(status), REASONS['suspended'])
        return (True, '') if _in_plan(status) else (False, NOT_IN_PLAN)           # inside the grace time the last answer decides
    if code == 401:
        _forget()
        return False, 'Set up the licence first.'
    if code in (200, 402) and answer.get('state'):
        _keep_status(saved, answer)
    if code == 402 or answer.get('allowed') is False:
        return False, REASONS.get(answer.get('reason') or '', REASONS['suspended'])
    if code == 200 and answer.get('allowed') is True:
        return (True, '') if _in_plan(answer) else (False, NOT_IN_PLAN)
    return False, UNREACHABLE


def _days_left(ts):
    try:
        return max(0, -int(-(float(ts) - time.time()) // 86400))      # whole days, a started day counts
    except (TypeError, ValueError):
        return None


def summary() -> dict:
    """What the Settings panel shows, from the saved answer only (no network). {} when the licence layer is off."""
    if not enabled():
        return {}
    saved = _load()
    status = saved.get('status') or {}
    if not saved.get('token'):
        return {'on': True, 'linked': False}
    state = status.get('state')
    ends = status.get('paid_until') if state == 'active' else status.get('trial_ends')
    bars = []
    for key, label in (('week', 'Last 7 days'), ('month', 'Last 30 days'), ('year', 'Last 12 months')):
        cap = (status.get('limits') or {}).get(key)
        used = (status.get('used') or {}).get(key, 0)
        bars.append({'label': label, 'used': used, 'cap': cap, 'pct': 0 if not cap else min(100, int(100 * used / cap))})
    return {'on': True, 'linked': True, 'org_name': saved.get('org_name') or status.get('org_name') or '', 'state': state,
            'days_left': _days_left(ends), 'bars': bars, 'in_plan': _in_plan(status), 'reason': REASONS.get(status.get('reason') or '', '')}
