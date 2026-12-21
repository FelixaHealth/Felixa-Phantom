"""One set of action icons: x closes or cancels, minus removes, plus adds, the small pencil edits, the folder opens a folder."""
import pathlib
import re
import unittest

from test_app import AppCase

ROOT = pathlib.Path(__file__).resolve().parent.parent
KINDS = {'x', 'minus', 'plus', 'pencil', 'folder'}


class ActionIcons(AppCase):
    def test_the_icon_layer_is_loaded_everywhere_and_knows_only_the_five_icons(self):
        script = (ROOT / 'static' / 'actions.js').read_text()
        for kind in KINDS:
            self.assertIn(f'{kind}:', script.replace('"', ''), kind)
        self.assertIn('MutationObserver', script)                       # buttons the page builds later are upgraded too
        self.assertIn('sr-only', script)                              # the old words stay for screen readers
        self.assertIn('setAttribute(\'title\'', script)                 # and as the tooltip
        aid = self.new_analysis(name='Night Owls')
        for path in ('/organization', '/database', f'/analysis/{aid}/workspace', f'/analysis/{aid}/analytics'):
            self.assertIn('/static/actions.js?v=', self.client.get(path).text, path)

    def test_every_marked_action_uses_one_of_the_five_icons_and_keeps_its_words(self):
        for f in sorted((ROOT / 'templates').glob('*.html')):
            text = f.read_text()
            for m in re.finditer(r'<(?:button|a|summary)\b[^>]*\bdata-act="([^"]*)"[^>]*>(.*?)</(?:button|a|summary)>', text, re.S):
                self.assertIn(m.group(1), KINDS, f.name)
                words = re.sub(r'<[^>]+>|\{\{.*?\}\}|\{%.*?%\}', '', m.group(2)).strip()
                self.assertTrue(words or 'aria-label=' in m.group(0), f'{f.name}: an icon without words or a label')

    def test_the_words_that_must_be_read_before_a_risky_action_stay(self):
        danger = (ROOT / 'templates' / '_danger.html').read_text()
        self.assertIn('Delete this community…', danger)
        self.assertNotIn('data-act', danger)
        settings = (ROOT / 'templates' / 'settings.html').read_text()
        self.assertIn('Delete everything…', settings)

    def test_names_are_never_cut_with_dots(self):
        css = (ROOT / 'static' / 'style.css').read_text()
        tail = css[css.rindex('One set of action icons'):]
        for sel in ('.cm-name', '.dbx-ft b', '.an-fo-t strong'):
            self.assertIn(sel, tail, sel)
        self.assertIn('text-overflow:clip!important', tail)

    def test_a_folder_shows_a_folder_icon_that_turns_into_x_while_it_is_open(self):
        css = (ROOT / 'static' / 'style.css').read_text()
        self.assertIn('.dbx-f[open]>summary .dbx-xi{display:grid}', css)


if __name__ == '__main__':
    unittest.main()


class SourcePopups(AppCase):
    def test_every_source_opens_a_pop_up_window_with_its_own_logo(self):
        aid = self.new_analysis(name='Pop')
        page = self.client.get(f'/analysis/{aid}/analytics').text
        self.assertIn('<dialog class="sp-panel" data-sp-panel', page, 'the panel is a pop-up window, not a strip at the bottom')
        self.assertIn('data-sp-logo', page)
        self.assertIn('showModal', (ROOT / 'static' / 'app.js').read_text())
