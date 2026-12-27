"""The Workplace page lists every workplace with + (add), a pencil (name, icon, colour) and a minus (remove, after asking)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_app import AppCase, flash  # noqa: E402


class WorkplacesList(AppCase):
    def test_the_organization_page_lists_a_tile_for_each_community_and_a_plus(self):
        first = self.new_analysis(name='Night Owls')
        second = self.new_analysis(name='Day Shift')
        page = self.client.get('/organization').text
        self.assertIn('href="/communities/new"', page)
        for aid, name in ((first, 'Night Owls'), (second, 'Day Shift')):
            self.assertIn(f'href="/analysis/{aid}/setup/1"', page)
            self.assertIn(name, page)
        self.assertNotIn('id="workplaces"', self.client.get(f'/analysis/{first}/workspace').text)

    def test_the_community_tab_is_one_row_per_community_that_opens_its_details(self):
        first = self.new_analysis(name='Night Owls')
        self.assertEqual(self.client.get('/communities', follow_redirects=False).status_code, 303)       # the rows moved to the organization page
        page = self.client.get('/organization').text
        self.assertIn(f'href="/analysis/{first}/setup/1"', page)
        self.assertIn('Add environment', page)
        self.assertIn('Upload', page)
        self.assertNotIn('data-share-card', self.client.get(f'/analysis/{first}/results').text)

    def test_the_pencil_opens_the_look_dialog_and_the_minus_removes(self):
        first = self.new_analysis(name='Night Owls')
        second = self.new_analysis(name='Day Shift')
        self.assertIn('look=1', self.client.get('/static/app.js').text)
        r = self.client.post(f'/analysis/{second}/look', data={'name': 'Late Shift', 'icon': 'heart', 'color': self.app.store.COLORS[1]})
        self.assertIn('saved', flash(r))
        names = {w['id']: (w['name'], w['icon'], w['color']) for w in self.app.store.workplace_names()}
        self.assertEqual(names[second], ('Late Shift', 'heart', self.app.store.COLORS[1]))
        self.assertIn('Deleted', flash(self.client.post(f'/analysis/{second}/delete')))
        left = [w['id'] for w in self.app.store.workplace_names()]
        self.assertIn(first, left)
        self.assertNotIn(second, left)


class DatabaseAddsFolders(AppCase):
    def test_a_folder_added_from_the_database_page_comes_back_to_that_community(self):
        aid = self.new_analysis(name='Night Owls')
        r = self.client.post(f'/analysis/{aid}/folders/add', data={'name': 'Support channels'}, follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        self.assertIn(f'/database?open={aid}', r.headers['location'])
        self.assertIn('Support channels', [f['name'] for f in self.app.store.folder_rows(aid)])


class RecordingWindow(AppCase):
    def test_the_source_window_has_icon_buttons_and_a_recording_window_with_one_row_of_icons(self):
        aid = self.new_analysis(name='Night Owls')
        page = self.client.get(f'/analysis/{aid}/analytics').text
        import voice
        self.assertEqual(page.count('class="an-btn an-ibtn'), 1 if voice.available() else 0)      # record audio stays an icon
        self.assertEqual(page.count('class="sp-vdz"'), 1 if voice.available() else 0)              # choosing a recording is a drop box
        self.assertIn('id="rec-win"', page)
        for hook in ('data-rec-stop', 'data-rec-save', 'data-rec-cancel', 'data-rec-clear', 'data-rec-go'):
            self.assertIn(hook, page, hook)
        self.assertIn('/static/recorder.js?v=', page)
        script = self.client.get('/static/recorder.js').text
        self.assertIn('window.PhantomRec', script)
        self.assertIn('window.confirm', script)                               # clearing and closing ask first
        self.assertNotIn('"/', script.replace("'/", '"'))                     # no string literal starting with a slash (the website rewrites those)


class RecordingSteps(AppCase):
    def test_the_window_listens_reads_back_turns_into_text_and_asks_who_is_speaking(self):
        page = self.client.get(f'/analysis/{self.new_analysis(name="Night Owls")}/analytics').text
        for hook in ('data-rec-pause', 'data-rec-retry', 'data-rec-pick', 'data-rec-play', 'data-rec-read', 'data-rec-file', 'Who is speaking?'):
            self.assertIn(hook, page, hook)
        script = self.client.get('/static/recorder.js').text
        for needle in ('NotAllowedError', "'rec-who'", 'Speaker ', 'speaker: l.who'):
            self.assertIn(needle, script, needle)

    def test_the_close_button_keeps_its_tap_area_to_itself(self):
        # actions.css gives .rec-x an invisible tap area placed against the button; without its own position it covers the whole window
        rule = next(line for line in self.client.get('/static/style.css').text.splitlines() if '.rec-x{' in line)
        self.assertIn('position:relative', rule.split('.rec-x{')[1].split('}')[0].split('all:unset')[1])
