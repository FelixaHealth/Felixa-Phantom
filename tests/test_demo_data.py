"""The demo data: a trial workspace starts with "Demo Org", its environment "Env1" and two folders, already checked. There is no button. Run with:

    python3 -m unittest tests.test_demo_data -v
"""
import datetime
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from test_app import AppCase  # noqa: E402

import demo_data  # noqa: E402
import recordings  # noqa: E402
from vibe_check import ingest  # noqa: E402


class Chats(unittest.TestCase):
    def test_three_chats_of_10_to_59_messages_from_at_most_10_people(self):
        self.assertEqual(len(demo_data.CHATS), 3)
        everyone = set()
        for label, name in demo_data.CHATS:
            units = ingest.units_from_file(str(demo_data.DATA / name), label=label, clean=False)
            self.assertTrue(10 <= len(units) <= 59, (name, len(units)))
            self.assertLessEqual(len({u['sender'] for u in units}), 10, name)
            self.assertEqual([u['timestamp'] for u in units], sorted(u['timestamp'] for u in units))
            everyone |= {u['sender'] for u in units}
        self.assertEqual(len(everyone), demo_data.WORKPLACES[0]['members'])

    def test_the_voice_sample_is_short_with_speakers_and_times(self):
        lines = json.loads((demo_data.DATA / 'sample_voice.json').read_text(encoding='utf-8'))
        self.assertTrue(10 <= len(lines) <= 59)
        self.assertLessEqual(len({who for _, who, _ in lines}), 10)
        self.assertEqual([at for at, _, _ in lines], sorted(at for at, _, _ in lines))


class DemoData(AppCase):
    def setUp(self):
        super().setUp()
        self.store.delete_everything()                                                   # every test starts from an empty workspace
        self.store.set_setting('org_name', '')

    def test_the_demo_is_one_organization_one_environment_and_two_folders(self):
        aid = demo_data.load()
        self.assertEqual(self.store.org_name(), 'Demo Org')
        self.assertEqual([w['name'] for w in self.store.workplace_names()], ['Env1'])
        self.assertEqual(self.store.count_units(aid), 127)                              # the newest check holds all three chats
        self.assertEqual(self.store.latest_job(aid)['status'], 'complete')              # read by word rules: no model was needed
        folders = {f['name']: f['id'] for f in self.store.folder_tree(aid)}
        self.assertEqual(set(folders), {'Sample Chat', 'Sample Voice'})
        self.assertEqual({u['folder_id'] for u in self.store.units_for(aid)}, {folders['Sample Chat']})
        self.assertEqual(set(self.store.run_folders(aid).values()), {folders['Sample Chat']})
        voice, = recordings.listing(aid)
        self.assertEqual((voice['name'], voice['folder_id'], voice['size']), ('Sample Voice 1', folders['Sample Voice'], None))
        page = self.client.get(f'/analysis/{aid}/recordings/{voice["id"]}').text
        self.assertIn('A written sample: there is no sound.', page)
        self.assertIn('can you both hear me', page)
        dates = [r['created_at'] for r in self.store.measure_history(aid)]              # a check for each chat, a week apart, the newest today
        self.assertEqual(len(dates), 3)
        self.assertEqual(dates, sorted(dates))
        self.assertEqual(dates[-1], f'{datetime.date.today().isoformat()}T18:00:00')
        database = self.client.get(f'/database?open={aid}').text
        for needle in ('Env1', 'Sample Chat', 'Sample Voice'):
            self.assertIn(needle, database, needle)
        for page in ('/', '/organization', f'/analysis/{aid}/results', f'/analysis/{aid}/report', f'/analysis/{aid}/workspace', f'/analysis/{aid}/safety',
                     f'/analysis/{aid}/track/empathy', f'/analysis/{aid}/track/escalation', '/dashboard'):
            self.assertEqual(self.client.get(page).status_code, 200, page)

    def test_the_names_of_the_demo_are_aliases_and_every_writer_has_a_parent_id(self):
        aid = demo_data.load()
        senders = {u['sender'] for u in self.store.units_for(aid)}
        self.assertEqual(senders, {f'P{i}' for i in range(1, 16)})
        ids = set(self.store.people(aid).values())
        self.assertEqual(len(ids), 15)                                                  # a person in two chats has one Parent ID
        self.assertTrue(all(p.startswith('P-') for p in ids), ids)

    def test_a_name_the_person_chose_for_the_organization_stays(self):
        self.store.set_setting('org_name', 'My Company')
        demo_data.load()
        self.assertEqual(self.store.org_name(), 'My Company')
        demo_data.remove()
        self.assertEqual(self.store.org_name(), 'My Company')

    def _earlier(self, name, digest='demo-old-0'):
        aid = self.new_analysis(name=name)
        self.store.add_upload(aid, 'old demo', [{'text': 'Hello', 'sender': 'Someone', 'timestamp': '2026-10-01T10:00:00'}], digest)
        return aid

    def test_an_earlier_demo_is_replaced_and_anything_the_person_added_to_is_kept(self):
        mine = self.new_analysis(name='Mine')
        self._earlier('Night Owls Community (demo)')
        self._earlier('Harbour Support Team (demo)')
        self._earlier('Guild Officers (demo)')
        forum = self._earlier('Open Forum (demo)')
        self.store.add_upload(forum, 'my file', [{'text': 'My own', 'sender': 'Someone', 'timestamp': '2026-10-02T10:00:00'}], 'mine')
        self.assertEqual(demo_data.renew(), 3)
        names = {w['name']: w['id'] for w in self.store.workplace_names()}
        self.assertEqual(set(names), {'Mine', 'Env1', 'Open Forum (demo)'})
        self.assertEqual((names['Mine'], names['Open Forum (demo)']), (mine, forum))
        self.assertEqual(self.store.count_units(names['Env1']), 127)
        self.assertEqual(demo_data.renew(), 0)                                          # nothing left to replace

    def test_there_is_no_demo_button_anywhere_and_no_route_to_load_it(self):
        for page in ('/', '/settings', '/dashboard'):
            html = self.client.get(page).text
            for gone in ('action="/demo"', 'Try the demo', 'Try it with demo data'):
                self.assertNotIn(gone, html, (page, gone))
        self.assertIn(self.client.post('/demo').status_code, (404, 405))

    def test_the_demo_can_be_taken_out_again_and_only_the_demo(self):
        mine = self.new_analysis(name='Env1')                                           # the person's own environment of the same name
        demo_data.load()
        self.assertEqual(len(self.store.workplace_names()), 2)
        self.assertTrue(demo_data.loaded())
        self.assertIn('Demo data is loaded', self.client.get('/dashboard').text)
        r = self.client.post('/demo/remove')
        self.assertEqual(r.status_code, 303)
        self.assertEqual([w['id'] for w in self.store.workplace_names()], [mine])
        self.assertFalse(demo_data.loaded())
        self.client.post('/demo/remove')                                                # nothing left to take out: no error
        self.assertEqual(self.client.get('/demo/remove').status_code, 405)              # a link cannot delete anything


if __name__ == '__main__':
    unittest.main()
