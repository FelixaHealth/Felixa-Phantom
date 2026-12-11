"""Names, contact details and message IDs are replaced the moment a message is imported (confidential.py, after Felixa Hermit's approach)."""
import unittest

import confidential


def unit(sender, text, ext=None, reply=None):
    return {'sender': sender, 'text': text, 'external_id': ext, 'reply_to': reply}


class Protect(unittest.TestCase):
    def test_speakers_become_aliases_in_the_order_they_first_write_and_keep_them(self):
        out = confidential.protect([unit('Alice Brown', 'hello'), unit('Bob', 'hi'), unit('alice brown', 'thanks'), unit('Bob', 'bye')])
        self.assertEqual([u['sender'] for u in out], ['P1', 'P2', 'P1', 'P2'])

    def test_a_name_inside_a_sentence_becomes_that_persons_alias(self):
        out = confidential.protect([unit('Alice Brown', 'hello Bob Stone'), unit('Bob Stone', 'hi Alice, thanks')])
        self.assertEqual([u['text'] for u in out], ['hello P2', 'hi P1, thanks'])

    def test_contact_details_and_mentions_are_masked(self):
        text = confidential.protect([unit('Ann', 'mail jo.smith@example.com or call +31 6 12345678, see https://example.org/x, ping @bob_x and <@1234567890123456>')])[0]['text']
        self.assertEqual(text, 'mail [email] or call [phone], see [link], ping [handle] and [handle]')

    def test_message_ids_are_new_and_the_original_ones_are_gone(self):
        out = confidential.protect([unit('Ann', 'a', ext='9f3'), unit('Ben', 'b', ext='9f4')])
        self.assertEqual([u['external_id'] for u in out], ['M1', 'M2'])

    def test_a_reply_points_to_the_alias_of_the_person_it_answers(self):
        out = confidential.protect([unit('Ann', 'first', ext='100'), unit('Ben', 'second', ext='101', reply='100'), unit('Cy', 'third', reply='Ann'), unit('Di', 'fourth', reply='Zed')])
        self.assertEqual([u['reply_to'] for u in out], [None, 'P1', 'P1', None])      # a reply to someone outside the chat becomes unknown

    def test_a_label_in_the_text_is_the_speaker_when_no_sender_is_given(self):
        out = confidential.protect([unit(None, 'Alice Brown: thanks Bob'), unit(None, 'Bob: welcome Alice Brown')])
        self.assertEqual([u['text'] for u in out], ['P1: thanks P2', 'P2: welcome P1'])

    def test_the_input_is_not_changed(self):
        units = [unit('Ann Lee', 'hi Ann Lee', ext='7')]
        confidential.protect(units)
        self.assertEqual(units, [unit('Ann Lee', 'hi Ann Lee', ext='7')])

    def test_running_it_again_on_protected_units_changes_nothing_but_the_numbers_stay_stable(self):
        once = confidential.protect([unit('Ann', 'hi Ben'), unit('Ben', 'hi Ann')])
        twice = confidential.protect(once)
        self.assertEqual([(u['sender'], u['text']) for u in twice], [(u['sender'], u['text']) for u in once])

    def test_a_later_file_in_the_same_check_continues_the_numbers(self):
        first = confidential.protect([unit('Ann', 'a'), unit('Ben', 'b')])
        label, number = confidential.next_numbers([u['sender'] for u in first], [u['external_id'] for u in first])
        self.assertEqual((label, number), (3, 3))
        second = confidential.protect([unit('Cy', 'c')], label, number)
        self.assertEqual((second[0]['sender'], second[0]['external_id']), ('P3', 'M3'))

    def test_ordinary_text_is_left_alone(self):
        for text in ('Note: the patch is out', 'what time is it? 10:30 works', 'Reminder: be kind'):
            self.assertEqual(confidential.protect([unit('Ann', text)])[0]['text'], text)


if __name__ == '__main__':
    unittest.main()
