"""Access for Felixa Phantom, the same way as Felixa Hermit: the Felixa master (FELIXA_MASTER_URL) decides who may use the app, which reader, which options and how many analyses.

The person asks for access on the website, the Felixa team sets the organisation up in the master and mails a code. The code is entered here, once per device: the master answers
with a device token that the BROWSER keeps (never this server) and sends with each visit. The server asks the master for the status at the start of a visit and again every few
minutes, and counts one analysis with a bare number. Results, chats and names never go to the master.

Without FELIXA_MASTER_URL nothing here is active and the app works as before."""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

PRODUCT = 'phantom'
REQUEST_PAGE = '/phantom/'   # the page of the website that holds Phantom's request form
REQUEST_FORM = 'access'      # the anchor of that form on the page
EVERY = 300                  # seconds between two asks of the master during a visit at most
TIMEOUT = 8


def master() -> str:
    return os.getenv('FELIXA_MASTER_URL', '').strip().rstrip('/')


def enabled() -> bool:
    return bool(master())


def _call(method: str, path: str, body: dict | None = None, token: str = '') -> tuple[int, dict]:
    """(status code, answer). 0 when the master cannot be reached."""
    headers = {'Content-Type': 'application/json', 'Origin': os.getenv('FELIXA_PUBLIC_ORIGIN', '').strip()}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request(master() + path, method=method, headers={k: v for k, v in headers.items() if v},
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b'{}')
        except ValueError:
            return e.code, {}
    except (urllib.error.URLError, OSError, ValueError):
        return 0, {}


def activate(code: str) -> tuple[int, dict]:
    return _call('POST', '/api/license/activate', {'code': code, 'product': PRODUCT})


def signup(body: dict) -> tuple[int, dict]:
    """Starts a trial for a new organisation (the master decides whether self set-up is on)."""
    return _call('POST', '/api/license/signup', {**body, 'product': PRODUCT})


def options() -> tuple[int, dict]:
    """The choices of the request form, with the owner's prices."""
    return _call('GET', '/api/license/options?product=' + PRODUCT)


def request_access(body: dict) -> tuple[int, dict]:
    """Someone asks the Felixa team for access. The master answers with a request id and a secret for asking about the answer."""
    return _call('POST', '/api/license/request', {**body, 'product': PRODUCT})


def request_poll(rid: str, secret: str) -> tuple[int, dict]:
    """Has the Felixa team answered? Approved carries the code."""
    return _call('GET', '/api/license/request/' + urllib.parse.quote(rid, safe='') + '?secret=' + urllib.parse.quote(secret, safe=''))


def status(token: str) -> tuple[int, dict]:
    return _call('GET', '/api/license/status', None, token)


WORKPLACE_KEYS = ('environment', 'workplace_name', 'members', 'time_zone', 'area', 'channel', 'role', 'goals')
WORKPLACE_TEXT, WORKPLACE_GOALS = 200, 10
WORKPLACE_ID = re.compile(r'[A-Za-z0-9._:-]{1,40}')


def workplace_id_ok(wid) -> bool:
    return isinstance(wid, str) and WORKPLACE_ID.fullmatch(wid) is not None


def workplace_body(a) -> dict:
    """The setup answers the master may hold: labels and numbers, at most 200 characters each. No chat text, no name or e-mail of the person."""
    def text(v):
        return str(v or '').strip()[:WORKPLACE_TEXT]
    try:
        goals = [g for g in json.loads(a['goals_json'] or '[]') if isinstance(g, str)]
    except ValueError:
        goals = []
    goals = [text(g) for g in goals + [a['goal_text'] or ''] if text(g)][:WORKPLACE_GOALS]
    row = {'environment': text(a['subject_type']), 'workplace_name': text(a['person_name']), 'members': text(a['members']), 'time_zone': text(a['time_zone']),
           'area': text(a['person_role']), 'channel': text(a['channel']), 'role': text(a['user_role']), 'goals': goals}
    return {'workplace_id': a['wid'], 'workplace': {k: v for k, v in row.items() if v}}


def send_workplace(token: str, a) -> None:
    """Gives the master the full current set of workplace answers, in the background. A failure (or a 401) is ignored: it never holds up the person's work."""
    if not token or not enabled():
        return
    body = workplace_body(a)
    if not workplace_id_ok(body['workplace_id']):                  # the master would refuse it: never sent
        return
    threading.Thread(target=_call, args=('POST', '/api/license/workplace', body, token), daemon=True).start()


def send_workplace_removed(token: str, wid) -> None:
    """A workplace was deleted on the device: the master drops its entry (the same id, an empty workplace). Background, failures ignored."""
    if not token or not enabled() or not workplace_id_ok(wid):
        return
    threading.Thread(target=_call, args=('POST', '/api/license/workplace', {'workplace_id': wid, 'workplace': {}}, token), daemon=True).start()


def use(token: str, ref: str) -> tuple[int, dict]:
    """Counts one analysis. Only the number and a reference go to the master."""
    return _call('POST', '/api/license/use', {'n': 1, 'ref': ref[:40]}, token)


def report_usage(token: str, used: dict) -> None:
    """Tells the master what a paid read used, for the bill: the model and numbers, never text. In the background; a failure never holds up the person's work."""
    if not token or not enabled():
        return
    for model, (calls, tokens_in, tokens_out) in used.items():
        body = {'ref': uuid.uuid4().hex, 'model': model, 'calls': calls, 'tokens_in': tokens_in, 'tokens_out': tokens_out}
        threading.Thread(target=_call, args=('POST', '/api/license/usage', body, token), daemon=True).start()


def member_signin(email: str, password: str) -> tuple[int, dict]:
    """A person signs in with e-mail and password. The master answers with the passcode step (a ticket) or, when the account has no passcode, with a device token."""
    return _call('POST', '/api/license/member/signin', {'product': PRODUCT, 'email': email, 'password': password})


def member_forgot(email: str) -> tuple[int, dict]:
    """Forgot password: the master mails the account a one-time link. It answers the same whether the address has an account or not."""
    return _call('POST', '/api/license/member/forgot', {'product': PRODUCT, 'email': email})


def member_setup(token: str, password: str) -> tuple[int, dict]:
    """The first login of a new trial: the master makes the account for the organisation's contact e-mail with this password."""
    return _call('POST', '/api/license/member/setup', {'product': PRODUCT, 'password': password}, token)


def member_code(ticket: str, code: str) -> tuple[int, dict]:
    """The passcode of the person's authenticator app, with the ticket of the first step. The answer carries the device token, as the answer to a code does."""
    return _call('POST', '/api/license/member/signin/code', {'product': PRODUCT, 'ticket': ticket, 'code': code})


def invitation(token: str) -> tuple[int, dict]:
    """Who an invitation link is for."""
    return _call('POST', '/api/license/member/invitation', {'product': PRODUCT, 'token': token})


def accept(token: str, password: str) -> tuple[int, dict]:
    """The person chooses a password; the master makes their account and answers with the key for their authenticator app."""
    return _call('POST', '/api/license/member/accept', {'product': PRODUCT, 'token': token, 'password': password})


def members(token: str) -> tuple[int, dict]:
    return _call('GET', '/api/license/members', None, token)


def change_members(token: str, action: str, body: dict) -> tuple[int, dict]:
    """action: 'add', 'update', 'remove' or 'invite'. The master decides who may do what; this only carries the request."""
    return _call('POST', '/api/license/members' + ('' if action == 'add' else '/' + action), body, token)


def wish(token: str, text: str) -> tuple[int, dict]:
    """"Request a source": the words go to the Felixa team, who get an e-mail."""
    return _call('POST', '/api/license/wish', {'text': text, 'product': PRODUCT}, token)


def request_url() -> str:
    """Where "I need a code" goes: the request form on the website's Phantom page. FELIXA_REQUEST_URL may name that page or only the site. Either way the link lands on the form:
    a bare site address means the Phantom page (the front page of the site belongs to Hermit), and a page address gets the form's anchor, so nobody has to scroll to find it.
    Empty when the setting is empty or is not an http(s) address without a login in it, because the value ends up in a link."""
    raw = os.getenv('FELIXA_REQUEST_URL', '').strip()
    try:
        parts = urllib.parse.urlsplit(raw)
        ok = parts.scheme in ('http', 'https') and bool(parts.hostname) and not parts.username and not parts.password
    except ValueError:
        return ''
    if not ok:
        return ''
    path = parts.path if parts.path.strip('/') else REQUEST_PAGE
    if path == REQUEST_PAGE.rstrip('/'):
        path = REQUEST_PAGE                      # the site answers /phantom with a redirect to /phantom/; go there directly
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment or REQUEST_FORM))


def terms(token: str) -> tuple[int, dict]:
    """The Felixa agreement's accept screen for this device: the boxes word for word, or {'needed': False}. The master keeps the text and the record."""
    return _call('GET', '/api/license/terms', token=token)


def accept_terms(token: str, body: dict) -> tuple[int, dict]:
    return _call('POST', '/api/license/terms', body, token=token)


def terms_url() -> str:
    """Where the agreement can be read, or '' with no master."""
    return master() + '/legal/terms' if enabled() else ''


def summary(st: dict) -> dict:
    """What the page may show: no token, only the plain status."""
    keep = ('org_name', 'state', 'reason', 'trial_ends', 'paid_until', 'limits', 'used', 'remaining', 'features', 'engine', 'message', 'pay_note', 'product')
    return {k: st.get(k) for k in keep}


class Gate:
    """The licence of one visit, kept in memory with the visit and gone with it."""

    def __init__(self, token: str, st: dict, now: float):
        self.token, self.st, self.checked = token, st, now

    def refresh(self, now: float, force: bool = False) -> bool:
        """Asks the master again when the last answer is old. False when the master says the licence is gone (revoked device). An unreachable master keeps the last answer."""
        if not force and now - self.checked < min(EVERY, int(self.st.get('check_again_s') or EVERY)):
            return True
        code, st = status(self.token)
        if code == 200:
            self.st, self.checked = st, now
            return True
        if code == 401:
            return False
        self.checked = now - EVERY + 30                      # unreachable: try again in 30 seconds, keep working meanwhile
        return True

    @property
    def locked(self) -> bool:
        return self.st.get('state') in ('locked', 'setup')

    def allows(self, feature: str) -> bool:
        return bool(self.st.get('features', {}).get(feature, True))


def engines_of(assigned) -> set:
    """The readers the master gave an organisation: one word or a comma list (claude, claude_login, openai_login, ollama; the older word local means ollama). Empty: the master named none."""
    out = {x.strip() for x in str(assigned or '').split(',') if x.strip()}
    if 'local' in out:
        out.discard('local')
        out.add('ollama')
    return out


def engine_allowed(assigned, engine) -> bool:
    """Whether a check's engine is one of the readers the organisation may use. Word lists never leave the computer, so they are always allowed. With no assignment everything is."""
    import cloud, rules
    ok = engines_of(assigned)
    if not ok or rules.is_rules(engine):
        return True
    if cloud.is_api(engine):
        return 'claude' in ok
    if cloud.is_login(engine):
        return 'claude_login' in ok or 'claude' in ok
    if cloud.is_codex(engine) or cloud.is_openai(engine):
        return 'openai_login' in ok or ok == {'claude'}
    return 'ollama' in ok
