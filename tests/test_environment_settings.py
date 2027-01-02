"""The settings of one environment, as in Hermit: policies, frame, languages, level, the row buttons, the nine setup steps and research."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import envsetup  # noqa: E402
from test_app import AppCase  # noqa: E402

THREATS = b'date,user,message\n2026-03-01 10:00,a,I know where you live. I will kill you.\n2026-03-01 10:01,b,hello there\n2026-03-01 10:02,a,you are such a worthless idiot\n'


class Policies(AppCase):
    def post(self, aid, **data):
        return self.client.post(f'/analysis/{aid}/policies', data=data, follow_redirects=False)

    def test_add_change_switch_off_and_remove(self):
        aid = self.new_analysis()
        self.post(aid, do='add', id='NO-THREATS', categories=['threats', 'harassment'], enabled='1')
        row = lambda: envsetup.policies(self.store.get_analysis(aid))
        self.assertEqual(row(), {'n': 1, 'items': [{'id': 'NO-THREATS', 'categories': ['threats', 'harassment'], 'enabled': True}]})
        self.post(aid, do='toggle', id='NO-THREATS')
        self.assertFalse(row()['items'][0]['enabled'])
        self.post(aid, do='edit', id='NO-THREATS', categories=['spam'])
        self.assertEqual(row()['items'][0]['categories'], ['spam'])
        self.post(aid, do='remove', id='NO-THREATS')
        self.assertEqual(row()['items'], [])
        self.assertEqual(envsetup.version(row()), 'v4')

    def test_the_built_in_one_cannot_be_taken_and_a_code_is_checked(self):
        aid = self.new_analysis()
        for code, cats in (('hr-safety', ['threats']), ('two words', ['threats']), ('OK', []), ('OK', ['hr_safety'])):
            self.post(aid, do='add', id=code, categories=cats, enabled='1')
        self.assertEqual(envsetup.policies(self.store.get_analysis(aid))['items'], [])
        page = self.client.get(f'/analysis/{aid}/policies').text
        self.assertIn('HR-SAFETY', page)
        self.assertNotIn('value="remove"><input type="hidden" name="id" value="HR-SAFETY"', page)

    def test_policies_belong_to_one_environment(self):
        first, second = self.new_analysis('One'), self.new_analysis('Two')
        self.post(first, do='add', id='A1', categories=['spam'], enabled='1')
        self.assertEqual(envsetup.policies(self.store.get_analysis(second))['items'], [])

    def test_matches_are_candidates_found_on_this_computer(self):
        aid = self.new_analysis()
        self.upload(aid, ('t.csv', THREATS, 'text/csv'))
        self.post(aid, do='add', id='NO-THREATS', categories=['threats'], enabled='1')
        view = envsetup.policy_view(aid)
        self.assertTrue(view['rows'][0]['found'])
        self.assertIn('kill you', view['rows'][0]['found'][0]['text'])
        page = self.client.get(f'/analysis/{aid}/policies').text
        self.assertIn('Candidates, unconfirmed', page)
        self.post(aid, do='toggle', id='NO-THREATS')
        self.assertEqual(envsetup.policy_view(aid)['rows'][0]['found'], [])                 # a policy that is off matches nothing

    def test_the_organization_card_and_the_environment_reach_the_page(self):
        aid = self.new_analysis()
        org = self.client.get('/organization').text
        self.assertIn('href="/policies"', org)
        self.assertIn(f'href="/analysis/{aid}/policies"', org)
        self.assertEqual(self.client.get(f'/policies?env={aid}', follow_redirects=False).headers['location'], f'/analysis/{aid}/policies')
        self.assertRegex(self.client.get('/policies', follow_redirects=False).headers['location'], r'^/analysis/\d+/policies$')
        self.assertEqual(self.client.get('/analysis/9999/policies').status_code, 404)

    def test_an_older_database_gains_the_columns_and_keeps_its_rows(self):
        aid = self.new_analysis('Kept')
        with self.store.db() as c:
            for col in ('policies_json', 'setup_json', 'research_json'):
                c.execute(f'ALTER TABLE analyses DROP COLUMN {col}')
        self.store.init_db()
        row = self.store.get_analysis(aid)
        self.assertEqual((row['person_name'], row['policies_json'], row['setup_json']), ('Kept', None, None))


class Card(AppCase):
    def tap(self, aid, field, value, **extra):
        return self.client.post(f'/analysis/{aid}/setting', data={'field': field, 'value': value, **extra}, follow_redirects=False)

    def view(self, aid):
        return envsetup.view(self.store.get_analysis(aid))

    def test_both_places_show_the_three_rows(self):
        aid = self.new_analysis()
        for page in ('/organization', f'/analysis/{aid}/workspace'):
            text = self.client.get(page).text
            for word in ('Sensitivity', 'Frame', 'Languages', 'Strict', 'Normal', 'Relaxed'):
                self.assertIn(word, text, page)

    def test_relaxed_needs_a_reason(self):
        aid = self.new_analysis()
        self.tap(aid, 'level', 'low')
        self.assertEqual(self.view(aid)['level'], 'medium')
        self.tap(aid, 'level', 'low', reason='Adults who asked for it')
        self.assertEqual((self.view(aid)['level'], self.view(aid)['reason']), ('low', 'Adults who asked for it'))

    def test_frames_keep_at_least_one_and_the_strictest_moves_the_level(self):
        aid = self.new_analysis()
        self.store.update_analysis(aid, age_group='ad', vibe_sensitivity='medium', env_type=None)
        self.assertEqual(self.view(aid)['frames'], ['games'])
        self.tap(aid, 'frame', 'games')
        self.assertEqual(self.view(aid)['frames'], ['games'])
        self.tap(aid, 'frame', 'learn')
        row = self.store.get_analysis(aid)
        self.assertEqual((self.view(aid)['frames'], row['env_type'], row['vibe_sensitivity']), (['games', 'learn'], 'learn', 'high'))
        self.tap(aid, 'frame', 'other')
        self.assertNotIn('other', self.view(aid)['frames'])
        self.tap(aid, 'frame', 'other', other='Chess club')
        self.assertIn('Other (Chess club)', self.view(aid)['frame_text'])

    def test_languages_default_to_english_and_are_kept(self):
        aid = self.new_analysis()
        self.assertEqual(self.view(aid)['languages'], ['English'])
        self.tap(aid, 'language', 'Polish')
        self.tap(aid, 'language', 'English')
        self.tap(aid, 'language', 'Polish')
        self.assertEqual(self.view(aid)['languages'], ['Polish'])


class RowButtons(AppCase):
    def test_each_row_has_folder_edit_and_an_inline_remove(self):
        aid = self.new_analysis()
        page = self.client.get('/organization').text
        for bit in (f'href="/database?open={aid}"', f'aria-label="Edit ', f'action="/analysis/{aid}/delete" class="cm-ask"'):
            self.assertIn(bit, page)
        self.assertNotIn('Open folder</a>', page)                                         # shown once, on the row
        self.client.post(f'/analysis/{aid}/delete')
        self.assertIsNone(self.store.get_analysis(aid))


class NineSteps(AppCase):
    def step(self, aid, n, go='next', **data):
        return self.client.post(f'/analysis/{aid}/setup/{n}', data={'go': go, **data}, follow_redirects=False)

    def start(self):
        r = self.client.get('/new', follow_redirects=False)
        self.assertTrue(r.headers['location'].endswith('/setup/1'))
        return int(r.headers['location'].split('/')[2])

    def test_from_name_to_saved(self):
        aid = self.start()
        for n in range(1, 10):
            self.assertEqual(self.client.get(f'/analysis/{aid}/setup/{n}', follow_redirects=False).status_code, 200 if n in envsetup.SHOWN else 303, n)
        self.assertEqual(self.step(aid, 1, workplace_name='x').headers['location'], f'/analysis/{aid}/setup/1')
        r = self.step(aid, 1, workplace_name='Chess club', preset='learning', environment='Online community', area='Other', area_other='Chess', members='1,200',
                      user_name='Sam', user_role='Moderator', goals=['Are people engaged?'])
        self.assertEqual(r.headers['location'], f'/analysis/{aid}/setup/4')
        self.step(aid, 2, channel=['Discord', 'Other'], channel_other='Mastodon', connection='live')
        self.step(aid, 3, age_group='other', age_other='Mixed')
        self.step(aid, 4, frame=['learn', 'games'], kind=['learn:Youth club', 'tech:Company chat'])
        self.step(aid, 5, policy_mode='Paste text', policy_text='No spoilers.', rule=['Swearing'], stance_0='Not allowed', new_rule='Spoilers')
        self.step(aid, 6, language=['English', 'Other'], lang_other='Dutch')
        self.assertEqual(self.step(aid, 7, level='low').headers['location'], f'/analysis/{aid}/setup/7')
        self.step(aid, 7, level='low', reason='Asked for')
        self.step(aid, 8, new_label='Audience', new_value='Students')
        self.assertEqual(self.store.get_analysis(aid)['status'], 'draft')
        self.assertEqual(self.step(aid, 9).headers['location'], f'/analysis/{aid}/workspace')
        a = self.store.get_analysis(aid)
        self.assertEqual((a['status'], a['person_name'], a['members'], a['person_role'], a['channel'], a['connection'], a['platform']),
                         ('ready', 'Chess club', 1200, 'Chess', 'Discord, Mastodon', 'live', 'discord'))
        self.assertEqual((a['age_group'], a['env_type'], a['vibe_sensitivity'], a['sens_reason']), ('unk', 'learn', 'low', 'Asked for'))
        s = envsetup.setup(a)
        self.assertEqual((s['age_other'], s['frame_kinds'], s['lang_other']), ('Mixed', {'games': [], 'learn': ['Youth club']}, 'Dutch'))
        self.assertEqual([(r['rule'], r['stance']) for r in s['rules']], [('Swearing', 'Not allowed'), ('Spoilers', 'Note only')])
        self.assertIn('Students', self.client.get(f'/analysis/{aid}/setup/9').text + self.client.get(f'/analysis/{aid}/setup/8').text)

    def test_a_checklist_is_confirmed_until_it_changes(self):
        aid = self.start()
        self.step(aid, 5, go='confirm', rule=['Swearing'], stance_0='Allowed')
        self.assertTrue(envsetup.setup(self.store.get_analysis(aid))['rules_ok'])
        self.step(aid, 5, go='del:0', rule=['Swearing'], stance_0='Allowed')
        s = envsetup.setup(self.store.get_analysis(aid))
        self.assertEqual((s['rules'], s['rules_ok']), ([], False))

    def test_back_keeps_what_is_right_and_a_draft_can_be_discarded(self):
        aid = self.start()
        self.assertEqual(self.step(aid, 4, go='back', frame=['games']).headers['location'], f'/analysis/{aid}/setup/1')
        self.step(aid, 1, go='discard')
        self.assertIsNone(self.store.get_analysis(aid))
        kept = self.new_analysis()
        self.step(kept, 1, go='discard')
        self.assertIsNotNone(self.store.get_analysis(kept))

    def test_an_old_word_rules_default_is_not_used_to_detect_rules(self):
        aid = self.start()
        self.store.set_setting('default_engine', 'rules:words')
        self.addCleanup(self.store.set_setting, 'default_engine', '')
        r = self.step(aid, 5, go='detect', policy_mode='Paste text', policy_text='No spoilers.')
        self.assertEqual(r.headers['location'], f'/analysis/{aid}/setup/5')
        self.assertNotIn('Word rules', self.client.get(f'/analysis/{aid}/setup/5').text)      # an old default that named them is not used: the usual AI engine reads

    def test_a_rule_without_its_quote_is_dropped(self):
        found = envsetup.parse_rules('{"rules":[{"rule":"Spoilers","stance":"Not allowed","quote":"no spoilers"},{"rule":"Invented","stance":"Allowed","quote":"be nice"}]}', 'Please: No Spoilers.')
        self.assertEqual([r['rule'] for r in found], ['Spoilers'])


ANSWER = ('{"subject_kind":"place","rows":[{"label":"Platform","value":"Discord server","kind":"fact","source_ids":["S1"],"quote":"We meet on Discord."},'
          '{"label":"Pace","value":"Fast","kind":"fact","source_ids":["S1"],"quote":"not in the text"},'
          '{"label":"Community behaviour","value":"Kind to @bob","kind":"interpretation","source_ids":["S1"],"derived_from":["Platform"]}]}')


class Research(AppCase):
    def setUp(self):
        super().setUp()
        self.aid = self.new_analysis()
        self.sent = []
        import pipeline
        real = pipeline.engine_call

        def fake(a):
            def call(instructions, text, **_kw):
                self.sent.append((a['cloud_ok'], text))
                return ANSWER, 'fake'
            return call
        pipeline.engine_call = fake
        self.addCleanup(setattr, pipeline, 'engine_call', real)

    def run_step(self, **data):
        return self.client.post(f'/analysis/{self.aid}/setup/8', data={'go': 'research', 'src_family_0': 'Official page', 'src_text_0': 'We meet on Discord.', **data}, follow_redirects=False)

    def engine(self, name):
        import app
        real = app.setup_engine
        app.setup_engine = lambda a: (name, name, 'Anthropic' if name.startswith('claude') else '', '')
        self.addCleanup(setattr, app, 'setup_engine', real)

    def test_a_cloud_engine_needs_the_tick(self):
        self.engine('claude:x')
        self.run_step()
        self.assertEqual(self.sent, [])
        self.run_step(cloud_ok='1')
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(self.store.get_analysis(self.aid)['cloud_ok'])             # the consent for this text is not consent for the messages

    def test_drafts_are_checked_and_only_ticked_ones_are_kept(self):
        self.engine('qwen2.5:7b')
        self.run_step()
        drafts = envsetup.setup(self.store.get_analysis(self.aid))['drafts']
        self.assertEqual([(d['label'], d['kind']) for d in drafts], [('Platform', 'fact'), ('Pace', 'unverified'), ('Community behaviour', 'unverified')])
        self.assertEqual(self.store.get_analysis(self.aid)['research_json'], '[]')           # nothing is kept before the person says so
        self.client.post(f'/analysis/{self.aid}/setup/8', data={'go': 'keep', 'keep': ['0']})
        row = self.store.get_analysis(self.aid)
        self.assertIn('Discord server', row['research_json'])
        self.assertNotIn('Pace', row['research_json'])
        self.assertNotIn('We meet on Discord. ', row['setup_json'])
        self.client.post(f'/analysis/{self.aid}/setup/8', data={'go': 'del:0', 'value_0': 'Discord server'})
        self.assertEqual(self.store.get_analysis(self.aid)['research_json'], '[]')

    def test_a_person_is_refused(self):
        rows, wrong = envsetup.verify_research('{"subject_kind":"person"}', [])
        self.assertEqual((rows, wrong), ([], envsetup.NOPERSON))


if __name__ == '__main__':
    unittest.main()
