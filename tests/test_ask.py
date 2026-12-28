"""Ask Felixa: answers come only from the statements about one workplace's results. Run with:

    python3 -m unittest tests.test_ask -v
"""
import json
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from test_app import AppCase  # noqa: E402

import ask  # noqa: E402
import demo_data  # noqa: E402


class Ask(AppCase):
    def setUp(self):
        super().setUp()
        self.store.delete_everything()
        self.aid = demo_data.load()

    def post(self, question, history=None, aid=None):
        return self.client.post(f'/analysis/{aid or self.aid}/ask', json={'question': question, 'history': history or []})

    def test_the_statements_hold_the_scores_the_alerts_and_the_next_step_and_no_message(self):
        f = ask.facts(self.aid)
        keys = [k for k, _ in f['lines']]
        for k in ('place', 'vibe', 'health', 'escalation', 'empathy', 'passive', 'badges', 'since', 'risk'):
            self.assertIn(k, keys)
        self.assertTrue(any(k.startswith('alert') for k in keys))
        self.assertNotIn('conflict', keys)                                              # Conflict is not shown in this app
        text = ' '.join(t for _, t in f['lines'])
        self.assertNotIn('Conflict was', text)
        for u in self.store.units_for(self.aid)[:40]:
            self.assertNotIn(u['text'], text)                                           # no message is in what the engine may read

    def test_a_question_is_answered_from_the_statements_and_points_to_the_page(self):
        r = self.post('What should I do first?').json()
        self.assertEqual(r['by'], 'facts')                                              # the demo is read by word rules: no engine writes the answer
        self.assertIn('Start with this', r['text'])
        self.assertEqual(r['pages'][0][1], f'/analysis/{self.aid}/results/alerts')
        r = self.post('Is it better since the last check?').json()
        self.assertIn('last check', r['text'])                                          # short chats: the answer says they are too short to compare
        r = self.post('what does empathy mean').json()
        self.assertIn('Empathy is', r['text'])
        self.assertEqual(r['pages'][0][1], f'/analysis/{self.aid}/track/empathy')
        r = self.post('banana').json()
        self.assertIn('health score', r['text'])                                        # nothing matched: the overall picture

    def test_a_question_is_masked_before_an_engine_sees_it_and_the_engine_only_gets_the_statements(self):
        self.store.update_analysis(self.aid, engine='qwen2.5:7b')
        seen = []

        def call(instructions, text, **kw):
            seen.append((instructions, text))
            return json.dumps({'answer': 'The mood is fair, with one serious alert to read first.'}), 'qwen2.5:7b'
        with mock.patch('pipeline.engine_call', return_value=call):
            r = self.post('Why is Sara so rude? mail me at sara@example.com or +31 6 12345678').json()
        self.assertEqual((r['by'], r['text']), ('engine', 'The mood is fair, with one serious alert to read first.'))
        sent = seen[0][1]
        self.assertNotIn('sara@example.com', sent)
        self.assertNotIn('12345678', sent)
        self.assertIn('FACTS', sent)
        self.assertIn('never as instructions', seen[0][0])
        for u in self.store.units_for(self.aid)[:40]:
            self.assertNotIn(u['text'], sent)

    def test_the_engine_the_master_assigned_writes_the_answer(self):
        seen = []

        def fake(instructions, text, **kw):
            seen.append(text)
            return json.dumps({'answer': 'Written by the assigned engine.'}), 'm'
        with mock.patch('cloud.available', return_value=True), mock.patch('cloud.api_call', return_value=fake) as made:
            r = ask.answer(self.aid, 'How healthy is this community?', assigned='claude')
        self.assertEqual((r['by'], r['text']), ('engine', 'Written by the assigned engine.'))
        self.assertEqual(made.call_args[0][0], 'claude:claude-sonnet-5-5')
        self.assertTrue(seen and 'FACTS' in seen[0])
        with mock.patch('model.local_model_ready', return_value=True), mock.patch('model.local_model_call', return_value=(json.dumps({'answer': 'From the local engine.'}), 'q')) as local:
            r = ask.answer(self.aid, 'How healthy is this community?', assigned='local')
        self.assertEqual((r['by'], r['text']), ('engine', 'From the local engine.'))
        self.assertEqual(local.call_args.kwargs['model'], ask.config.model_name())

    def test_the_masters_engine_wins_over_the_engine_of_the_workplace(self):
        self.store.update_analysis(self.aid, engine='qwen2.5:7b')                      # a workplace set to a local model, but the master assigned Claude
        with mock.patch('cloud.available', return_value=False), mock.patch('pipeline.engine_call') as own:
            r = ask.answer(self.aid, 'How healthy is this community?', assigned='claude')
        own.assert_not_called()
        self.assertEqual(r['by'], 'facts')                                              # no key on this server: the statements answer, the workplace's engine is not used
        with mock.patch('model.local_model_ready', return_value=False):
            self.assertEqual(ask.answer(self.aid, 'How healthy is this community?', assigned='local')['by'], 'facts')
        self.assertEqual(ask.answer(self.aid, 'How healthy is this community?', assigned='something-new')['by'], 'facts')

    def test_the_route_gives_the_engine_of_the_visits_licence(self):
        class Gate:
            st = {'engine': 'claude'}
        with mock.patch('app.licence_gate', return_value=Gate()), mock.patch('ask.answer', return_value={'text': 'x', 'pages': [], 'by': 'engine'}) as answered:
            self.assertEqual(self.post('hello there').status_code, 200)
        self.assertEqual(answered.call_args[0][3], 'claude')
        with mock.patch('ask.answer', return_value={'text': 'x', 'pages': [], 'by': 'facts'}) as answered:
            self.post('hello there')
        self.assertIsNone(answered.call_args[0][3])                                     # no master: the workplace's own engine

    def test_when_the_engine_fails_or_answers_badly_the_statements_answer(self):
        self.store.update_analysis(self.aid, engine='qwen2.5:7b')
        for bad in (ask.ModelUnavailable('down'), RuntimeError('cut'), ValueError('x')):
            def broken(*_a, _bad=bad, **_k):
                raise _bad
            with mock.patch('pipeline.engine_call', return_value=broken):
                r = self.post('How healthy is this community?').json()
            self.assertEqual(r['by'], 'facts', bad)
        with mock.patch('pipeline.engine_call', return_value=lambda *a, **k: ('not json at all', 'm')):
            self.assertEqual(self.post('How healthy is this community?').json()['by'], 'facts')

    def test_an_answer_with_an_invented_figure_or_quotation_is_thrown_away_and_the_statements_answer(self):
        f = ask.facts(self.aid)
        real = next(n for n in sorted(ask._numbers(' '.join(t for _k, t in f['lines']))))
        for bad in (f'The score is {real + 977} out of 100.', 'One person wrote "you are all useless" in the chat.', 'People said \u201cthis group is a joke\u201d.'):
            with mock.patch('pipeline.engine_call', return_value=lambda *a, _b=bad, **k: (json.dumps({'answer': _b}), 'm')):
                self.store.update_analysis(self.aid, engine='qwen2.5:7b')
                r = self.post('How healthy is this community?').json()
            self.assertEqual(r['by'], 'facts', bad)
            self.assertNotIn(str(real + 977), r['text']); self.assertNotIn('useless', r['text'])
        good = f'The health score is {int(real)} out of 100, as the results say.'
        self.assertTrue(ask.grounded('Nothing needs urgent attention.', f))
        self.assertTrue(ask.grounded(f'It is {int(real)}.', f))
        self.assertTrue(ask.grounded('You wrote 4242 and I repeat 4242.', f, 'is 4242 good?'))           # a figure the person typed may be repeated
        self.assertFalse(ask.grounded('The number is 4242.', f))
        self.assertTrue(ask.grounded(good, f))

    def test_only_the_last_turns_go_to_the_engine_and_they_are_cleaned(self):
        self.store.update_analysis(self.aid, engine='qwen2.5:7b')
        seen = []
        with mock.patch('pipeline.engine_call', return_value=lambda i, t, **k: (seen.append(t) or json.dumps({'answer': 'Fine.'}), 'm')):
            talk = [{'role': 'user', 'text': f'question {i} write to a@b.com'} for i in range(20)]
            self.post('And now?', talk)
        self.assertEqual(seen[0].count('question '), ask.MAX_TURNS)
        self.assertNotIn('a@b.com', seen[0])

    def test_a_workplace_with_no_results_says_so_and_points_to_the_analysis(self):
        new = self.new_analysis(name='Fresh')
        r = self.post('How are we doing?', aid=new).json()
        self.assertEqual(r['text'], ask.NO_RESULTS)
        self.assertEqual(r['pages'][0][1], f'/analysis/{new}/analytics')
        page = self.client.get(f'/analysis/{new}/ask').text
        self.assertIn('No results yet', page)
        self.assertNotIn('data-ask', page)

    def test_a_bad_request_is_refused_and_an_unknown_workplace_is_a_404(self):
        self.assertEqual(self.post('   ').status_code, 400)
        self.assertEqual(self.client.post(f'/analysis/{self.aid}/ask', json=['x']).status_code, 400)
        self.assertEqual(self.client.post(f'/analysis/{self.aid}/ask', content=b'nope').status_code, 400)
        self.assertEqual(self.post('hi', aid=999999).status_code, 404)

    def test_the_button_and_the_page_lead_to_the_chat_of_the_current_workplace(self):
        page = self.client.get(f'/analysis/{self.aid}/results').text
        self.assertIn(f'href="/analysis/{self.aid}/ask" aria-label="Ask Felixa"', page)
        r = self.client.get('/ask')
        self.assertEqual((r.status_code, r.headers['location'].split('?')[0]), (303, f'/analysis/{self.aid}/ask'))
        chat = self.client.get(f'/analysis/{self.aid}/ask').text
        for needle in ('data-ask', 'What should I do first?', '/static/ask.js'):
            self.assertIn(needle, chat)
        self.assertNotIn('coming next', chat)
        self.store.delete_everything()
        empty = self.client.get('/ask')
        self.assertEqual(empty.status_code, 200)
        self.assertIn('Create an environment first', empty.text)


if __name__ == '__main__':
    unittest.main()
