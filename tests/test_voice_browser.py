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
    def test_the_voice_model_is_served_and_nothing_else_of_its_kind(self):
        base = whisper_models.SPEAKER_MODEL + '/resolve/main/'
        for ok in ('config.json', 'preprocessor_config.json', 'onnx/model_quantized.onnx'):
            self.assertTrue(whisper_models.wanted(base + ok), ok)
        for bad in (base + 'onnx/model.onnx', base + 'tokenizer.json', 'Xenova/whisper-tiny/resolve/main/onnx/model_quantized.onnx',
                    'onnx-community/other/resolve/main/config.json'):
            self.assertFalse(whisper_models.wanted(bad), bad)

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
        self.assertNotIn('turned into text inside your browser', page)                      # not always true: the server is the fallback
        self.assertNotIn('kept in this app', page)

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

    def test_phrases_with_times_and_speakers_keep_both(self):
        aid = self.new_analysis()
        item = {'name': 'call.m4a', 'digest': hashlib.sha256(b'call').hexdigest(), 'seconds': 70, 'recorded': '2026-12-21 09:30:30',
                'sentences': [{'text': 'Welcome to the call.', 'start': 0.0, 'end': 2.5, 'speaker': 1},
                              {'text': 'Thanks for having me.', 'start': 2.5, 'end': 4.0, 'speaker': 2},
                              {'text': 'Glad you could join.', 'start': 65.4, 'end': 67.0, 'speaker': 1}]}
        self.assertIn('Imported 3', flash(self.post(aid, [item])))
        units = self.store.units_for(aid)
        who = [u['sender'] for u in units]
        self.assertTrue(who[0] and who[1] and who[0] == who[2] != who[1], 'two people, the first speaking again at the end (the store gives each writer its own alias)')
        self.assertEqual([u['timestamp'][:19] for u in units], ['2026-12-21 09:29:20', '2026-12-21 09:29:22', '2026-12-21 09:30:25'], 'the recording ended at 09:30:30 and lasted 70 s, so it began at 09:29:20')

    def test_without_times_or_speakers_the_messages_are_plain_and_a_bad_date_is_ignored(self):
        aid = self.new_analysis()
        item = {'name': 'a.mp3', 'digest': hashlib.sha256(b'a').hexdigest(), 'seconds': 'x', 'recorded': 'last Tuesday',
                'sentences': [{'text': 'Nothing is known here.', 'start': 3, 'speaker': 'two'}, 'And a plain one.']}
        self.assertIn('Imported 2', flash(self.post(aid, [item])))
        units = self.store.units_for(aid)
        self.assertEqual([(u['sender'], u['timestamp']) for u in units], [(None, ''), (None, '')])

    def test_the_worker_labels_speakers_and_keeps_the_phrase_times(self):
        worker = (STATIC / 'whisper' / 'worker.js').read_text()
        self.assertIn("from './speakers.js'", worker)
        for needle in ('labelSpeakers(spoken, parts)', 'start:', 'end:', 'speaker:'):
            self.assertIn(needle, worker)
        self.assertTrue((STATIC / 'whisper' / 'speakers.js').exists())
        page = (STATIC / 'voice-browser.js').read_text()
        self.assertIn('sentences: done.sentences', page)
        self.assertIn('recorded: localStamp(file.lastModified)', page)


class SpeakerLabels(unittest.TestCase):
    """The best-guess grouping of phrases by how their voices sound (voice fallback on the server; the page has the same method in speakers.js)."""

    @staticmethod
    def voice(np, f0, tilt, seconds, seed):
        rng = np.random.default_rng(seed)
        t = np.arange(int(16000 * seconds)) / 16000
        wobble = 1 + 0.03 * np.sin(2 * np.pi * 3 * t + seed)
        x = sum((tilt ** k) / (k + 1) * np.sin(2 * np.pi * f0 * wobble * (k + 1) * t) for k in range(1, 30) if f0 * (k + 1) < 7500)
        x = x * (0.6 + 0.4 * np.sin(2 * np.pi * 2.5 * t) ** 2) + 0.01 * rng.standard_normal(len(t))
        return (x / np.max(np.abs(x)) * 0.5).astype('float32')

    def test_two_different_voices_are_told_apart_and_numbered_in_order_of_speaking(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest('numpy is not installed')
        import speakers
        low, high = (lambda n: self.voice(np, 110, 0.93, 2.0, n)), (lambda n: self.voice(np, 230, 0.8, 2.0, n))
        parts = [high(1), low(2), high(3), low(4)]
        audio = np.concatenate([np.concatenate([p, np.zeros(8000, dtype='float32')]) for p in parts])
        segments, at = [], 0.0
        for p in parts:
            segments.append({'start': at, 'end': at + len(p) / 16000})
            at += len(p) / 16000 + 0.5
        self.assertEqual(speakers.label_speakers(audio, segments), [0, 1, 0, 1])

    def test_one_voice_or_too_little_audio_gives_no_labels(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest('numpy is not installed')
        import speakers
        one = np.concatenate([self.voice(np, 120, 0.9, 2.0, n) for n in (1, 2, 3)])
        self.assertIsNone(speakers.label_speakers(one, [{'start': 0, 'end': 2}, {'start': 2, 'end': 4}, {'start': 4, 'end': 6}]))
        self.assertIsNone(speakers.label_speakers(one, [{'start': 0, 'end': 0.3}, {'start': 0.3, 'end': 0.6}]))
        self.assertIsNone(speakers.label_speakers(one, []))

    def test_a_phrase_still_reads_as_text_and_carries_its_time_and_speaker(self):
        import voice
        phrase = voice.Phrase('Thanks for coming.', 1.5, 3.0, 2)
        self.assertEqual(phrase, 'Thanks for coming.')
        self.assertEqual((phrase.start, phrase.end, phrase.speaker), (1.5, 3.0, 2))


if __name__ == '__main__':
    unittest.main()
