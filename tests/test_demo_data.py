"""The demo data: one button fills an empty workspace with a finished analysis. Run with:

    python3 -m unittest tests.test_demo_data -v
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from test_app import AppCase  # noqa: E402

import demo_data  # noqa: E402


class DemoData(AppCase):
    def setUp(self):
        super().setUp()
        self.store.delete_everything()                                                   # every test starts from an empty workspace

    def test_the_demo_loads_once_into_an_empty_workspace(self):
        self.assertIn('Try it with demo data', self.client.get('/').text)
        r = self.client.post('/demo')
        self.assertEqual(r.status_code, 303)
        aid = self.store.workplace_names()[0]['id']
        self.assertEqual(self.store.workplace_names()[0]['name'], demo_data.NAME)
        self.assertEqual(r.headers['location'].split('?')[0], f'/analysis/{aid}/results')
        self.assertEqual(self.store.latest_job(aid)['status'], 'complete')            # read by word rules: no model was needed
        self.assertEqual(self.store.latest_vibe(aid)['status'], 'ok')
        self.assertGreater(self.store.count_units(aid), 10)
        for w in self.store.workplace_names():                                          # each workplace has a history of dated checks, one a week
            dates = [r['created_at'] for r in self.store.measure_history(w['id'])]
            self.assertGreaterEqual(len(dates), 3)
            self.assertEqual(dates, sorted(dates))
            self.assertEqual(dates[-1], '2026-12-16T18:00:00')
        for page in ('/', f'/analysis/{aid}/results', f'/analysis/{aid}/report', f'/analysis/{aid}/workspace', '/dashboard'):
            self.assertEqual(self.client.get(page).status_code, 200, page)
        self.client.post('/demo')                                                        # a second press adds nothing
        self.assertEqual(len(self.store.workplace_names()), 2)

    def test_the_demo_is_offered_to_a_person_who_already_has_a_workplace(self):
        aid = self.new_analysis(name='Mine')
        home = self.client.get('/').text
        self.assertIn('Try it with demo data', home)                                     # the Overview with no results offers it next to the workplace
        self.assertIn('Open Mine', home)
        for page in ('/', f'/analysis/{aid}/workspace', '/settings'):                    # and the side menu offers it on every page
            menu = self.client.get(page).text.split('<aside', 1)[1].split('</aside>', 1)[0]
            self.assertIn('action="/demo"', menu, page)
            self.assertIn('Try the demo', menu, page)
        self.client.post('/demo')
        home = self.client.get('/').text
        self.assertNotIn('Try it with demo data', home)
        self.assertNotIn('Try the demo', home)
        self.assertIn('Demo data is loaded', home)
        self.assertIn('action="/demo/remove"', home)

    def test_the_demo_can_be_taken_out_again_and_only_the_demo(self):
        mine = self.new_analysis(name='Mine')
        self.client.post('/demo')
        self.assertEqual(len(self.store.workplace_names()), 3)
        self.assertTrue(demo_data.loaded())
        r = self.client.post('/demo/remove')
        self.assertEqual(r.status_code, 303)
        self.assertEqual([w['name'] for w in self.store.workplace_names()], ['Mine'])
        self.assertEqual(self.store.workplace_names()[0]['id'], mine)
        self.assertFalse(demo_data.loaded())
        self.assertIn('Try it with demo data', self.client.get('/').text)                # offered again
        self.client.post('/demo/remove')                                                 # nothing left to take out: no error
        self.assertEqual([w['name'] for w in self.store.workplace_names()], ['Mine'])
        self.assertEqual(self.client.get('/demo/remove').status_code, 405)              # a link cannot delete anything


if __name__ == '__main__':
    unittest.main()
