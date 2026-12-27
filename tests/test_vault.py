"""The device vault: the server keeps nothing between visits. Run with:

    python3 -m unittest tests.test_vault -v
"""
import io
import os
import shutil
import tempfile
import time
import unittest
import zipfile
from unittest import mock

from starlette.testclient import TestClient

from tests.test_app import AppCase, FakeOllama


class VaultCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = FakeOllama('qwen2.5:7b')
        cls.url = cls.fake.start()
        cls.tmp = tempfile.mkdtemp(prefix='bei-vault-')
        cls.env = mock.patch.dict(os.environ, {'FELIXA_DATA_DIR': cls.tmp, 'FELIXA_OLLAMA_URL': cls.url, 'FELIXA_LOCAL_MODEL': 'qwen2.5:7b', 'FELIXA_ALLOWED_HOSTS': 'testserver',
                                               'FELIXA_VAULT': '1'})
        cls.env.start()
        os.environ.pop('FELIXA_PASSWORD', None)
        os.environ.pop('FELIXA_REQUIRE_AUTH', None)
        import app
        import config
        import vault
        cls.app, cls.config, cls.vault = app, config, vault

    @classmethod
    def tearDownClass(cls):
        cls.fake.stop()
        cls.env.stop()
        cls.vault.wipe_all()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def visit(self, blob=None):
        """A new browser: a client with its own cookies that has opened a workspace."""
        client = TestClient(self.app.app, follow_redirects=False, base_url='https://testserver')
        r = client.post('/vault/open', content=blob or b'')
        self.assertEqual(r.status_code, 200, r.text)
        return client

    def make_workplace(self, client, name):
        aid = int(client.get('/new').headers['location'].split('/')[2])
        client.post(f'/analysis/{aid}/step/1', data={'environment': 'Online community'})
        return aid


class Vault(VaultCase):
    def test_nothing_opens_before_a_workspace_is_opened(self):
        client = TestClient(self.app.app, follow_redirects=False, base_url='https://testserver')
        r = client.get('/', headers={'accept': 'text/html'})
        self.assertEqual(r.status_code, 303)
        self.assertTrue(r.headers['location'].startswith('/vault/open'))
        self.assertEqual(client.post('/new').status_code, 401)
        self.assertEqual(client.get('/vault/open').status_code, 200)
        self.assertEqual(client.get('/health').status_code, 200)

    def named(self, client, name):
        aid = self.make_workplace(client, name)
        client.post(f'/analysis/{aid}/step/2', data={'workplace_name': name, 'members': '12'})
        client.post(f'/analysis/{aid}/step/6', data={'goals': ['Is my community healthy?']})
        return aid

    def test_every_visit_has_its_own_workspace(self):
        a, b = self.visit(), self.visit()
        self.assertEqual(a.get('/analysis/1/step/1').status_code, 404, 'a new workspace is empty')
        self.named(a, 'Alpha Guild Private')
        self.named(b, 'Beta Club Private')
        self.assertIn('Alpha Guild Private', a.get('/settings').text)
        self.assertNotIn('Beta Club Private', a.get('/settings').text)
        self.assertIn('Beta Club Private', b.get('/settings').text)
        self.assertNotIn('Alpha Guild Private', b.get('/settings').text)

    def test_the_workspace_goes_to_the_device_and_comes_back(self):
        a = self.visit()
        self.named(a, 'Keep Me Guild')
        r = a.get('/vault/export')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers['content-type'], 'application/zip')
        self.assertEqual(zipfile.ZipFile(io.BytesIO(r.content)).namelist(), ['felixa.db'])
        etag = r.headers['etag']
        self.assertEqual(a.get('/vault/export', headers={'If-None-Match': etag}).status_code, 304, 'no change: nothing is sent again')
        a.post('/analysis/1/step/2', data={'workplace_name': 'Keep Me Guild', 'members': '99'})
        self.assertEqual(a.get('/vault/export', headers={'If-None-Match': etag}).status_code, 200, 'a change: the device gets a new copy')
        blob = a.get('/vault/export').content
        a.post('/vault/close')
        self.assertEqual(a.get('/vault/export').status_code, 401)
        again = self.visit(blob)                                   # a later visit: the device sends its copy back
        self.assertIn('Keep Me Guild', again.get('/settings').text)

    def test_settings_offers_a_backup_and_the_downloaded_file_restores(self):
        a = self.visit()
        self.named(a, 'Backup Guild')
        page = a.get('/settings').text
        for part in ('id="backup"', 'data-backup-get', 'data-backup-put', 'data-backup-file', '/settings#backup'):
            self.assertIn(part, page)
        r = a.get('/vault/export?download=1')
        self.assertIn('attachment', r.headers['content-disposition'])
        self.assertIn('Backup Guild', self.visit(r.content).get('/settings').text)

    def test_closing_deletes_the_server_copy(self):
        a = self.visit()
        folder = next(iter(self.vault._VISITS.values())).folder if self.vault.count() == 1 else None
        self.make_workplace(a, 'Gone')
        token = a.cookies.get(self.vault.COOKIE)
        visit = self.vault.get(token)
        self.assertTrue(visit.db.exists())
        path = visit.folder
        a.post('/vault/close')
        self.assertFalse(path.exists(), 'the folder is deleted')

    def test_an_idle_visit_is_deleted(self):
        a = self.visit()
        visit = self.vault.get(a.cookies.get(self.vault.COOKIE))
        path = visit.folder
        real = self.vault.CLOCK
        with mock.patch.object(self.vault, 'CLOCK', lambda: real() + self.vault.idle_seconds() + 5):
            self.assertEqual(self.vault.sweep() >= 1, True)
        self.assertFalse(path.exists())
        self.assertEqual(a.get('/vault/export').status_code, 401)

    def test_a_bad_workspace_file_is_refused(self):
        client = TestClient(self.app.app, follow_redirects=False, base_url='https://testserver')
        self.assertEqual(client.post('/vault/open', content=b'not a zip').status_code, 400)
        evil = io.BytesIO()
        import sqlite3
        scratch = tempfile.mkdtemp()
        try:
            path = os.path.join(scratch, 'x.db')
            c = sqlite3.connect(path)
            c.execute('CREATE TABLE secrets(a)')
            c.execute('CREATE TRIGGER t AFTER INSERT ON secrets BEGIN SELECT 1; END')
            c.commit(); c.close()
            with zipfile.ZipFile(evil, 'w') as z:
                z.write(path, 'felixa.db')
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        r = client.post('/vault/open', content=evil.getvalue())
        self.assertEqual(r.status_code, 400)
        self.assertIn('did not write', r.json()['error'])
        two = io.BytesIO()
        with zipfile.ZipFile(two, 'w') as z:
            z.writestr('felixa.db', b'x'); z.writestr('other.txt', b'y')
        self.assertEqual(client.post('/vault/open', content=two.getvalue()).status_code, 400)

    def test_the_server_writes_no_workspace_outside_the_visit_folder(self):
        before = set(os.listdir(self.tmp))
        a = self.visit()
        self.make_workplace(a, 'No trace')
        self.assertEqual(set(os.listdir(self.tmp)), before, 'nothing appears in the data folder of the server')

    def test_the_pages_load_the_vault_script_and_settings_has_no_workspace_card(self):
        a = self.visit()
        self.assertIn('/static/vault.js', a.get('/settings').text)
        self.assertNotIn('id="workspace"', a.get('/settings').text)
        self.assertEqual(a.get('/static/vault.js').status_code, 200)
        self.assertIn('data-vault-open', a.get('/vault/open').text)

    def test_a_real_analysis_runs_on_the_workspace_of_its_visit(self):
        from tests.test_app import CHAT, wait_job
        a, b = self.visit(), self.visit()
        aid = self.named(a, 'Job Guild')
        self.named(b, 'Other Guild')
        a.post(f'/analysis/{aid}/upload', files={'files': ('guild_chat.csv', CHAT, 'text/csv')})
        r = a.post(f'/analysis/{aid}/run-ai', data={})
        self.assertEqual(r.status_code, 303, r.text)
        job = wait_job(a, aid)
        self.assertEqual(job['status'], 'complete', job)
        
        visit = self.vault.get(a.cookies.get(self.vault.COOKIE))
        other = self.vault.get(b.cookies.get(self.vault.COOKIE))
        import sqlite3
        def rated(v):
            with sqlite3.connect(v.db) as c:
                return c.execute('SELECT COUNT(*) FROM unit_ratings').fetchone()[0]
        self.assertGreater(rated(visit), 0, 'the job wrote its ratings into its own visit')
        self.assertEqual(rated(other), 0, 'and nowhere else')


if __name__ == '__main__':
    unittest.main()
