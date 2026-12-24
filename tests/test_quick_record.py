"""The microphone at the top of every page: one press from anywhere to the recording window."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TopMicrophone(unittest.TestCase):
    def read(self, name):
        return (ROOT / name).read_text(encoding='utf-8')

    def test_every_page_has_it_in_the_top_bar(self):
        bar = re.search(r'<header class="appbar.*?</header>', self.read('templates/base.html'), re.S).group(0)
        self.assertIn('data-quick-rec', bar)
        self.assertIn("'/analysis/%d/analytics?record=1'|format(cur.id) if cur else '/communities/new'", bar)
        self.assertIn('aria-label="Record a conversation, up to 60 minutes"', bar)

    def test_the_analysis_page_opens_the_window_once_and_forgets_the_mark(self):
        script = self.read('static/recorder.js')
        self.assertIn("[data-quick-rec]", script)
        self.assertIn("address.searchParams.delete('record')", script)
        self.assertIn('history.replaceState', script)


if __name__ == '__main__':
    unittest.main()
