"""Every setting of an environment changes a check as its "i" says: Word rules end to end, and what an AI engine is told (a stand-in captures it; no real model is called)."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import envsetup  # noqa: E402
import rules  # noqa: E402
import runsettings  # noqa: E402
import taunts  # noqa: E402
from test_app import AppCase  # noqa: E402

CHAT = (b'date,user,message\n'
        b'2026-03-01 10:00,a,I will kill you after the match\n'
        b'2026-03-01 10:01,b,thanks for nothing\n'
        b'2026-03-01 10:02,c,you are such an idiot lol\n'
        b'2026-03-01 10:03,a,this is total bullshit\n'
        b'2026-03-01 10:04,b,hello there everyone\n'
        b'2026-03-01 10:05,c,great game thanks all\n'
        b'2026-03-01 10:06,a,see you tomorrow\n')


class Settings(AppCase):
    def make(self):
        aid = self.new_analysis()
        self.upload(aid, ('chat.csv', CHAT, 'text/csv'))
        self.store.update_analysis(aid, engine=rules.ENGINE, env_type=None, age_group=None, vibe_sensitivity='medium')
        return aid

    def check(self, aid):
        job = self.run_job(aid)
        self.assertEqual(job['status'], 'complete', job)
        return {(f['message'], f['type']) for f in self.store.latest_vibe(aid)['flagged']}

    def step(self, aid, n, **data):
        self.client.post(f'/analysis/{aid}/setup/{n}', data={'go': 'next', **data})

    def marked(self, aid):
        return {(m['code'], m['text']) for m in envsetup.marks(aid)['items'] if m['state'] != 'dismissed'}

    def test_policies_are_matched_by_a_check_and_answered_by_a_person(self):
        aid = self.make()
        self.client.post(f'/analysis/{aid}/policies', data={'do': 'add', 'id': 'CALM', 'categories': ['provocation', 'threats'], 'enabled': '1'})
        self.check(aid)
        self.assertIn(('CALM', 'thanks for nothing'), self.marked(aid))
        self.assertIn(('CALM', 'I will kill you after the match'), self.marked(aid))
        page = self.client.get(f'/analysis/{aid}/results').text
        self.assertIn('Breaks policy', page)
        self.assertIn('Settings used', page)
        before = envsetup.marks(aid)['count']
        key = next(m['key'] for m in envsetup.marks(aid)['items'] if m['text'] == 'thanks for nothing')
        self.client.post(f'/analysis/{aid}/verdict', data={'key': key, 'verdict': 'dismissed', 'back': 'results'})
        self.assertEqual(envsetup.marks(aid)['count'], before - 1)
        self.client.post(f'/analysis/{aid}/verdict', data={'key': key, 'verdict': 'confirmed', 'back': 'policies'})
        self.assertEqual((envsetup.marks(aid)['count'], envsetup.marks(aid)['confirmed']), (before, 1))
        self.assertIn('thanks for nothing', self.client.get(f'/analysis/{aid}/policies').text)
        # a policy changed after the check counts from the next one
        self.client.post(f'/analysis/{aid}/policies', data={'do': 'add', 'id': 'LATER', 'categories': ['provocation'], 'enabled': '1'})
        self.assertNotIn('LATER', {c for c, _t in self.marked(aid)})
        self.assertIn('Run again', self.client.get(f'/analysis/{aid}/policies').text)
        self.assertIn('Changed since: run again', self.client.get(f'/analysis/{aid}/results').text)
        self.check(aid)
        self.assertIn(('LATER', 'thanks for nothing'), self.marked(aid))
        for path in ('report', 'report.pdf', 'export'):
            self.assertEqual(self.client.get(f'/analysis/{aid}/{path}').status_code, 200, path)
        self.assertIn('Breaks policy (candidates)', [r[0] for r in self.export_rows(aid) if r])

    def test_a_check_that_kept_no_record_still_opens(self):
        aid = self.make()
        self.check(aid)
        self.store.update_analysis(aid, run_json=None)
        for path in ('results', 'report', 'policies', 'report.pdf', 'export'):
            self.assertEqual(self.client.get(f'/analysis/{aid}/{path}').status_code, 200, path)
        self.assertIn('Policy matches', self.client.get(f'/analysis/{aid}/results').text)

    def test_written_rules_count_once_confirmed(self):
        aid = self.make()
        swear, insult = ('this is total bullshit', 'profanity'), ('you are such an idiot lol', 'insult')
        self.step(aid, 5, rule=['Swearing', 'Insults and trash talk'], stance_0='Allowed', stance_1='Allowed')
        self.assertLessEqual({swear, insult}, self.check(aid))                     # a draft changes nothing
        self.client.post(f'/analysis/{aid}/setup/5', data={'go': 'confirm', 'rule': ['Swearing', 'Insults and trash talk'], 'stance_0': 'Allowed', 'stance_1': 'Allowed'})
        flagged = self.check(aid)
        self.assertFalse({swear, insult} & flagged)
        self.assertIn(('I will kill you after the match', 'threat'), flagged)
        ratings = {u['id']: u['ratings'] for u in self.store.rated_units(aid)}
        by_text = {u['text']: ratings[u['id']] for u in self.store.units_for(aid)}
        self.assertEqual((by_text['this is total bullshit']['Rude'], by_text['you are such an idiot lol']['Disrespectful']), (0, 0))

    def test_frame_and_age_change_what_a_laugh_excuses(self):
        aid = self.make()
        insult = ('you are such an idiot lol', 'insult')
        self.assertIn(insult, self.check(aid))
        self.step(aid, 4, frame=['games'])
        self.assertNotIn(insult, self.check(aid))
        self.step(aid, 3, age_group='u13')
        self.assertIn(insult, self.check(aid))
        self.assertEqual(self.store.latest_vibe(aid)['sensitivity'], 'high')       # the age moved the level too
        self.assertTrue(taunts.is_taunt('lol thanks for nothing', 'strict'))
        self.assertFalse(taunts.is_taunt('lol thanks for nothing', 'relaxed'))

    def test_languages_say_what_word_rules_cannot_read(self):
        aid = self.make()
        before = self.check(aid)
        self.step(aid, 6, language=['German'])
        self.assertEqual(self.check(aid), before)                                  # no German word list exists: nothing is claimed
        page = self.client.get(f'/analysis/{aid}/results').text
        self.assertIn('German (not used in this check)', page)
        self.assertIn('Word lists are English only', page)

    def test_an_ai_engine_is_told_the_settings_with_names_replaced(self):
        aid = self.make()
        self.step(aid, 3, age_group='t')
        self.step(aid, 4, frame=['games'], kind=['games:Esports'])
        self.step(aid, 6, language=['German', 'English'])
        self.client.post(f'/analysis/{aid}/setup/5', data={'go': 'confirm', 'rule': ['Spoilers'], 'stance_0': 'Not allowed'})
        self.client.post(f'/analysis/{aid}/setup/8', data={'go': 'add', 'new_label': 'Platform', 'new_value': 'Run by Zed, mail zed@example.com'})
        self.store.update_analysis(aid, user_name='Zed', engine=None)
        seen = []
        import pipeline

        def stand_in(a):
            def call(instructions, text, **kw):
                seen.append(instructions)
                return rules.rules_call(instructions, text, **kw)
            return call
        with mock.patch.object(pipeline, 'engine_call', stand_in):
            self.check(aid)
        kinds = [x for x in seen if x.startswith(('You are the FELIXA observable', 'You are the FELIXA Vibe'))]
        self.assertGreaterEqual(len(kinds), 2)
        for told in kinds:
            for needle in ('Age group: 13 to 17', 'Kind of place: Games and play', 'Esports', 'English, German', 'Spoilers: Not allowed', 'Platform: Run by P'):
                self.assertIn(needle, told)
            self.assertNotIn('Zed', told)
            self.assertNotIn('zed@example.com', told)

    def test_a_plain_environment_tells_an_engine_nothing_more(self):
        aid = self.make()
        self.assertEqual(runsettings.context_block(aid, runsettings.take(self.store.get_analysis(aid))), '')


if __name__ == '__main__':
    unittest.main()
