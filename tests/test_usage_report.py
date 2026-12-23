"""What a paid read used goes to the master: the model and numbers only, once per finished check. A pretend provider answers; nothing is sent to a real one.

    python3 -m unittest tests.test_usage_report -v
"""
import io
import json
import unittest
from unittest import mock

import cloud
import licence
from tests import test_licence


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def provider(body):
    return mock.patch('urllib.request.urlopen', lambda *a, **k: Answer(json.dumps(body).encode()))


CLAUDE = {'content': [{'type': 'text', 'text': '{}'}], 'usage': {'input_tokens': 100, 'output_tokens': 20}, 'model': 'claude-haiku-5-5-20260101'}
OPENAI = {'choices': [{'message': {'content': '{}'}}], 'usage': {'prompt_tokens': 7, 'completion_tokens': 3}}


class Meter(unittest.TestCase):
    def test_both_providers_are_added_up_under_the_model_that_was_asked_for(self):
        with mock.patch('config.anthropic_key', lambda: 'k'), mock.patch('config.openai_key', lambda: 'k'), cloud.metered() as used:
            with provider(CLAUDE):
                cloud.api_call('claude:claude-haiku-5-5')('i', 't')
                cloud.api_call('claude:claude-haiku-5-5')('i', 't')
            with provider(OPENAI):
                cloud.openai_call('openai:gpt-4o-mini')('i', 't')
        self.assertEqual(used, {'claude-haiku-5-5': [2, 200, 40], 'gpt-4o-mini': [1, 7, 3]})

    def test_nothing_is_kept_outside_a_metered_block(self):
        with mock.patch('config.anthropic_key', lambda: 'k'), provider(CLAUDE):
            self.assertEqual(cloud.api_call('claude:claude-haiku-5-5')('i', 't')[0], '{}')

    def test_the_report_carries_numbers_only(self):
        sent = []
        with mock.patch.dict('os.environ', {'FELIXA_MASTER_URL': 'https://master.test'}), mock.patch('licence._call', lambda *a: sent.append(a) or (200, {})), \
                mock.patch('threading.Thread', lambda target, args, daemon: mock.Mock(start=lambda: target(*args))):
            licence.report_usage('T' * 30, {'gpt-4o-mini': [1, 7, 3]})
            licence.report_usage('', {'gpt-4o-mini': [1, 7, 3]})
            licence.report_usage('T' * 30, {})
        (method, path, body, token), = sent
        self.assertEqual((method, path, token), ('POST', '/api/license/usage', 'T' * 30))
        self.assertEqual(sorted(body), ['calls', 'model', 'ref', 'tokens_in', 'tokens_out'])
        self.assertLessEqual(len(body['ref']), 40)


class Job(unittest.TestCase):
    def run_one(self, status):
        import app

        def run(jid, aid, kind, call=None, with_ollama=True):
            with mock.patch('config.anthropic_key', lambda: 'k'), provider(CLAUDE):
                cloud.api_call('claude:claude-haiku-5-5')('i', 't')

        with mock.patch('pipeline.run_job', run), mock.patch('store.job', lambda jid: {'status': status}), mock.patch('licence.report_usage') as report:
            app.run_counted(1, 1, 'full', True, 'token')
        return report

    def test_a_finished_check_is_reported(self):
        self.run_one('complete').assert_called_once_with('token', {'claude-haiku-5-5': [1, 100, 20]})

    def test_a_failed_or_cancelled_check_is_not(self):
        for status in ('failed', 'cancelled'):
            self.run_one(status).assert_not_called()


class Chat(test_licence.Licence):
    """The chat answers through the same count: a licensed visit on the demo workspace a trial opens with."""

    def test_an_answer_written_by_a_paid_engine_is_reported(self):
        client = self.signed_in()
        page = client.get('/ask', follow_redirects=True).text
        import re
        aid = re.search(r'/analysis/(\d+)/', page).group(1)

        def answer(aid, question, history, assigned=None, by='engine'):
            cloud._count('claude-sonnet-5-5', 50, 5)
            return {'text': 'x', 'pages': [], 'by': by}

        with mock.patch('ask.answer', answer), mock.patch('licence.report_usage') as report:
            self.assertEqual(client.post(f'/analysis/{aid}/ask', json={'question': 'What now?'}).status_code, 200)
        report.assert_called_once_with('T' * 30, {'claude-sonnet-5-5': [1, 50, 5]})


for _name in [n for n in dir(test_licence.Licence) if n.startswith('test_')]:     # the licence tests run in their own module
    setattr(Chat, _name, None)


if __name__ == '__main__':
    unittest.main()
