"""Conflict, Empathy and Passive-aggressive are read as Felixa Hermit reads them (felixa_tracks), and counted from that reading."""
import json
import unittest

import measures
from felixa_tracks import reader, tracks, tracks_ai

TONES = dict.fromkeys(('Polite', 'Funny', 'Empathetic', 'Encouraging', 'Ignorant', 'Egocentric', 'Neurotic', 'Sarcastic', 'Agitated', 'Aggressive', 'Rude', 'Disrespectful', 'Judgmental'), 0)
LINES = ['That is not true, you never listen', 'I understand, that sounds hard', 'Per my last email, the form is due Monday', 'The schedule is posted in the pinned list']


def units(texts):
    return [{'id': 100 + i, 'text': t, 'actor_role': 'P%d' % (1 + i % 2)} for i, t in enumerate(texts)]


class WordRules(unittest.TestCase):
    def test_the_word_rules_are_hermits_word_rules(self):
        flags, report = reader.read(units(LINES))
        self.assertEqual((report['by'], report['words'], report['ai']), ('words', 4, 0))
        for u, text in zip(units(LINES), LINES):
            want = tracks.read_message(text)
            self.assertEqual(flags[u['id']], {k: bool(want[k]) for k in reader.KEYS}, text)
        self.assertTrue(flags[100]['conflict'] and flags[101]['empathy'] and flags[102]['passive'])
        self.assertEqual(flags[103], {'conflict': False, 'empathy': False, 'passive': False})


class ModelReading(unittest.TestCase):
    def call(self, answer):
        seen = []

        def call(instructions, text, schema=None):
            seen.append((instructions, text, schema))
            return json.dumps(answer(text)), 'model'
        call.seen = seen
        return call

    def test_the_model_gets_hermits_definitions_and_its_marks_are_kept(self):
        call = self.call(lambda t: {'seen': 4, 'r': [{'n': 1, 't': []}, {'n': 2, 't': [{'k': 'passive', 'c': 3}]}, {'n': 3, 't': [{'k': 'conflict', 'c': 1}]}, {'n': 4, 't': [{'k': 'empathy', 'c': 2}]}]})
        flags, report = reader.read(units(LINES), call, parse=json.loads)
        self.assertEqual((report['by'], report['ai'], report['words'], report['failed_windows']), ('ai', 4, 0, 0))
        system, user, schema = call.seen[0]
        self.assertEqual(system, tracks_ai.system_prompt(reader.KEYS))
        self.assertIn(tracks_ai.DEFS['passive'], system)
        self.assertIn('CONVERSATION START', user)
        self.assertEqual(flags[100], {'conflict': False, 'empathy': False, 'passive': False})       # the model found nothing, and the word rules do not overrule it
        self.assertTrue(flags[101]['passive'])
        self.assertFalse(flags[102]['conflict'])                                                    # confidence 1 (possible) is not counted
        self.assertTrue(flags[103]['empathy'])                                                      # confidence 2 (likely) is

    def test_a_window_the_model_cannot_answer_is_read_by_the_word_rules(self):
        flags, report = reader.read(units(LINES), self.call(lambda t: 'not an answer'), parse=lambda t: None)
        self.assertEqual((report['ai'], report['words'], report['failed_windows']), (0, 4, 1))
        self.assertTrue(flags[100]['conflict'])

    def test_a_model_that_raises_never_stops_the_run(self):
        def boom(*a, **k):
            raise RuntimeError('down')
        flags, report = reader.read(units(LINES), boom, parse=json.loads)
        self.assertEqual((report['failed_windows'], report['words']), (1, 4))


class Counting(unittest.TestCase):
    def test_conflict_empathy_and_dig_follow_the_readers_and_a_message_can_be_two(self):
        tones = dict(TONES, Rude=3)
        f = measures.message_flags(tones, {'conflict': False, 'empathy': True, 'passive': True})
        self.assertEqual((f['hostile'], f['care'], f['dig']), (0, 1, 1))
        self.assertEqual(f['heated'], 1)                                                            # Escalation still reads the tones
        both = measures.message_flags(TONES, {'conflict': True, 'empathy': False, 'passive': True})
        self.assertEqual((both['hostile'], both['dig']), (1, 1))

    def test_without_the_readers_the_tones_count_as_before(self):
        f = measures.message_flags(dict(TONES, Empathetic=2, Sarcastic=2))
        self.assertEqual((f['hostile'], f['care'], f['dig'], f['heated']), (0, 1, 1, 1))
        self.assertEqual(measures.message_flags(dict(TONES, Empathetic=2), {'conflict': True})['care'], 1)      # an incomplete reading is not used


if __name__ == '__main__':
    unittest.main()
