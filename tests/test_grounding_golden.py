"""Golden checks of the grounding rule of Ask Felixa. They need no model, no network and no person to update them: the cases are built from the statements themselves, so they
stay right when the results change. Two promises are tested, both over every statement of the demo workplace:
  1. nothing true is refused: every statement, and every sentence of it, passes;
  2. nothing invented passes: a figure changed, a quotation added or an alias named that the statements do not hold is always refused.
Run with:  python3 -m unittest tests.test_grounding_golden -v
"""
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from test_app import AppCase  # noqa: E402

import ask  # noqa: E402
import demo_data  # noqa: E402

QUOTES = ('“{}”', '"{}"', '«{}»', '„{}“')


class GroundingGolden(AppCase):
    def setUp(self):
        super().setUp()
        self.store.delete_everything()
        self.aid = demo_data.load()
        self.f = ask.facts(self.aid)
        self.assertTrue(self.f and self.f['lines'])

    def test_every_statement_and_every_sentence_of_it_is_accepted(self):
        for key, text in self.f['lines']:
            with self.subTest(key=key):
                self.assertTrue(ask.grounded(text, self.f), text)
                for sentence in re.split(r'(?<=[.!?])\s+', text):
                    self.assertTrue(ask.grounded(sentence, self.f), sentence)

    def test_every_figure_of_every_statement_refused_when_it_is_changed(self):
        known = set()
        for _k, text in self.f['lines']:
            for n in ask._numbers(text):
                known.update({n, float(round(n))})
        changed = 0
        for key, text in self.f['lines']:
            for m in ask.NUMBER.finditer(text):
                value = float(m.group().replace(',', '.'))
                for wrong in (value + 7, value * 3 + 11, 987654):
                    if wrong in known or float(round(wrong)) in known:
                        continue                                   # it happens to be another true figure
                    mutated = text[:m.start()] + str(wrong).rstrip('0').rstrip('.') + text[m.end():]
                    with self.subTest(key=key, was=m.group(), now=wrong):
                        self.assertFalse(ask.grounded(mutated, self.f), mutated)
                    changed += 1
        self.assertGreater(changed, 10)

    def test_a_quotation_is_always_refused_in_every_style_of_quotation_mark(self):
        for q in QUOTES:
            for words in ('you are all useless', 'this group is a joke', 'nobody cares anyway'):
                with self.subTest(q=q, words=words):
                    self.assertFalse(ask.grounded(f'One person wrote {q.format(words)} in the chat.', self.f))

    def test_an_alias_the_statements_do_not_name_is_refused(self):
        self.assertFalse(ask.grounded('P3 is the one to talk to.', self.f))
        self.assertTrue(ask.grounded('P3 is the one to talk to.', self.f, 'who is P3?'))           # the person named it

    def test_a_made_up_sum_or_percentage_is_refused(self):
        figures = sorted(ask._numbers(' '.join(t for _k, t in self.f['lines'])))
        total = sum(figures[:3]) + 0.37
        self.assertFalse(ask.grounded(f'Together that is {total:g}.', self.f))
        self.assertFalse(ask.grounded('That is 100% sure and 0.001% wrong.', self.f))


if __name__ == '__main__':
    unittest.main()
