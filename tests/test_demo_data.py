"""The demo data: a trial workspace starts with three short chats of invented people, already checked. There is no button. Run with:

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

import demo_data  # noqa: E402
from vibe_check import ingest  # noqa: E402


class Chats(unittest.TestCase):
    def test_three_chats_of_10_to_59_messages_from_at_most_10_people(self):
        self.assertEqual(len(demo_data.WORKPLACES), 3)
        for spec in demo_data.WORKPLACES:
            units = ingest.units_from_file(str(demo_data.DATA / spec['file']), label=spec['file'], clean=False)
            self.assertTrue(10 <= len(units) <= 59, (spec['file'], len(units)))
            self.assertEqual(len({u['sender'] for u in units}), spec['members'], spec['file'])
            self.assertLessEqual(spec['members'], 10)
            self.assertEqual([u['timestamp'] for u in units], sorted(u['timestamp'] for u in units))


class DemoData(AppCase):
    def setUp(self):
        super().setUp()
        self.store.delete_everything()                                                   # every test starts from an empty workspace

    def test_the_demo_is_filled_in_with_both_workplaces_each_checked_weekly(self):
        aid = demo_data.load()
        self.assertEqual({w['name'] for w in self.store.workplace_names()}, set(demo_data.NAMES))
        self.assertEqual(self.store.get_analysis(aid)['members'], 8)
        self.assertEqual(self.store.latest_job(aid)['status'], 'complete')            # read by word rules: no model was needed
        self.assertEqual(self.store.latest_vibe(aid)['status'], 'ok')
        today = datetime.date.today().isoformat()
        for w in self.store.workplace_names():                                          # each workplace has a history of dated checks, one a week
            dates = [r['created_at'] for r in self.store.measure_history(w['id'])]
            self.assertGreaterEqual(len(dates), 3)
            self.assertEqual(dates, sorted(dates))
            self.assertEqual(dates[-1], f'{today}T18:00:00')
        self.assertEqual(len(self.store.measure_history(aid)), 5)
        self.assertEqual(self.store.count_units(aid), 55)                              # the newest check holds the whole chat
        for page in ('/', f'/analysis/{aid}/results', f'/analysis/{aid}/report', f'/analysis/{aid}/workspace', f'/analysis/{aid}/safety', f'/analysis/{aid}/track/empathy',
                     f'/analysis/{aid}/track/escalation', '/dashboard'):
            self.assertEqual(self.client.get(page).status_code, 200, page)

    def test_the_names_of_the_demo_are_aliases_like_any_other_chat(self):
        aid = demo_data.load()
        senders = {u['sender'] for u in self.store.units_for(aid)}
        self.assertEqual(senders, {f'P{i}' for i in range(1, 9)})

    def test_every_writer_has_a_parent_id_and_it_is_the_same_in_every_environment(self):
        demo_data.load()
        ids = {w['name']: set(self.store.people(w['id']).values()) for w in self.store.workplace_names()}
        for name, mine in ids.items():
            self.assertTrue(all(p.startswith('P-') for p in mine), mine)
        self.assertEqual({name: len(mine) for name, mine in ids.items()}, {s['name']: s['members'] for s in demo_data.WORKPLACES})
        self.assertTrue(ids[demo_data.NAME] & ids[demo_data.TEAM])                   # a person in two chats has one Parent ID

    def _earlier(self, name, members, digest='demo-old-0'):
        aid = self.new_analysis(name=name)
        self.store.update_analysis(aid, members=members)
        self.store.add_upload(aid, 'old demo', [{'text': 'Hello', 'sender': 'Someone', 'timestamp': '2026-10-01T10:00:00'}], digest)
        return aid

    def test_an_earlier_demo_is_replaced_and_anything_the_person_added_to_is_kept(self):
        mine = self.new_analysis(name='Mine')
        self._earlier('Night Owls Community (demo)', 100)
        self._earlier('Harbour Support Team (demo)', 12)
        forum = self._earlier('Open Forum (demo)', 340)
        self.store.add_upload(forum, 'my file', [{'text': 'My own', 'sender': 'Someone', 'timestamp': '2026-10-02T10:00:00'}], 'mine')
        self.assertEqual(demo_data.renew(), 2)
        names = {w['name']: w['id'] for w in self.store.workplace_names()}
        self.assertEqual(set(names), {'Mine', demo_data.NAME, demo_data.TEAM, 'Open Forum (demo)'})
        self.assertEqual(names['Mine'], mine)
        self.assertEqual(names['Open Forum (demo)'], forum)
        self.assertEqual(self.store.count_units(names[demo_data.NAME]), 55)
        self.assertEqual(demo_data.renew(), 0)                                       # nothing left to replace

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
