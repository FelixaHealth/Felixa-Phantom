"""The workplace answers go to the Felixa master (POST /api/license/workplace): labels and numbers only. Run with:

    python3 -m unittest tests.test_workplace_to_master -v
"""
import json
import threading
import unittest

import licence
from tests import test_licence
from tests.test_app import AppCase
from tests.test_vault import VaultCase

KEYS = {'environment', 'workplace_name', 'members', 'time_zone', 'area', 'channel', 'role', 'goals'}
ROW = {'wid': 'w0123456789abcdef', 'subject_type': 'Online community', 'person_name': 'Night Owls', 'members': '120', 'time_zone': 'Europe/London', 'person_role': 'Gaming', 'channel': 'Discord',
       'user_name': 'Alex Private', 'user_role': 'Owner or founder', 'goals_json': json.dumps(['Calmer chats']), 'goal_text': 'Fewer fights'}


def sent(master):
    for t in threading.enumerate():
        if t is not threading.current_thread() and t.daemon and t.name.startswith('Thread'):
            t.join(2)
    return [c for c in master.calls if c[1] == '/api/license/workplace']


class WorkplaceToMaster(VaultCase):
    setUp, tearDown, browser, open, signed_in = (getattr(test_licence.Licence, n) for n in ('setUp', 'tearDown', 'browser', 'open', 'signed_in'))

    def test_the_body_holds_only_the_eight_keys_and_never_the_persons_name(self):
        body = licence.workplace_body(ROW)
        self.assertEqual(set(body), {'workplace_id', 'workplace'})
        self.assertEqual(body['workplace_id'], 'w0123456789abcdef')
        self.assertEqual(set(body['workplace']), KEYS)
        self.assertEqual(body['workplace']['goals'], ['Calmer chats', 'Fewer fights'])
        self.assertNotIn('Alex Private', json.dumps(body))

    def test_texts_and_goals_are_cut_to_the_masters_limits_and_empty_answers_are_left_out(self):
        long = {**ROW, 'person_name': 'x' * 500, 'goals_json': json.dumps(['g' * 300] * 15), 'goal_text': '', 'channel': ''}
        w = licence.workplace_body(long)['workplace']
        self.assertEqual(len(w['workplace_name']), 200)
        self.assertEqual(len(w['goals']), 10)
        self.assertTrue(all(len(g) == 200 for g in w['goals']))
        self.assertNotIn('channel', w)

    def test_saving_the_setup_steps_posts_the_full_current_set_with_the_device_token(self):
        client = self.signed_in()
        aid = int(client.get('/new').headers['location'].split('/analysis/')[1].split('/')[0])
        client.post(f'/analysis/{aid}/step/1', data={'environment': 'Online community'})
        client.post(f'/analysis/{aid}/step/2', data={'workplace_name': 'Night Owls', 'members': '120', 'time_zone': 'Europe/London'})
        calls = sent(self.master)
        self.assertGreaterEqual(len(calls), 2)
        method, path, body, token = calls[-1]
        self.assertEqual((method, path, token), ('POST', '/api/license/workplace', 'T' * 30))
        self.assertEqual(set(body), {'workplace_id', 'workplace'})
        self.assertTrue(licence.workplace_id_ok(body['workplace_id']))
        self.assertLessEqual(set(body['workplace']), KEYS)
        self.assertEqual(body['workplace']['workplace_name'], 'Night Owls')
        self.assertEqual(body['workplace']['environment'], 'Online community')

    def test_nothing_is_sent_without_a_master_or_a_visit(self):
        licence.send_workplace('', ROW)
        self.assertEqual(sent(self.master), [])

    def test_a_master_that_refuses_or_cannot_be_reached_does_not_stop_the_person(self):
        client = self.signed_in()
        aid = int(client.get('/new').headers['location'].split('/analysis/')[1].split('/')[0])
        self.master.reach = False
        r = client.post(f'/analysis/{aid}/step/1', data={'environment': 'Online community'})
        self.assertEqual(r.status_code, 303)

    def make(self, client, name):
        aid = int(client.get('/new').headers['location'].split('/analysis/')[1].split('/')[0])
        client.post(f'/analysis/{aid}/step/1', data={'environment': 'Online community'})
        client.post(f'/analysis/{aid}/step/2', data={'workplace_name': name, 'members': '10'})
        return aid

    def test_two_workplaces_arrive_under_two_different_ids_and_each_keeps_its_id(self):
        client = self.signed_in()
        a, b = self.make(client, 'First'), self.make(client, 'Second')
        client.post(f'/analysis/{a}/step/3', data={'area': 'Gaming'})
        calls = sent(self.master)
        ids = {}
        for _, _, body, token in calls:
            if 'workplace_name' in body['workplace']:
                ids.setdefault(body['workplace']['workplace_name'], set()).add(body['workplace_id'])
        self.assertEqual(set(ids), {'First', 'Second'})
        self.assertTrue(all(len(v) == 1 for v in ids.values()))
        self.assertNotEqual(ids['First'], ids['Second'])

    def test_a_deleted_workplace_sends_its_id_with_an_empty_workplace_and_the_demo_sends_nothing(self):
        client = self.signed_in()
        aid = self.make(client, 'Gone soon')
        wid = [c[2]['workplace_id'] for c in sent(self.master)][-1]
        self.master.calls.clear()
        client.post(f'/analysis/{aid}/delete')
        calls = sent(self.master)
        self.assertEqual([c[2] for c in calls], [{'workplace_id': wid, 'workplace': {}}])
        self.assertEqual(calls[0][3], 'T' * 30)
        self.master.calls.clear()
        client.post('/demo/remove')
        self.assertEqual(sent(self.master), [])

    def test_an_id_the_master_would_refuse_is_never_sent(self):
        for bad in ('', 'x' * 41, 'has space', 'semi;colon', None):
            licence.send_workplace('T' * 30, {**ROW, 'wid': bad})
            licence.send_workplace_removed('T' * 30, bad)
        self.assertEqual(sent(self.master), [])
        self.assertTrue(licence.workplace_id_ok('w0123456789abcdef') and licence.workplace_id_ok('a.b_c-d:9'))



class Ids(AppCase):
    def test_every_workplace_has_a_stable_id_even_one_made_before_the_id_existed(self):
        store = self.store
        aid = store.create_analysis()
        wid = store.get_analysis(aid)['wid']
        self.assertTrue(licence.workplace_id_ok(wid))
        with store.db() as c:
            c.execute('UPDATE analyses SET wid=NULL WHERE id=?', (aid,))
        store.init_db()
        first = store.get_analysis(aid)['wid']
        store.init_db()
        self.assertTrue(licence.workplace_id_ok(first))
        self.assertEqual(store.get_analysis(aid)['wid'], first)
        self.assertNotEqual(store.get_analysis(store.create_analysis())['wid'], first)


if __name__ == '__main__':
    unittest.main()
