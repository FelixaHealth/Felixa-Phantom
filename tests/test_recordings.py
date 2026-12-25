"""Recordings are kept inside the app: a name, a folder, the sound and the transcript; they reach the analysis, and they go when a person deletes them."""
import datetime
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault('FELIXA_DATA_DIR', tempfile.mkdtemp())

import recordings  # noqa: E402
import store  # noqa: E402
from tests.test_app import AppCase  # noqa: E402

SOUND = b'\x1aE\xdf\xa3' + bytes(range(256)) * 8


class Kept(AppCase):
    def community(self, days_ago=40, n=30):
        aid = self.new_analysis(name='Night Owls')
        first = datetime.datetime.now() - datetime.timedelta(days=days_ago)
        store.add_units(aid, [{'text': f'hello friend number {i}, great day', 'source': 'old.txt', 'timestamp': (first + datetime.timedelta(hours=i)).strftime('%Y-%m-%d %H:%M:%S')} for i in range(n)], 'UPLOAD')
        return aid

    def keep(self, aid, name='Team call', digest='a' * 64, folder='', sound=SOUND, sentences=None):
        sentences = sentences if sentences is not None else [{'text': 'You are useless and I hate this', 'start': 1.0, 'speaker': 1}, {'text': 'Thank you so much, well done', 'start': 65.0, 'speaker': 2}]
        data = {'name': name, 'folder_id': folder, 'sentences': json.dumps(sentences), 'recorded': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'seconds': '70', 'digest': digest}
        return self.client.post(f'/analysis/{aid}/recordings', data=data, files={'audio': ('recording.webm', sound, 'audio/webm')} if sound else None)

    def finish(self, aid):
        for _ in range(200):
            if not store.active_job(aid):
                return
            time.sleep(0.1)
        self.fail('the check did not finish')

    def run_check(self, aid, period='all'):
        self.client.post(f'/analysis/{aid}/analytics', data={'vibe_sensitivity': 'medium', 'volume': 'all', 'period': period, 'engine': 'rules:words'})
        self.finish(aid)

    def rated(self, aid, name):
        with store.db() as c:
            return c.execute('SELECT COUNT(DISTINCT u.id) n FROM unit_ratings r JOIN communication_units u ON u.id=r.unit_id WHERE u.analysis_id=? AND u.source_label=?', (aid, name)).fetchone()['n']

    def test_the_recordings_folder_is_made_once_and_offered_first(self):
        aid = self.community()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        self.assertIn('<option value="recordings">Recordings</option>', page)
        self.keep(aid, folder='recordings')
        answer = self.keep(aid, name='Second call', folder='recordings', digest='b' * 64).json()
        made = [r for r in store.folder_rows(aid) if r['name'] == 'Recordings']
        self.assertEqual(len(made), 1)
        self.assertEqual({r['folder_id'] for r in recordings.listing(aid)}, {made[0]['id']})
        for url in (f'/analysis/{aid}/analytics', answer['url']):
            page = self.client.get(url).text
            self.assertIn(f'<option value="{made[0]["id"]}"', page)
            self.assertNotIn('value="recordings"', page)

    def test_a_saved_recording_has_its_name_folder_sound_and_transcript(self):
        aid = self.community()
        fid = store.add_folder(aid, 'Calls')
        answer = self.keep(aid, folder=str(fid)).json()
        self.assertEqual(answer['name'], 'Team call')
        page = self.client.get(answer['url']).text
        for needle in ('Team call', 'You are useless and I hate this', 'Thank you so much, well done', '01:05', 'Speaker 2', '<audio controls'):
            self.assertIn(needle, page)
        database = self.client.get(f'/database?open={aid}').text
        self.assertIn(f'href="{answer["url"]}"', database)
        self.assertIn('Team call', database)
        self.assertEqual(recordings.listing(aid)[0]['folder_id'], fid)
        self.assertEqual({e['source_label']: e['folder_id'] for e in store.evidence_by_source(aid)}['Team call'], fid)
        sound = self.client.get(answer['url'] + '/audio')
        self.assertEqual((sound.content, sound.headers['content-type']), (SOUND, 'audio/webm'))
        part = self.client.get(answer['url'] + '/audio', headers={'Range': 'bytes=4-9'})
        self.assertEqual((part.status_code, part.content, part.headers['content-range']), (206, SOUND[4:10], f'bytes 4-9/{len(SOUND)}'))
        self.assertEqual(self.client.get(answer['url'] + '/audio', headers={'Range': 'bytes=999999-'}).status_code, 416)

    def test_two_recordings_never_share_a_name_and_the_same_one_is_kept_once(self):
        aid = self.community()
        first, again = self.keep(aid).json(), self.keep(aid).json()
        self.assertEqual(again['url'], first['url'])
        self.assertEqual(self.keep(aid, digest='b' * 64).json()['name'], 'Team call (2)')
        self.assertEqual(len(recordings.listing(aid)), 2)

    def test_the_analysis_runs_again_with_the_new_recording(self):
        aid = self.community()
        self.run_check(aid)
        answer = self.keep(aid).json()
        self.assertIn('running again', answer['note'])
        self.finish(aid)
        self.assertEqual(self.rated(aid, 'Team call'), 2)

    def test_before_any_check_it_waits_for_run_analysis(self):
        aid = self.community()
        self.assertIn('Press Run Analysis', self.keep(aid).json()['note'])
        self.assertFalse(store.active_job(aid))
        self.run_check(aid)
        self.assertEqual(self.rated(aid, 'Team call'), 2)

    def test_a_last_30_days_time_frame_moves_with_the_new_recording(self):
        aid = self.community()
        self.run_check(aid, period='30d')
        self.keep(aid)
        self.finish(aid)
        self.assertEqual(self.rated(aid, 'Team call'), 2)
        a = store.get_analysis(aid)
        start, end = (datetime.datetime.strptime(a[k], '%Y-%m-%dT%H:%M') for k in ('period_start', 'period_end'))
        self.assertEqual(end - start, datetime.timedelta(days=30))

    def test_dates_a_person_typed_stay_and_the_app_says_the_recording_is_outside(self):
        aid = self.community()
        store.update_analysis(aid, period_start='2020-01-01', period_end='2020-02-01')
        self.assertIn('outside the time frame', self.keep(aid).json()['note'])
        self.assertEqual(store.get_analysis(aid)['period_end'], '2020-02-01')

    def test_renaming_takes_the_messages_along(self):
        aid = self.community()
        url = self.keep(aid).json()['url']
        self.client.post(url + '/edit', data={'name': 'Monday stand-up', 'folder_id': ''})
        self.assertEqual(recordings.listing(aid)[0]['name'], 'Monday stand-up')
        self.assertEqual(recordings.in_analysis(aid, 'Monday stand-up'), 2)

    def test_new_analytics_keeps_the_recording_and_it_can_be_added_again(self):
        aid = self.community()
        url = self.keep(aid).json()['url']
        self.client.post(f'/analysis/{aid}/check/new')
        self.assertEqual(store.count_units(aid), 0)
        self.assertIn('Add to the analysis', self.client.get(url).text)
        self.client.post(url + '/include')
        self.assertEqual(recordings.in_analysis(aid, 'Team call'), 2)

    def test_deleting_removes_the_sound_the_text_and_the_messages(self):
        aid = self.community()
        url = self.keep(aid).json()['url']
        self.client.post(url + '/delete')
        self.assertEqual(recordings.listing(aid), [])
        self.assertEqual(recordings.in_analysis(aid, 'Team call'), 0)
        self.assertEqual(self.client.get(url + '/audio').status_code, 404)

    def test_delete_evidence_and_delete_community_leave_no_recording(self):
        for action in ('clear-units', 'delete'):
            aid = self.community()
            self.keep(aid)
            self.client.post(f'/analysis/{aid}/{action}')
            with store.db() as c:
                self.assertEqual(c.execute('SELECT COUNT(*) n FROM recordings WHERE analysis_id=?', (aid,)).fetchone()['n'], 0, action)

    def test_without_room_the_text_is_kept_and_the_app_says_so(self):
        aid = self.community()
        with mock.patch.object(recordings, 'MAX_AUDIO_BYTES', 10):
            answer = self.keep(aid).json()
        self.assertIn('not the sound', answer['note'])
        self.assertIn('was not kept', self.client.get(answer['url']).text)

    def test_names_in_the_transcript_are_masked_like_every_message(self):
        aid = self.community()
        url = self.keep(aid, sentences=[{'text': 'Write to me at someone@example.com', 'start': 0, 'speaker': 1}]).json()['url']
        self.assertNotIn('someone@example.com', self.client.get(url).text)

    def test_the_workspace_file_of_the_device_vault_carries_the_recordings_table(self):
        import vault
        self.assertIn(('table', 'recordings'), vault._own_schema())

    def test_the_recording_window_saves_in_the_app_not_on_the_computer(self):
        js = (Path(__file__).resolve().parent.parent / 'static' / 'recorder.js').read_text()
        for gone in ('showDirectoryPicker', 'a.download', 'Downloads folder'):
            self.assertNotIn(gone, js)
        aid = self.community()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        for needle in ('data-rec-name', 'data-rec-folder', f'data-save="/analysis/{aid}/recordings"'):
            self.assertIn(needle, page)

    def test_continue_goes_on_to_the_next_step_of_the_analysis(self):
        aid = self.community()
        self.assertEqual(self.keep(aid).json()['next'], f'/analysis/{aid}/analytics?step=2')
        app_js = (Path(__file__).resolve().parent.parent / 'static' / 'app.js').read_text()
        self.assertIn("searchParams.get('step')", app_js)
        self.assertIn("go(asked === '2' && board.dataset.hasSource === '1' ? 1 : 0)", app_js)

    def test_a_finished_recording_does_not_offer_a_file_instead(self):
        aid = self.community()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        self.assertIn('data-rec-pick data-on="blocked"', page)


if __name__ == '__main__':
    unittest.main()
