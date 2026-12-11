"""Reading who wrote a chat line, and who a message addresses. (Names are replaced by `confidential.py`, on import.)

A chat line starts with a speaker label ("Alice: ..." or a WhatsApp "12/03/2026, 10:15 - Alice Brown: ..."), and a message may @mention someone.
These patterns find them. A name typed inside a sentence is not found here: `namepseudo` replaces the names of the speakers wherever they stand."""
import re

NOT_NAMES = {'note', 'edit', 'update', 'reminder', 'warning', 'tip', 'q', 'a', 'ps', 'nb', 'important', 'question', 'answer', 'summary', 're',
             'fyi', 'todo', 'quote', 'source', 'example', 'result', 'results', 'problem', 'solution', 'step', 'steps', 'topic', 'subject'}
STAMP = r'(?:\[\s*)?\d{1,4}[/.\-]\d{1,2}[/.\-]\d{1,4},?\s+\d{1,2}:\d{2}(?::\d{2})?\s*(?:[AaPp]\.?[Mm]\.?)?(?:\s*\])?'
LABEL = re.compile(rf'^(?P<stamp>\s*{STAMP}\s*[-–—]?\s*)?(?P<name>[^\W\d_][\w.\-]*(?: [^\W\d_][\w.\-]*){{0,2}}|\w[\w.\-]{{0,29}}):\s+(?=\S)')
MENTION = re.compile(r'<@[!&]?\d{5,}>|(?<![\w@])@[\w.\-]{2,32}')


def label_of(text):
    """Who wrote a chat line, from its speaker label, or None."""
    m = LABEL.match(str(text or ''))
    if not m:
        return None
    name = m.group('name').strip()
    return None if (name.lower() in NOT_NAMES or len(name) > 40) else name


def mention_of(text):
    """Who a message answers or addresses: the first @mention in it, or None."""
    m = MENTION.search(str(text or ''))
    return m.group(0).lstrip('@').strip('<>!&@') if m else None
