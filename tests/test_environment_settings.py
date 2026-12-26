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


if __name__ == '__main__':
    unittest.main()
