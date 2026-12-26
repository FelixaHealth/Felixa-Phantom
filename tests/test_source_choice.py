"""The New analysis page is for a new check: it has no list to pick old sources from, and a check reads every source that is loaded. Run with:

    python3 -m unittest tests.test_source_choice -v
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from test_app import AppCase  # noqa: E402


class SourceChoice(AppCase):
    def setUp(self):
        super().setUp()
        self.store.delete_everything()
        self.aid = self.store.create_analysis()
        self.store.update_analysis(self.aid, status='ready')
        for name, n in (('monday.txt', 5), ('today', 2)):
            self.store.add_upload(self.aid, name, [{'text': f'{name} line {i}', 'source': name} for i in range(n)], name * 8)
        self.keys = {e['source_label']: json.dumps([e['source_label'], e['source_type']]) for e in self.store.evidence_by_source(self.aid)}

    def run_check(self, **more):
        data = {'vibe_sensitivity': 'medium', 'volume': 'all', 'period': 'all', 'engine': 'rules:words', 'engine_list': '1', **more}
        return self.client.post(f'/analysis/{self.aid}/analytics', data=data, follow_redirects=False)

    def read(self):
        return sorted({u['source_label'] for u in self.store.units_for(self.aid, in_period=True)})

    def leave_one_out(self):
        """What an earlier version saved when a source was left unticked."""
        self.store.update_analysis(self.aid, skip_sources=json.dumps([json.loads(self.keys['monday.txt'])]))

    def test_the_page_has_no_list_to_tick(self):
        page = self.client.get(f'/analysis/{self.aid}/analytics').text
        self.assertNotIn('name="use_source"', page)
        self.assertNotIn('Analyze these', page)
        self.assertIn('7 messages from 2 sources<', page)

    def test_a_source_left_out_before_is_counted_and_read_again(self):
        self.leave_one_out()
        self.assertIn('7 messages from 2 sources<', self.client.get(f'/analysis/{self.aid}/analytics').text)
        self.run_check()
        self.assertEqual(self.read(), ['monday.txt', 'today'])
        self.assertEqual(self.store.get_analysis(self.aid)['skip_sources'], '')

    def test_the_typed_number_may_reach_everything_loaded(self):
        self.leave_one_out()
        self.run_check(volume_custom='7')
        self.assertEqual(self.store.get_analysis(self.aid)['check_volume'], 7)

    def test_removing_a_source_forgets_that_it_was_left_out(self):
        self.leave_one_out()
        self.store.remove_source(self.aid, 'monday.txt', json.loads(self.keys['monday.txt'])[1])
        self.assertEqual(self.store.get_analysis(self.aid)['skip_sources'], '')


if __name__ == '__main__':
    unittest.main()
