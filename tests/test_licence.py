"""Access through the Felixa master (licence.py): code entry, status on each visit, options, the reader, the count of one analysis. Run with:

    python3 -m unittest tests.test_licence -v
"""
import re
import time
import unittest

import licence
from unittest import mock

from starlette.testclient import TestClient

from tests.test_vault import VaultCase

STATUS = {'org_name': 'Acme Care', 'state': 'trial', 'reason': None, 'product': 'phantom', 'engine': 'claude', 'message': 'Trial: 14 days left.', 'check_again_s': 3600,
          'features': {'analysis': True, 'upload': True, 'tracks': True, 'highrisk': True, 'pdf': True, 'teach': True}, 'limits': {'week': 7, 'month': 25, 'year': 150},
          'used': {'week': 0, 'month': 0, 'year': 0}, 'remaining': {'week': 7, 'month': 25, 'year': 150}}


class FakeMaster:
    def __init__(self):
        self.status = dict(STATUS)
        self.reach = True
        self.calls = []
        self.use_code = 200
        self.sharing = None

    def __call__(self, method, path, body=None, token=''):
        self.calls.append((method, path, body, token))
        if not self.reach:
            return 0, {}
        if path == '/api/license/activate':
            return (200, {'token': 'T' * 30, **self.status}) if body['code'] == 'GOODCODE1234' and body['product'] == 'phantom' else (404, {'error': 'This code is not valid'})
        if token != 'T' * 30:
            return 401, {'error': 'Not allowed'}
        if path == '/api/license/status':
            return 200, dict(self.status)
        if path == '/api/license/terms' and method == 'GET':
            return 200, {'needed': bool(self.status.get('terms')), 'email': '', 'intro': 'I confirm that:', 'notes': ['A note.'],
                         'boxes': [{'key': k, 'text': k, 'url': 'https://master.test/legal/terms'} for k in ('terms', 'privacy', 'acceptable_use')]}
        if path == '/api/license/terms':
            if not all((body.get('boxes') or {}).get(k) is True for k in ('terms', 'privacy', 'acceptable_use')):
                return 400, {'error': 'Tick all three boxes to continue.'}
            self.status['terms'] = False
            return 200, {'ok': True, **({'training': self.sharing} if body.get('training') else {})}
        if path == '/api/license/use':
            return self.use_code, {**self.status, 'allowed': self.use_code == 200}
        if path == '/api/license/wish':
            return 201, {'ok': True}
        return 404, {}


class Licence(VaultCase):
    def setUp(self):
        self.master = FakeMaster()
        self.patches = [mock.patch.dict('os.environ', {'FELIXA_MASTER_URL': 'https://master.test'}), mock.patch('licence._call', self.master)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def browser(self):
        return TestClient(self.app.app, follow_redirects=False, base_url='https://testserver')

    def open(self, client, token='T' * 30):
        return client.post('/vault/open', content=b'', headers={'x-phantom-licence': token} if token else {})

    def signed_in(self):
        client = self.browser()
        self.assertEqual(self.open(client).status_code, 200)
        return client

    def test_the_agreement_is_accepted_before_a_workspace_opens(self):
        self.master.status['terms'] = True
        client = self.browser()
        r = self.open(client)
        self.assertEqual((r.status_code, r.json()['error'], len(r.json()['terms']['boxes'])), (409, 'terms_needed', 3))
        self.assertNotIn('set-cookie', r.headers)                                       # no workspace was opened
        head = {'x-phantom-licence': 'T' * 30}
        r = client.post('/vault/terms', json={'boxes': {'terms': True}}, headers=head)
        self.assertEqual((r.status_code, r.json()['error']), (400, 'Tick all three boxes to continue.'))
        ticks = {'terms': True, 'privacy': True, 'acceptable_use': True}
        self.assertEqual(client.post('/vault/terms', json={'boxes': ticks, 'email': 'a@example.test'}, headers=head).status_code, 200)
        self.assertIn(('POST', '/api/license/terms', {'boxes': ticks, 'email': 'a@example.test'}, 'T' * 30), self.master.calls)
        self.assertEqual(self.open(client).status_code, 200)
        self.assertIn('lic-terms', client.get('/vault/open').text)
        self.assertIn('https://master.test/legal/terms', client.get('/vault/open').text)

    def test_the_words_of_the_agreement_reach_the_create_account_screen(self):
        self.master.status['terms'] = True
        client = self.browser()
        r = client.get('/vault/terms-text', headers={'x-phantom-licence': 'T' * 30})
        self.assertEqual((r.status_code, r.json()['needed'], len(r.json()['boxes'])), (200, True, 3))
        self.assertEqual(client.get('/vault/terms-text').json(), {'needed': False})                  # no device, nothing to show
        self.master.status['terms'] = False
        self.assertEqual(client.get('/vault/terms-text', headers={'x-phantom-licence': 'T' * 30}).json()['needed'], False)

    def test_the_optional_box_about_training_is_passed_on_and_its_token_goes_to_the_browser(self):
        self.master.status['terms'] = True
        self.master.sharing = {'install_id': 'INS-ABCDEF', 'token': 'k' * 43, 'version': '1'}
        client = self.browser()
        ticks = {'terms': True, 'privacy': True, 'acceptable_use': True}
        r = client.post('/vault/terms', json={'boxes': ticks, 'email': 'a@example.test', 'training': 'h' * 64}, headers={'x-phantom-licence': 'T' * 30})
        self.assertEqual(r.json(), {'ok': True, 'training': self.master.sharing})
        self.assertIn(('POST', '/api/license/terms', {'boxes': ticks, 'email': 'a@example.test', 'training': 'h' * 64}, 'T' * 30), self.master.calls)

    def test_a_visit_needs_a_code_and_the_page_asks_for_one(self):
        client = self.browser()
        r = self.open(client, token='')
        self.assertEqual((r.status_code, r.json()['error']), (401, 'code_needed'))
        page = client.get('/vault/open').text
        self.assertIn('lic-input', page)
        self.assertIn('data-licence', page)

    def test_a_source_request_reaches_the_felixa_team(self):
        r = self.signed_in().post('/source-request', json={'name': '  Signal   export '})
        self.assertEqual((r.status_code, r.json()), (200, {'sent': True}))
        self.assertIn(('POST', '/api/license/wish', {'text': 'Signal export', 'product': 'phantom'}, 'T' * 30), self.master.calls)
        client = self.signed_in()
        self.assertEqual(client.post('/source-request', json={'name': ' '}).status_code, 400)
        self.master.reach = False
        self.assertEqual(client.post('/source-request', json={'name': 'Signal'}).json(), {'sent': False})

    def test_the_sign_in_page_has_the_lost_code_form_the_passkey_lock_and_the_master_address(self):
        page = self.browser().get('/vault/open').text
        for key in ('lic-lost-open', 'lic-mail', 'lic-lost-go', 'mem-pk', 'data-master="https://master.test"'):
            self.assertIn(key, page)
        self.assertIn("connect-src 'self' https://master.test", self.browser().get('/vault/open').headers['content-security-policy'])

    def test_the_sign_in_page_opens_with_the_welcome_screen_and_waits_for_start(self):
        """The frog Welcome screen (the text decodes letter by letter) is the first thing on the sign-in page, as in Felixa Hermit; the sign-in starts after Start."""
        client = self.browser()
        page = client.get('/vault/open').text
        for key in ('id="welcome"', 'id="wl-start"', 'class="wl-h"', '/static/welcome.css', '/static/welcome.js', '/static/theme.js', 'welcome-logo.mp4'):
            self.assertIn(key, page)
        self.assertLess(page.index('id="welcome"'), page.index('data-vault-open'))
        self.assertIn('#welcome', client.get('/static/welcome.css').text)
        self.assertIn('phantom-welcome-start', client.get('/static/vault.js').text)
        self.assertIn('phantom-welcome-start', client.get('/static/welcome.js').text)
        app_page = client.get('/static/style.css').text
        self.assertNotIn('#welcome{display:none', app_page)          # one copy of the Welcome style, in welcome.css

    def test_the_passkey_lock_is_offered_right_after_the_code_is_accepted(self):
        client = self.browser()
        page = client.get('/vault/open').text
        for key in ('id="lic-pk"', 'id="lic-pk-yes"', 'id="lic-pk-no"'):
            self.assertIn(key, page)
        js = client.get('/static/vault.js').text
        self.assertIn("getElementById('lic-pk-yes')", js)
        self.assertIn('passkeyMake()', js)

    def test_a_new_trial_workspace_opens_with_the_demo_in_it_and_a_paid_one_opens_empty(self):
        trial = self.signed_in()
        names = [line for line in re.findall(r'href="/\?w=\d+"><span>([^<]+)</span>', trial.get('/').text)]
        self.assertEqual(names, ['Env1'])
        self.assertNotIn('action="/demo"', trial.get('/').text)                                 # there is no button: the demo is simply there
        self.master.status['state'] = 'active'
        paid = self.signed_in()
        self.assertEqual(re.findall(r'href="/\?w=\d+"><span>([^<]+)</span>', paid.get('/').text), [])

    def test_a_trial_workspace_that_comes_back_from_the_device_is_not_given_the_demo_again(self):
        first = self.signed_in()
        before = re.findall(r'href="/\?w=\d+"><span>([^<]+)</span>', first.get('/').text)
        mine = first.get('/vault/export').content
        self.assertTrue(mine)
        second = self.browser()
        r = second.post('/vault/open', content=mine, headers={'x-phantom-licence': 'T' * 30})
        self.assertEqual(r.status_code, 200)
        names = re.findall(r'href="/\?w=\d+"><span>([^<]+)</span>', second.get('/').text)
        self.assertEqual(names, before)                                                          # the same two workplaces, not two more

    def test_the_menu_and_settings_show_the_licence(self):
        client = self.signed_in()
        page = client.get('/settings').text
        self.assertIn('href="/settings#licence"', page)
        self.assertIn('id="licence"', page)

    def test_the_passkey_lock_script_is_served_and_settings_has_no_workspace_card(self):
        client = self.signed_in()
        self.assertNotIn('id="workspace"', client.get('/settings').text)          # the owner took the card off Settings
        js = client.get('/static/vault.js').text
        self.assertIn('userVerification', js)
        self.assertIn('/api/license/reissue', js)

    def test_the_passkey_lock_says_what_went_wrong_and_waits_for_a_press(self):
        """A passkey that fails shows why in plain words; a device that cannot hold one is not offered it; the browser's window opens on a press of the button, never on its own
        (Safari refuses a prompt that no tap asked for)."""
        js = self.browser().get('/static/vault.js').text
        for key in ('isUserVerifyingPlatformAuthenticatorAvailable', 'passkeyWhy(', 'NotAllowedError', 'InvalidStateError', 'SecurityError', 'NotSupportedError',
                    'This device has no fingerprint, face or PIN lock that a passkey can use.', 'Try again, or tap Not now.', 'A passkey prompt is already open.',
                    'Tap Use passkey to try again'):
            self.assertIn(key, js)
        self.assertIn("getElementById('mem-pk').addEventListener('click', unlock)", js)
        self.assertIn("getElementById('mem-req').addEventListener('click', function () { askAccess(); })", js)
        self.assertIn('var hideAll = function () { hideScreens();', js)                     # showing the waiting or request screen hides every other screen, the sign-in page too
        self.assertNotIn('unlock(true)', js)                                        # nothing opens the window before the button is pressed
        self.assertNotIn("msg.textContent = 'Welcome back.'; unlock", js)
        self.assertNotIn('setTimeout(function () { pkBox.hidden = true; proceed(); }, 3500)', js)          # no timer moves on before the person has read why it failed
        self.assertNotIn('The passkey was not accepted. Try again.', js)          # the old answer that named no reason

    def test_the_passkey_offer_is_a_screen_of_its_own_before_the_browsers_passkey_window(self):
        """Like the Hermit sign-in: a heading, one plain line, the "Set up a passkey" button with the key on it. The passkey lock itself is the Use passkey button of the sign-in page."""
        client = self.browser()
        page = client.get('/vault/open').text
        offer = page[page.index('id="lic-pk"'):page.index('id="lic-paused"')]
        for key in ('class="lk-h">Signed in</h1>', 'Lock this device with a passkey?', 'id="lic-pk-yes" class="lk-key"', 'class="kicon"', 'Set up a passkey</button>', 'id="lic-pk-no"', 'id="lic-pk-msg"'):
            self.assertIn(key, offer)
        self.assertEqual(page.count('class="kicon"'), 1)                              # the key is on the passkey offer button
        self.assertIn('.lk-h{', page)
        js = client.get('/static/vault.js').text
        self.assertIn("name: 'Felixa Phantom', displayName: 'Felixa Phantom'", js)     # what the browser's own window shows for the passkey
        self.assertNotIn('this-device', js)

    def test_i_need_a_code_leads_to_the_request_form_not_to_the_front_page_of_the_website(self):
        """The link asks for the form itself: the Phantom page of the website, scrolled to the request form. A setting that names only the site, or only the page, still lands there."""
        import licence
        form = 'https://www.felixahealth.com/phantom/#access'
        for setting, landing in (('https://www.felixahealth.com/phantom', form), ('https://www.felixahealth.com/phantom/', form), ('https://www.felixahealth.com/phantom#access', form),
                                 ('https://www.felixahealth.com', form), ('https://www.felixahealth.com/', form), ('  https://www.felixahealth.com/phantom/  ', form),
                                 ('https://www.felixahealth.com/phantom/#request', 'https://www.felixahealth.com/phantom/#request'),
                                 ('https://help.example.com/get-access', 'https://help.example.com/get-access#access'),
                                 ('http://localhost:8000/request?lang=en', 'http://localhost:8000/request?lang=en#access')):
            with mock.patch.dict('os.environ', {'FELIXA_REQUEST_URL': setting}):
                self.assertEqual(licence.request_url(), landing, setting)

    def test_the_request_link_is_left_out_unless_the_setting_is_a_plain_web_address(self):
        import licence
        for setting in ('', '   ', 'javascript:alert(1)', 'data:text/html,hi', 'ftp://www.felixahealth.com/phantom', '//www.felixahealth.com/phantom', 'www.felixahealth.com/phantom',
                        'https://user:secret@www.felixahealth.com/phantom', 'https://', 'https://[bad'):
            with mock.patch.dict('os.environ', {'FELIXA_REQUEST_URL': setting}):
                self.assertEqual(licence.request_url(), '', setting)
                self.assertNotIn('request access', self.browser().get('/vault/open').text, setting)

    def test_the_sign_in_page_opens_the_request_form_in_a_new_tab_and_writes_the_address_safely(self):
        with mock.patch.dict('os.environ', {'FELIXA_REQUEST_URL': 'https://www.felixahealth.com/phantom'}):
            page = self.browser().get('/vault/open').text
        self.assertIn('<a class="file" href="https://www.felixahealth.com/phantom/#access" target="_blank" rel="noopener">I need a code: request access</a>', page)
        self.assertLess(page.index('id="lic-code"'), page.index('I need a code: request access'))          # on the code screen, where the code is asked for
        with mock.patch.dict('os.environ', {'FELIXA_REQUEST_URL': 'https://www.felixahealth.com/phantom?a=1&b="2"'}):
            page = self.browser().get('/vault/open').text
        self.assertIn('href="https://www.felixahealth.com/phantom/?a=1&amp;b=&quot;2&quot;#access"', page)

    def test_the_first_screen_offers_start_free_trial_or_sign_in_with_a_quiet_install_link_and_no_welcome_screen(self):
        page = self.browser().get('/vault/open').text
        setup = page[page.index('id="lic-setup"'):page.index('id="lic-trial"')]
        for part in ('id="su-go" class="pri">Start free trial</button>', 'id="su-req" class="alt">', '<span>Request access</span>', 'id="su-dl" class="alt">', '<span>Install app</span>', 'id="su-steps"', 'class="or"', '\u2190 Back to the website'):
            self.assertIn(part, setup)
        for gone in ('su-org', 'su-region', 'Region', 'su-code'):
            self.assertNotIn(gone, setup)
        trial = page[page.index('id="lic-trial"'):page.index('id="lic-login"')]
        for part in ('id="su-name"', 'id="su-mail"', 'id="su-org"', 'Organisation name (optional)', 'id="su-start" class="pri">Start free trial</button>'):
            self.assertIn(part, trial)
        self.assertLess(trial.index('su-name'), trial.index('su-org'))                     # name and e-mail first; the organisation is optional and last
        login = page[page.index('id="lic-login"'):page.index('id="lic-ask"')]
        for part in ('Create account', 'id="lg-mail"', 'readonly', 'id="lg-pw"'):
            self.assertIn(part, login)
        member = page[page.index('id="lic-member"'):page.index('id="lic-forgot"')]
        for part in ('aria-label="Email"', 'id="mem-pw"', 'id="mem-eye"', 'id="mem-go" class="pri">Sign in</button>', 'class="or"', 'id="mem-pk" class="alt">', 'Sign in with a passkey', 'Use an access code</span>', 'id="mem-req"', 'Request access</button>', 'id="mem-trial"', 'id="mem-forgot">Forgot password?', 'id="mem-notyou"'):
            self.assertIn(part, member)
        self.assertIn('src="/static/felixa-logo.webp"', page)                      # the sign-in page shows the Felixa F with its name
        self.assertNotIn('id="lic-lock"', page)                                            # the passkey lock is part of the sign-in page
        for part in ('id="lic-ask"', 'id="rq-confirm"', 'id="lic-wait"', 'id="wt-check"', 'id="rq-opts"', 'id="lic-ask-full"'):          # asking for full access lives on the paused screen
            self.assertIn(part, page)
        js = self.browser().get('/static/vault.js').text
        self.assertIn("sessionStorage.setItem('phantom-welcomed', '1')", js)

    def test_a_request_for_access_goes_to_the_master_with_only_the_form_fields_and_is_polled(self):
        client = self.browser()
        sent = {'name': 'Ana', 'email': 'ana@example.org', 'org_name': 'Clinic', 'note': '', 'options': ['analysis', 'teach'], 'admin': True}
        with mock.patch('licence.request_access', return_value=(201, {'request_id': 'REQ-ABC123', 'poll_secret': 's' * 20})) as call:
            r = client.post('/vault/request', json=sent)
        self.assertEqual(r.json(), {'request_id': 'REQ-ABC123', 'poll_secret': 's' * 20})
        self.assertNotIn('admin', call.call_args[0][0])
        self.assertEqual(call.call_args[0][0]['options'], ['analysis', 'teach'])
        self.assertEqual(client.post('/vault/request', json={**sent, 'options': ['BAD KEY']}).status_code, 400)
        with mock.patch('licence.request_access', return_value=(429, {})):
            self.assertEqual(client.post('/vault/request', json=sent).status_code, 400)
        with mock.patch('licence.request_poll', return_value=(200, {'status': 'approved', 'code': 'GOODCODE1234'})):
            self.assertEqual(client.post('/vault/request/poll', json={'id': 'REQ-ABC123', 'secret': 's' * 20}).json(), {'status': 'approved', 'code': 'GOODCODE1234'})
        with mock.patch('licence.request_poll', return_value=(200, {'status': 'pending'})):
            self.assertEqual(client.post('/vault/request/poll', json={'id': 'REQ-ABC123', 'secret': 's' * 20}).json(), {'status': 'pending'})
        with mock.patch('licence.request_poll', return_value=(404, {})):
            self.assertEqual(client.post('/vault/request/poll', json={'id': 'REQ-ABC123', 'secret': 's' * 20}).status_code, 404)
        self.assertEqual(client.post('/vault/request/poll', json={'id': '../x', 'secret': 'short'}).status_code, 404)

    def test_the_code_is_checked_by_the_master_and_the_token_goes_to_the_browser(self):
        client = self.browser()
        self.assertEqual(client.post('/vault/activate', json={'code': 'WRONG'}).status_code, 400)
        self.assertEqual(client.post('/vault/activate', json={'code': ''}).status_code, 400)
        r = client.post('/vault/activate', json={'code': 'GOODCODE1234'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['token'], 'T' * 30)
        self.assertNotIn('token', r.json()['status'])
        self.assertEqual(self.master.calls[-1][2]['product'], 'phantom')           # a Hermit code does not open Phantom

    def test_every_page_loads_the_first_open_guide(self):
        client = self.signed_in()
        page = client.get('/', headers={'accept': 'text/html'}).text
        self.assertIn('/static/guide.js', page)
        self.assertEqual(client.get('/static/guide.js').status_code, 200)

    def test_the_form_profile_goes_to_the_master_for_a_trial_and_a_request_and_the_shared_form_is_served(self):
        client = self.browser()
        prof = {'goals': ['Gaming'], 'size': '101+', 'admins': 2, 'features': ['Toxicity']}
        with mock.patch('licence.signup', return_value=(201, {'code': 'ABCDEFGH2345', 'mailed': False})) as call:
            client.post('/vault/signup', json={'org_name': 'Acme', 'contact_name': 'Ann', 'contact_email': 'ann@example.com', 'region': 'EU', 'profile': prof})
        self.assertEqual(call.call_args[0][0]['profile'], prof)
        with mock.patch('licence.request_access', return_value=(201, {'request_id': 'REQ-ABC123', 'poll_secret': 's' * 20})) as call:
            client.post('/vault/request', json={'name': 'Ana', 'email': 'ana@example.org', 'org_name': 'Clinic', 'profile': prof})
        self.assertEqual(call.call_args[0][0]['profile'], prof)
        with mock.patch('licence.signup', return_value=(201, {'code': 'ABCDEFGH2345', 'mailed': False})) as call:
            client.post('/vault/signup', json={'org_name': 'Acme', 'contact_name': 'Ann', 'contact_email': 'ann@example.com', 'region': 'EU', 'profile': 'x'})
        self.assertNotIn('profile', call.call_args[0][0])                                  # only an object passes
        js = client.get('/static/felixa-form.js')
        self.assertEqual(js.status_code, 200); self.assertIn('Free trial', js.text); self.assertIn('Request access', js.text); self.assertIn('Environment privacy', js.text)
        self.assertIn('/static/felixa-form.js', client.get('/vault/open').text)

    def test_a_trial_gets_a_code_from_the_master_and_the_first_login_is_made_with_the_device_token(self):
        client = self.browser()
        sent = {'org_name': 'Acme', 'contact_name': 'Ann', 'contact_email': 'ann@example.com', 'region': 'EU', 'workplace': 'Main'}
        with mock.patch('licence.signup', return_value=(201, {'code': 'ABCDEFGH2345', 'state': 'trial', 'mailed': False})) as call:
            r = client.post('/vault/signup', json=sent)
        self.assertEqual(r.json(), {'mailed': False, 'code': 'ABCDEFGH2345'})           # no mail at the master: the code is shown
        self.assertEqual(call.call_args[0][0], {**sent, 'want_code': True})
        with mock.patch('licence.signup', return_value=(201, {'mailed': True, 'state': 'trial'})):
            self.assertEqual(client.post('/vault/signup', json=sent).json(), {'mailed': True})      # mailed: the code is not on the screen
        with mock.patch('licence.signup', return_value=(409, {})):
            self.assertEqual(client.post('/vault/signup', json=sent).status_code, 400)
        with mock.patch('licence.member_setup', return_value=(200, {'ok': True, 'email': 'ann@example.com'})) as call:
            r = client.post('/vault/member/setup', json={'password': 'correct horse battery'}, headers={'x-phantom-licence': 'T' * 30})
        self.assertEqual((r.status_code, r.json()), (200, {'ok': True})); self.assertEqual(call.call_args[0], ('T' * 30, 'correct horse battery'))
        with mock.patch('licence.member_setup', return_value=(400, {'error': 'Use a password of at least 10 characters.'})):
            r = client.post('/vault/member/setup', json={'password': 'x'}, headers={'x-phantom-licence': 'T' * 30})
        self.assertEqual((r.status_code, r.json()['error']), (400, 'Use a password of at least 10 characters.'))

    def test_a_busy_master_does_not_make_the_device_forget_its_activation(self):
        client = self.browser()
        for code in (429, 500, 502, 503):
            with mock.patch('licence.status', return_value=(code, {})):
                r = self.open(client, token='T' * 30)
            self.assertEqual((r.status_code, r.json()['error'] != 'code_needed'), (503, True), code)

    def test_open_with_a_good_device_works_and_a_revoked_one_is_asked_for_a_code(self):
        client = self.signed_in()
        self.assertEqual(client.get('/', headers={'accept': 'text/html'}).status_code, 200)
        r = self.open(self.browser(), token='X' * 30)
        self.assertEqual((r.status_code, r.json()['error']), (401, 'code_needed'))

    def test_an_unreachable_master_is_said_plainly_and_a_paused_organisation_is_not_let_in(self):
        self.master.reach = False
        self.assertEqual(self.open(self.browser()).status_code, 503)
        self.master.reach = True
        self.master.status = {**STATUS, 'state': 'locked', 'reason': 'trial_ended', 'message': 'Your trial has ended.'}
        r = self.open(self.browser())
        self.assertEqual(r.status_code, 402)
        self.assertEqual(r.json()['status']['message'], 'Your trial has ended.')

    def test_a_pause_during_a_visit_stops_the_pages_but_keeps_the_backup(self):
        client = self.signed_in()
        self.master.status = {**STATUS, 'state': 'locked', 'reason': 'suspended', 'message': 'This account is paused by the Felixa team.'}
        for visit in self.vault._VISITS.values():
            visit.gate.checked = float("-inf")         # long ago, whatever the machine's uptime (the app times this with time.monotonic())
        r = client.get('/', headers={'accept': 'text/html'})
        self.assertEqual((r.status_code, r.headers['location']), (303, '/vault/open?paused=1'))
        self.assertIn('paused by the Felixa team', client.get('/vault/open?paused=1').text)
        self.assertEqual(client.get('/vault/export?download=1').status_code, 200)

    def test_an_option_that_is_off_is_refused(self):
        self.master.status = {**STATUS, 'features': {**STATUS['features'], 'tracks': False, 'pdf': False}}
        client = self.signed_in()
        aid = self.make_workplace(client, 'x')
        for path in (f'/analysis/{aid}/track/trends', f'/analysis/{aid}/report.pdf'):
            r = client.get(path)
            self.assertEqual(r.status_code, 403, path)
            self.assertIn('Not included', r.text)
        self.assertNotEqual(client.get(f'/analysis/{aid}/workspace').status_code, 403)

    def test_the_reader_the_master_assigned_decides_which_engine_may_run(self):
        client = self.signed_in()                                                  # the master says claude; this check uses the local model
        aid = self.make_workplace(client, 'x')
        client.post(f'/analysis/{aid}/upload', files=[('files', ('chat.txt', b'Alice: hi\nBob: hello\nAlice: ok', 'text/plain'))])
        r = client.post(f'/analysis/{aid}/run-vibe')
        self.assertEqual(r.status_code, 303)
        self.assertIn('Press%20Go%20to%20run', r.headers.get('set-cookie', ''))       # no engine is named to a customer
        self.assertTrue(licence.engine_allowed('claude_login,ollama', 'ollama') and licence.engine_allowed('claude_login,ollama', 'claudecode:sonnet'))
        self.assertFalse(licence.engine_allowed('claude_login,ollama', 'codex:default') or licence.engine_allowed('openai_login', 'claude:x'))
        self.assertTrue(licence.engine_allowed('local', 'llama3') and licence.engine_allowed('', 'claude:x') and licence.engine_allowed('openai_login', __import__('rules').ENGINE))
        self.assertFalse([c for c in self.master.calls if c[1] == '/api/license/use'])

    def test_one_analysis_is_counted_with_a_number_only_and_the_cap_stops_it(self):
        self.master.status = {**STATUS, 'engine': 'local'}
        client = self.signed_in()
        aid = self.make_workplace(client, 'x')
        client.post(f'/analysis/{aid}/upload', files=[('files', ('chat.txt', b'Alice: hi\nBob: hello\nAlice: ok', 'text/plain'))])
        self.master.use_code = 402
        r = client.post(f'/analysis/{aid}/run-vibe')
        self.assertEqual(r.status_code, 303)
        uses = [c for c in self.master.calls if c[1] == '/api/license/use']
        self.assertTrue(uses)
        self.assertEqual(set(uses[-1][2]), {'n', 'ref'})                             # nothing but a count and a reference
        self.assertIsNone(client.get(f'/analysis/{aid}/job').json().get('status'))   # no job was made

    def test_sharing_is_offered_only_when_the_setup_allows_it_and_hands_over_only_the_messages(self):
        client = self.signed_in()
        aid = self.make_workplace(client, 'x')
        client.post(f'/analysis/{aid}/upload', files=[('files', ('chat.txt', b'Alice: hi\nBob: hello\nAlice: ok', 'text/plain'))])
        page = client.get('/settings').text
        self.assertIn('data-share-settings', page)
        self.assertIn('<meta name="phantom-master" content="https://master.test">', page)
        self.assertIn('connect-src \'self\' https://master.test', client.get('/settings').headers['content-security-policy'])
        data = client.get(f'/analysis/{aid}/share.json').json()
        self.assertEqual(len(data['messages']), 3)
        self.assertEqual(set(data['messages'][0]), {'who', 'text', 'at'})

    def test_sharing_is_hidden_and_refused_when_the_option_is_off(self):
        self.master.status = {**STATUS, 'features': {**STATUS['features'], 'teach': False}}
        client = self.signed_in()
        aid = self.make_workplace(client, 'x')
        page = client.get('/settings').text
        self.assertNotIn('data-share-settings', page)
        self.assertNotIn('phantom-master', page)
        self.assertEqual(client.get(f'/analysis/{aid}/share.json').status_code, 403)

    def test_no_shared_password_is_needed_with_the_master(self):
        with mock.patch.dict('os.environ', {'FELIXA_REQUIRE_AUTH': '1'}):
            client = self.browser()
            self.assertEqual(client.get('/vault/open').status_code, 200)

    def test_without_a_master_nothing_changes(self):
        with mock.patch.dict('os.environ', {'FELIXA_MASTER_URL': ''}):
            client = self.browser()
            self.assertEqual(self.open(client, token='').status_code, 200)
            self.assertNotIn('lic-input', client.get('/vault/open').text)


if __name__ == '__main__':
    unittest.main()


class SideMenu(unittest.TestCase):
    def test_menu_groups_each_page_once(self):
        html = open('templates/base.html').read()
        for label in ('Analysis', 'Vibe Check', 'Sentiment', 'Badges &amp; Alerts', 'Report', 'Heated language'):
            self.assertEqual(html.count('<span>' + label + '</span>'), 1, label)
        self.assertIn('<span>Results</span></a><button class="sx-gt"', html)
        for k in ('Empathy',):
            self.assertEqual(html.count("'" + k + "'"), 1, k)
        for k in ('Trends', 'Conflict', 'De-escalation'):
            self.assertNotIn("'" + k + "'", html, k)


class Launcher(unittest.TestCase):
    def run_launcher(self, env):
        import subprocess, sys, os
        base = {'PATH': os.environ['PATH'], 'FELIXA_NO_LOCAL_MODEL': '1'}
        r = subprocess.run([sys.executable, 'start_online.py'], env={**base, **env}, capture_output=True, text=True, timeout=20)
        return r.stderr + r.stdout

    def test_the_master_and_the_vault_need_no_shared_password_or_volume(self):
        self.assertIn('FELIXA_PASSWORD is required', self.run_launcher({}))
        out = self.run_launcher({'FELIXA_VAULT': '1', 'FELIXA_MASTER_URL': 'https://master.example.com', 'RAILWAY_ENVIRONMENT_ID': 'x'})
        self.assertNotIn('FELIXA_PASSWORD', out)
        self.assertNotIn('volume', out)
        self.assertIn('FELIXA_ANTHROPIC_API_KEY', out)          # the next thing it asks for


class MasterUnderAPath(unittest.TestCase):
    def test_the_page_rule_names_the_site_when_the_master_lives_under_a_path(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {'FELIXA_MASTER_URL': 'https://www.example.com/master/'}):
            import app
            self.assertIn("connect-src 'self' https://www.example.com;", app.csp())
            import licence
            self.assertEqual(licence.master() + '/api/license/config', 'https://www.example.com/master/api/license/config')


class RemoteEngine(unittest.TestCase):
    def test_a_remote_ollama_means_this_container_starts_no_model_server(self):
        src = open('start_online.py').read()
        self.assertIn('remote_model', src)
        self.assertIn('ollama = None if no_model_server', src)
        self.assertIn('if not no_model_server:\n        threading.Thread', src)
