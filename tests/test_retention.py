"""Keeping only what progress needs: the fixed numbers of each check (facts.py), deleting messages after the retention time, and giving the space back. Run with:

    python3 -m unittest tests.test_retention -v
"""
import datetime
import json
import os
import pathlib
import sys
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

import facts  # noqa: E402
from test_app import AppCase, flash  # noqa: E402


class Retention(AppCase):
    def setUp(self):
        super().setUp()
        for key in ('retention_days',):
            self.store.set_setting(key, '')
        self.env = mock.patch.dict(os.environ, {'FELIXA_RETENTION_DAYS': ''})
        self.env.start()
        self.addCleanup(self.env.stop)

    def age(self, aid, days):
        old = (datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
        with self.store.db() as c:
            for table in ('communication_units', 'jobs', 'vibe_runs', 'findings'):
                c.execute(f'UPDATE {table} SET created_at=? WHERE analysis_id=?', (old, aid))

    def checked(self, **kw):
        aid = self.with_chat(**kw)
        self.assertEqual(self.run_job(aid)['status'], 'complete')
        return aid

    # -- the numbers of a check -------------------------------------------------
    def test_a_check_keeps_a_fixed_record_of_numbers_and_no_text(self):
        aid = self.checked()
        history = self.store.facts_history(aid)
        self.assertEqual(len(history), 1)
        rec = history[0]
        self.assertEqual(rec['version'], 1)
        self.assertEqual(rec['n_messages'], self.store.count_units(aid))
        self.assertGreater(rec['n_rated'], 0)
        self.assertTrue(rec['tones'] and set(rec['tones']) <= set(facts.SIGNALS))
        for tone in rec['tones'].values():
            self.assertEqual(set(tone), {'n', 'detected', 'mean'})
            self.assertTrue(0 <= tone['mean'] <= 3)
        self.assertTrue(all(len(k) == 10 and isinstance(v, int) for k, v in rec['daily'].items()))
        self.assertEqual(sum(rec['daily'].values()), len([u for u in self.store.units_for(aid) if facts.parse_ts(u['timestamp'])]))
        stored = json.dumps(rec).lower()
        for unit in self.store.units_for(aid)[:20]:
            words = [w for w in unit['text'].lower().split() if len(w) > 5]
            for word in words[:3]:
                self.assertNotIn(word, stored)
            if unit['sender']:
                self.assertNotIn(unit['sender'].lower(), stored)

    def test_a_second_run_on_the_same_messages_replaces_the_record(self):
        aid = self.checked()
        self.assertEqual(self.run_job(aid)['status'], 'complete')
        self.assertEqual(len(self.store.facts_history(aid)), 1)

    def test_the_reader_of_the_record_drops_anything_that_could_hold_text(self):
        good = facts.compute(self.checked())
        bad = json.loads(json.dumps(good))
        bad['daily']['Sam said something private'] = 3
        bad['tones']['free text here'] = {'n': 1, 'detected': 0, 'mean': 0.0}
        bad['tone_halves']['another note'] = [0.0, 1.0]
        bad['note'] = 'a message'
        clean = self.store.clean_facts(bad)
        self.assertNotIn('Sam said something private', clean['daily'])
        self.assertNotIn('free text here', clean['tones'])
        self.assertNotIn('another note', clean['tone_halves'])
        self.assertNotIn('note', clean)
        self.assertIsNone(self.store.clean_facts({**good, 'version': 99}))
        self.assertIsNone(self.store.clean_facts('text'))

    def test_deleting_the_evidence_keeps_the_numbers_and_deleting_the_workplace_removes_them(self):
        aid = self.checked()
        self.store.clear_evidence(aid)
        self.assertEqual(self.store.count_units(aid), 0)
        self.assertEqual(len(self.store.facts_history(aid)), 1)
        self.store.delete_analysis(aid)
        self.assertEqual(self.store.facts_history(aid), [])

    # -- how long messages are kept ---------------------------------------------
    def test_retention_days_default_environment_and_setting(self):
        self.assertEqual(self.store.retention_days(), 30)
        with mock.patch.dict(os.environ, {'FELIXA_RETENTION_DAYS': '14'}):
            self.assertEqual(self.store.retention_days(), 14)
            self.store.set_setting('retention_days', '90')
            self.assertEqual(self.store.retention_days(), 90)
            self.store.set_setting('retention_days', '0')
            self.assertEqual(self.store.retention_days(), 0)
            self.store.set_setting('retention_days', 'soon')
            self.assertEqual(self.store.retention_days(), 14)

    def test_messages_older_than_the_retention_time_are_deleted_and_the_numbers_stay(self):
        old, fresh = self.checked(name='Old'), self.checked(name='Fresh')
        self.age(old, 40)
        self.age(fresh, 5)
        cleared = self.app.maintenance.expire()
        self.assertIn(old, cleared)
        self.assertNotIn(fresh, cleared)
        self.assertEqual(self.store.count_units(old), 0)
        self.assertGreater(self.store.count_units(fresh), 0)
        self.assertEqual(len(self.store.facts_history(old)), 1)
        self.assertTrue(self.store.measure_history(old))
        self.assertIsNotNone(self.store.get_analysis(old))
        self.assertIn('Old', self.client.get('/dashboard').text + self.client.get('/').text)

    def test_the_numbers_are_saved_before_messages_of_an_older_check_go(self):
        aid = self.checked()
        with self.store.db() as c:
            c.execute('DELETE FROM check_facts WHERE analysis_id=?', (aid,))          # as if the check ran before this feature existed
        self.age(aid, 60)
        self.app.maintenance.expire()
        self.assertEqual(self.store.count_units(aid), 0)
        self.assertEqual(len(self.store.facts_history(aid)), 1)

    def test_a_running_task_and_a_keep_forever_setting_stop_the_deletion(self):
        aid = self.checked()
        self.age(aid, 90)
        jid = self.store.create_job(aid, 'full')
        self.assertNotIn(aid, self.store.expirable(30))
        self.store.job_update(jid, 'complete', 'done')
        self.store.set_setting('retention_days', '0')
        self.assertEqual(self.app.maintenance.expire(), [])
        self.assertGreater(self.store.count_units(aid), 0)
        self.store.set_setting('retention_days', '365')
        self.assertEqual(self.app.maintenance.expire(), [])

    def test_a_workplace_with_no_messages_is_left_alone(self):
        aid = self.new_analysis(name='Empty')
        self.assertNotIn(aid, self.store.expirable(1, datetime.datetime.now() + datetime.timedelta(days=400)))

    def test_the_settings_page_shows_and_saves_the_time_and_refuses_other_values(self):
        page = self.client.get('/settings').text
        self.assertIn('name="retention_days"', page)
        self.assertRegex(page, r'<option value="30" selected>')
        r = self.client.post('/settings', data={'default_engine': '', 'default_sensitivity': 'medium', 'retention_days': '7'})
        self.assertIn('Settings saved', flash(r))
        self.assertEqual(self.store.retention_days(), 7)
        self.assertIn('Choose how long', flash(self.client.post('/settings', data={'default_engine': '', 'default_sensitivity': 'medium', 'retention_days': '5'})))
        self.assertEqual(self.store.retention_days(), 7)
        self.client.post('/settings', data={'default_engine': '', 'default_sensitivity': 'medium'})              # an older form without the field changes nothing
        self.assertEqual(self.store.retention_days(), 7)

    # -- giving the space back --------------------------------------------------
    def test_compact_shrinks_the_file_after_a_delete(self):
        aid = self.new_analysis(name='Big')
        self.store.add_units(aid, [{'text': ('long message %d ' % i) * 40, 'timestamp': '2026-01-01T10:00:00'} for i in range(3000)], 'UPLOAD')
        size = lambda: os.path.getsize(self.app.config.db_path())          # noqa: E731
        self.store.clear_evidence(aid)
        before = size()
        self.assertTrue(self.store.compact())
        self.assertLess(size(), before)
        self.assertIsNotNone(self.store.get_analysis(aid))

    def test_the_background_loop_runs_and_can_be_stopped_or_switched_off(self):
        calls = []
        with mock.patch.object(self.app.maintenance, 'expire', lambda: calls.append(1)):
            stop = self.app.maintenance.start(first=0.05, every=0.05)
            time.sleep(0.4)
            stop()
            seen = len(calls)
            time.sleep(0.2)
            self.assertGreaterEqual(seen, 2)
            self.assertLessEqual(len(calls), seen + 1)
            with mock.patch.dict(os.environ, {'FELIXA_MAINTENANCE': '0'}):
                calls.clear()
                self.app.maintenance.start(first=0.01)()
                time.sleep(0.1)
                self.assertEqual(calls, [])


if __name__ == '__main__':
    unittest.main()
