"""The engine list of Settings (research only), the Claude login as the usual engine, "Ollama reads alongside", that nobody else is shown an engine, and the icons of
Sensitivity and Health Metrics. Run with:

    python3 -m unittest tests.test_engine_picker -v
"""
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from test_app import AppCase, flash, wait_job  # noqa: E402

import alongside  # noqa: E402
import analysis  # noqa: E402
import cloud  # noqa: E402
import model  # noqa: E402
import rules  # noqa: E402
from vibe_check.engine import ModelUnavailable  # noqa: E402

CHAT = ('Alice Brown: thanks all, great game\n'
        'Bob Stone: you are a useless idiot\n'
        'Carl Diaz: that was a QUIETDIG of a plan, Alice\n'
        'Dana Wu: the schedule is posted\n'
        'Alice Brown: see you on friday\n'
        'Bob Stone: match starts at eight\n')


def radio(page, value):
    """The radio button of one engine on the Settings page."""
    found = re.search(rf'<input type="radio" data-submit name="default_engine" value="{re.escape(value)}"[^>]*>', page)
    return found.group(0) if found else ''


def ticked(page):
    return re.findall(r'<input type="radio" data-submit name="default_engine" value="([^"]+)"[^>]* checked>', page)


def box(page):
    """The "Ollama reads alongside" box."""
    found = re.search(r'<input type="checkbox" data-submit name="ollama_alongside"[^>]*>', page)
    return found.group(0) if found else ''


def fake_ollama_call(seen):
    """A stand-in for Ollama's answer to Vibe Check: it flags every insult and every message with QUIETDIG in it."""
    def call(instructions, input_text, model=None, schema=None):
        seen.append((model, instructions, input_text))
        answer = json.loads(rules.vibe_reply(instructions, input_text))
        lines = [line.split('. ', 1) for line in input_text.splitlines()]
        answer['flaggedMessages'] = [{'n': int(n), 'type': 'insult', 'severity': 6} for n, text in lines if 'idiot' in text or 'QUIETDIG' in text]
        return json.dumps(answer), model
    return call


class Picker(AppCase):
    def setUp(self):
        super().setUp()
        patched = mock.patch.dict(os.environ, {'FELIXA_CLAUDE_CLI_PATH': '/nonexistent/claude', 'FELIXA_CODEX_CLI_PATH': '/nonexistent/codex'})
        patched.start()
        self.addCleanup(patched.stop)
        for name in ('FELIXA_ANTHROPIC_API_KEY', 'ANTHROPIC_API_KEY', 'FELIXA_OPENAI_API_KEY', 'OPENAI_API_KEY'):
            os.environ.pop(name, None)
        self.store.set_setting('default_engine', '')
        cloud.SIGNED_IN.clear()

    def claude_program(self, mode='ok'):
        folder = pathlib.Path(tempfile.mkdtemp(prefix='bei-fakeclaude-'))
        self.addCleanup(shutil.rmtree, folder, True)
        program = folder / 'claude'
        program.write_text(f'#!{sys.executable}\nimport runpy, sys\nsys.argv[0] = {str(ROOT / "tests" / "fake_claude.py")!r}\nrunpy.run_path(sys.argv[0], run_name="__main__")\n')
        program.chmod(0o755)
        patched = mock.patch.dict(os.environ, {'FELIXA_CLAUDE_CLI_PATH': str(program), 'FAKE_CLAUDE_LOG': str(folder / 'calls.jsonl'), 'FAKE_CLAUDE_MODE': mode,
                                               'FAKE_CLAUDE_URL': self.url, 'FAKE_CLAUDE_KEY': self.fake.claude_key})
        patched.start()
        self.addCleanup(patched.stop)

    def chat(self):
        aid = self.new_analysis()
        self.client.post(f'/analysis/{aid}/add-text', data={'raw_text': CHAT, 'actor_role': 'SUBJECT', 'back': 'check'})
        self.store.update_analysis(aid, status='ready')
        return aid

    def page(self, aid):
        return self.client.get(f'/analysis/{aid}/analytics').text

    def settings(self):
        return self.client.get('/settings').text

    def press_run(self, aid, **data):
        """A check whose main reader is not Ollama and sends nothing anywhere: the sample data's reader, set in the record, because the page offers AI engines only."""
        along = 1 if data.get('ollama_alongside') == '1' else 0 if data.get('ollama_shown') else None
        self.store.update_analysis(aid, engine=rules.ENGINE, cloud_ok=0, ollama_alongside=along)
        return self.client.post(f'/analysis/{aid}/run-ai')

    def run_it(self, aid, **data):
        with mock.patch.object(analysis.time, 'sleep', lambda s: None):
            r = self.press_run(aid, **data)
            self.assertEqual(r.status_code, 303, r.text)
            self.assertIsNotNone(self.store.latest_job(aid), flash(r))
            return wait_job(self.client, aid)

    # ---- icons ------------------------------------------------------------------------------
    def test_the_three_levels_and_every_health_metric_are_offered_each_with_its_own_icon(self):
        page = self.page(self.chat())
        sens = page[page.index('id="win-sens"'):page.index('id="an-run-step"')]
        health = page[page.index('id="an-run-step"'):]
        self.assertEqual(re.findall(r'name="vibe_sensitivity" value="(\w+)"', sens), ['high', 'medium', 'low'], 'Strict, Normal, Relaxed')
        self.assertIn('name="age_group"', sens)
        self.assertIn('name="env_type"', sens)
        icons = re.findall(r'name="evaluate"[^>]*><span><i class="an-evi"><svg class="ic"[^>]*>(.*?)</svg>', health, re.S)
        self.assertEqual(len(icons), len(self.app.EVALUATE))
        self.assertEqual(len(set(icons)), len(self.app.EVALUATE), 'each has a different drawing')

    # ---- the engine list of Settings -----------------------------------------------------------
    def test_the_analytics_and_run_step_name_no_engine(self):
        self.claude_program()
        page = self.page(self.chat())
        for word in ('win-engine', 'name="engine"', 'data-sum="engine"', 'Claude', 'Ollama', 'OpenAI', 'Word rules', 'qwen'):
            self.assertNotIn(word, page, word)
        self.assertIn('Send my messages to an outside AI service', page, 'the consent stays, without a name')

    def test_with_a_signed_in_claude_login_sonnet_is_selected_in_settings(self):
        self.claude_program()
        page = self.settings()
        self.assertEqual(ticked(page), ['claudecode:sonnet'])
        for value in ('claudecode:haiku', 'claudecode:sonnet', 'claudecode:opus', 'qwen2.5:7b'):
            self.assertNotIn('disabled', radio(page, value), value)
        self.assertIn('disabled', radio(page, 'claude:claude-sonnet-5-5'), 'no key on the server')
        self.assertIn('Not connected', page)

    def test_a_claude_login_that_is_not_signed_in_leaves_the_earlier_default(self):
        self.claude_program('signedout')
        page = self.settings()
        self.assertEqual(ticked(page), ['qwen2.5:7b'])
        self.assertIn('disabled', radio(page, 'claudecode:sonnet'))

    def test_without_claude_code_the_model_on_this_computer_is_selected(self):
        self.assertEqual(ticked(self.settings()), ['qwen2.5:7b'])

    def test_the_engine_chosen_in_settings_is_the_one_a_run_uses(self):
        self.claude_program()
        aid = self.chat()
        self.store.update_analysis(aid, engine='claudecode:haiku', cloud_ok=1)        # an earlier check of this environment
        self.client.post('/settings', data={'default_engine': 'qwen2.5:7b'})
        self.assertEqual(ticked(self.settings()), ['qwen2.5:7b'])
        with mock.patch.object(analysis.time, 'sleep', lambda s: None):
            r = self.client.post(f'/analysis/{aid}/analytics', data={'vibe_sensitivity': 'medium', 'volume': 'all', 'period': 'all'})
            self.assertEqual(r.status_code, 303, r.text)
            wait_job(self.client, aid)
        self.assertEqual(self.store.get_analysis(aid)['engine'], 'qwen2.5:7b')

    def test_no_engine_ticked_starts_nothing(self):
        aid = self.chat()
        r = self.client.post(f'/analysis/{aid}/analytics', data={'vibe_sensitivity': 'medium', 'volume': 'all', 'period': 'all', 'engine_list': '1'})
        self.assertIn('Choose an engine', flash(r))
        self.assertIsNone(self.store.latest_job(aid))

    def test_the_licence_greys_out_readers_the_organisation_may_not_use(self):
        self.claude_program()
        gate = mock.Mock(st={'engine': 'ollama', 'testing': True}, token='t')
        with mock.patch.object(self.app, 'licence_gate', return_value=gate), mock.patch.object(self.app.licence, 'enabled', return_value=True):
            page = self.settings()
            self.assertEqual(ticked(page), ['qwen2.5:7b'])
            self.assertIn('disabled', radio(page, 'claudecode:sonnet'))
            self.assertIn('Not in your plan', page)
            gate.st = {'engine': 'claude_login', 'testing': True}
            page = self.settings()
            self.assertEqual(ticked(page), ['claudecode:sonnet'])

    def test_only_research_sees_the_engines_or_chooses_one(self):
        self.claude_program()
        aid = self.chat()
        for state in ('trial', 'active'):
            gate = mock.Mock(st={'engine': 'claude_login,ollama', 'state': state}, token='t')
            with mock.patch.object(self.app, 'licence_gate', return_value=gate), mock.patch.object(self.app.licence, 'enabled', return_value=True):
                self.assertTrue(self.app.engine_locked())
                page = self.settings()
                self.assertNotIn('id="set-engine"', page)
                self.assertNotIn('default_engine', page)
                self.client.post('/settings', data={'default_engine': 'qwen2.5:7b'})
                self.assertEqual(self.store.setting('default_engine') or '', '', 'the choice of a customer is not kept')
                self.store.update_analysis(aid, engine='qwen2.5:7b')
                self.assertEqual(self.app.forced_engine(self.store.get_analysis(aid)), 'claudecode:sonnet', 'whatever was chosen before')
                self.assertEqual(self.client.get(f'/analysis/{aid}/check/6').headers['location'], f'/analysis/{aid}/analytics')
                job = self.app.plain_job({'status': 'failed', 'message': 'Claude Code is not signed in.'})
                self.assertNotIn('Claude', job['message'])
        testing = mock.Mock(st={'engine': 'claude_login,ollama', 'state': 'active', 'testing': True}, token='t')
        with mock.patch.object(self.app, 'licence_gate', return_value=testing), mock.patch.object(self.app.licence, 'enabled', return_value=True):
            self.assertFalse(self.app.engine_locked())
            self.assertIn('id="set-engine"', self.settings())

    # ---- "Ollama reads alongside" ---------------------------------------------------
    def test_ollama_reads_alongside_is_a_switch_in_settings(self):
        self.claude_program()
        self.assertIn(' checked', box(self.settings()))
        self.client.post('/settings', data={'default_engine': 'claudecode:sonnet', 'ollama_shown': '1'})
        self.assertNotIn(' checked', box(self.settings()))
        with mock.patch.dict(os.environ, {'FELIXA_OLLAMA_URL': 'http://127.0.0.1:9'}):
            self.assertEqual(box(self.settings()), '', 'nothing to switch when Ollama cannot read')

    def test_a_model_that_ollama_runs_in_the_cloud_is_never_the_one_that_reads_alongside(self):
        self.assertEqual(alongside.reader_model([{'name': 'gpt-oss:120b-cloud'}, {'name': 'big:cloud'}, {'name': 'far:7b', 'remote': True}, {'name': 'nomic-embed-text:latest'}]), None)
        self.assertEqual(alongside.reader_model([{'name': 'gpt-oss:120b-cloud'}, {'name': 'llama3.2:3b'}]), 'llama3.2:3b')
        self.assertEqual(alongside.reader_model([{'name': 'llama3.2:3b'}, {'name': 'qwen2.5:7b'}]), 'qwen2.5:7b')

    def test_what_only_ollama_marked_is_listed_apart_and_changes_nothing(self):
        aid, plain = self.chat(), self.chat()
        seen = []
        with mock.patch.object(model, 'local_model_call', fake_ollama_call(seen)):
            job = self.run_it(aid, ollama_alongside='1')
            self.assertEqual(job['status'], 'complete', job)
            self.run_it(plain, ollama_shown='1')                                     # the same check with the box unticked
        self.assertNotIn('Ollama', job['message'])
        self.assertEqual({m for m, _i, _t in seen}, {'qwen2.5:7b'})
        self.assertEqual(self.fake.claude_requests + self.fake.openai_requests, [], 'nothing went to a cloud engine')
        for name in ('Alice', 'Bob Stone', 'Carl', 'Dana'):
            self.assertNotIn(name, ' '.join(t for _m, _i, t in seen), 'names are replaced, as for the chosen engine')
        numbers = lambda n: [(m['attribute'], m['fas'], m['detected_n']) for m in analysis.metrics_for(n)]      # noqa: E731
        self.assertEqual(numbers(aid), numbers(plain))
        a, b = self.store.latest_vibe(aid), self.store.latest_vibe(plain)
        self.assertEqual((a['score'], a['sentiment'], [f['message'] for f in a['flagged']]), (b['score'], b['sentiment'], [f['message'] for f in b['flagged']]))
        for path in ('results', 'report'):
            page = self.client.get(f'/analysis/{aid}/{path}').text
            self.assertIn('Also found by a second reading', page, path)
            section = page[page.index('id="also-ollama"'):]
            section = section[:section.index('</section>')]
            self.assertIn('QUIETDIG', section, path)
            self.assertNotIn('idiot', section, 'the main reading marked that one already')
            self.assertNotIn('Alice', section)
        self.assertNotIn('Also found by a second reading', self.client.get(f'/analysis/{plain}/results').text)
        self.assertEqual(self.store.get_analysis(plain)['ollama_alongside'], 0)
        self.client.post(f'/analysis/{aid}/check/new')                               # the messages go, and with them what Ollama quoted
        self.assertIsNone(self.store.latest_alongside(aid))
        self.assertIsNone(self.store.get_analysis(aid)['ollama_alongside'])

    def test_when_ollama_fails_the_result_still_shows_with_one_line(self):
        aid = self.chat()

        def broken(*_args, **_kwargs):
            raise ModelUnavailable('gone')
        with mock.patch.object(model, 'local_model_call', broken):
            job = self.run_it(aid, ollama_alongside='1')
        self.assertEqual(job['status'], 'complete', job)
        self.assertIn('The second reading did not finish', job['message'])
        self.assertEqual(self.store.latest_vibe(aid)['status'], 'ok')
        self.assertIn('The second reading did not finish. The result is complete without it.', self.client.get(f'/analysis/{aid}/results').text)

    def test_an_ollama_that_is_too_slow_is_not_waited_for(self):
        aid = self.chat()
        release = threading.Event()
        self.addCleanup(release.set)

        def stuck(*_args, **_kwargs):
            release.wait(30)
            raise ModelUnavailable('late')
        with mock.patch.object(model, 'local_model_call', stuck), mock.patch.dict(os.environ, {'FELIXA_ALONGSIDE_WAIT': '1'}):
            job = self.run_it(aid, ollama_alongside='1')
        self.assertEqual(job['status'], 'complete', job)
        self.assertEqual(self.store.latest_alongside(aid)['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
