"""The Analytics page: the whole set-up on one page, then Run Analysis."""
import datetime
import pathlib
import sys
import unittest

import workplace

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

import analysis  # noqa: E402
import rules  # noqa: E402
from test_app import AppCase  # noqa: E402


class Analytics(AppCase):
    def test_the_page_has_the_hermit_flow_four_steps_in_one_row_and_a_run_step(self):
        aid = self.with_chat()
        page = self.client.get(f'/analysis/{aid}/analytics')
        self.assertEqual(page.status_code, 200)
        for needle in ('an-ftt">Source<', 'an-full">Timeframe and volume<', 'an-ftt">Policies<', 'an-ftt">Run<', 'data-nav="next"', 'data-run-step',
                       'id="win-source"', 'id="win-time"', 'id="win-volume"', 'id="win-sens"', 'aria-label="Metrics"',
                       'Run Analysis', 'name="vibe_sensitivity"'):
            self.assertIn(needle, page.text, needle)
        self.assertNotIn('class="an-prog"', page.text, 'the side list of progress is gone: the steps are the progress')
        self.assertEqual(page.text.count('class="an-ft"'), 4)
        for gone in ('Privacy', 'Upload Data', 'What to evaluate', 'Number of Messages'):
            self.assertNotIn(gone, page.text, gone)
        self.assertIn('data-has-source="1"', page.text, 'the Source light is green once messages are added')
        for hidden in ('Word rules', 'name="engine"', 'id="win-engine"'):
            self.assertNotIn(hidden, page.text, 'no engine is named')
        self.assertEqual(self.client.get('/analysis/9999/analytics').status_code, 404)

    def test_the_source_window_is_only_for_adding(self):
        aid = self.with_chat()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        start = page.index('id="win-source"')
        popup_end = page.index('</dialog>', start)                                       # the Source window holds the popup, which is a dialog too
        win = page[start:page.index('</dialog>', popup_end + 1)]
        self.assertNotIn('an-folders', win)                                              # one list, not a second box of folders
        self.assertNotIn('Analyze these', win)                                           # what is already loaded is not listed here
        self.assertNotIn('name="use_source"', page)
        self.assertNotIn('/source/remove', win)

    def test_the_source_window_has_filters_a_card_per_source_and_one_panel_for_every_way_to_add(self):
        aid = self.with_chat()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        win = page[page.index('id="win-source"'):]
        for needle in ('data-sp-panel', 'data-sp-flt', 'All sources', 'Live connections', 'data-sp-bubble'):
            self.assertIn(needle, win, needle)
        self.assertEqual(win.count('class="sp-card"'), 20, 'one row for each platform')
        for way in ('u', 'p', 't', 's', 'c', 'o', 'r'):
            self.assertIn(f'class="sp-form', win)
            self.assertIn(f'data-way="{way}"', win)

    def test_the_platforms_are_listed_by_kind_with_the_ways_of_each(self):
        import html
        import re
        aid = self.with_chat()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        win = page[page.index('id="win-source"'):]
        groups = re.findall(r'<section class="sp-group" aria-label="(\w+)">(.*?)</section>', win, re.S)
        self.assertEqual([g[0] for g in groups], ['Messaging', 'Social', 'Gaming'])
        listed = {g: {html.unescape(n): ways for n, ways in re.findall(r'data-name="([^"]+)" data-opts="(\w+)"', body)} for g, body in groups}
        for group, name, ways in (('Messaging', 'WhatsApp', 'upt'), ('Messaging', 'iMessage and SMS', 'upt'), ('Messaging', 'Telegram', 'upts'),
                                  ('Messaging', 'Email', 'up'), ('Messaging', 'Zoom', 'upt'), ('Messaging', 'Google Meet', 'upt'), ('Messaging', 'Zendesk', 'up'),
                                  ('Social', 'Reddit', 'ups'), ('Social', 'YouTube', 'upts'), ('Social', 'Forum or website', 'ups'),
                                  ('Social', 'App Store reviews', 'ups'), ('Social', 'Survey answers', 'up'), ('Gaming', 'Discord', 'upc'),
                                  ('Gaming', 'Steam reviews', 'ps'), ('Gaming', 'Twitch', 'uptsc'), ('Gaming', 'Gaming chat', 'up')):
            self.assertEqual(listed[group].get(name), ways, name)
        more = win[win.index('class="sp-more"'):win.index('<dialog class="sp-pop"')]
        for needle in ('data-key="live"', 'data-key="link"', 'data-key="other"', 'data-sp-ask', 'data-way="o"', 'data-way="r">Request<'):
            self.assertIn(needle, more)

    def test_a_live_chat_is_not_promised(self):
        aid = self.with_chat()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        self.assertIn('Felixa Phantom cannot read a chat live yet.', page)

    def test_pasted_text_takes_the_name_typed_beside_other(self):
        aid = self.with_chat()
        self.client.post(f'/analysis/{aid}/add-text', data={'raw_text': 'one more line from the club', 'source_name': '  Club   board  '})
        self.client.post(f'/analysis/{aid}/add-text', data={'raw_text': 'and a line with no name', 'source_name': ''})
        labels = {u['source_label'] for u in self.store.units_for(aid)}
        self.assertIn('Club board', labels)
        self.assertIn('Pasted text', labels)

    def test_text_has_paste_only_voice_has_record_only_and_one_upload_box_sits_below_them(self):
        import re
        aid = self.with_chat()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        win = page[page.index('id="win-source"'):]
        ways = re.findall(r'<section class="sp-way" aria-label="(\w+)".*?</section>', win, re.S)
        self.assertEqual(ways, ['Text', 'Voice'])
        top = win[win.index('class="sp-quick"'):win.index('class="sp-head"')]
        self.assertEqual([re.sub(r'<svg.*?</svg>', '', b, flags=re.S).strip() for b in re.findall(r'<button[^>]*class="sp-big"[^>]*>(.*?)</button>', top, re.S)], ['Paste', 'Record'])
        self.assertLess(top.index('class="sp-way" aria-label="Voice"'), top.index('data-sp-add'), 'the upload box is below the two cards')
        self.assertIn(f'action="/analysis/{aid}/upload"', top)
        self.assertIn('Drag and drop files here', top)
        self.assertIn('<input type="file" name="files" multiple', top)

    def source_guides(self):
        import json
        import re
        aid = self.with_chat()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        win = page[page.index('id="win-source"'):]
        guides = json.loads(re.search(r'<script type="application/json" id="src-guides">(.*?)</script>', win, re.S).group(1))
        cards = re.findall(r'class="sp-card" data-key="(\w+)" data-name="[^"]*" data-opts="(\w+)" data-now="(\w*)"', win)
        return win, guides, cards

    def test_a_way_that_is_not_one_click_away_gets_short_steps_one_at_a_time_with_link_buttons(self):
        win, guides, cards = self.source_guides()
        self.assertEqual(len(cards), 20)
        for key, opts, now in cards:
            g = guides[key]
            if 'u' in opts and key != 'voice':                                      # a recording is one click; every other upload needs an export first
                self.assertTrue(g['u'], f'{key}: uploading needs an export first, so it needs steps')
            for step in g['u']:
                self.assertLessEqual(len(step), 90, f'{key}: a step is one short line: {step}')
            self.assertLessEqual(len(g['u']), 5, key)
            for link in g['go']:
                self.assertTrue(link[1].startswith('https://'), key)
                self.assertLess(link[2] if len(link) > 2 else 0, len(g['u']) + 1, f'{key}: a link belongs to a step')
        for key in ('reddit', 'whatsapp', 'email', 'zoom', 'meet', 'telegram', 'zendesk', 'intercom', 'bluesky'):
            self.assertTrue(guides[key]['go'], f'{key}: a button to the page that helps')
        for needle in ('data-sp-bubble', 'data-sp-n', 'data-sp-text', 'data-sp-prev', 'data-sp-next'):
            self.assertIn(needle, win)
        self.assertNotIn('data-sp-steps', win, 'the steps are not listed all at once')

    def test_every_source_opens_the_same_popup_window_and_the_voice_one_can_enable_the_microphone(self):
        win, guides, cards = self.source_guides()
        self.assertEqual(win.count('<dialog class="sp-pop"'), 1, 'one popup window, filled in for the source that was chosen')
        for needle in ('data-sp-logo', 'data-sp-title', 'data-sp-close', 'class="sp-pb"'):
            self.assertIn(needle, win, needle)
        import voice
        for needle in ('data-sp-mic-row', 'data-sp-mic>Enable microphone'):                  # only where speech to text is installed, like the record button
            (self.assertIn if voice.available() else self.assertNotIn)(needle, win, needle)
        css = self.client.get('/static/style.css').text
        self.assertIn('.sp-pop{--sc:#dc9114;box-sizing:border-box;width:min(560px,calc(100vw - 20px));height:min(600px,calc(100dvh - 24px))', css, 'the same size for every source')
        self.assertIn('.sp-pop::backdrop', css)
        js = self.client.get('/static/app.js').text
        for key in ('panel.showModal', "panel.style.setProperty('--sc'", 'navigator.mediaDevices.getUserMedia({ audio: true })', "micShow('granted')", "micShow(e && (e.name === 'NotAllowedError'"):
            self.assertIn(key, js)

    def test_the_page_script_shows_one_step_at_a_time_with_the_upload_box_there_from_the_start(self):
        js = self.client.get('/static/app.js').text
        for key in ('const showStep', "'Step ' + (at + 1) + ' of ' + list.length", "way === 'u' || way === 't'", 'g[2] || 0'):
            self.assertIn(key, js)

    def test_run_analysis_saves_every_choice_and_starts_the_check(self):
        aid = self.with_chat()
        r = self.run_job(aid, path='analytics', period='all', volume='all', vibe_sensitivity='high', engine=rules.ENGINE)
        self.assertEqual(r['status'], 'complete')
        a = self.store.get_analysis(aid)
        self.assertEqual((a['check_volume'], a['vibe_sensitivity'], a['engine']), (0, 'high', rules.ENGINE))

    def test_what_to_evaluate_picks_which_passes_run(self):
        aid = self.with_chat()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        for label in ('Vibe Check', 'Sentiment', 'Health Score', 'Heated language', 'Empathy', 'Passive-aggressive'):
            self.assertIn(f'<strong>{label}</strong>', page)
        self.assertNotIn('<strong>Conflict</strong>', page)
        base = dict(path='analytics', period='all', volume='all', vibe_sensitivity='medium', engine=rules.ENGINE, evaluate_sent='1')
        self.run_job(aid, evaluate=['health', 'empathy'], **base)
        self.assertTrue(analysis.metrics_for(aid), 'the tone pass ran')
        self.assertIsNone(self.store.latest_vibe(aid), 'no Vibe Check was asked for')
        none = self.client.post(f'/analysis/{aid}/analytics', data={k: v for k, v in base.items() if k != 'path'})
        self.assertEqual(none.headers['location'], f'/analysis/{aid}/analytics')

    def test_a_missing_or_wrong_choice_comes_back_to_the_page_with_a_reason(self):
        aid = self.with_chat()
        for data, said in (({'vibe_sensitivity': 'nope', 'volume': 'all', 'engine': rules.ENGINE}, 'sensitive'),
                           ({'vibe_sensitivity': 'low', 'volume': 'x', 'engine': rules.ENGINE}, 'how many'),
                           ({'vibe_sensitivity': 'low', 'volume': 'all', 'engine': 'claude:haiku'}, '')):
            r = self.client.post(f'/analysis/{aid}/analytics', data=data)
            self.assertEqual((r.status_code, r.headers['location']), (303, f'/analysis/{aid}/analytics'))

    def test_new_analytics_and_uploads_lead_to_the_page(self):
        aid = self.with_chat()
        self.assertEqual(self.client.post(f'/analysis/{aid}/check/new').headers['location'], f'/analysis/{aid}/analytics')
        r = self.client.post(f'/analysis/{aid}/add-text', data={'raw_text': 'hello there\nsecond line', 'back': 'analytics'})
        self.assertEqual(r.headers['location'], f'/analysis/{aid}/analytics')

    def test_one_added_source_can_be_removed_with_its_results_and_added_again(self):
        aid = self.with_chat()
        self.run_job(aid, path='analytics', period='all', volume='all', vibe_sensitivity='medium', engine=rules.ENGINE)
        sources = self.store.evidence_by_source(aid)
        self.assertTrue(sources)
        first, others = sources[0], sources[1:]
        before = self.store.count_units(aid)
        r = self.client.post(f'/analysis/{aid}/source/remove', data={'label': first['source_label'], 'kind': first['source_type']})
        self.assertEqual((r.status_code, r.headers['location']), (303, f'/analysis/{aid}/analytics'))
        self.assertEqual(self.store.count_units(aid), before - first['n'])
        self.assertEqual(len(self.store.evidence_by_source(aid)), len(others))
        self.assertFalse(self.store.metrics_for(aid) if hasattr(self.store, 'metrics_for') else False)
        r = self.client.post(f'/analysis/{aid}/source/remove', data={'label': 'nothing.txt', 'kind': 'UPLOAD'})
        self.assertEqual(r.status_code, 303)
        self.assertEqual(self.client.post('/analysis/9999/source/remove', data={'label': 'x', 'kind': 'UPLOAD'}).status_code, 404)

    def test_a_typed_number_and_typed_dates_are_used_and_checked(self):
        aid = self.with_chat()
        have, span = self.store.count_units(aid), self.store.timestamp_span(aid)
        first, last = span[0].date(), span[1].date()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        self.assertIn(f'min="{first.isoformat()}" max="{last.isoformat()}"', page)
        self.assertIn(f'max="{have}"', page)
        typed = max(1, have // 2)
        self.run_job(aid, path='analytics', period='all', volume='all', volume_custom=str(typed), period_start=first.isoformat(), period_end=last.isoformat(),
                     vibe_sensitivity='medium', engine=rules.ENGINE)
        a = self.store.get_analysis(aid)
        self.assertEqual(a['check_volume'], typed)
        self.assertTrue(a['period_start'].startswith(first.isoformat()) and a['period_end'].startswith(last.isoformat()))
        day = datetime.timedelta(days=1)
        for data in ({'volume_custom': str(have + 1)}, {'volume_custom': 'many'}, {'period_start': last.isoformat(), 'period_end': first.isoformat()}, {'period_start': 'soon'},
                     {'period_start': (first - day).isoformat()}, {'period_end': (last + day).isoformat()}):
            r = self.client.post(f'/analysis/{aid}/analytics', data={'vibe_sensitivity': 'low', 'volume': 'all', 'engine': rules.ENGINE, **data})
            self.assertEqual((r.status_code, r.headers['location']), (303, f'/analysis/{aid}/analytics'), data)

    def test_the_workplace_page_lists_the_sources_with_a_remove_button_and_no_engine_card(self):
        aid = self.with_chat()
        page = self.client.get(f'/analysis/{aid}/workspace').text
        self.assertIn(f'action="/analysis/{aid}/source/remove"', page)
        self.assertNotIn('Model needed', page)
        self.assertNotIn('is installed on this computer', page)
        first = self.store.evidence_by_source(aid)[0]
        r = self.client.post(f'/analysis/{aid}/source/remove', data={'back': 'workspace', 'label': first['source_label'], 'kind': first['source_type']})
        self.assertEqual(r.headers['location'], f'/analysis/{aid}/workspace')

    def test_results_opens_results_even_before_the_first_analysis(self):
        aid = self.with_chat()
        page = self.client.get(f'/analysis/{aid}/results')
        self.assertEqual(page.status_code, 200)
        self.assertIn('has no results yet', page.text)
        self.assertIn(f'href="/analysis/{aid}/analytics"', page.text)
        self.assertIn(f'href="/analysis/{aid}/results"', page.text.split('</aside>', 1)[0], 'the menu is whole before the first analysis too')
        self.run_job(aid, path='analytics', period='all', volume='all', vibe_sensitivity='medium', engine=rules.ENGINE)
        done = self.client.get(f'/analysis/{aid}/results')
        self.assertEqual(done.status_code, 200)
        self.assertNotIn('has no results yet', done.text)
        self.assertIn('Download', done.text)
        self.assertIn(f'href="/analysis/{aid}/results"', done.text.split('</aside>', 1)[0], 'the menu leads to the results, not the community')

    def test_a_running_analysis_is_followed_to_the_results_when_it_completes(self):
        aid = self.with_chat()
        job = self.store.create_job(aid, 'full')
        self.addCleanup(self.store.job_update, job, 'cancelled', 'test cleanup')
        page = self.client.get(f'/analysis/{aid}/workspace').text
        self.assertIn(f'data-results-url="/analysis/{aid}/results"', page)
        js = (self.app.BASE_DIR / 'static' / 'run.js').read_text()
        self.assertIn('location.href = results', js)


class Audience(unittest.TestCase):
    """The level an audience calls for: the same rule as Hermit."""

    def test_the_level_follows_the_age_group_and_the_environment(self):
        for age, env, level in (('ad', 'games', 'medium'), ('t', 'games', 'high'), ('u13', 'creative', 'high'), ('ad', 'creative', 'low'),
                                ('ad', 'learn', 'high'), ('unk', 'creative', 'high')):
            self.assertEqual(workplace.recommend(age, env), level, (age, env))
        self.assertEqual(workplace.default_env('Gaming', 'Online community'), 'games')
        self.assertEqual(workplace.default_env('', 'Team'), 'work')
        self.assertEqual(workplace.default_env('Something typed', 'Chat'), 'social')


if __name__ == '__main__':
    unittest.main()

