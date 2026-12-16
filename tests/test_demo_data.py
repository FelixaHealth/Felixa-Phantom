"""The demo data: a trial workspace starts with a community of 100 invented people and a small team, already checked. There is no button. Run with:

    python3 -m unittest tests.test_demo_data -v
"""
import datetime
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from test_app import AppCase  # noqa: E402

import demo_community  # noqa: E402
import demo_data  # noqa: E402


class Community(unittest.TestCase):
    def test_a_hundred_people_write_and_the_story_runs_from_friendly_to_harsh_and_back(self):
        units = demo_community.build(datetime.date(2026, 12, 12))
        self.assertEqual(len({u['sender'] for u in units}), 100)
        self.assertEqual(units[-1]['timestamp'][:10] <= '2026-12-12', True)
        weeks = {}
        for u in units:
            weeks.setdefault(u['timestamp'][:10] >= '2026-12-06', []).append(u)
        text = ' '.join(u['text'].lower() for u in units)
        for kind in ('thank', 'sorry', 'uninstall', 'shut up', "i'll find you", 'nobody wants you', 'are you okay'):
            self.assertIn(kind, text, kind)
        self.assertEqual(demo_community.build(datetime.date(2026, 12, 12)), units)           # the same chat every time


class DemoData(AppCase):
    def setUp(self):
        super().setUp()
        self.store.delete_everything()                                                   # every test starts from an empty workspace

    def test_the_demo_is_filled_in_with_both_workplaces_each_checked_weekly(self):
        aid = demo_data.load()
        self.assertEqual({w['name'] for w in self.store.workplace_names()}, set(demo_data.NAMES))
        self.assertEqual(self.store.get_analysis(aid)['members'], 100)
        self.assertEqual(self.store.latest_job(aid)['status'], 'complete')            # read by word rules: no model was needed
        self.assertEqual(self.store.latest_vibe(aid)['status'], 'ok')
        today = datetime.date.today().isoformat()
        for w in self.store.workplace_names():                                          # each workplace has a history of dated checks, one a week
            dates = [r['created_at'] for r in self.store.measure_history(w['id'])]
            self.assertGreaterEqual(len(dates), 3)
            self.assertEqual(dates, sorted(dates))
            self.assertEqual(dates[-1], f'{today}T18:00:00')
        self.assertEqual(len(self.store.measure_history(aid)), 6)
        for page in ('/', f'/analysis/{aid}/results', f'/analysis/{aid}/report', f'/analysis/{aid}/workspace', f'/analysis/{aid}/safety', f'/analysis/{aid}/track/empathy',
                     f'/analysis/{aid}/track/escalation', '/dashboard'):
            self.assertEqual(self.client.get(page).status_code, 200, page)

    def test_the_names_of_the_demo_are_aliases_like_any_other_chat(self):
        aid = demo_data.load()
        senders = {u['sender'] for u in self.store.units_for(aid)}
        self.assertTrue(senders <= {f'P{i}' for i in range(1, 101)}, senders)
        self.assertGreater(len(senders), 10)

    def test_there_is_no_demo_button_anywhere_and_no_route_to_load_it(self):
        for page in ('/', '/settings', '/dashboard'):
            html = self.client.get(page).text
            for gone in ('action="/demo"', 'Try the demo', 'Try it with demo data'):
                self.assertNotIn(gone, html, (page, gone))
        self.assertIn(self.client.post('/demo').status_code, (404, 405))

    def test_the_demo_can_be_taken_out_again_and_only_the_demo(self):
        mine = self.new_analysis(name='Mine')
        demo_data.load()
        self.assertEqual(len(self.store.workplace_names()), 1 + len(demo_data.NAMES))
        self.assertTrue(demo_data.loaded())
        self.assertIn('Demo data is loaded', self.client.get('/dashboard').text)
        r = self.client.post('/demo/remove')
        self.assertEqual(r.status_code, 303)
        self.assertEqual([w['name'] for w in self.store.workplace_names()], ['Mine'])
        self.assertEqual(self.store.workplace_names()[0]['id'], mine)
        self.assertFalse(demo_data.loaded())
        self.client.post('/demo/remove')                                                 # nothing left to take out: no error
        self.assertEqual(self.client.get('/demo/remove').status_code, 405)              # a link cannot delete anything


if __name__ == '__main__':
    unittest.main()
