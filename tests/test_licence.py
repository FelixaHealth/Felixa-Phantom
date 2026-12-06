"""Felixa Phantom as a client of the licence server, tested against a small fake server. Run with:

    python3 -m unittest tests.test_licence -v

The fake server answers the routes Phantom calls. These tests prove what Phantom does with each answer. They do not prove that a real
licence server agrees: that is the end-to-end run in tools/licence_e2e.md.
"""
import json
import os
import pathlib
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import urlparse

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from test_app import AppCase, flash  # noqa: E402


class FakeMaster:
    """In-memory licence server. `status` is what routes 3, 4 and 5 return; `calls` records (method, path, body, token)."""

    def __init__(self):
        self.calls = []
        self.reset()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _answer(self, code, body):
                raw = json.dumps(body).encode()
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _handle(self, method):
                length = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(length) or b'{}') if length else None
                token = (self.headers.get('Authorization') or '').removeprefix('Bearer ')
                path = urlparse(self.path).path
                owner.calls.append((method, self.path, body, token))
                code, answer = owner.route(method, path, body, token)
                self._answer(code, answer)

            def do_GET(self):
                self._handle('GET')

            def do_POST(self):
                self._handle('POST')

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:%d' % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def reset(self):
        self.calls.clear()
        self.token = 'T' * 43
        self.code = 'ABCD2345WXYZ'
        self.revoked = False
        self.request_state = 'pending'
        self.use_answer = None
        self.status = {'org_id': 'o1', 'org_name': 'Acme', 'state': 'active', 'reason': None, 'trial_ends': None, 'paid_until': time.time() + 20 * 86400,
                       'limits': {'week': 10, 'month': 30, 'year': 200}, 'used': {'week': 1, 'month': 2, 'year': 3}, 'features': {'phantom': True},
                       'pay_note': '', 'check_again_s': 3600}

    def route(self, method, path, body, token):
        if path == '/api/license/activate':
            if (body or {}).get('code') == self.code:
                return 200, {**self.status, 'token': self.token}
            return 404, {}
        if path == '/api/license/request' and method == 'POST':
            return 201, {'request_id': 'r1', 'poll_secret': 's1'}
        if path == '/api/license/request/r1':
            return 200, ({'status': self.request_state, 'code': self.code} if self.request_state == 'approved' else {'status': self.request_state})
        if token != self.token or self.revoked:
            return 401, {}
        if path == '/api/license/status':
            return 200, self.status
        if path == '/api/license/use':
            if self.use_answer:
                return self.use_answer
            return 200, {'allowed': True, **self.status}
        return 404, {}

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


class Licence(AppCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.master = FakeMaster()

    @classmethod
    def tearDownClass(cls):
        cls.master.stop()
        super().tearDownClass()

    def setUp(self):
        super().setUp()
        self.master.reset()
        for key in ('licence', 'licence_request'):
            self.store.set_setting(key, '')
        self.env = mock.patch.dict(os.environ, {'FELIXA_MASTER_URL': self.master.url})
        self.env.start()
        self.addCleanup(self.env.stop)

    def make(self, chat=False, **kw):
        """A workplace made with the licence layer off, as one saved before the licence was switched on."""
        with mock.patch.dict(os.environ, {'FELIXA_MASTER_URL': ''}):
            return self.with_chat(**kw) if chat else self.new_analysis(**kw)

    def link(self):
        r = self.client.post('/licence/code', data={'code': self.master.code})
        self.assertEqual(r.headers['location'], '/', flash(r))

    def test_off_without_a_master_address_nothing_changes(self):
        with mock.patch.dict(os.environ, {'FELIXA_MASTER_URL': ''}):
            self.assertEqual(self.client.get('/').status_code, 200)
            self.assertNotIn('id="licence"', self.client.get('/settings').text)
        self.assertEqual(self.master.calls, [])

    def test_no_token_every_page_goes_to_the_setup_page_but_health_stays_open(self):
        for path in ('/', '/settings', '/new'):
            r = self.client.get(path)
            self.assertEqual((r.status_code, r.headers['location']), (303, '/licence'), path)
        page = self.client.get('/licence').text
        self.assertIn('Set up your licence', page)
        self.assertIn('Ask for access', page)
        self.assertEqual(self.client.get('/health').status_code, 200)
        self.assertEqual(self.client.get('/static/style.css').status_code, 200)

    def test_a_good_code_opens_the_app_and_a_bad_one_says_so(self):
        r = self.client.post('/licence/code', data={'code': 'WRONGWRONG12'})
        self.assertIn('not valid', flash(r))
        self.link()
        self.assertEqual(self.client.get('/').status_code, 200)
        self.assertEqual(self.client.get('/licence').headers['location'], '/')

    def test_phantom_not_in_the_plan_shows_the_plain_screen_and_nothing_else(self):
        for features in ({'phantom': False}, {}, None):
            self.master.status['features'] = features
            if features is None:
                del self.master.status['features']
            self.store.set_setting('licence', '')
            self.link()
            self.assertEqual(self.client.get('/').headers['location'], '/licence', features)
            self.assertIn('Felixa Phantom is not part of your plan. Ask us to add it.', self.client.get('/licence').text)

    def test_a_locked_licence_says_why_shows_the_pay_note_and_keeps_the_data(self):
        aid = self.make(name='Kept')
        self.link()
        self.master.status.update(state='locked', reason='payment_overdue', pay_note='Pay by transfer to ACME.')
        self.client.post('/licence/check')
        page = self.client.get('/licence').text
        self.assertIn('This workspace is locked', page)
        self.assertIn('Pay by transfer to ACME.', page)
        self.assertIn('Everything you saved is kept', page)
        self.assertIsNotNone(self.store.get_analysis(aid))
        self.master.status.update(state='active', reason=None, pay_note='')
        r = self.client.post('/licence/check')
        self.assertEqual(r.headers['location'], '/')
        self.assertEqual(self.client.get('/').status_code, 200)

    def test_a_revoked_token_sends_the_workspace_back_to_setup(self):
        self.link()
        self.master.revoked = True
        self.client.post('/licence/check')
        self.assertIn('Set up your licence', self.client.get('/licence').text)

    def test_when_the_server_cannot_be_reached_the_last_answer_holds_for_72_hours_then_stops(self):
        self.link()
        saved = json.loads(self.store.setting('licence'))
        saved['checked'] = time.time() - 4000                          # older than check_again_s: it will ask again
        self.store.set_setting('licence', json.dumps(saved))
        with mock.patch.dict(os.environ, {'FELIXA_MASTER_URL': 'http://127.0.0.1:9'}):
            self.assertEqual(self.client.get('/').status_code, 200)
            saved['checked'] = time.time() - 73 * 3600
            self.store.set_setting('licence', json.dumps(saved))
            r = self.client.get('/')
            self.assertEqual(r.headers['location'], '/licence')
            self.assertIn('cannot be checked', self.client.get('/licence').text)

    def test_a_check_asks_the_server_first_and_carries_only_a_count_and_a_reference(self):
        aid = self.make(chat=True)
        self.link()
        self.master.calls.clear()
        job = self.run_job(aid, path='run-vibe')
        self.assertEqual(job['status'], 'complete')
        uses = [c for c in self.master.calls if c[1] == '/api/license/use']
        self.assertEqual(len(uses), 1)
        _m, _p, body, token = uses[0]
        self.assertEqual(token, self.master.token)
        self.assertEqual(body['n'], 1)
        self.assertTrue(body['ref'].startswith('phantom:') and len(body['ref']) <= 40)
        self.assertEqual(set(body), {'n', 'ref'})
        everything = json.dumps([c[2] for c in self.master.calls])
        self.assertNotIn('guild', everything.lower())

    def test_a_refused_check_does_not_start_and_says_why_in_plain_words(self):
        aid = self.make(chat=True)
        self.link()
        self.master.use_answer = (402, {**self.master.status, 'allowed': False, 'reason': 'limit_week'})
        r = self.client.post(f'/analysis/{aid}/run-vibe', data={})
        self.assertEqual(r.status_code, 303)
        self.assertIn('limit for the last 7 days', flash(r))
        self.assertFalse(self.store.active_job(aid))
        self.master.use_answer = (402, {**self.master.status, 'allowed': False, 'reason': 'trial_ended'})
        self.assertIn('free trial has ended', flash(self.client.post(f'/analysis/{aid}/run-vibe', data={})))

    def test_ask_for_access_waits_then_opens_by_itself_when_approved(self):
        r = self.client.post('/licence/request', data={'name': 'Sam', 'email': 'sam@example.org', 'org_name': 'Acme', 'note': 'hello'})
        self.assertIn('request was sent', flash(r))
        body = [c for c in self.master.calls if c[1] == '/api/license/request'][0][2]
        self.assertEqual(body['options'], ['phantom'])
        self.assertIn('waiting for approval', self.client.get('/licence').text)
        self.assertIn('Still waiting', flash(self.client.post('/licence/check')))
        self.master.request_state = 'approved'
        r = self.client.post('/licence/check')
        self.assertEqual(r.headers['location'], '/')
        self.assertEqual(self.client.get('/').status_code, 200)

    def test_a_denied_request_is_said_plainly_and_the_form_comes_back(self):
        self.client.post('/licence/request', data={'name': 'Sam', 'email': 'sam@example.org', 'org_name': 'Acme'})
        self.master.request_state = 'denied'
        self.assertIn('not approved', flash(self.client.post('/licence/check')))
        self.assertIn('Send the request', self.client.get('/licence').text)

    def test_a_bad_request_form_is_refused_before_anything_is_sent(self):
        self.master.calls.clear()
        r = self.client.post('/licence/request', data={'name': '', 'email': 'nope', 'org_name': ''})
        self.assertIn('valid e-mail', flash(r))
        self.assertEqual(self.master.calls, [])

    def test_settings_shows_the_licence_and_leaving_needs_a_confirmation_and_keeps_the_data(self):
        aid = self.make(name='Still here')
        self.link()
        page = self.client.get('/settings').text
        for needle in ('Licence', 'Acme', 'Active', '20 days left', 'Last 7 days', 'Check now', 'Leave this organisation'):
            self.assertIn(needle, page, needle)
        panel = page.split('id="licence"', 1)[1].split('set-about', 1)[0].lower()
        for forbidden in ('ollama', 'claude', 'engine', 'invoice', 'reader', 'model'):
            self.assertNotIn(forbidden, panel, forbidden)
        self.assertIn('Type leave', flash(self.client.post('/licence/leave', data={'confirm': 'no'})))
        self.assertEqual(self.client.get('/').status_code, 200)
        self.client.post('/licence/leave', data={'confirm': 'leave'})
        self.assertEqual(self.client.get('/').headers['location'], '/licence')
        self.assertIsNotNone(self.store.get_analysis(aid))


if __name__ == '__main__':
    unittest.main()
