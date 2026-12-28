"""Organization and communities: the platform list, how a community is made, the organization score and its own-usual reading, the two comparisons, and the pages."""
import datetime
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import communities  # noqa: E402
import organization  # noqa: E402
import platform_icons  # noqa: E402
from test_app import AppCase  # noqa: E402


def check(aid, day, health, n=100, **kw):
    return {'aid': aid, 'workplace': f'C{aid}', 'platform': '', 'kind': '', 'when': datetime.datetime.combine(day, datetime.time(12)), 'n': n, 'members': None,
            'health': health, 'vibe': kw.get('vibe'), 'friendly': None, 'neutral': None, 'unfriendly': None, 'flagged': None, 'conflict': None,
            'empathy': kw.get('empathy'), 'passive': None, 'heated': kw.get('heated'), 'episodes': None}


def three_communities():
    """Three checked communities to compare: five, three and four weeks of checks."""
    import demo_data
    for name, channel, checks in (('Night Owls Community', 'Discord', 5), ('Guild Officers', 'Discord', 3), ('Open Forum', 'Reddit', 4)):
        chats = tuple((f'chat {i}', demo_data.CHATS[i % 3][1]) for i in range(checks))
        demo_data._build(dict(name=name, kind='Online community', area='Gaming', channel=channel, members=10, goals=['Is my community healthy?'],
                              chats=chats, folder='Chats'), demo_data.newest())


class Catalog(unittest.TestCase):
    def test_every_platform_has_a_unique_key_a_group_and_an_icon(self):
        keys = [p['key'] for p in communities.PLATFORMS]
        self.assertEqual(len(keys), len(set(keys)))
        groups = {g for g, _t, _d in communities.ORG_GROUPS}
        for p in communities.PLATFORMS:
            self.assertIn(p['group'], groups, p['key'])
            self.assertRegex(p['color'], r'^#[0-9A-Fa-f]{6}$')
            self.assertIn('<svg', communities.mark(p['key']), p['key'])
            self.assertTrue(p['mark'] == 'brand' and p['key'] in platform_icons.BRANDS or p['mark'] in platform_icons.LUCIDE, p['key'])
        self.assertIn('other', keys)

    def test_the_picker_shows_every_platform_once_in_four_groups(self):
        shown = [p['key'] for _g, _t, _d, items in communities.groups() for p in items]
        self.assertEqual(sorted(shown), sorted(p['key'] for p in communities.PLATFORMS))
        self.assertEqual(len(communities.groups()), 4)

    def test_where_people_talk_gives_the_platform(self):
        self.assertEqual(communities.from_channel('Discord, Reddit'), 'discord')
        self.assertEqual(communities.from_channel('Facebook Messenger'), 'facebook')
        self.assertEqual(communities.from_channel('Microsoft Teams'), 'teams')
        self.assertEqual(communities.from_channel('Something typed'), '')
        self.assertEqual(communities.from_channel(None), '')
        self.assertEqual(communities.get('nope')['key'], 'other')

    def test_a_name_is_escaped_in_the_tile(self):
        self.assertIn('title="Reddit"', communities.tile('reddit'))


class Numbers(unittest.TestCase):
    def test_the_usual_level_needs_enough_earlier_checks(self):
        today = datetime.date(2026, 6, 30)
        rows = [check(1, today - datetime.timedelta(days=7 * i), h) for i, h in zip(range(5, -1, -1), (60, 62, 64, 70, 80, 90))]
        usual, n = organization.usual_level(rows)
        self.assertEqual(n, 5)
        self.assertAlmostEqual(usual, (60 + 62 + 64 + 70 + 80) / 5)
        self.assertEqual(organization.usual_level(rows[:3]), (None, 2))                       # two earlier checks are too few
        self.assertEqual(organization.usual_level([])[0], None)

    def test_the_usual_level_counts_each_check_by_its_messages(self):
        rows = [check(1, datetime.date(2026, 5, d), h, n) for d, h, n in ((1, 40, 300), (8, 80, 100), (15, 80, 100), (22, 90, 100))]
        self.assertAlmostEqual(organization.usual_level(rows)[0], (40 * 300 + 80 * 100 + 80 * 100) / 500)

    def test_organization_score_is_the_latest_scores_by_messages(self):
        items = [{'health': 80, 'n': 300, 'change': 5}, {'health': 50, 'n': 100, 'change': -5}, {'health': None, 'n': 0, 'change': None}]
        score, change = organization.organization_score(items)
        self.assertAlmostEqual(score, (80 * 300 + 50 * 100) / 400)
        self.assertAlmostEqual(change, score - ((75 * 300 + 55 * 100) / 400))
        self.assertEqual(organization.organization_score([{'health': None, 'n': 0, 'change': None}]), (None, None))

    def test_period_bounds_give_the_period_before_and_the_same_dates_a_year_earlier(self):
        today = datetime.date(2026, 3, 31)
        self.assertEqual(organization.period_bounds(30, 'previous', today), ((datetime.date(2026, 3, 2), today), (datetime.date(2026, 1, 31), datetime.date(2026, 3, 1))))
        self.assertEqual(organization.period_bounds(7, 'year', today)[1], (datetime.date(2025, 3, 25), datetime.date(2025, 3, 31)))
        leap = organization.period_bounds(7, 'year', datetime.date(2028, 2, 29))
        self.assertEqual(leap[1][1], datetime.date(2027, 2, 28))

    def test_timeframes_compare_one_period_against_the_one_before(self):
        today = datetime.date(2026, 6, 30)
        rows = [check(1, today - datetime.timedelta(days=3), 70, 100, vibe=7.0, heated=4.0), check(1, today - datetime.timedelta(days=35), 60, 100, vibe=6.0, heated=2.0),
                check(2, today - datetime.timedelta(days=2), 90, 300, vibe=9.0, heated=1.0), check(2, today - datetime.timedelta(days=40), 90, 100, vibe=9.0, heated=1.0)]
        both = organization.timeframes_compare(30, 'previous', today=today, rows=rows)
        self.assertAlmostEqual(both['now']['health'], (70 * 100 + 90 * 300) / 400)
        self.assertAlmostEqual(both['before']['health'], 75.0)
        one = organization.timeframes_compare(30, 'previous', aid=1, today=today, rows=rows)
        self.assertAlmostEqual(one['diff']['health'], 10)
        self.assertAlmostEqual(one['diff']['heated'], 2.0)
        empty = organization.timeframes_compare(7, 'year', today=today, rows=rows)
        self.assertIsNone(empty['diff']['health'])

    def test_heated_going_up_is_bad_and_care_going_up_is_good(self):
        self.assertEqual(organization.tone('heated', 3), 'bad')
        self.assertEqual(organization.tone('heated', -3), 'good')
        self.assertEqual(organization.tone('empathy', 3), 'good')
        self.assertEqual(organization.tone('health', None), '')
        self.assertEqual(organization.tone('health', 0), '')

    def test_the_trend_line_needs_two_points(self):
        self.assertEqual(organization.spark_points([5]), '')
        self.assertEqual(len(organization.spark_points([1, 2, 3]).split()), 3)
        self.assertEqual(len(organization.spark_points([4, 4, 4]).split()), 3)                  # a flat line does not divide by zero


class Pages(AppCase):
    def test_a_new_community_has_a_platform_and_the_defaults(self):
        aid = self.store.create_community('  Felixa   server ', 'discord')
        row = self.store.get_analysis(aid)
        self.assertEqual((row['person_name'], row['platform'], row['channel'], row['status']), ('Felixa server', 'discord', 'Discord', 'ready'))
        self.assertEqual(self.store.get_analysis(self.store.create_community('x', 'no-such'))['platform'], 'other')

    def test_a_workplace_made_before_communities_gets_its_platform_from_where_people_talk(self):
        aid = self.new_analysis(name='Old one')
        with self.store.db() as c:
            c.execute("UPDATE analyses SET platform=NULL, channel='Reddit' WHERE id=?", (aid,))
        self.store.init_db()
        self.assertEqual(self.store.get_analysis(aid)['platform'], 'reddit')

    def test_choosing_where_people_talk_in_the_edit_form_changes_the_platform(self):
        aid = self.new_analysis(name='Moves')
        self.store.update_analysis(aid, channel='WhatsApp')
        self.assertEqual(self.store.get_analysis(aid)['platform'], 'whatsapp')

    def test_the_picker_lists_every_platform_and_posts_to_create(self):
        page = self.client.get('/communities/new').text
        for p in communities.PLATFORMS:
            self.assertIn(f'value="{p["key"]}"', page)
        self.assertIn('action="/communities/new"', page)
        self.assertIn('Public environments', page)
        self.assertIn('Customer conversations', page)
        self.assertIn('checked', self.client.get('/communities/new?platform=reddit').text.split('value="reddit"')[1][:40])

    def test_creating_a_community_opens_the_page_for_its_messages(self):
        r = self.client.post('/communities/new', data={'platform': 'whatsapp', 'name': 'Moderators'})
        self.assertEqual(r.status_code, 303)
        aid = int(r.headers['location'].split('/')[2])
        self.assertTrue(r.headers['location'].endswith('/analytics'))
        row = self.store.get_analysis(aid)
        self.assertEqual((row['person_name'], row['platform']), ('Moderators', 'whatsapp'))
        again = self.client.post('/communities/new', data={'platform': 'telegram', 'name': ''})
        self.assertEqual(self.store.get_analysis(int(again.headers['location'].split('/')[2]))['person_name'], 'Telegram')       # blank name: the platform's own

    def test_a_wrong_platform_goes_back_to_the_picker(self):
        r = self.client.post('/communities/new', data={'platform': 'nope', 'name': 'x'})
        self.assertEqual(r.headers['location'], '/communities/new')

    def test_the_organization_page_shows_each_community_with_its_platform(self):
        a = self.store.create_community('Felixa server', 'discord')
        b = self.store.create_community('Felixa subreddit', 'reddit')
        page = self.client.get('/organization').text
        for needle in ('Felixa server', 'Felixa subreddit', 'Environments', 'Add environment', 'Messages', 'Folders'):
            self.assertIn(needle, page, needle)
        self.assertIn(f'/analysis/{a}/setup/1', page)      # the pen on each row
        self.assertIn(f'/analysis/{b}/setup/1', page)
        self.assertIn('Latest Analysis', page)
        self.assertIn(f'action="/analysis/{a}/delete" class="cm-ask"', page)      # a minus that asks first, in the row
        self.assertIn(f'/database?open={a}', page)      # and a link to its folder
        self.assertEqual(page.count('<summary class="cm-row'), len(self.store.workplace_names()))   # one row per community, nothing else
        for gone in ('og-card', 'og-row', 'Overview', 'Competitive analysis'):
            self.assertNotIn(gone, page, gone)

    def test_the_organization_keeps_a_name_icon_and_colour(self):
        r = self.client.post('/organization/edit', data={'org_name': ' Felixa  Gaming ', 'icon': 'users', 'color': '#bogus'})
        self.assertEqual(r.status_code, 303)
        org = organization.organization()
        self.assertEqual((org['name'], org['icon'], org['color']), ('Felixa Gaming', 'users', self.store.COLORS[0]))
        self.assertIn('Felixa Gaming', self.client.get('/organization').text)

    def test_a_community_with_checks_has_a_score_and_its_own_usual_reading(self):
        three_communities()
        items = organization.cards()
        self.assertGreaterEqual(len(items), 2)
        night = next(c for c in items if c['name'].startswith('Night Owls'))
        self.assertEqual(night['platform'], 'discord')
        self.assertGreaterEqual(night['checks'], 5)
        self.assertIsNotNone(night['usual'])                                                     # five checks: enough history
        forum = next(c for c in items if c['name'].startswith('Open Forum'))
        self.assertEqual(forum['platform'], 'reddit')
        team = next(c for c in items if c['name'].startswith('Guild Officers'))
        self.assertIsNone(team['usual'])                                                         # three checks: not yet

    def test_compare_communities_has_every_community_and_a_row_for_the_own_usual(self):
        three_communities()
        page = self.client.get('/compare').text
        for needle in ('Night Owls Community', 'Guild Officers', 'Health score', 'Vibe Check', 'Heated per 100', 'Care per 100', 'Against its own usual', 'Not enough history yet'):
            self.assertIn(needle, page, needle)
        self.assertIn('class="side-link sub on" href="/compare"', page)

    def test_compare_reads_as_cards_and_says_what_to_do_when_a_timeframe_is_empty(self):
        three_communities()
        page = self.client.get('/compare?mode=timeframes&days=30').text
        self.assertEqual(page.count('class="cmt-row'), 5, 'four measures and the checks row')
        self.assertIn('data-k="Last 30 days"', page, 'each value says which timeframe it is, which the phone layout shows')
        empty = self.client.get('/compare?mode=timeframes&days=90').text
        self.assertIn('class="cm-empty"', empty)
        self.assertIn('Run a check', empty)
        people = self.client.get('/compare?mode=communities&days=30').text
        self.assertGreaterEqual(people.count('class="cmc-card"'), 2, 'one card per community for phones')
        self.assertIn('class="table-wrap cm-wide"', people, 'the table stays for wider screens')

    def test_compare_timeframes_for_the_organization_and_for_one_community(self):
        three_communities()
        first = self.store.workplace_names()[0]['id']
        for url in ('/compare?mode=timeframes', f'/compare?mode=timeframes&community={first}&days=90&against=year', '/compare?mode=timeframes&days=7'):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertIn('Change', r.text)
            self.assertIn('Checks and messages rated', r.text)
        self.assertIn('The whole organization', self.client.get('/compare?mode=timeframes').text)

    def test_strange_compare_parameters_fall_back_to_the_defaults(self):
        for url in ('/compare?mode=x&days=abc', '/compare?days=5&against=zzz', '/compare?mode=timeframes&community=999999', '/compare?community=%00'):
            r = self.client.get(url)
            self.assertIn(r.status_code, (200, 422), url)
        self.assertEqual(self.client.get('/compare?days=5').status_code, 200)

    def test_compare_without_any_community_offers_to_add_one(self):
        for w in self.store.workplace_names(limit=500):
            self.store.delete_analysis(w['id'])
        page = self.client.get('/compare').text
        self.assertIn('There are no environments to compare yet.', page)

    def test_the_side_menu_leads_to_the_organization_the_community_and_the_comparison(self):
        self.new_analysis(name='Menu test')
        page = self.client.get('/organization').text
        top = page.split('</nav>', 1)[0]
        for needle in ('href="/organization"', 'href="/compare"', '<span>Compare</span>'):
            self.assertIn(needle, top, needle)
        self.assertNotIn('<span>Community</span>', top)


class RowSize(unittest.TestCase):
    def test_community_and_member_rows_are_one_size(self):
        css = (Path(__file__).resolve().parent.parent / 'static' / 'style.css').read_text()
        self.assertIn('.orx-card .cm-list summary.cm-row,.orx-card.om .om-list .om-row{box-sizing:border-box;min-height:60px', css)
        self.assertIn('.orx-card .cm-list summary.cm-row,.orx-card.om .om-list .om-row{display:grid;min-height:74px', css)      # phones


if __name__ == '__main__':
    unittest.main()


class CreateAsksThreeThings(AppCase):
    def test_the_form_asks_name_then_place_then_live_or_upload_and_remembers_the_choice(self):
        page = self.client.get('/communities/new').text
        self.assertLess(page.index('name="name"'), page.index('Where do they talk?'))
        self.assertLess(page.index('Where do they talk?'), page.index('How the messages arrive'))
        for needle in ('value="upload"', 'value="live"', 'Coming soon'):
            self.assertIn(needle, page)
        self.client.post('/communities/new', data={'platform': 'discord', 'name': 'Live one', 'connection': 'live'}, follow_redirects=False)
        row = next(w for w in self.store.workplace_names() if w['name'] == 'Live one')
        self.assertEqual(self.store.get_analysis(row['id'])['connection'], 'live')
        self.client.post('/communities/new', data={'platform': 'reddit', 'name': 'Up one'}, follow_redirects=False)
        row = next(w for w in self.store.workplace_names() if w['name'] == 'Up one')
        self.assertEqual(self.store.get_analysis(row['id'])['connection'], 'upload')


class DatabaseAndDepth(AppCase):
    def test_the_database_is_a_calendar_and_one_folder_for_each_community(self):
        three_communities()
        page = self.client.get('/database').text
        for needle in ('dbx-cal', 'dbx-folders', 'Mon', 'Sun', ' analytic', 'dbx-rows', 'messages'):
            self.assertIn(needle, page, needle)
        for gone in ('Apply', 'Clear', 'Last 7 days', 'All platforms', 'db-tabs'):
            self.assertNotIn(gone, page, gone)
        self.assertEqual(self.client.get('/database?m=2001-02&d=2001-02-03&open=99').status_code, 200)
        self.assertEqual(self.client.get('/database?m=bad&d=bad').status_code, 200)

    def test_compare_now_lives_under_results_and_the_organization_page_has_no_such_section(self):
        aid = self.with_chat(name='Gamma')
        self.assertIn('Competitive analysis', self.client.get(f'/analysis/{aid}/results').text)
        self.assertNotIn('Competitive analysis', self.client.get('/organization').text)
        menu = self.client.get('/organization').text
        self.assertIn('href="/database"', menu)
        self.assertIn('<span>Compare</span>', menu)

    def test_the_3d_layout_gives_every_bar_a_height_and_the_chart_a_width(self):
        comp = [{'name': 'A', 'platform': 'discord', 'now': {'health': 80}, 'before': {'health': 40}},
                {'name': 'B', 'platform': '', 'now': {'health': None}, 'before': {'health': None}}]
        chart = organization.t3d_communities(comp)
        self.assertEqual(len(chart['groups']), 1)
        before, now = chart['groups'][0]['bars']
        self.assertGreater(now['h'], before['h'])
        self.assertGreater(chart['width'], 0)
        self.assertIsNone(organization.t3d_communities([]))
        tf = {'now': {'health': 60, 'vibe': 7.5}, 'before': {'health': None, 'vibe': None}}
        self.assertEqual(len(organization.t3d_timeframes(tf)['groups']), 2)


class CreateFormNeverGoesQuiet(AppCase):
    def test_no_radio_is_required_so_the_button_always_answers(self):
        page = self.client.get('/communities/new').text
        self.assertNotIn(' required', page)
        self.assertIn('id="np-err"', page)
        r = self.client.post('/communities/new', data={'name': 'x'}, follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers['location'], '/communities/new')


class ErrorPageWithoutWorkspace(AppCase):
    def test_a_missing_page_still_answers_404_when_the_visit_has_no_tables(self):
        from unittest import mock
        with mock.patch.object(self.store, 'workplace_names', side_effect=RuntimeError('no such table: analyses')):
            r = self.client.get('/vault/status-that-does-not-exist')
        self.assertEqual(r.status_code, 404)


class MembersCardOnTheOrganizationPage(AppCase):
    """The Members card (header with Invite, one row for each person) shows where people can sign in, and only there."""
    def setUp(self):
        self.g = self.app.templates.env.globals
        self.saved = self.g['members_on']

    def tearDown(self):
        self.g['members_on'] = self.saved

    def test_card_is_there_when_the_organization_has_people(self):
        self.g['members_on'] = lambda: True
        page = self.client.get('/organization').text
        for needle in ('data-orgmem', 'Members', 'data-om-invite', '/static/org-members.js', '/static/org-members.css'):
            self.assertIn(needle, page, needle)

    def test_no_card_without_a_licence(self):
        self.g['members_on'] = lambda: False
        self.assertNotIn('data-orgmem', self.client.get('/organization').text)

    def test_files_exist(self):
        import pathlib
        root = pathlib.Path(__file__).resolve().parent.parent / 'static'
        for name in ('org-members.js', 'org-members.css', *[f'avatar-{n}.svg' for n in range(1, 8)]):
            self.assertTrue((root / name).exists(), name)


class OrganizationLogo(unittest.TestCase):
    def test_only_a_small_real_picture_is_kept_as_the_logo(self):
        import base64
        png = 'data:image/png;base64,' + base64.b64encode(b'\x89PNG' + b'0' * 50).decode()
        self.assertEqual(organization.clean_logo(png), png)
        for bad in ('', 'javascript:alert(1)', 'data:image/svg+xml;base64,PHN2Zz4=', 'data:image/png;base64,' + base64.b64encode(b'GIF89a').decode(), 'data:image/png;base64,!!!'):
            self.assertEqual(organization.clean_logo(bad), '', bad)


class OrganizationUsageTab(AppCase):
    """Overview | Usage is there only when a licence counted analyses; the figures are the licence's own."""
    def setUp(self):
        self.g = self.app.templates.env.globals
        self.saved = self.g['licence_view'], self.app.licence_view

    def tearDown(self):
        self.g['licence_view'], self.app.licence_view = self.saved

    def test_no_switch_without_a_licence(self):
        page = self.client.get('/organization?tab=usage').text
        self.assertNotIn('orx-sw', page)
        self.assertIn('orx-top', page)

    def test_the_usage_tab_shows_the_counted_analyses(self):
        view = lambda: {'used': {'week': 2}, 'limits': {'week': 7}, 'org_name': 'Acme'}
        self.g['licence_view'] = self.app.licence_view = view
        self.assertIn('orx-sw', self.client.get('/organization').text)
        page = self.client.get('/organization?tab=usage').text
        self.assertIn('<b>2 / 7</b>', page)
        self.assertNotIn('orx-top', page)
