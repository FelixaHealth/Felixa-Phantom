"""One set of action icons: x closes or cancels, minus removes, plus adds, the small pencil edits, the folder opens a folder, play runs an analysis, and so on."""
import pathlib
import re
import unittest

from test_app import AppCase

ROOT = pathlib.Path(__file__).resolve().parent.parent
KINDS = set(re.findall(r'"(\w+)": "<', (ROOT / 'static' / 'actions.js').read_text()))


class ActionIcons(AppCase):
    def test_the_icon_layer_is_loaded_everywhere(self):
        script = (ROOT / 'static' / 'actions.js').read_text()
        for kind in KINDS:
            self.assertIn(f'{kind}:', script.replace('"', ''), kind)
        self.assertIn('MutationObserver', script)                       # buttons the page builds later are upgraded too
        self.assertIn('sr-only', script)                              # the old words stay for screen readers
        self.assertIn('setAttribute(\'title\'', script)                 # and as the tooltip
        aid = self.new_analysis(name='Night Owls')
        for path in ('/organization', '/database', f'/analysis/{aid}/workspace', f'/analysis/{aid}/analytics'):
            self.assertIn('/static/actions.js?v=', self.client.get(path).text, path)

    def test_every_marked_action_has_an_icon_and_keeps_its_words(self):
        for f in sorted((ROOT / 'templates').glob('*.html')):
            text = f.read_text()
            for m in re.finditer(r'<(?:button|a|summary)\b[^>]*\bdata-act="([^"]*)"[^>]*>(.*?)</(?:button|a|summary)>', text, re.S):
                for kind in (re.findall(r": '([a-z]+)'|%\}([a-z]+)\{%", m.group(1)) if '{' in m.group(1) else [(m.group(1), '')]):
                    kind = kind[0] or kind[1]
                    self.assertIn(kind, KINDS, f.name)
                words = re.sub(r'<[^>]+>|\{\{\s*(?:icon|lu)\(.*?\)\s*\}\}|\{%.*?%\}', '', m.group(2)).strip()      # a {{ name }} counts as words
                self.assertTrue(words or 'aria-label=' in m.group(0), f'{f.name}: an icon without words or a label')

    def test_a_delete_keeps_its_explanation_and_its_red(self):
        danger = (ROOT / 'templates' / '_danger.html').read_text()
        self.assertIn('It cannot be undone.', danger)                    # the sentence that must be read stays on screen
        self.assertEqual(danger.count('<button data-act="minus" class="btn danger"'), 2)
        self.assertIn('.ia.btn.danger', (ROOT / 'static' / 'actions.css').read_text())

    def test_the_sign_in_and_sign_up_screens_keep_their_words(self):
        sign_in, sign_up = self.app.login_page().body.decode(), self.app.vault_page().body.decode()
        for page in (sign_in, sign_up, (ROOT / 'templates' / 'join.html').read_text()):
            self.assertNotIn('data-act=', page)
            self.assertNotIn('/static/actions.js', page)
        self.assertIn('<button type="submit">Sign in</button>', sign_in)
        for words in ('>Start a new workspace</button>', '>Create my account</button>'):
            self.assertIn(words, sign_up + (ROOT / 'templates' / 'join.html').read_text(), words)

    def test_every_page_loads_the_icon_stylesheet_and_the_tap_area_is_44_px(self):
        css = (ROOT / 'static' / 'actions.css').read_text()
        self.assertIn('width:44px;height:44px', css)
        self.assertIn('.ia[hidden]', css)                                # a hidden button stays hidden
        self.assertNotIn('display:inline-flex!important', css)           # so a page that hides a button (print, the Hermit frame) still can
        aid = self.new_analysis(name='Night Owls')
        page = self.client.get(f'/analysis/{aid}/results').text
        self.assertIn('/static/actions.css?v=', page)
        self.assertIn('data-act="run"', page)                            # "Run your first analysis" is the play icon

    def test_names_are_never_cut_with_dots(self):
        css = (ROOT / 'static' / 'style.css').read_text()
        tail = css[css.rindex('One set of action icons'):]
        for sel in ('.cm-name', '.dbx-ft b', '.an-fo-t strong'):
            self.assertIn(sel, tail, sel)
        self.assertIn('text-overflow:clip!important', tail)

    def test_a_folder_shows_a_folder_icon_that_turns_into_x_while_it_is_open(self):
        css = (ROOT / 'static' / 'style.css').read_text()
        self.assertIn('.dbx-f[open]>summary .dbx-xi{display:grid}', css)


class SourcePopups(AppCase):
    def test_every_source_opens_a_pop_up_window_with_its_own_logo(self):
        aid = self.new_analysis(name='Pop')
        page = self.client.get(f'/analysis/{aid}/analytics').text
        self.assertIn('<dialog class="sp-pop" data-sp-panel', page, 'the panel is a pop-up window, not a strip at the bottom')
        self.assertIn('data-sp-logo', page)
        self.assertIn('showModal', (ROOT / 'static' / 'app.js').read_text())


if __name__ == '__main__':
    unittest.main()
