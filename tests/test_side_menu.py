"""The bottom of the side menu: Settings and Logout, and the dark-mode button in the top bar. Run with:

    python3 -m unittest tests.test_side_menu -v
"""
import html
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from test_app import AppCase  # noqa: E402
from test_vault import VaultCase  # noqa: E402


def menu_of(page: str) -> str:
    return page.split('<aside', 1)[1].split('</aside>', 1)[0]


def anchors(page: str) -> list:
    """The addresses a person can open from a page by pressing a link (not the ones a form posts to)."""
    found = [html.unescape(h) for h in re.findall(r'<a [^>]*?href="(/[^"#]*)', page)]
    return [h for h in found if not h.startswith(('/static/', '/logout', '/new')) and not re.search(r'\.(pdf|csv)|/export', h)]


class SideMenu(AppCase):
    def setUp(self):
        super().setUp()
        self.store.delete_everything()

    def test_the_menu_is_velvet_green_in_light_and_dark_and_is_open_on_every_screen_until_the_person_closes_it(self):
        css = (ROOT / 'static' / 'style.css').read_text()
        self.assertIn('.sidebar{--sx-panel:repeating-linear-gradient', css)            # velvet green (#242e22) by default, not only in Dark mode
        self.assertIn(':root[data-theme="dark"] .sidebar{--sx-panel:repeating-linear-gradient', css)
        self.assertIn('#242e22;--sx-ink', css)
        theme = (ROOT / 'static' / 'theme.js').read_text()
        self.assertIn('innerWidth>900', theme)                                          # always open on a wide screen (no menu button there); a phone starts closed
        self.assertIn("sessionStorage.getItem('phantom-side')", theme)                # the choice made during this visit wins
        self.assertIn("sessionStorage.setItem('phantom-side'", (ROOT / 'static' / 'app.js').read_text())

    def test_the_menu_has_the_floating_logo_and_no_gap_before_its_footer(self):
        page = self.client.get('/').text
        self.assertIn('id="sx-logo"', page)                           # the menu carries the floating Felixa logo and Collapse all
        self.assertIn('id="sx-all"', page)
        self.assertNotIn('id="sx-q"', page)                           # the menu has no search field, no hint and no filter
        self.assertNotIn('<kbd>', menu_of(page))
        self.assertNotIn('sx-search', menu_of(page))
        self.assertIn('Felixa Phantom', menu_of(page))
        self.assertIn('src="/static/felixa-spin.mp4"', menu_of(page))          # the floating Felixa logo, with no frog on either side
        self.assertNotIn('phantom-logo.png', menu_of(page))
        self.assertNotIn('phantom-frog.png', menu_of(page))                    # nor the small frog that sat beside Results
        self.assertIn('id="wl-logo"', page)                           # the Welcome screen plays the supplied animation
        css = (ROOT / 'static' / 'style.css').read_text(encoding='utf-8')
        foot = re.search(r'html body \.sidebar \.side-foot\{[^}]*\}', css).group(0)
        self.assertIn('margin-top:auto', foot)                        # the footer (Logout) sits at the end of the menu and never lies over the menu items
        sidebar = re.search(r'\.sidebar\{position:sticky;top:0;height:100vh;[^}]*\}', css).group(0)
        self.assertIn('overflow-y:auto', sidebar)                     # a window shorter than the menu scrolls it instead of cutting the footer off
        self.assertNotIn('overflow:hidden', sidebar)

    def test_a_computer_set_to_dark_gets_a_dark_page_and_not_light_text_on_white(self):
        css = (ROOT / 'static' / 'style.css').read_text(encoding='utf-8')
        rule = re.search(r'@media \(prefers-color-scheme: dark\)\{html:not\(\[data-theme="light"\]\) body\{([^}]*)\}\}', css)
        self.assertTrue(rule, 'the rule for a computer set to dark that has no saved choice')
        self.assertIn('background:var(--bg)', rule.group(1))          # "none" left the page transparent over a white canvas, with pale text on it
        theme = (ROOT / 'static' / 'theme.js').read_text(encoding='utf-8')
        self.assertIn('prefers-color-scheme: dark', theme)            # with no saved choice the page takes the full dark theme, cards included
        self.assertLess(theme.index('felixa-theme'), theme.index('prefers-color-scheme'))      # a choice made with the switch is read first and wins

    def test_a_new_workplace_has_the_whole_menu_and_so_has_a_workspace_with_no_workplace(self):
        aid = self.new_analysis(name='Brand new')
        menu = menu_of(self.client.get(f'/analysis/{aid}/workspace').text)
        for here in ('/results/vibe', '/results/sentiment', '/results/alerts', '/safety', '/track/escalation', '/track/empathy', '/report', f'/analysis/{aid}/results"'):
            self.assertIn(here, menu)
        self.assertIn(f'/analysis/{aid}/analytics', menu)
        self.store.delete_everything()
        menu = menu_of(self.client.get('/').text)
        for label in ('Vibe Check', 'Sentiment', 'Badges &amp; Alerts', 'High Risk', 'Heated language', 'Empathy', 'Report'):
            self.assertIn(f'<span>{label}</span>', menu, label)            # with no workplace the items lead to the page that creates one
        self.assertIn('href="/new"', menu)
        aid = self.new_analysis(name='Brand new')
        for page in (f'/?w={aid}', f'/analysis/{aid}/results'):       # the cards say "Not run" and lead to the first analysis
            cards = re.findall(r'<a class="hcard[^"]*" href="([^"]+)"', self.client.get(page).text)
            self.assertTrue(cards, page)
            self.assertEqual(set(cards), {f'/analysis/{aid}/analytics'}, page)

    def test_no_link_of_a_new_workplace_ends_on_a_blank_screen(self):
        aid = self.new_analysis(name='Brand new')
        start = ['/', f'/?w={aid}', '/dashboard', '/settings', '/ask', f'/analysis/{aid}/workspace', f'/analysis/{aid}/analytics', f'/analysis/{aid}/results']
        seen, queue, dead, examined = set(), list(start), [], 0
        while queue:
            url = queue.pop()
            if url in seen:
                continue
            seen.add(url)
            r = self.client.get(url)
            while r.status_code in (301, 302, 303, 307) and r.headers['location'] not in seen:
                seen.add(r.headers['location'])
                r = self.client.get(r.headers['location'])
            if r.status_code >= 400:
                dead.append((r.status_code, url))
            elif 'text/html' in r.headers.get('content-type', '') and url in start:   # the pages themselves, and every address they offer
                links = anchors(r.text)
                examined += len(links)
                queue.extend(a for a in links if a not in seen)
        self.assertEqual([d for d in dead if d[0] not in (404, 409)], [], 'links of a community with no results that lead to a failure')
        self.assertGreater(examined, 60)                              # the crawl really looked at the menus and cards of every page

    def test_a_workplace_with_results_keeps_every_page_in_the_menu(self):
        import demo_data
        aid = demo_data.load()
        menu = menu_of(self.client.get(f'/analysis/{aid}/workspace').text)
        for here in ('/results/vibe', '/results/sentiment', '/results/alerts', '/track/escalation', '/track/empathy', '/report', f'/analysis/{aid}/results"'):
            self.assertIn(here, menu)
        self.assertNotIn('appear here after the first analysis', menu)
        for label in ('Organization', 'Analysis', 'Vibe Check', 'Sentiment', 'Heated language', 'Empathy', 'Badges &amp; Alerts', 'High Risk', 'Compare', 'Report', 'Settings'):
            self.assertIn(f'<span>{label}</span>', menu, label)
        self.assertIn('<span>Results</span></a><button class="sx-gt"', menu)       # Results is one link to all results, and the one group that folds
        self.assertNotIn('<span>All results</span>', menu)
        self.assertEqual(menu.count('class="sx-g sx-grow'), 4)      # Organization, Results, Live and Settings fold
        for label in ('Insights', 'Sensitivity Level', 'About', 'Danger zone', 'Live', 'Connect', 'Radar', 'Predictive analytics', 'Decipher'):
            self.assertIn(f'<span>{label}</span>', menu, label)
        self.assertNotIn('<span>Help</span>', menu)
        self.assertNotIn(' +</span>', menu)                     # arrows, not "+"
        self.assertNotIn('<span>Database</span>', menu)         # Database is a tile on the Organization page
        self.assertIn('class="orx-db" href="/database"', self.client.get('/organization').text)
        self.assertNotIn('sx-tag', menu)                        # no "new" or "soon" tags
        self.assertNotIn('/communities/new', menu)              # adding a community is on the Organization page only
        self.assertIn('href="/communities/new"', self.client.get('/organization').text)
        self.assertIn('class="orx-db" href="/database"', self.client.get('/organization').text)
        self.assertNotIn('data-theme-switch', menu)             # light and dark sits in the top bar
        top = self.client.get('/').text.split('<header', 1)[1].split('</header>', 1)[0]
        self.assertLess(top.index('data-theme-switch'), top.index('class="top-mic"'))     # the microphone stays on the right
        about = self.client.get('/settings').text
        self.assertIn('href="https://www.felixahealth.com/phantom/"', about)          # what was under Help is on the website
        order = [menu.index(x) for x in ('Organization', 'Analysis', '>Results<', 'Vibe Check', 'Sentiment', 'Heated language', 'Empathy', 'Badges &amp; Alerts', 'High Risk', '<span>Report</span>', '<span>Settings</span>')]
        self.assertEqual(order, sorted(order))                 # the order of the design
        self.assertEqual(menu.count('/report"'), 1)                      # one Report link, no Full report, no second link
        for gone in ('Full report', 'Reports', 'Overview', 'Track', 'Trends', 'Conflict', 'De-escalation'):
            self.assertNotIn(f'<span>{gone}</span>', menu, gone)
        cards = re.findall(r'<a class="hcard[^"]*" href="([^"]+)"', self.client.get(f'/?w={aid}').text)
        self.assertIn(f'/analysis/{aid}/results/health', cards)       # with results, each card opens its own screen
        self.assertNotIn(f'/analysis/{aid}/analytics', cards)

    def test_what_is_not_built_yet_says_so(self):
        for what in ('predictive', 'live', 'live-connect'):
            page = self.client.get(f'/soon/{what}')
            self.assertEqual(page.status_code, 200, what)
            self.assertIn('Coming soon', page.text)
        self.assertEqual(self.client.get('/soon/nothing').status_code, 404)

    def test_decipher_offers_the_helper_and_the_way_to_add_its_file(self):
        page = self.client.get('/decipher').text
        self.assertIn('https://www.felixahealth.com/hermit/deciphier/', page)
        self.assertIn('href="https://www.felixahealth.com/assets/Felixa-Decipher.dmg', page)      # one press downloads it
        self.assertIn('Download JSON', page)
        self.assertIn('href="/decipher"', menu_of(page))

    def test_a_decipher_file_keeps_who_said_what(self):
        import json
        rows = [{'sequence': i + 1, 'sender_alias': 'Person-00%d' % (1 + i % 2), 'text': t, 'seconds_since_start': i * 40} for i, t in enumerate(['shall we meet', 'yes let us', 'good'])]
        aid = self.new_analysis(name='From Decipher')
        self.client.post(f'/analysis/{aid}/upload', files={'files': ('chat.json', json.dumps({'messages': rows}).encode())})
        senders = [u['sender'] for u in self.store.units_for(aid)]
        self.assertEqual(len(senders), 3)
        self.assertTrue(all(senders), senders)
        self.assertEqual(senders[0], senders[2])
        self.assertNotEqual(senders[0], senders[1])

    def test_radar_draws_the_chat(self):
        import demo_data
        aid = demo_data.load()
        page = self.client.get(f'/analysis/{aid}/radar').text
        self.assertIn('id="rdr-data"', page)
        self.assertIn(f'href="/analysis/{aid}/radar"', menu_of(page))
        import radar
        data = radar.build(aid)
        self.assertEqual(len(data['messages']), self.store.count_units(aid))
        self.assertTrue(data['rated'])
        self.assertEqual(data['kinds'], ['Heated', 'Toxic', 'High Risk'])
        import high_risk, safety_module
        listed = high_risk.build(aid, safety_module.build(aid) if safety_module.AVAILABLE else None)['messages']
        self.assertEqual(sum(m[0] >> 2 & 1 for m in data['messages']), listed)          # the same messages as the High Risk screen
        for name in ('Heated', 'Toxic', 'High Risk'):          # each is found somewhere in the demo chat
            i = data['kinds'].index(name)
            self.assertTrue(any(m[0] >> i & 1 for m in data['messages']), name)
        empty = self.new_analysis(name='Nothing yet')
        self.assertIn('No messages yet', self.client.get(f'/analysis/{empty}/radar').text)

    def test_the_dark_mode_switch_is_always_there_and_logout_only_where_there_is_a_sign_in(self):
        page = self.client.get('/').text
        self.assertIn('data-theme-switch', page)
        self.assertNotIn('<span>Logout</span>', page)                 # this test app has no password and no vault: nothing to sign out of

    def test_logout_shows_where_a_password_is_set(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {'FELIXA_PASSWORD': 'x'}):
            self.assertTrue(self.app.templates.get_template('base.html').environment.globals['password_on']())


class VaultSideMenu(VaultCase):
    def test_logout_closes_the_visit_in_a_vault_workspace(self):
        page = self.visit().get('/').text
        self.assertIn('data-vault-close', page)
        self.assertIn('<span>Logout</span>', page)
        self.assertIn('data-theme-switch', page)


if __name__ == '__main__':
    unittest.main()


class FoldingMenu(AppCase):
    def test_the_menu_folds_with_a_button_and_the_choice_is_kept_between_pages(self):
        page = self.client.get('/').text
        self.assertGreaterEqual(page.count('data-menu'), 2)                 # the button in the top bar and the arrow in the menu itself
        js = self.client.get('/static/app.js').text
        theme = self.client.get('/static/theme.js').text
        self.assertNotIn("felixa-side", js)                                  # the menu is open on every visit on a computer; a fold is not remembered
        self.assertIn("dataset.side", theme)                                 # set before the page is drawn, so the menu never flashes
        self.assertNotIn(".sidebar a').forEach", js)                         # a link in the menu does not close it


class ErrorPageMenu(AppCase):
    def setUp(self):
        super().setUp()
        self.store.delete_everything()

    def test_an_error_page_of_a_workplace_keeps_that_workplaces_side_menu(self):
        import demo_data
        aid = demo_data.load()
        page = self.client.get(f'/analysis/{aid}/track/conflict')            # a page this app no longer has
        self.assertEqual(page.status_code, 404)
        menu = page.text.split('</aside>', 1)[0]
        for label in ('Heated language', 'Empathy', 'Report', 'Settings'):
            self.assertIn(f'<span>{label}</span>', menu, label)
        self.assertIn('err-actions', page.text)

    def test_the_error_page_of_a_new_workplace_keeps_a_menu_with_nothing_dead_in_it(self):
        aid = self.new_analysis(name='Menu Stays')
        self.store.update_analysis(aid, status='ready')
        page = self.client.get(f'/analysis/{aid}/track/escalation')          # no results yet: the page says so
        self.assertEqual(page.status_code, 404)
        menu = page.text.split('</aside>', 1)[0]
        for label in ('Analysis', 'Vibe Check', 'Heated language', 'Report', 'Settings'):
            self.assertIn(f'<span>{label}</span>', menu, label)
        self.assertIn('err-actions', page.text)
