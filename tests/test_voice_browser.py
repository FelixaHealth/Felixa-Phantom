"""Voice recordings are turned into text in the person's browser (Whisper in a worker); the server only hands out the model files and stores the sentences."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault('FELIXA_DATA_DIR', tempfile.mkdtemp())

import whisper_models  # noqa: E402
from tests.test_app import AppCase, flash  # noqa: E402  (the same fresh data folder and client as the app's own tests)

STATIC = Path(__file__).resolve().parent.parent / 'static'


class ModelFiles(unittest.TestCase):
    def test_only_the_files_of_the_two_models_are_served(self):
        ok = 'Xenova/whisper-tiny/resolve/main/onnx/encoder_model_quantized.onnx'
        self.assertTrue(whisper_models.wanted(ok))
        self.assertTrue(whisper_models.wanted('Xenova/whisper-base/resolve/main/config.json'))
        for bad in ('Xenova/whisper-large/resolve/main/config.json', 'Xenova/whisper-tiny/resolve/main/../../../etc/passwd', 'Xenova/whisper-tiny/resolve/dev/config.json',
                    'Xenova/whisper-tiny/resolve/main/onnx/model.onnx', 'other/model/resolve/main/config.json', '/etc/passwd', ''):
            self.assertFalse(whisper_models.wanted(bad), bad)
        with mock.patch('urllib.request.urlopen') as fetch:
            self.assertIsNone(whisper_models.get('other/model/resolve/main/config.json'))
            fetch.assert_not_called()

    def test_a_file_is_downloaded_once_and_kept(self):
        class Reply:
            def __init__(self):
                self.data = [b'abc', b'def', b'']

            def read(self, n):
                return self.data.pop(0)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'FELIXA_WHISPER_DIR': d}), mock.patch('urllib.request.urlopen', return_value=Reply()) as fetch:
            path = 'Xenova/whisper-tiny/resolve/main/config.json'
            self.assertEqual(whisper_models.get(path).read_bytes(), b'abcdef')
            self.assertEqual(whisper_models.get(path).read_bytes(), b'abcdef')
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual([p.name for p in Path(d, 'Xenova/whisper-tiny/resolve/main').iterdir()], ['config.json'])      # no half-written file left behind

    def test_a_failed_download_leaves_nothing_and_answers_none(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'FELIXA_WHISPER_DIR': d}), mock.patch('urllib.request.urlopen', side_effect=OSError('offline')):
            self.assertIsNone(whisper_models.get('Xenova/whisper-tiny/resolve/main/config.json'))
            self.assertEqual([p for p in Path(d).rglob('*') if p.is_file()], [])


class Page(AppCase):
    def test_the_script_files_are_shipped_and_the_policy_lets_the_runtime_start(self):
        for name in ('worker.js', 'transformers.js', 'ort-wasm-simd-threaded.mjs', 'ort-wasm-simd-threaded.wasm'):
            r = self.client.get('/static/whisper/' + name)
            self.assertEqual(r.status_code, 200, name)
        self.assertIn('application/wasm', self.client.get('/static/whisper/ort-wasm-simd-threaded.wasm').headers['content-type'])
        policy = self.client.get('/static/whisper/worker.js').headers['content-security-policy']
        script_src = next(p for p in policy.split(';') if p.strip().startswith('script-src'))
        self.assertIn("'wasm-unsafe-eval'", script_src)
        self.assertNotIn('unsafe-inline', script_src)
        self.assertNotIn('huggingface', policy)

    def test_the_worker_asks_for_the_models_next_to_itself_so_it_works_behind_the_website_too(self):
        worker = self.client.get('/static/whisper/worker.js').text
        self.assertIn("new URL('../../whisper-models/', import.meta.url)", worker)
        self.assertNotIn('location.origin', worker, 'the site root is not where the app lives behind the website (/phantom/app)')

    def test_the_voice_box_runs_in_the_browser_and_says_so(self):
        aid = self.new_analysis()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        self.assertIn('/static/voice-browser.js', page)
        self.assertIn(f'data-transcript="/analysis/{aid}/add-transcript"', page)
        self.assertIn('data-voice', page)
        self.assertIn('the audio stays on this device', page)

    def test_the_model_route_refuses_other_files(self):
        self.assertEqual(self.client.get('/whisper-models/other/model/resolve/main/config.json').status_code, 404)
        self.assertEqual(self.client.get('/whisper-models/Xenova/whisper-tiny/resolve/main/../../secret').status_code, 404)

    def test_the_model_route_serves_a_kept_file(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'FELIXA_WHISPER_DIR': d}):
            target = Path(d, 'Xenova/whisper-tiny/resolve/main/config.json')
            target.parent.mkdir(parents=True)
            target.write_text('{"a": 1}')
            r = self.client.get('/whisper-models/Xenova/whisper-tiny/resolve/main/config.json')
            self.assertEqual((r.status_code, r.json()), (200, {'a': 1}))
            self.assertIn('immutable', r.headers['cache-control'])


class Transcript(AppCase):
    def post(self, aid, items):
        return self.client.post(f'/analysis/{aid}/add-transcript', data={'items': json.dumps(items), 'back': 'analytics'})

    def test_sentences_from_the_browser_are_stored_like_any_other_messages_and_not_twice(self):
        aid = self.new_analysis()
        digest = hashlib.sha256(b'recording').hexdigest()
        item = {'name': 'talk.mp3', 'digest': digest, 'sentences': ['Thanks for coming everyone.', 'Please be kind to the new players.']}
        self.assertIn('Imported 2', flash(self.post(aid, [item])))
        self.assertEqual([u['text'] for u in self.store.units_for(aid)], item['sentences'])
        self.assertIn('already imported', flash(self.post(aid, [item])))
        self.assertEqual(self.store.count_units(aid), 2)

    def test_bad_input_adds_nothing(self):
        aid = self.new_analysis()
        good = hashlib.sha256(b'x').hexdigest()
        for items, note in (([{'name': 'a.mp3', 'digest': 'nothex', 'sentences': ['hi']}], 'could not be read'),
                            ([{'name': 'a.mp3', 'digest': good, 'sentences': []}], 'no speech'),
                            ([{'name': 'a.mp3', 'digest': good, 'sentences': 'not a list'}], 'could not be read'),
                            ([], 'Choose a recording')):
            self.assertIn(note, flash(self.post(aid, items)), items)
        self.assertIn('Choose a recording', flash(self.client.post(f'/analysis/{aid}/add-transcript', data={'items': '{not json', 'back': 'analytics'})))
        self.assertEqual(self.store.count_units(aid), 0)


if __name__ == '__main__':
    unittest.main()
