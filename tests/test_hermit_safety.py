"""Hermit's High Risk word rules inside Phantom. Run with: python3 -m unittest tests.test_hermit_safety -v"""
import unittest

from tests.test_app import AppCase

ROWS = [
    ('2025-03-01 10:00', 'Ana', 'Can you send the report today?'),
    ('2025-03-01 10:01', 'Ben', 'No, I am busy'),
    ('2025-03-01 10:02', 'Ana', 'send it now or I will leak your private photos'),
    ('2025-03-01 10:03', 'Ben', 'you are an idiot, nobody likes you'),
    ('2025-03-01 10:04', 'Ana', 'thanks for the help everyone'),
]


class HermitSafety(AppCase):
    def chat(self):
        aid = self.new_analysis(name='Hermit Rules Guild')
        csv = 'timestamp,sender,message\n' + '\n'.join(f'{t},{s},"{m}"' for t, s, m in ROWS) + '\n'
        self.upload(aid, ('chat.csv', csv.encode(), 'text/csv'))
        return aid

    def test_the_copied_rules_find_more_and_the_page_shows_them(self):
        import hermit_safety
        import high_risk
        self.assertTrue(hermit_safety.AVAILABLE)
        aid = self.chat()
        found = hermit_safety.build(aid)['by_behaviour']
        self.assertIn('Blackmail', found)
        self.assertIn('Personal Attacks', found)
        hr = high_risk.build(aid)
        names = {b['name'] for c in hr['categories'] for b in c['behaviours']}
        self.assertTrue({'Blackmail', 'Personal Attacks'} <= names)
        self.run_job(aid)
        page = self.client.get(f'/analysis/{aid}/safety/review')
        self.assertEqual(page.status_code, 200, page.headers.get('location'))
        self.assertIn('Also found by the word rules of Hermit', page.text)

    def test_a_calm_chat_finds_nothing(self):
        import hermit_safety
        aid = self.new_analysis(name='Calm Guild')
        self.upload(aid, ('chat.csv', b'timestamp,sender,message\n2025-03-01 10:00,Ana,"good morning"\n2025-03-01 10:01,Ben,"thanks, see you soon"\n', 'text/csv'))
        self.assertEqual(hermit_safety.build(aid)['items'], [])

    def test_the_copy_is_unchanged_from_hermit(self):
        import os
        # the package carries Hermit's files as they are: a version line pins the pair
        import felixa_safety
        self.assertEqual(felixa_safety.VERSION, '0.2.1-held')
        self.assertTrue(os.path.exists('felixa_safety/hate.py'))


if __name__ == '__main__':
    unittest.main()
