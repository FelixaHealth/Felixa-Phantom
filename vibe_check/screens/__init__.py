"""Screenshots of a chat, from the words found in them to messages.

The person's browser finds the words (static/device-read.js; the pictures are never uploaded) and sends them as a small JSON file:

    {"schema": "phantom.screens.v1",
     "pages": [{"width": 1170, "height": 2532, "lines": [[[word, confidence 0-100, x0, y0, x1, y1], ...], ...]}]}

This module clears away what was not a word (ticks, icons), and `ocr_layout` rebuilds the chat: who is on which side, names above bubbles, times, and
the bars of the phone left out. `ocr_layout.py`, `ocr_text.py` and `headings.py` are byte-for-byte copies of the files of Felixa Hermit
(engine/server/ptb_app/); change them there first.
"""
from __future__ import annotations

import datetime
import re
import unicodedata

SCHEMA = 'phantom.screens.v1'
SOURCE = 'Screenshots'
MAX_PAGES = 60
MAX_LINES = 1500            # of one page
MAX_WORDS = 80              # of one line
# Who wrote, when the pictures name nobody: tokens that no message contains. The app turns every writer into P1, P2 ...
LEFT, RIGHT = 'zzsideleft', 'zzsideright'

_LETTERS = re.compile(r'[^\W_]')
SHORT_REPLIES = frozenset('ok okay no yes hi hey yo k kk ya ye ja si sí oui non tak nie da'.split())
_TALL = frozenset('bdfhklt!?|/()[]{}\'"ł')          # reach above the small letters (so do capitals, figures and accents)
_HANGING = frozenset('gjpqy,;()[]{}|ąęçşţ')        # reach below the line


def _word(raw):
    """(text, confidence, x0, y0, x1, y1) of one word as the browser sent it, or None when it is not one."""
    try:
        text, confidence, x0, y0, x1, y1 = raw
        word = (' '.join(str(text).split())[:200], float(confidence), float(x0), float(y0), float(x1), float(y1))
    except (TypeError, ValueError, OverflowError):
        return None
    return word if word[0] and all(-1e6 < v < 1e6 for v in word[1:]) else None


def _is_short_reply(word) -> bool:
    return word[0].strip('.!?,').lower() in SHORT_REPLIES


def _time(text: str) -> str | None:
    """"10:41" from a time with the two read ticks stuck to it ("10:41,", "10:41w", "1041w"), else None."""
    m = re.fullmatch(r'(\d{1,2}:\d{2})[^\w:]*[wvV]{0,2}', text)
    if m:
        return m.group(1)
    m = re.fullmatch(r'([01]?\d|2[0-3])([0-5]\d)[wvV]{1,2}', text)
    return f'{m.group(1)}:{m.group(2)}' if m else None


def _full_height(text: str, y0: float, y1: float) -> tuple[float, float]:
    """The box of a whole line of type. The reader's box is tight round the ink, so a line with no tall or no hanging letter comes out short,
    and the gap to the next line of the same bubble looks like the gap between two bubbles."""
    tall = any(c.isupper() or c.isdigit() or c in _TALL or len(unicodedata.normalize('NFD', c)) > 1 for c in text)
    hanging = any(c in _HANGING for c in text)
    height = y1 - y0
    if tall and hanging:
        return y0, y1
    if tall:
        return y0, y1 + 0.3 * height
    if hanging:
        return y0 - 0.28 * height, y1
    return y0 - 0.4 * height, y1 + 0.42 * height


def clean_line(words: list) -> list:
    """The words of one line without the marks a text reader makes out of ticks, icons and the edges of bubbles. A lone "|" is a capital I."""
    if not words:
        return []
    height = max(w[5] - w[3] for w in words) or 1
    words = [(_time(w[0]), *w[1:]) if _time(w[0]) else ('I' + w[0][1:], *w[1:]) if w[0].startswith(("|'", '|’')) else w for w in words]
    kept = []
    for i, w in enumerate(words):
        text, confidence = w[0], w[1]
        if text == '|':                                                 # the letter I, or the edge of a bubble
            after = [x for x in words[i + 1:] if _LETTERS.search(x[0])]
            if kept and after:                                          # between two words: "Fine. I will"
                real = confidence >= 40
            elif after:                                                 # first: "I said", never "I Ok"
                real = confidence >= 70 and after[0][0][:1].islower()
            else:                                                       # last: "you and I", not a mark after a full stop
                real = confidence >= 80 and bool(kept) and kept[-1][0][-1] not in '.!?I'
            if real:
                kept.append(('I', *w[1:]))
            continue
        if not _LETTERS.search(text):                                   # punctuation alone: kept only when clearly read, and written the way people write it
            if confidence < 80 or not re.fullmatch(r'[?!.…\-–—&;,"\']{1,4}|[:;]-?[()]', text):
                continue
        kept.append(w)

    if kept and kept[0][0].startswith('(') and len(kept[0][0]) > 1 and not any(')' in w[0] for w in kept):
        kept[0] = (kept[0][0][1:], *kept[0][1:])                        # the edge of a bubble or a button read as a bracket

    def stray(w, neighbour_gap) -> bool:                                # a short mark at an end of the line: a tick, an avatar letter, an icon
        if _time(w[0]) or _is_short_reply(w):
            return False
        if neighbour_gap <= 0.7 * height and re.fullmatch(r'[^\W\d_]{2}', w[0]) and w[0].islower() and set(w[0]) - set('vw'):
            return False                                                # a little word spaced like the others, faintly read; ticks come out as v and w
        return (len(w[0]) <= 2 and w[1] < 60) or (neighbour_gap > 1.5 * height and (len(w[0]) <= 2 or w[1] < 60))

    while len(kept) > 1 and stray(kept[-1], kept[-1][2] - kept[-2][4]):
        kept.pop()
    while len(kept) > 1 and stray(kept[0], kept[1][2] - kept[0][4]):
        kept.pop(0)
    if kept and all(len(w[0]) <= 2 and w[1] < 70 and not _is_short_reply(w) and not _time(w[0]) for w in kept):
        return []
    if len(kept) == 1 and kept[0][1] < 80 and re.fullmatch(r'([01]\d|2[0-3]):[0-5]', kept[0][0]):
        return []                                                       # a time cut short at the edge of a bubble
    return kept


def pages_of(payload: dict) -> list[dict]:
    """The browser's pages in the shape `ocr_layout.build` reads: lines of {text, confidence, x, y, w, h}, as fractions of the page."""
    given = payload.get('pages')
    pages = []
    for number, page in enumerate(given[:MAX_PAGES] if isinstance(given, list) else [], 1):
        try:
            width, height = float(page['width']), float(page['height'])
            lines = list(page['lines'])[:MAX_LINES]
        except (KeyError, TypeError, ValueError):
            continue
        if not (0 < width < 1e6 and 0 < height < 1e6):
            continue
        out = []
        for line in lines:
            words = clean_line([w for w in map(_word, line[:MAX_WORDS] if isinstance(line, list) else []) if w])
            if not words:
                continue
            text = ' '.join(w[0] for w in words)
            confidence = sum(w[1] for w in words) / len(words) / 100
            if all(_is_short_reply(w) for w in words):                  # "Ok" alone in a small bubble is often read with little certainty
                confidence = max(confidence, 0.6)
            # one poorly read word is an icon; several in a row are a faint line of the chat, such as the second line of a bubble
            if confidence < (0.45 if len(words) < 2 else 0.25) or not _LETTERS.search(text):
                continue
            x0, y0 = min(w[2] for w in words), min(w[3] for w in words)
            x1, y1 = max(w[4] for w in words), max(w[5] for w in words)
            y0, y1 = _full_height(text, y0, y1)
            out.append({'text': text, 'confidence': confidence, 'x': x0 / width, 'y': y0 / height, 'w': (x1 - x0) / width, 'h': (y1 - y0) / height})
        pages.append({'n': number, 'width': int(width), 'height': int(height), 'lines': out})
    return pages


def _name(value) -> str:
    """A name the pictures show, or '' when it cannot be one."""
    name = ' '.join(str(value or '').split())
    if not name or len(name) > 40 or ':' in name or name[0] in '[<>' or not any(c.isalpha() for c in name):
        return ''
    return name


def messages(payload: dict, today: datetime.date | None = None) -> list[dict]:
    """[{sender, text, timestamp}] in reading order. A time is kept only when the pictures give the day as well."""
    from . import ocr_layout
    pages = pages_of(payload)
    if not any(p['lines'] for p in pages):
        return []
    draft = ocr_layout.build(pages, today)
    suggested = draft.get('suggested_names') or {}
    side_names = {'left': _name(suggested.get('left')) or LEFT, 'right': _name(suggested.get('right')) or RIGHT}
    out, side = [], 'left'
    for m in draft['messages']:
        side = m['side'] if m['side'] in ('left', 'right') else side       # a message with no side goes with the one before it
        text = str(m.get('text') or '').strip()
        if text:
            when = str(m.get('t') or '')
            out.append({'sender': _name(m.get('who')) or side_names[side], 'text': text, 'timestamp': when.replace('T', ' ') if 'T' in when else ''})
    return out
