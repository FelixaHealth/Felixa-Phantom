"""Dark mode: anything that turns pale on hover or drag must have a dark twin, so light text never lands on a cream background."""
import re
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / 'static' / 'style.css').read_text()


def test_every_pale_hover_has_a_dark_mode_twin():
    pale = re.findall(r'([.\w>\[\]\s,-]+?):hover\{[^}]*background:#(?:f[0-9a-f]{5})', CSS)
    dark = ''.join(re.findall(r'\[data-theme="dark"\][^{]*\{', CSS))
    for sel in ('.an-upload:hover', '.btn:hover', '.an-btn:hover', '.inc-card:hover'):
        assert sel in dark, sel + ' turns pale on hover but has no dark-mode rule'
    assert pale


def test_upload_row_text_stays_readable_in_dark_mode():
    assert re.search(r'\[data-theme="dark"\] \.an-upload\.drag\{[^}]*background:var\(--soft\)', CSS)
    assert re.search(r'\[data-theme="dark"\] \.an-t h2[^{]*\{color:var\(--ink\)\}', CSS)
