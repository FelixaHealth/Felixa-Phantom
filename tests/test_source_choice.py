"""Tick boxes on the New analysis page: a check reads only the ticked sources. Run with:

    python3 -m unittest tests.test_source_choice -v
"""
import json
import pathlib
import re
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

    def run_with(self, ticked, **more):
        data = {'vibe_sensitivity': 'medium', 'volume': 'all', 'period': 'all', 'engine': 'rules:words', 'engine_list': '1',
                'source_list': '1', 'use_source': [self.keys[n] for n in ticked], **more}
        return self.client.post(f'/analysis/{self.aid}/analytics', data=data, follow_redirects=False)

    def read(self):
        return sorted({u['source_label'] for u in self.store.units_for(self.aid, in_period=True)})

    def test_with_every_box_ticked_a_check_reads_what_it_read_before(self):
        before = self.store.units_for(self.aid, in_period=True)
        self.run_with(['monday.txt', 'today'])
        self.assertEqual(self.store.units_for(self.aid, in_period=True), before)
        self.assertEqual(self.store.get_analysis(self.aid)['skip_sources'], '')

    def test_an_unticked_source_is_kept_but_not_read(self):
        self.run_with(['today'])
        self.assertEqual(self.read(), ['today'])
        self.assertEqual(self.store.count_chosen(self.aid), 2)
        self.assertEqual(self.store.count_units(self.aid), 7)              # nothing is deleted

    def test_the_page_shows_what_will_be_read(self):
        self.store.update_analysis(self.aid, skip_sources=json.dumps([json.loads(self.keys['monday.txt'])]))
        page = self.client.get(f'/analysis/{self.aid}/analytics').text
        self.assertIn('2 messages from 1 source<', page)
        self.assertEqual(len(re.findall(r'name="use_source"[^>]* checked>', page)), 1)

    def test_the_typed_number_cannot_pass_what_the_ticked_sources_hold(self):
        self.run_with(['today'], volume_custom='7')
        self.assertIsNone(self.store.get_analysis(self.aid)['check_volume'])
        self.assertEqual(self.read(), ['monday.txt', 'today'])

    def test_at_least_one_source_must_be_ticked(self):
        self.run_with([])
        self.assertEqual(self.read(), ['monday.txt', 'today'])

    def test_removing_a_source_forgets_that_it_was_unticked(self):
        self.run_with(['today'])
        self.store.remove_source(self.aid, 'monday.txt', json.loads(self.keys['monday.txt'])[1])
        self.assertEqual(self.store.get_analysis(self.aid)['skip_sources'], '')


if __name__ == '__main__':
    unittest.main()
