"""The people of an organisation: sign in with e-mail, the invitation page and the Members card of Settings and of the Workplace page. The Felixa master keeps the accounts; this app only carries what a person types
and shows the master's answer. A fake master stands in for it. Run with:

    python3 -m unittest tests.test_members -v
"""
import re
import unittest
from unittest import mock

from starlette.testclient import TestClient

from tests.test_licence import FakeMaster, STATUS
from tests.test_vault import VaultCase

MEMBER = 'M' * 30
ANA = {'email': 'ana@example.com', 'name': 'Ana Lee', 'role': 'Admin', 'status': 'active', 'added': 1, 'last_active': 2, 'expires': None}
NEW = {'email': 'new@example.com', 'name': 'New Person', 'role': 'Guest', 'status': 'invited', 'added': 3, 'last_active': None, 'expires': 4}


class MemberMaster(FakeMaster):
    """The master as far as people go. Every call is kept in `calls` as (method, path, body, token)."""

    def __init__(self):
        super().__init__()
        self.people = [dict(ANA), dict(NEW)]
        self.can_admin = True
        self.refuse = None                    # (status, answer) for the next call about the members list

    def __call__(self, method, path, body=None, token=''):
        if not path.startswith('/api/license/member'):
            return super().__call__(method, path, body, 'T' * 30 if token == MEMBER else token)
        self.calls.append((method, path, body, token))
        if not self.reach:
            return 0, {}
        if path == '/api/license/member/signin':
            ok = body['email'] == 'ana@example.com' and body['password'] == 'correct horse battery' and body['product'] == 'phantom'
            return (200, {'step': 'code', 'ticket': 'TICKET'}) if ok else (401, {'error': 'Email or password is not right.', 'code': 'bad_login'})
        if path == '/api/license/member/forgot':
            return (200, {'ok': True, 'mail': True, 'sent': True}) if body.get('product') == 'phantom' and body.get('email') else (400, {})
        if path == '/api/license/member/signin/code':
            if body['ticket'] == 'TICKET' and body['code'] == '123456' and body['product'] == 'phantom':
                return 200, {'token': MEMBER, **self.status, 'you': {'email': 'ana@example.com', 'name': 'Ana Lee', 'role': 'Admin'}}
            return 401, {'error': 'That passcode is not right.', 'code': 'bad_passcode'}
        if path == '/api/license/member/invitation':
            if body['token'] == 'INVITE' and body['product'] == 'phantom':
                return 200, {'email': 'new@example.com', 'organization': 'Acme Care', 'min_password': 12, 'passcode': True, 'internal': 'not for the page'}
            return 404, {'error': 'This invitation is not valid any more.', 'code': 'gone'}
        if path == '/api/license/member/accept':
            if body['token'] != 'INVITE' or body['product'] != 'phantom':
                return 404, {'error': 'This invitation is not valid any more.', 'code': 'gone'}
            if len(body['password']) < 12:
                return 400, {'error': 'Use a password of at least 12 characters.', 'code': 'short_password'}
            return 200, {'ok': True, 'email': 'new@example.com', 'organization': 'Acme Care', 'secret': 'JBSWY3DPEHPK3PXP', 'uri': 'otpauth://totp/Felixa%20Phantom:new@example.com?secret=JBSWY3DPEHPK3PXP', 'internal': 'x'}
        if token not in ('T' * 30, MEMBER):
            return 401, {'error': 'Not allowed', 'code': 'again'}
        if self.refuse:
            answer, self.refuse = self.refuse, None
            return answer
        if method == 'POST' and not body.get('email'):
            return 400, {'error': 'Enter their email, so the invitation can be sent.', 'code': 'bad_email'}
        if method == 'GET':
            return 200, {'members': self.people, 'can_manage': True, 'can_admin': self.can_admin, 'you': 'ana@example.com' if token == MEMBER else None, 'passcode': True}
        if path == '/api/license/members':
            return 200, {'hours': 72, 'passcode': True, 'member': {**NEW, 'email': body['email'], 'name': body['name'], 'role': body['role']}, 'existing': False, 'token': 'NEWINVITE'}
        if path == '/api/license/members/update':
            return 200, {'member': {**NEW, 'email': body['email'], 'role': body['role']}}
        if path == '/api/license/members/remove':
            return 200, {'ok': True}
        if path == '/api/license/members/invite':
            return 200, {'hours': 72, 'passcode': True, 'member': NEW, 'existing': False, 'token': 'AGAIN'}
        return 404, {}


class People(VaultCase):
    def setUp(self):
        self.master = MemberMaster()
        self.patches = [mock.patch.dict('os.environ', {'FELIXA_MASTER_URL': 'https://master.test'}), mock.patch('licence._call', self.master)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.vault.wipe_all()

    def browser(self):
        return TestClient(self.app.app, follow_redirects=False, base_url='https://testserver')

    def signed_in(self, token=MEMBER):
        client = self.browser()
        r = client.post('/vault/open', content=b'', headers={'x-phantom-licence': token})
        self.assertEqual(r.status_code, 200, r.text)
        return client

    def last(self, path):
        return [c for c in self.master.calls if c[1] == path][-1]

    # ---- the sign-in page
    def test_the_sign_in_page_offers_e_mail_and_its_script(self):
        page = self.browser().get('/vault/open').text
        for key in ('id="mem-open"', 'id="lic-member"', 'id="mem-mail"', 'id="mem-pw"', 'id="lic-passcode"', 'id="mem-code"', '/static/member.js'):
            self.assertIn(key, page)
        self.assertIn('autocomplete="username"', page)
        self.assertIn('autocomplete="current-password"', page)
        self.assertIn('autocomplete="one-time-code"', page)
        self.assertLess(page.index('/static/vault.js'), page.index('/static/member.js'))
        self.assertNotIn('hidden', re.search(r'<button[^>]*id="mem-open"[^>]*>', page).group(0))          # it sits in the box the page shows; hidden itself it would never be offered
        with mock.patch.dict('os.environ', {'FELIXA_MASTER_URL': ''}):                  # no master, no sign-in with e-mail
            plain = self.browser().get('/vault/open').text
        for key in ('mem-open', 'lic-member', 'member.js'):
            self.assertNotIn(key, plain)

    def test_the_scripts_hand_the_token_to_the_same_steps_as_a_code(self):
        client = self.browser()
        vault_js, member_js = client.get('/static/vault.js').text, client.get('/static/member.js').text
        self.assertIn("addEventListener('phantom-signed-in'", vault_js)
        self.assertIn('var signedIn = function (tok)', vault_js)
        self.assertEqual(vault_js.count("localStorage.setItem(KEY, tok)"), 1)             # one place keeps the token, whichever way it was given
        self.assertIn("new CustomEvent('phantom-signed-in'", member_js)
        for path in ('/vault/member/signin', '/vault/member/code'):
            self.assertIn(path, member_js)
        self.assertIn('lic-pk-yes', vault_js)                                              # the passkey offer is still there

    def test_forgot_password_goes_to_the_master_and_the_page_has_the_button(self):
        client = self.browser()
        r = client.post('/vault/member/forgot', json={'email': 'ana@example.com'}); self.assertEqual((r.status_code, r.json()), (200, {'ok': True, 'mail': True}))
        self.assertEqual(self.master.calls[-1][1], '/api/license/member/forgot')
        page = client.get('/vault/open').text
        for key in ('id="mem-forgot"', 'id="lic-forgot"', 'id="fg-mail"'): self.assertIn(key, page)

    # ---- signing in
    def test_e_mail_and_password_then_the_passcode_give_the_device_token_to_the_browser(self):
        client = self.browser()
        r = client.post('/vault/member/signin', json={'email': 'ana@example.com', 'password': 'correct horse battery'})
        self.assertEqual((r.status_code, r.json()), (200, {'step': 'code', 'ticket': 'TICKET'}))
        self.assertEqual(self.last('/api/license/member/signin')[2], {'product': 'phantom', 'email': 'ana@example.com', 'password': 'correct horse battery'})
        r = client.post('/vault/member/code', json={'ticket': 'TICKET', 'code': '123456'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['token'], MEMBER)
        self.assertEqual(r.json()['you'], {'email': 'ana@example.com', 'name': 'Ana Lee', 'role': 'Admin'})
        self.assertEqual(r.json()['status']['state'], 'trial')
        self.assertNotIn('token', r.json()['status'])
        self.assertNotIn('set-cookie', r.headers)                                          # the browser keeps the token; this server does not
        self.assertEqual(self.last('/api/license/member/signin/code')[2], {'product': 'phantom', 'ticket': 'TICKET', 'code': '123456'})
        self.assertEqual(self.signed_in().get('/', headers={'accept': 'text/html'}).status_code, 200)       # the token opens a workspace like a code's

    def test_an_account_without_a_passcode_gets_the_token_at_once(self):
        with mock.patch.object(self.master, 'status', {**STATUS}):
            real = self.master.__call__
            with mock.patch('licence._call', lambda m, p, b=None, t='': (200, {'token': MEMBER, **STATUS, 'you': {'email': 'ana@example.com'}}) if p.endswith('/signin') else real(m, p, b, t)):
                r = self.browser().post('/vault/member/signin', json={'email': 'ana@example.com', 'password': 'x'})
        self.assertEqual((r.status_code, r.json()['token']), (200, MEMBER))

    def test_the_masters_plain_words_and_status_reach_the_page(self):
        client = self.browser()
        r = client.post('/vault/member/signin', json={'email': 'ana@example.com', 'password': 'wrong'})
        self.assertEqual((r.status_code, r.json()), (401, {'error': 'Email or password is not right.', 'code': 'bad_login'}))
        r = client.post('/vault/member/code', json={'ticket': 'TICKET', 'code': '000000'})
        self.assertEqual((r.status_code, r.json()['code']), (401, 'bad_passcode'))
        for body in ({}, {'email': 5, 'password': ['x']}, [1], None):
            self.assertEqual(client.post('/vault/member/signin', json=body).status_code, 401)           # nothing breaks on a body that is not what was asked for
        self.master.reach = False
        r = client.post('/vault/member/signin', json={'email': 'ana@example.com', 'password': 'correct horse battery'})
        self.assertEqual((r.status_code, r.json()['error']), (503, 'The Felixa team cannot be reached. Try again soon.'))

    def test_an_answer_that_is_neither_the_step_nor_a_token_is_an_error(self):
        with mock.patch('licence._call', lambda *a, **k: (200, {'unexpected': True})):
            r = self.browser().post('/vault/member/signin', json={'email': 'a@b.co', 'password': 'x'})
        self.assertEqual(r.status_code, 502)
        with mock.patch('licence._call', lambda *a, **k: (500, {'error': 'boom ' * 100})):
            r = self.browser().post('/vault/member/signin', json={'email': 'a@b.co', 'password': 'x'})
        self.assertEqual(r.status_code, 502)
        self.assertLessEqual(len(r.json()['error']), 200)

    def test_without_a_master_the_routes_are_off(self):
        with mock.patch.dict('os.environ', {'FELIXA_MASTER_URL': ''}):
            client = self.browser()
            for path in ('/vault/member/signin', '/vault/member/code', '/vault/member/invitation', '/vault/member/accept'):
                r = client.post(path, json={})
                self.assertEqual((r.status_code, r.json()), (404, {'error': 'licence_off'}), path)          # the app's own answer, not the master's
            self.assertEqual(client.get('/vault/join', follow_redirects=False).status_code, 303)

    # ---- the invitation
    def test_the_join_page_needs_no_workspace_and_carries_its_script(self):
        client = self.browser()
        r = client.get('/vault/join?token=INVITE')
        self.assertEqual(r.status_code, 200)
        for key in ('id="j-form"', 'id="j-pw"', 'id="j-key"', 'id="j-uri"', '/static/join.js', '/static/join.css', 'Felixa Phantom'):
            self.assertIn(key, r.text)
        self.assertIn("script-src 'self'", r.headers['content-security-policy'])
        self.assertEqual(client.get('/static/join.css').status_code, 200)
        js = client.get('/static/join.js').text
        for path in ('/vault/member/invitation', '/vault/member/accept'):
            self.assertIn(path, js)

    def test_the_invitation_and_its_acceptance_pass_through(self):
        client = self.browser()
        r = client.post('/vault/member/invitation', json={'token': 'INVITE'})
        self.assertEqual((r.status_code, r.json()), (200, {'email': 'new@example.com', 'organization': 'Acme Care', 'min_password': 12, 'passcode': True}))     # only what the page needs
        self.assertEqual(self.last('/api/license/member/invitation')[2], {'product': 'phantom', 'token': 'INVITE'})
        r = client.post('/vault/member/invitation', json={'token': 'OLD'})
        self.assertEqual((r.status_code, r.json()['code']), (404, 'gone'))
        r = client.post('/vault/member/accept', json={'token': 'INVITE', 'password': 'short'})
        self.assertEqual((r.status_code, r.json()['code']), (400, 'short_password'))
        r = client.post('/vault/member/accept', json={'token': 'INVITE', 'password': 'a long enough password'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'ok': True, 'email': 'new@example.com', 'organization': 'Acme Care', 'secret': 'JBSWY3DPEHPK3PXP', 'uri': 'otpauth://totp/Felixa%20Phantom:new@example.com?secret=JBSWY3DPEHPK3PXP'})
        self.assertEqual(self.last('/api/license/member/accept')[2], {'product': 'phantom', 'token': 'INVITE', 'password': 'a long enough password'})

    # ---- the Members card, in Settings and on the Workplace page
    def test_settings_show_the_members_card_only_with_a_licence(self):
        page = self.signed_in().get('/settings').text
        for key in ('id="members"', 'data-members', '/static/members.js', '/static/members.css'):
            self.assertIn(key, page)
        with mock.patch.dict('os.environ', {'FELIXA_MASTER_URL': ''}):                  # a visit with no licence has nobody to manage
            client = self.browser()
            self.assertEqual(client.post('/vault/open', content=b'').status_code, 200)
            self.assertNotIn('data-members', client.get('/settings').text)
            self.assertEqual(client.get('/settings/members.json').status_code, 404)
        js = self.browser().get('/static/members.js').text
        self.assertNotIn('innerHTML', js)                                                  # what a person typed is only ever text
        for path in ('/settings/members.json', "'/settings/members/'", '/vault/join?token='):
            self.assertIn(path, js)

    def test_the_workplace_page_has_a_members_tab_only_with_a_licence(self):
        client = self.signed_in()
        aid = self.make_workplace(client, 'Acme')
        page = client.get(f'/analysis/{aid}/workspace').text
        self.assertEqual(page.count('href="#tab-members"'), 1)
        self.assertEqual(page.count('id="tab-members"'), 1)
        self.assertEqual(page.count('data-members'), 1)                                      # one card, inside the panel of the tab
        self.assertLess(page.index('href="#tab-data"'), page.index('href="#tab-members"'))      # after Overview, Teams and Data
        self.assertRegex(page, r'<div class="tabpanel" id="tab-members"[^>]*\bhidden\b')         # the panel starts closed
        self.assertLess(page.index('id="tab-members"'), page.index('data-members'))
        for key in ('/static/members.js', '/static/members.css'):
            self.assertIn(key, page)
        self.assertEqual((page.count('Members</span>'), page.count('>Members</h2>')), (1, 1))                   # the word on the tab and on the card
        self.assertFalse([c for c in self.master.calls if c[1].startswith('/api/license/members')])      # the page itself asks the master nothing: the card does, once its tab opens
        device = self.signed_in(token='T' * 30)                                           # a device opened with a code sees the tab too, in a workspace of its own
        self.assertIn('href="#tab-members"', device.get(f'/analysis/{self.make_workplace(device, "Beta")}/workspace').text)
        with mock.patch.dict('os.environ', {'FELIXA_MASTER_URL': ''}):                  # a visit with no licence has nobody to manage
            plain = self.browser()
            self.assertEqual(plain.post('/vault/open', content=b'').status_code, 200)
            other = self.make_workplace(plain, 'Gamma')
            page = plain.get(f'/analysis/{other}/workspace').text
        self.assertIn('href="#tab-teams"', page)
        for key in ('tab-members', 'data-members', 'members.js', 'members.css'):
            self.assertNotIn(key, page)

    def test_the_members_card_waits_for_its_tab(self):
        js = self.browser().get('/static/members.js').text
        for key in ("closest('.tabpanel')", 'MutationObserver', "attributeFilter: ['hidden']", 'watch.disconnect()'):
            self.assertIn(key, js)
        self.assertIn('Add a member', js)
        self.assertIn('Add this member', js)
        self.assertNotIn('Add a person', js)

    def test_the_list_comes_from_the_master_with_this_visits_token(self):
        client = self.signed_in()
        r = client.get('/settings/members.json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual([m['email'] for m in r.json()['members']], ['ana@example.com', 'new@example.com'])
        self.assertEqual((r.json()['can_manage'], r.json()['can_admin'], r.json()['you']), (True, True, 'ana@example.com'))
        self.assertEqual(self.last('/api/license/members')[3], MEMBER)
        code_device = self.signed_in(token='T' * 30).get('/settings/members.json')          # a device opened with a code is nobody in particular
        self.assertIsNone(code_device.json()['you'])

    def test_changes_go_to_the_right_route_with_only_what_the_master_takes(self):
        client = self.signed_in()
        r = client.post('/settings/members/add', json={'name': 'Bo Kim', 'email': 'bo@example.com', 'role': 'Guest', 'product': 'hermit', 'org_id': 'other', 'x': 1})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json()['token'], r.json()['hours'], r.json()['existing']), ('NEWINVITE', 72, False))
        self.assertEqual(self.master.calls[-1], ('POST', '/api/license/members', {'name': 'Bo Kim', 'email': 'bo@example.com', 'role': 'Guest'}, MEMBER))
        self.assertEqual(client.post('/settings/members/update', json={'email': 'bo@example.com', 'role': 'Collaborator', 'product': 'hermit'}).status_code, 200)
        self.assertEqual(self.master.calls[-1], ('POST', '/api/license/members/update', {'email': 'bo@example.com', 'role': 'Collaborator'}, MEMBER))
        self.assertEqual(client.post('/settings/members/remove', json={'email': 'bo@example.com'}).json(), {'ok': True})
        self.assertEqual(self.master.calls[-1][1], '/api/license/members/remove')
        self.assertEqual(client.post('/settings/members/invite', json={'email': 'new@example.com'}).json()['token'], 'AGAIN')
        self.assertEqual(self.master.calls[-1][1], '/api/license/members/invite')
        self.assertEqual(client.post('/settings/members/delete-everything', json={}).status_code, 404)
        r = client.post('/settings/members/add', content=b'not json', headers={'content-type': 'application/json'})            # an empty ask: the master says what is missing
        self.assertEqual((r.status_code, r.json()['code']), (400, 'bad_email'))
        self.assertEqual(self.master.calls[-1][2], {})

    def test_the_masters_refusals_reach_the_card_in_its_words(self):
        client = self.signed_in()
        self.master.refuse = (403, {'error': 'Only an admin can add or change an admin.', 'code': 'admins_only'})
        r = client.post('/settings/members/add', json={'name': 'Bo Kim', 'email': 'bo@example.com', 'role': 'Admin'})
        self.assertEqual((r.status_code, r.json()['error'], r.json()['code']), (403, 'Only an admin can add or change an admin.', 'admins_only'))
        self.master.refuse = (409, {'error': 'That person is already a member.', 'code': 'already'})
        self.assertEqual(client.post('/settings/members/add', json={'name': 'Bo Kim', 'email': 'ana@example.com', 'role': 'Guest'}).status_code, 409)
        self.master.refuse = (403, {'error': 'This licence is locked', 'code': 'locked'})
        self.assertEqual(client.get('/settings/members.json').json()['error'], 'This licence is locked')
        self.master.reach = False
        self.assertEqual(client.get('/settings/members.json').status_code, 503)

    def test_a_person_the_master_no_longer_knows_is_sent_back_to_sign_in(self):
        client = self.signed_in()
        self.master.refuse = (401, {'error': 'Not allowed', 'code': 'again'})
        r = client.get('/settings/members.json')
        self.assertEqual((r.status_code, r.json()['error']), (401, 'vault_closed'))
        self.assertEqual(client.get('/settings/members.json').status_code, 401)          # the visit was closed with it: the workspace folder is gone from the server
        self.assertEqual(self.vault.count(), 0)

    def test_nothing_about_people_works_without_a_visit(self):
        client = self.browser()
        self.assertEqual(client.get('/settings/members.json').status_code, 401)
        self.assertEqual(client.post('/settings/members/add', json={'name': 'Bo Kim', 'email': 'bo@example.com', 'role': 'Guest'}).status_code, 401)
        self.assertFalse([c for c in self.master.calls if c[1].startswith('/api/license/members')])


if __name__ == '__main__':
    unittest.main()
