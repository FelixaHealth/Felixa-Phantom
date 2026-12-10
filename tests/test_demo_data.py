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


if __name__ == '__main__':
    unittest.main()
