"""The bottom of the side menu: Settings, Help, the dark-mode switch and Logout. Run with:

    python3 -m unittest tests.test_side_menu -v
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from test_app import AppCase  # noqa: E402
from test_vault import VaultCase  # noqa: E402


class SideMenu(AppCase):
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
        self.assertIn("felixa-side", js)
        self.assertIn("felixa-side", theme)                                  # read before the page is drawn, so a folded menu never flashes open
        self.assertNotIn(".sidebar a').forEach", js)                         # a link in the menu does not close it


class ErrorPageMenu(AppCase):
    def test_an_error_page_of_a_workplace_keeps_that_workplaces_side_menu(self):
        aid = self.new_analysis(name='Menu Stays')
        self.store.update_analysis(aid, status='ready')
        page = self.client.get(f'/analysis/{aid}/track/escalation')          # no results yet: the page says so
        self.assertEqual(page.status_code, 404)
        menu = page.text.split('</aside>', 1)[0]
        for label in ('Menu Stays', 'Overview', 'Heated language', 'Empathy', 'Full report', 'Settings'):
            self.assertIn(f'<span>{label}</span>', menu, label)
        self.assertIn('err-actions', page.text)
