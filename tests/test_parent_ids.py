"""Parent IDs: one anonymous ID per person across environments and uploads, a record only when a person confirms a match, and never a name."""
import datetime
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import envsetup  # noqa: E402
import maintenance  # noqa: E402
import parentid  # noqa: E402
import rules  # noqa: E402
from test_app import AppCase  # noqa: E402

def chat(day, one, two, three):
    lines = [(one, 'I will kill you after the match'), (two, 'thanks for nothing'), (three, 'you are such an idiot lol'), (one, 'this is total bullshit'),
             (two, 'hello there everyone'), (three, 'great game thanks all'), (one, 'see you tomorrow')]
    return ('date,user,message\n' + ''.join(f'2026-03-0{day} 10:0{i},{who},{text}\n' for i, (who, text) in enumerate(lines))).encode('utf-8')


FIRST = chat(1, 'Zofia Kowalska', 'Brandon', 'Cecylia')
LATER = chat(5, 'ZOFIA KOWALSKA', 'Cecylia', 'Brandon')


class ParentIds(AppCase):
    def make(self, chat):
        aid = self.new_analysis()
        self.upload(aid, ('chat.csv', chat, 'text/csv'))
        self.store.update_analysis(aid, engine=rules.ENGINE, env_type=None, age_group=None, vibe_sensitivity='medium')
        self.client.post(f'/analysis/{aid}/policies', data={'do': 'add', 'id': 'CALM', 'categories': ['threats'], 'enabled': '1'})
        self.assertEqual(self.run_job(aid)['status'], 'complete')
        return aid

    def ids(self, aid):
        by = self.store.people(aid)
        return {u['text']: by.get(u['id'], '') for u in self.store.units_for(aid)}

    def threat(self, aid):
        return next(m for m in envsetup.marks(aid)['items'] if m['code'] == 'CALM' and m['text'].startswith('I will kill'))

    def answer(self, aid, verdict):
        self.client.post(f'/analysis/{aid}/verdict', data={'key': self.threat(aid)['key'], 'verdict': verdict, 'back': 'policies'})

    def test_one_person_one_id_and_no_name_is_kept(self):
        a, b = self.make(FIRST), self.make(LATER)
        first, later = self.ids(a), self.ids(b)
        zofia = first['I will kill you after the match']
        self.assertRegex(zofia, r'^P-[A-Z2-7]{12}$')
        self.assertEqual(zofia, later['I will kill you after the match'])                    # another environment, other capitals
        self.assertNotEqual(zofia, first['thanks for nothing'])
        self.assertEqual(first['thanks for nothing'], first['hello there everyone'])
        self.assertEqual(first['thanks for nothing'], later['you are such an idiot lol'])     # Brandon, under another alias
        self.assertNotIn('person', self.store.units_for(a)[0])                         # engines, shares and exports never see it
        with self.store.db() as c:
            dump = '\n'.join(c.iterdump()).lower()
        self.assertNotIn('zofia', dump)
        self.assertNotIn('brandon', dump)

    def test_an_unnamed_writer_gets_an_id_for_one_chat_only(self):
        a = self.make(chat(1, 'You', 'Person A', 'Speaker 1'))
        b = self.make(chat(5, 'You', 'Person A', 'Speaker 1'))                         # the same labels in another chat
        first, later = self.ids(a), self.ids(b)
        one = first['I will kill you after the match']
        self.assertRegex(one, r'^T-[A-Z2-7]{12}$')
        self.assertEqual(one, first['this is total bullshit'])                         # held together inside the chat
        self.assertNotEqual(one, first['thanks for nothing'])
        self.assertNotEqual(one, later['I will kill you after the match'])             # never linked across chats
        self.assertEqual(parentid.maker([{'text': 'hi'}])('Deleted User'), '')         # may cover several people
        self.answer(a, 'confirmed')
        self.assertIn(f'{one} · 1 chat', self.client.get(f'/analysis/{a}/policies').text)
        self.store.delete_everything()                                                # its record does not stay for the other tests

    def test_a_placeholder_is_not_a_person(self):
        make = parentid.maker()
        for label in ('P1', 'Speaker 2', 'Person A', 'P B', 'zzspk0001', 'You', 'me', 'Unknown', '', '  '):
            self.assertEqual(make(label), '', label)
        self.assertEqual(make('Ｚofia'), make('@zofia'))

    def test_a_record_only_when_confirmed_and_it_counts_across_environments(self):
        a, b = self.make(FIRST), self.make(LATER)
        self.assertEqual(self.store.offence_people(), [])                              # a candidate alone keeps nothing
        self.answer(a, 'confirmed')
        self.answer(a, 'confirmed')                                                    # pressed twice: still one
        [person] = self.store.offence_people()
        self.assertEqual((person['n'], person['codes']), (1, ['CALM']))
        self.assertEqual(self.threat(b)['seen'], 1)                                    # the moderator sees it in the other environment before answering
        self.answer(b, 'confirmed')
        self.assertEqual(self.store.offence_people()[0]['n'], 2)
        page = self.client.get(f'/analysis/{a}/policies').text
        self.assertIn(person['person'], page)
        self.assertNotIn(person['person'], self.client.get(f'/analysis/{a}/report').text)
        self.answer(b, 'dismissed')
        self.assertEqual(self.store.offence_people()[0]['n'], 1)
        self.answer(a, '')
        self.assertEqual(self.store.offence_people(), [])

    def test_the_record_outlives_the_messages_but_not_the_environment_the_person_or_180_days(self):
        a = self.make(FIRST)
        self.answer(a, 'confirmed')
        self.store.clear_evidence(a)
        [person] = self.store.offence_people()
        now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        maintenance.expire(now + datetime.timedelta(days=179))
        self.assertEqual(len(self.store.offence_people()), 1)
        maintenance.expire(now + datetime.timedelta(days=181))
        self.assertEqual(self.store.offence_people(), [])
        b = self.make(FIRST)
        self.answer(b, 'confirmed')
        self.client.post(f'/analysis/{b}/policies', data={'do': 'forget', 'id': person['person']})
        self.assertEqual(self.store.offence_people(), [])
        self.answer(b, 'confirmed')
        self.assertTrue(self.store.delete_analysis(b))
        self.assertEqual(self.store.offence_people(), [])


if __name__ == '__main__':
    unittest.main()
