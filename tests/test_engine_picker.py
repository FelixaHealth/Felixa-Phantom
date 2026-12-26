"""The Engine window of the Analytics page (quick choices, then engines as radio rows), the Claude login as the usual engine, "Ollama reads alongside", and the icons of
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
    """The radio button of one engine on the Analytics page."""
    found = re.search(rf'<input type="radio" name="engine" value="{re.escape(value)}"[^>]*>', page)
    return found.group(0) if found else ''


def ticked(page):
    return re.findall(r'<input type="radio" name="engine" value="([^"]+)"[^>]* checked>', page)


def box(page):
    """The "Ollama reads alongside" box."""
    found = re.search(r'<input type="checkbox" name="ollama_alongside"[^>]*>', page)
    return found.group(0) if found else ''


def quick(page):
    """{label: engine} of the three quick choices."""
    return {label: value for value, label in re.findall(r'<button type="button" class="an-q" data-pick="([^"]*)".*?<b>([^<]+)</b>', page, re.S)}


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

    def press_run(self, aid, **data):
        form = {'vibe_sensitivity': 'medium', 'volume': 'all', 'period': 'all', 'engine_list': '1', 'engine': rules.ENGINE}
        form.update(data)
        return self.client.post(f'/analysis/{aid}/analytics', data=form)

    def run_it(self, aid, **data):
        with mock.patch.object(analysis.time, 'sleep', lambda s: None):
            r = self.press_run(aid, **data)
            self.assertEqual(r.status_code, 303, r.text)
            self.assertIsNotNone(self.store.latest_job(aid), flash(r))
            return wait_job(self.client, aid)

    # ---- icons ------------------------------------------------------------------------------
    def test_the_three_levels_and_every_health_metric_are_offered_each_with_its_own_icon(self):
        page = self.page(self.chat())
        sens = page[page.index('id="win-sens"'):page.index('id="win-health"')]
        health = page[page.index('id="win-health"'):page.index('id="win-engine"')]
        self.assertEqual(re.findall(r'name="vibe_sensitivity" value="(\w+)"', sens), ['high', 'medium', 'low'], 'Strict, Normal, Relaxed')
        self.assertIn('name="age_group"', sens)
        self.assertIn('name="env_type"', sens)
        icons = re.findall(r'name="evaluate"[^>]*><span><i class="an-evi"><svg class="ic"[^>]*>(.*?)</svg>', health, re.S)
        self.assertEqual(len(icons), len(self.app.EVALUATE))
        self.assertEqual(len(set(icons)), len(self.app.EVALUATE), 'each has a different drawing')

    # ---- the engine window ------------------------------------------------------------------
    def test_with_a_signed_in_claude_login_sonnet_is_selected_and_the_quick_choices_are_haiku_sonnet_and_opus(self):
        self.claude_program()
        page = self.page(self.chat())
        self.assertNotIn('<select name="engine"', page)
        self.assertEqual(ticked(page), ['claudecode:sonnet'])
        self.assertEqual(quick(page), {'Least expensive': 'claudecode:haiku', 'Most balanced': 'claudecode:sonnet', 'Best': 'claudecode:opus'})
        self.assertNotIn('class="an-why"', page)
        for value in ('claudecode:haiku', 'claudecode:sonnet', 'claudecode:opus', 'qwen2.5:7b', rules.ENGINE):
            self.assertNotIn('disabled', radio(page, value), value)
        self.assertIn('disabled', radio(page, 'claude:claude-sonnet-5-5'), 'no key on the server')
        self.assertIn('Not connected', page)

    def test_a_claude_login_that_is_not_signed_in_leaves_the_earlier_default_and_says_so(self):
        self.claude_program('signedout')
        page = self.page(self.chat())
        self.assertEqual(ticked(page), ['qwen2.5:7b'])
        self.assertIn('disabled', radio(page, 'claudecode:sonnet'))
        self.assertIn('Claude login is not signed in here, so qwen2.5:7b is selected.', page)

    def test_without_claude_code_the_model_on_this_computer_is_selected_and_the_page_says_so(self):
        page = self.page(self.chat())
        self.assertEqual(ticked(page), ['qwen2.5:7b'])
        self.assertIn('Claude login is not available here, so qwen2.5:7b is selected.', page)
        self.assertEqual(quick(page)['Most balanced'], 'qwen2.5:7b')

    def test_a_stored_choice_wins_over_the_claude_login(self):
        self.claude_program()
        aid = self.chat()
        self.store.update_analysis(aid, engine=rules.ENGINE)
        self.assertEqual(ticked(self.page(aid)), [rules.ENGINE])
        self.store.update_analysis(aid, engine=None)
        self.store.set_setting('default_engine', 'claudecode:opus')
        self.assertEqual(ticked(self.page(aid)), ['claudecode:opus'])

    def test_choosing_the_model_on_this_computer_is_remembered_even_when_nothing_was_rated(self):
        self.claude_program()
        aid = self.chat()
        self.run_it(aid, engine='qwen2.5:7b', evaluate_sent='1', evaluate=['vibe'])
        self.assertEqual(ticked(self.page(aid)), ['qwen2.5:7b'])

    def test_no_engine_ticked_starts_nothing(self):
        aid = self.chat()
        r = self.client.post(f'/analysis/{aid}/analytics', data={'vibe_sensitivity': 'medium', 'volume': 'all', 'period': 'all', 'engine_list': '1'})
        self.assertIn('Choose an engine', flash(r))
        self.assertIsNone(self.store.latest_job(aid))

    def test_the_licence_greys_out_readers_the_organisation_may_not_use(self):
        self.claude_program()
        aid = self.chat()
        gate = mock.Mock(st={'engine': 'ollama'})
        with mock.patch.object(self.app, 'licence_gate', return_value=gate):
            page = self.page(aid)
        self.assertEqual(ticked(page), ['qwen2.5:7b'])
        self.assertIn('disabled', radio(page, 'claudecode:sonnet'))
        self.assertIn('Not in your plan', page)
        gate.st = {'engine': 'claude_login'}
        with mock.patch.object(self.app, 'licence_gate', return_value=gate):
            page = self.page(aid)
        self.assertEqual(ticked(page), ['claudecode:sonnet'])
        self.assertIn('disabled', box(page))
        self.assertIn('Ollama is not in your plan', page)

    def test_a_trial_cannot_choose_the_engine_but_a_paid_licence_and_a_copy_without_a_master_can(self):
        self.claude_program()
        aid = self.chat()
        trial = mock.Mock(st={'engine': 'claude_login,ollama', 'state': 'trial'})
        with mock.patch.object(self.app, 'licence_gate', return_value=trial):
            page = self.page(aid)
            self.assertIn('Felixa chooses the engine during your trial', page)
            self.assertEqual(len(ticked(page)), 1)
            chosen = ticked(page)[0]
            other = next(n for n in re.findall(r'name="engine" value="([^"]+)"', page) if n != chosen)
            self.assertIn('disabled', radio(page, other), 'every other engine is greyed out')
            self.assertTrue(self.app.engine_locked())
            self.assertEqual(self.app.forced_engine(self.store.get_analysis(aid)), chosen, 'the master chooses, whatever the form says')
        paid = mock.Mock(st={'engine': 'claude_login,ollama', 'state': 'active'})
        with mock.patch.object(self.app, 'licence_gate', return_value=paid):
            self.assertFalse(self.app.engine_locked())
            self.assertNotIn('Felixa chooses the engine', self.page(aid))
        self.assertNotIn('Felixa chooses the engine', self.page(aid))

    # ---- the box "Ollama reads alongside" ---------------------------------------------------
    def test_the_box_is_ticked_for_a_claude_engine_and_greyed_when_ollama_cannot_read(self):
        self.claude_program()
        aid = self.chat()
        self.assertIn(' checked', box(self.page(aid)))
        self.assertNotIn(' disabled', box(self.page(aid)))
        self.store.update_analysis(aid, engine='qwen2.5:7b')                       # Ollama is the engine: nothing to read alongside
        self.assertIn(' disabled', box(self.page(aid)))
        self.assertNotIn(' checked', box(self.page(aid)))
        self.store.update_analysis(aid, engine=None)
        with mock.patch.dict(os.environ, {'FELIXA_OLLAMA_URL': 'http://127.0.0.1:9'}):
            page = self.page(aid)
        self.assertIn(' disabled', box(page))
        self.assertNotIn(' checked', box(page))
        self.assertRegex(page, r'data-own-text="[^"]*">Ollama is not running\.</small>')
        self.fake.models_listed = False
        self.addCleanup(setattr, self.fake, 'models_listed', True)
        self.assertIn('Ollama has no model downloaded.', self.page(aid))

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
            self.assertIn('Also found by Ollama', page, path)
            section = page[page.index('id="also-ollama"'):]
            section = section[:section.index('</section>')]
            self.assertIn('QUIETDIG', section, path)
            self.assertNotIn('idiot', section, 'the main reading marked that one already')
            self.assertNotIn('Alice', section)
        self.assertNotIn('Also found by Ollama', self.client.get(f'/analysis/{plain}/results').text)
        self.assertEqual(self.store.get_analysis(plain)['ollama_alongside'], 0)
        self.assertNotIn(' checked', box(self.page(plain)), 'an unticked box stays unticked')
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
        self.assertIn('Ollama did not finish', job['message'])
        self.assertEqual(self.store.latest_vibe(aid)['status'], 'ok')
        self.assertIn('Ollama did not finish. The result of the engine you chose is complete without it.', self.client.get(f'/analysis/{aid}/results').text)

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
