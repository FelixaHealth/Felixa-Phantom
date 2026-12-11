"""The Settings page: how strict a new check is, the look, what the app keeps, and deleting everything. The engine, the hide-names box, the time messages are kept and the Claude and OpenAI cards are not on it. Run with:

    python3 -m unittest tests.test_settings -v
"""
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from test_app import AppCase, flash  # noqa: E402


class Settings(AppCase):
    def test_the_page_is_in_the_top_bar_and_covers_the_whole_app(self):
        top = self.client.get('/').text.split('</header>', 1)[0]
        self.assertIn('href="/settings"', top)
        page = self.client.get('/settings').text
        for needle in ('Settings for the whole app', 'How a new check starts', 'Appearance', 'About this app', 'Danger zone', 'name="default_sensitivity"', 'name="theme-choice"', 'Save settings'):
            self.assertIn(needle, page, needle)
        self.assertIn('aria-current="page"', page.split('</header>', 1)[0])

    def test_the_engine_the_claude_and_openai_cards_and_two_defaults_are_off_the_page(self):
        page = self.client.get('/settings').text
        for gone in ('Your Claude login', 'Claude and OpenAI switches', 'action="/settings/switches"', 'name="switch_', 'name="default_engine"', 'Engine on this computer',
                     'name="default_incognito"', 'Hide names by default', 'name="retention_days"', 'Keep messages for'):
            self.assertNotIn(gone, page, gone)
        for kept in ('Version', 'Workplaces', 'Your data is kept in'):                      # the rest of the About card stays
            self.assertIn(f'<dt>{kept}</dt>', page)

    def test_saved_defaults_come_back_and_are_used_by_new_workplaces_and_new_checks(self):
        r = self.client.post('/settings', data={'default_engine': 'rules:words', 'default_sensitivity': 'low', 'default_incognito': '1'})          # a Settings page from before these two left it
        self.assertIn('Settings saved', flash(r))
        page = self.client.get('/settings').text
        self.assertRegex(page, r'name="default_sensitivity" value="low" checked')
        aid = self.new_analysis(name='Defaults')
        self.assertEqual(self.store.get_analysis(aid)['vibe_sensitivity'], 'low')
        self.store.new_check(aid)
        engine_page = self.client.get(f'/analysis/{aid}/check/6').text
        self.assertRegex(engine_page, r'value="rules:words"\s+checked')
        self.client.post('/settings', data={'default_engine': '', 'default_sensitivity': 'medium'})
        self.store.new_check(aid)

    def test_saving_the_page_changes_the_strictness_and_leaves_the_other_defaults_as_they_are(self):
        self.store.set_setting('default_engine', 'rules:words')
        self.store.set_setting('default_incognito', '1')
        self.store.set_setting('retention_days', '7')
        r = self.client.post('/settings', data={'default_sensitivity': 'low'})                  # all the page sends now
        self.assertIn('Settings saved', flash(r))
        self.assertEqual(self.store.setting('default_sensitivity'), 'low')
        self.assertEqual((self.store.setting('default_engine'), self.store.setting('default_incognito'), self.store.retention_days()), ('rules:words', '1', 7))
        self.assertIn('Choose how strict', flash(self.client.post('/settings', data={'default_sensitivity': 'wild'})))
        self.assertEqual(self.store.setting('default_sensitivity'), 'low')

    def test_a_value_that_is_not_offered_is_refused_and_nothing_changes(self):
        self.client.post('/settings', data={'default_engine': '', 'default_sensitivity': 'high'})
        self.assertIn('Choose one of the engines', flash(self.client.post('/settings', data={'default_engine': 'gpt-99', 'default_sensitivity': 'low'})))
        self.assertIn('Choose how strict', flash(self.client.post('/settings', data={'default_engine': '', 'default_sensitivity': 'wild'})))
        self.assertEqual(self.store.setting('default_sensitivity'), 'high')

    def test_the_claude_login_is_not_on_the_page_whether_it_is_ready_missing_or_off(self):
        import cloud
        for ready, offered in ((True, True), (False, True), (False, False)):
            with mock.patch.object(cloud, 'login_available', return_value=ready), mock.patch.object(cloud, 'login_offered', return_value=offered):
                page = self.client.get('/settings').text
            for gone in ('Your Claude login', 'Claude Code was not found', 'switched off', 'Ready.'):
                self.assertNotIn(gone, page, (ready, offered, gone))

    def test_delete_everything_needs_the_words_and_then_removes_every_workplace(self):
        self.new_analysis(name='One')
        self.new_analysis(name='Two')
        self.client.post('/settings', data={'default_engine': '', 'default_sensitivity': 'low'})
        before = len(self.store.workplaces())
        self.assertGreaterEqual(before, 2)
        self.assertIn('Nothing was deleted', flash(self.client.post('/settings/delete-all', data={'confirm': 'yes'})))
        self.assertEqual(len(self.store.workplaces()), before)
        self.assertIn('Deleted', flash(self.client.post('/settings/delete-all', data={'confirm': ' Delete Everything '})))
        self.assertEqual(self.store.workplaces(), [])
        self.assertEqual(self.store.setting('default_sensitivity'), 'low', 'the settings stay')

    def test_delete_only_the_ticked_workplaces(self):
        a = self.new_analysis(name='Keep Me')
        b = self.new_analysis(name='Drop Me')
        page = self.client.get('/settings').text
        self.assertIn('Delete the workplaces I choose', page)
        self.assertIn(f'value="{b}"', page)
        self.assertIn('Nothing was deleted', flash(self.client.post('/settings/delete-selected', data={'ids': [str(b)], 'confirm': 'no'})))
        self.assertIn('Nothing was deleted', flash(self.client.post('/settings/delete-selected', data={'confirm': 'delete'})))
        self.assertIn('Deleted 1 workplace', flash(self.client.post('/settings/delete-selected', data={'ids': [str(b), '99999'], 'confirm': ' Delete '})))
        names = [w['person_name'] for w in self.store.workplaces()]
        self.assertIn('Keep Me', names)
        self.assertNotIn('Drop Me', names)
        self.assertTrue(self.store.get_analysis(a))

class Switches(AppCase):
    """The Claude login and OpenAI on/off switches: the route and what it does to the engine lists. The Settings page no longer shows them."""

    def setUp(self):
        super().setUp()
        for key in ('FELIXA_PASSWORD', 'FELIXA_VAULT', 'FELIXA_CLAUDE_LOGIN'):
            patcher = mock.patch.dict('os.environ', {}, clear=False)
            patcher.start()
            self.addCleanup(patcher.stop)
            import os
            os.environ.pop(key, None)
        import store
        for name in ('claude_login', 'codex_login', 'openai'):
            store.set_setting(f'switch_{name}', '')

    def test_the_claude_switch_removes_and_restores_the_login_engines(self):
        import app as phantom_app
        self.assertTrue(any(g == 'Your Claude login' for _v, _l, g in phantom_app.engine_choices()))
        self.assertIn('Switches saved', flash(self.client.post('/settings/switches', data={'switch_openai': '1'})))
        self.assertFalse(any(g == 'Your Claude login' for _v, _l, g in phantom_app.engine_choices()))
        self.client.post('/settings/switches', data={'switch_claude_login': '1'})
        self.assertTrue(any(g == 'Your Claude login' for _v, _l, g in phantom_app.engine_choices()))

    def test_the_openai_login_switch_removes_and_restores_the_codex_engine(self):
        import app as phantom_app
        self.assertTrue(any(g == 'Your OpenAI login' for _v, _l, g in phantom_app.engine_choices()))
        self.client.post('/settings/switches', data={'switch_claude_login': '1'})
        self.assertFalse(any(g == 'Your OpenAI login' for _v, _l, g in phantom_app.engine_choices()))
        self.client.post('/settings/switches', data={'switch_codex_login': '1'})
        self.assertTrue(any(g == 'Your OpenAI login' for _v, _l, g in phantom_app.engine_choices()))
        import os
        os.environ['FELIXA_PASSWORD'] = 'x'                       # a shared app: the host's flag decides, a stored 'on' is ignored
        import cloud
        self.assertFalse(cloud.codex_offered())
        os.environ['FELIXA_CODEX_LOGIN'] = '1'
        self.assertTrue(cloud.codex_offered())
        os.environ.pop('FELIXA_CODEX_LOGIN'); os.environ.pop('FELIXA_PASSWORD')

    def test_the_openai_switch_hides_openai_only_when_a_key_exists(self):
        import app as phantom_app
        with mock.patch('config.openai_key', return_value='sk-test'):
            self.assertTrue(any(g == 'OpenAI API' for _v, _l, g in phantom_app.engine_choices()))
            self.client.post('/settings/switches', data={'switch_claude_login': '1'})
            self.assertFalse(any(g == 'OpenAI API' for _v, _l, g in phantom_app.engine_choices()))
            self.client.post('/settings/switches', data={'switch_claude_login': '1', 'switch_openai': '1'})
            self.assertTrue(any(g == 'OpenAI API' for _v, _l, g in phantom_app.engine_choices()))

    def test_a_default_engine_that_the_switch_removes_is_cleared(self):
        import store
        self.client.post('/settings', data={'default_engine': 'claudecode:' + __import__('cloud').LOGIN_MODELS[0][0], 'default_sensitivity': 'low'})
        self.client.post('/settings/switches', data={'switch_openai': '1'})
        self.assertEqual(store.setting('default_engine'), '')

    def test_the_environment_flag_still_wins_and_a_shared_app_cannot_be_switched_by_a_visitor(self):
        import os, app as phantom_app, cloud
        os.environ['FELIXA_CLAUDE_LOGIN'] = '0'
        self.client.post('/settings/switches', data={'switch_claude_login': '1'})
        self.assertFalse(cloud.login_offered())
        os.environ.pop('FELIXA_CLAUDE_LOGIN')
        self.client.post('/settings/switches', data={'switch_claude_login': '1'})
        os.environ['FELIXA_PASSWORD'] = 'x'
        self.client.post('/settings/switches', data={})
        self.assertFalse(cloud.login_offered())          # the host has not set FELIXA_CLAUDE_LOGIN=1
        os.environ['FELIXA_CLAUDE_LOGIN'] = '1'
        self.assertTrue(cloud.login_offered())            # a stored 'off' is ignored on a shared app
        os.environ.pop('FELIXA_PASSWORD')
        os.environ.pop('FELIXA_CLAUDE_LOGIN')
        for editable in (True, False):                                      # the page has no switches, whoever may change them
            with mock.patch('cloud.switches_editable', return_value=editable):
                page = self.client.get('/settings').text
            self.assertNotIn('host sets these switches', page)
            self.assertNotIn('action="/settings/switches"', page)


if __name__ == '__main__':
    unittest.main()
