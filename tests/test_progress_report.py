"""The downloadable progress report and the numbers inside it, and messages going when an old workspace is opened. Run with:

    python3 -m unittest tests.test_progress_report -v
"""
import datetime
import hashlib
import io
import json
import os
import pathlib
import re
import sqlite3
import sys
import unittest
import zipfile
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

import progress_report  # noqa: E402
from test_app import AppCase, CHAT, flash  # noqa: E402
from test_vault import VaultCase  # noqa: E402


def numbers_of(text):
    return json.loads(re.search(r'<script type="application/json" id="phantom-numbers">(.*?)</script>', text, re.S).group(1).replace('<\\/', '</'))


def sealed(records, **over):
    data = {'format': 'felixa-phantom-numbers', 'v': 1, 'product': 'phantom', 'exported': '2026-12-01T10:00:00', 'records': records}
    data['sha256'] = hashlib.sha256(progress_report._canonical(records).encode()).hexdigest()
    data.update(over)
    return json.dumps(data).encode()


GOOD_VIBE = {'created_at': '2026-11-01T10:00:00', 'score': 6.5, 'friendly': 60, 'neutral': 25, 'unfriendly': 15, 'flagged_count': 4, 'toxicity_types': {'insults': 3},
             'sources': ['0123456789ab'], 'analyzed_n': 80, 'sensitivity': 'medium'}


class ProgressReport(AppCase):
    def checked(self, runs=1, **kw):
        aid = self.with_chat(**kw)
        for _ in range(runs):
            self.assertEqual(self.run_job(aid, path='run-vibe')['status'], 'complete')
        return aid

    def fresh(self):
        return self.new_analysis(name='Fresh')

    def test_the_report_downloads_as_one_file_with_a_checked_numbers_block(self):
        aid = self.checked(runs=2, name='Night Owls Guild')
        r = self.client.get(f'/analysis/{aid}/progress.html')
        self.assertEqual(r.status_code, 200)
        self.assertIn('attachment', r.headers['content-disposition'])
        self.assertIn('Progress report: Night Owls Guild', r.text)
        self.assertIn('How it moved', r.text)
        self.assertIn('Where it is heading', r.text)
        data = numbers_of(r.text)
        self.assertEqual((data['format'], data['v'], data['product']), ('felixa-phantom-numbers', 1, 'phantom'))
        self.assertEqual(len(data['records']['vibe']), 2)
        self.assertEqual(data['sha256'], hashlib.sha256(progress_report._canonical(data['records']).encode()).hexdigest())
        self.assertEqual(self.client.get('/analysis/99999/progress.html').status_code, 404)

    def test_the_file_carries_no_messages_no_names_and_no_reader(self):
        aid = self.checked(runs=1)
        self.run_job(aid)                                                         # a full run too: it saves the measures and the numbers record
        text = self.client.get(f'/analysis/{aid}/progress.html').text
        for unit in self.store.units_for(aid)[:25]:
            if len(unit['text']) >= 20:
                self.assertNotIn(unit['text'][:20], text)                   # no stretch of a message (the report's own advice may share single words with chats)
            if unit['sender']:
                self.assertNotIn(unit['sender'], text)
        low = text.lower()
        for reader in ('qwen', 'ollama', 'claude', 'haiku', 'sonnet', 'opus'):
            self.assertNotIn(reader, low, reader)
        records = numbers_of(text)['records']
        self.assertTrue(records['measures'])
        self.assertTrue(all('model' not in m and 'model_key' not in m for m in records['measures']))

    def test_a_report_brings_the_history_back_in_a_new_workplace_and_the_forecast_with_it(self):
        old = self.checked(runs=3)
        report = self.client.get(f'/analysis/{old}/progress.html').content
        new = self.fresh()
        r = self.client.post(f'/analysis/{new}/progress/add', files={'file': ('r.html', report, 'text/html')})
        self.assertIn('Added 3 earlier checks', flash(r))
        self.assertEqual(len(self.store.vibe_history(new)), 3)
        self.assertEqual(len(self.store.measure_history(new)), len(self.store.measure_history(old)))
        again = self.client.post(f'/analysis/{new}/progress/add', files={'file': ('r.html', report, 'text/html')})
        self.assertIn('already here', flash(again))
        self.assertEqual(len(self.store.vibe_history(new)), 3)
        forecast = self.app.forecast.behavior_probability(self.store.vibe_history(new)) if hasattr(self.app, 'forecast') else None
        from vibe_check import forecast as fc
        self.assertIsNotNone(fc.behavior_probability(self.store.vibe_history(new)))

    def test_a_changed_or_foreign_file_is_refused_with_a_plain_reason_and_nothing_is_added(self):
        aid = self.fresh()
        good = sealed({'vibe': [GOOD_VIBE], 'measures': [], 'facts': []})
        data = json.loads(good)
        data['records']['vibe'][0]['score'] = 9.9                                  # an edit after the file was sealed
        cases = [
            (json.dumps(data).encode(), 'changed or damaged'),
            (b'hello', 'not a Felixa Phantom progress report'),
            (b'\xff\xfe\x00', 'not a Felixa Phantom progress report'),
            (sealed({'vibe': [GOOD_VIBE], 'measures': [], 'facts': []}, product='hermit'), 'not a Felixa Phantom progress report'),
            (sealed({'vibe': [GOOD_VIBE], 'measures': [], 'facts': []}, v=2), 'cannot read'),
            (sealed({'vibe': [], 'measures': [], 'facts': []}), 'holds no checks'),
            (sealed({'vibe': [{**GOOD_VIBE, 'created_at': '2999-01-01T00:00:00'}], 'measures': [], 'facts': []}), 'future'),
            (sealed({'vibe': [dict(GOOD_VIBE, created_at='2026-11-%02dT10:00:00' % (i % 28 + 1)) for i in range(401)], 'measures': [], 'facts': []}), 'too many'),
        ]
        for raw, reason in cases:
            r = self.client.post(f'/analysis/{aid}/progress/add', files={'file': ('r.html', raw, 'text/html')})
            self.assertIn(reason, flash(r), reason)
        self.assertEqual(self.store.vibe_history(aid), [])
        self.assertIn('Choose a progress report', flash(self.client.post(f'/analysis/{aid}/progress/add', data={})))

    def test_only_known_fields_come_in_even_from_a_sealed_file(self):
        aid = self.fresh()
        dirty = {**GOOD_VIBE, 'text': 'a private message', 'note': 'x', 'toxicity_types': {'insults': 3, 'Sam said hello': 2}, 'sources': ['0123456789ab', 'my chat file.csv']}
        self.client.post(f'/analysis/{aid}/progress/add', files={'file': ('r.json', sealed({'vibe': [dirty], 'measures': [], 'facts': []}), 'application/json')})
        stored = json.dumps(self.store.vibe_history(aid))
        for bad in ('private message', 'Sam said hello', 'chat file', '"note"'):
            self.assertNotIn(bad, stored)
        self.assertIn('"insults": 3', stored)

    def test_the_report_page_offers_the_download_and_the_add_form(self):
        aid = self.checked()
        page = self.client.get(f'/analysis/{aid}/report').text
        self.assertIn(f'/analysis/{aid}/progress.html', page)
        self.assertIn(f'action="/analysis/{aid}/progress/add"', page)

    def test_a_workplace_with_no_check_gives_a_plain_report_not_an_error(self):
        aid = self.fresh()
        r = self.client.get(f'/analysis/{aid}/progress.html')
        self.assertEqual(r.status_code, 200)
        self.assertIn('nothing to show', r.text)
        self.assertEqual(numbers_of(r.text)['records'], {'vibe': [], 'measures': [], 'facts': []})


class OpenOldWorkspace(VaultCase):
    def test_messages_past_the_retention_time_are_gone_when_the_workspace_is_opened_and_the_numbers_stay(self):
        client = self.visit()
        aid = self.make_workplace(client, 'Old')
        client.post(f'/analysis/{aid}/upload', files=[('files', ('guild_chat.csv', CHAT, 'text/csv'))])
        visit = self.vault.get(client.cookies.get(self.vault.COOKIE))
        old = (datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(days=45)).strftime('%Y-%m-%d %H:%M:%S')
        with sqlite3.connect(visit.db) as c:
            self.assertGreater(c.execute('SELECT COUNT(*) FROM communication_units').fetchone()[0], 0)
            c.execute('UPDATE communication_units SET created_at=?', (old,))
            c.execute("INSERT INTO vibe_history(analysis_id,created_at,snapshot_json) VALUES(?,?,?)", (aid, '2026-11-01T10:00:00', json.dumps(GOOD_VIBE)))
        blob = client.get('/vault/export').content
        later = self.visit(blob)
        visit2 = self.vault.get(later.cookies.get(self.vault.COOKIE))
        with sqlite3.connect(visit2.db) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM communication_units').fetchone()[0], 0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM vibe_history').fetchone()[0], 1)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM analyses').fetchone()[0], 1)


if __name__ == '__main__':
    unittest.main()
