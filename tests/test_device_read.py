"""Two things the person's browser reads before anything is sent: a copy of the Apple Messages database (one chosen chat) and screenshots of a chat.

The database reader and the picture clean-up are JavaScript and are run here with Node (skipped where there is no Node); what the server makes of the
result is tested through the app. All names, numbers and messages below are made up."""
import datetime
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault('FELIXA_DATA_DIR', tempfile.mkdtemp())

import text_data  # noqa: E402
from tests.test_app import AppCase, flash  # noqa: E402
from vibe_check import screens  # noqa: E402
from vibe_check.office import REFUSALS  # noqa: E402

STATIC = Path(__file__).resolve().parent.parent / 'static'
NODE = shutil.which('node')
TODAY = datetime.date(2026, 12, 22)


def node(script, *args):
    run = subprocess.run([NODE, '-e', script, *map(str, args)], capture_output=True, text=True, encoding='utf-8', timeout=60)
    if run.returncode:
        raise AssertionError(run.stderr)
    return json.loads(run.stdout)


def nanoseconds(*when):
    """A date the way chat.db keeps it: nanoseconds since 2001."""
    moment = datetime.datetime(*when, tzinfo=datetime.timezone.utc) - datetime.datetime(2001, 1, 1, tzinfo=datetime.timezone.utc)
    return int(moment.total_seconds()) * 10**9


def archived(text):
    """The part of a typedstream that holds the words of a message whose `text` column is empty."""
    data = text.encode()
    length = bytes([len(data)]) if len(data) < 128 else b'\x81' + len(data).to_bytes(2, 'little')
    return b'\x04\x0bstreamtyped\x81\xe8\x03\x84\x01@\x84\x84\x84\x12NSAttributedString\x00\x84\x84\x08NSObject\x00\x85\x92\x84\x84\x84\x08NSString\x01\x94\x84\x01+' + length + data + b'\x86'


def make_chat_db(folder: Path):
    """chat.db and chat.db-wal with three chats. The two newest messages are only in the log, as on a Mac where Messages is running."""
    work = folder / 'work.db'
    con = sqlite3.connect(work)
    con.execute('PRAGMA page_size=1024')
    con.execute('PRAGMA journal_mode=WAL')
    con.execute('PRAGMA wal_autocheckpoint=0')
    con.execute('CREATE TABLE handle (ROWID INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT)')
    con.execute('CREATE TABLE chat (ROWID INTEGER PRIMARY KEY AUTOINCREMENT, chat_identifier TEXT, display_name TEXT)')
    con.execute('CREATE TABLE message (ROWID INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, attributedBody BLOB, handle_id INTEGER, date INTEGER, is_from_me INTEGER, associated_message_type INTEGER)')
    con.execute('CREATE TABLE chat_message_join (chat_id INTEGER, message_id INTEGER, PRIMARY KEY (chat_id, message_id))')

    def add(chat, text, who, when, me=0, reaction=0, body=None):
        row = con.execute('INSERT INTO message(text,attributedBody,handle_id,date,is_from_me,associated_message_type) VALUES(?,?,?,?,?,?)', (text, body, who, when, me, reaction))
        con.execute('INSERT INTO chat_message_join VALUES(?,?)', (chat, row.lastrowid))

    for number in ('+15555550101', '+15555550102', 'made.up@example.com'):
        con.execute('INSERT INTO handle(id) VALUES(?)', (number,))
    for identifier, name in (('a', 'Weekend football'), ('b', 'Made Up Group'), ('c', '')):
        con.execute('INSERT INTO chat(chat_identifier,display_name) VALUES(?,?)', (identifier, name))
    for i in range(300):                                   # enough rows that the table needs more than one page
        add(1, f'Filler message {i} about the pitch booking', 1 if i % 3 else 2, nanoseconds(2026, 3, 1) + i * 60 * 10**9, me=1 if i % 5 == 0 else 0)
    add(2, 'Can you cover Saturday?', 1, nanoseconds(2026, 11, 2, 18, 0))
    add(2, None, 0, nanoseconds(2026, 11, 2, 18, 1), me=1, body=archived("No, sorry. I can't this week."))
    add(2, 'Loved “No, sorry.”', 1, nanoseconds(2026, 11, 2, 18, 2), reaction=2000)
    add(2, 'You owe me this one. ' + 'And another thing. ' * 120, 3, nanoseconds(2026, 11, 2, 18, 3))       # longer than a page
    add(2, '\ufffc', 1, nanoseconds(2026, 11, 2, 18, 4))  # a picture with no words
    add(3, 'Are we still on for lunch?', 3, nanoseconds(2026, 9, 9))
    con.commit()
    con.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    add(2, 'Please stop asking.', 0, nanoseconds(2026, 12, 20, 9, 30), me=1)
    add(2, 'Fine. I will ask again after the weekend.', 1, nanoseconds(2026, 12, 20, 9, 31))
    con.commit()
    shutil.copy(work, folder / 'chat.db')
    shutil.copy(str(work) + '-wal', folder / 'chat.db-wal')
    con.close()


READ_DB = """
const fs = require('fs'), db = require(process.argv[1]);
const main = fs.readFileSync(process.argv[2]), wal = process.argv[3] ? fs.readFileSync(process.argv[3]) : null;
const opened = db.open(new Uint8Array(main), wal ? new Uint8Array(wal) : null);
const list = db.chats(opened);
const chosen = list.find((c) => c.count < 10 && c.count > 1);
process.stdout.write(JSON.stringify({ list, messages: db.messages(opened, chosen.id, 5000), newest: db.messages(opened, chosen.id, 2) }));
"""


@unittest.skipUnless(NODE, 'Node is needed to run the reader that works in the browser')
class AppleMessagesInTheBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            make_chat_db(Path(d))
            cls.both = node(READ_DB, STATIC / 'chatdb.js', Path(d, 'chat.db'), Path(d, 'chat.db-wal'))
            cls.main_only = node(READ_DB, STATIC / 'chatdb.js', Path(d, 'chat.db'))

    def test_the_list_holds_counts_and_dates_and_nothing_that_names_anyone(self):
        self.assertEqual([c['count'] for c in self.both['list']], [5, 1, 300])                  # newest chat first
        self.assertEqual(set(self.both['list'][0]), {'id', 'count', 'people', 'from', 'to'})
        said = json.dumps(self.both)
        for private in ('Weekend football', 'Made Up Group', '+15555550101', 'made.up@example.com'):
            self.assertNotIn(private, said)

    def test_only_the_chosen_chat_is_read_oldest_first_without_reactions_or_empty_messages(self):
        messages = self.both['messages']
        self.assertEqual([m['text'][:22] for m in messages], ['Can you cover Saturday', "No, sorry. I can't thi", 'You owe me this one. A', 'Please stop asking.', 'Fine. I will ask again'])
        self.assertGreater(len(messages[2]['text']), 2000)
        self.assertEqual([m['sender'] for m in messages], ['zzspk0001', 'zzspk0002', 'zzspk0003', 'zzspk0002', 'zzspk0001'])
        self.assertRegex(messages[0]['timestamp'], r'^2026-11-0[23] \d\d:\d\d:00$')
        self.assertEqual([m['text'] for m in self.both['newest']], ['Please stop asking.', 'Fine. I will ask again after the weekend.'])

    def test_messages_still_in_the_log_need_the_log(self):
        self.assertEqual(self.main_only['list'][0]['count'], 3)


@unittest.skipUnless(NODE, 'Node is needed to run the picture clean-up that works in the browser')
class PictureCleanUp(unittest.TestCase):
    def test_white_words_on_a_coloured_bubble_and_dark_words_on_white_both_come_out_dark_on_white(self):
        script = """
const { flatten } = require(process.argv[1]);
const W = 320, H = 200, px = new Uint8ClampedArray(W * H * 4);
const box = (x0, y0, x1, y1, c) => { for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) px.set([c[0], c[1], c[2], 255], (y * W + x) * 4); };
box(0, 0, W, H, [255, 255, 255]);
box(20, 20, 200, 90, [10, 100, 250]);       // a blue bubble
box(50, 50, 56, 66, [255, 255, 255]);       // a stroke of a white letter in it
box(50, 130, 56, 146, [0, 0, 0]);           // a stroke of a black letter on the white page
flatten(px, W, H);
const at = (x, y) => px[(y * W + x) * 4];
process.stdout.write(JSON.stringify({ whiteLetter: at(52, 58), bubble: at(120, 40), blackLetter: at(52, 138), page: at(250, 160) }));
"""
        seen = node(script, STATIC / 'flatten.js')
        self.assertLess(seen['whiteLetter'], 60)
        self.assertLess(seen['blackLetter'], 60)
        self.assertGreater(seen['bubble'], 220)
        self.assertGreater(seen['page'], 220)


class BehindTheWebsite(unittest.TestCase):
    """The website serves the app under /phantom/app and moves "/" links in every script there (site/web/serve.py of Felixa Hermit). In a library that is
    not a link: it broke the text reader, which then waited for ever. The reader's scripts must hold nothing the website would change."""

    def test_the_website_changes_nothing_in_the_scripts_of_the_readers(self):
        words = 'analysis|ask|dashboard|demo|go|health|login|logout|new|search|settings|update|vault|static|v'
        rules = (re.compile(r"""["'`(=]/(""" + words + r""")(?=[/?#"'`)\s&]|$)"""),                      # PH_PATH there
                 re.compile(r"""((href|action)=["']|location\.(href\s*=|replace\()\s*["']|\|\|\s*["']|:\s*["'])/(?=["'])"""))       # PH_ROOT there
        scripts = sorted(STATIC.glob('ocr/*.js')) + [STATIC / n for n in ('device-read.js', 'chatdb.js', 'flatten.js')]
        self.assertGreaterEqual(len(scripts), 6)
        for path in scripts:
            text = path.read_text(encoding='utf-8')
            for rule in rules:
                found = rule.search(text)
                self.assertIsNone(found, found and f'{path.name}: {text[max(0, found.start() - 60):found.end() + 20]!r} (write the slash as \\x2f)')


# ---- what the server makes of the words found in screenshots ------------------------
def line(text, x, y, height=44, confidence=95):
    """One line as the browser sends it: every word with its box."""
    out, at = [], x
    for word in text.split():
        width = 24 * len(word)
        out.append([word, confidence, at, y, at + width, y + height])
        at += width + 14
    return out


def pictures(*lines):
    return {'schema': screens.SCHEMA, 'pages': [{'width': 1170, 'height': 2532, 'lines': list(lines)}]}


CHAT = pictures(line('Can you cover Saturday?', 80, 500), line('No, sorry. I cannot.', 640, 660), line('Come on, you owe', 80, 830), line('me this one.', 80, 892),
                line('I said no.', 850, 1050))


class WordsIntoMessages(unittest.TestCase):
    def test_bubbles_and_sides_are_rebuilt(self):
        found = screens.messages(CHAT, TODAY)
        self.assertEqual([m['text'] for m in found], ['Can you cover Saturday?', 'No, sorry. I cannot.', 'Come on, you owe me this one.', 'I said no.'])
        self.assertEqual([m['sender'] for m in found], [screens.LEFT, screens.RIGHT, screens.LEFT, screens.RIGHT])
        self.assertEqual({m['timestamp'] for m in found}, {''})

    def test_marks_read_out_of_ticks_and_edges_are_cleared_and_a_bar_can_be_the_letter_i(self):
        def cleaned(*words):
            boxes, at = [], 0
            for text, confidence in words:
                boxes.append((text, confidence, at, 0, at + 20 * len(text), 40))
                at += 20 * len(text) + 12
            return ' '.join(w[0] for w in screens.clean_line(boxes))
        self.assertEqual(cleaned(('Fine.', 95), ('|', 69), ('will', 96)), 'Fine. I will')
        self.assertEqual(cleaned(('|', 76), ('think', 96), ('so.', 96)), 'I think so.')
        self.assertEqual(cleaned(('|', 89), ('Ok', 95)), 'Ok')                                   # the edge of a bubble
        self.assertEqual(cleaned(('Ok,', 95), ('that', 90), ('19:06', 58), ('w', 58)), 'Ok, that 19:06')
        self.assertEqual(cleaned(('10:40w', 73)), '10:40')
        self.assertEqual(cleaned(('19:1', 68)), '')                                              # a time cut short
        self.assertEqual(cleaned(('2:1', 96)), '2:1')                                            # a score is a message
        self.assertEqual(cleaned(('pomogłem', 90), ('ci', 3)), 'pomogłem ci')                    # a small word, faintly read
        self.assertEqual(cleaned(('LJ', 30)), '')

    def test_a_line_without_tall_or_hanging_letters_does_not_cut_a_bubble_in_two(self):
        # what the reader gave for one wrapped bubble: the first line has no letter below the line, so its box ends early
        wrapped = pictures(line('Who took the bibs?', 80, 500, 54), line('Not me, I left them.', 640, 660, 52), line('Fair? You lost the cones last month', 80, 1437, 44),
                           line('too, and you never owned up.', 80, 1515, 54), line('I will bring new ones.', 640, 1700, 52))
        self.assertIn('Fair? You lost the cones last month too, and you never owned up.', [m['text'] for m in screens.messages(wrapped, TODAY)])

    def test_what_is_not_a_payload_of_words_gives_nothing(self):
        for bad in ({}, {'pages': 'x'}, {'pages': [1, {'width': 0, 'height': 1, 'lines': []}]}, pictures([['a', 'b']], 'x', [None]),
                    {'pages': [{'width': 'wide', 'height': 1, 'lines': []}]}):
            self.assertEqual(screens.messages(bad, TODAY), [], bad)


class ThroughTheApp(AppCase):
    def upload(self, aid, name, data, kind='application/json'):
        return self.client.post(f'/analysis/{aid}/upload', files=[('files', (name, data, kind))])

    def test_a_chosen_chat_is_stored_without_names_or_numbers(self):
        aid = self.new_analysis()
        chat = {'channel': 'Apple Messages', 'messages': [
            {'sender': 'zzspk0001', 'text': 'Call me on +1 555 555 0199 tonight', 'timestamp': '2026-11-02 18:00:00'},
            {'sender': 'zzspk0002', 'text': 'No.', 'timestamp': '2026-11-02 18:01:00'}]}
        self.assertIn('Imported 2', flash(self.upload(aid, 'Apple Messages.json', json.dumps(chat))))
        units = self.store.units_for(aid)
        self.assertEqual({u['source_label'] for u in units}, {'Apple Messages'})
        said = json.dumps([dict(u) for u in units])
        self.assertNotIn('zzspk', said)
        self.assertNotIn('555 0199', said)

    def test_the_words_of_screenshots_become_messages_of_two_people(self):
        aid = self.new_analysis()
        self.assertIn('Imported 4', flash(self.upload(aid, 'Screenshots.json', json.dumps(CHAT))))
        units = self.store.units_for(aid)
        self.assertEqual({u['source_label'] for u in units}, {'Screenshots'})
        self.assertEqual(len({u['sender'] for u in units}), 2)
        self.assertNotIn('zzside', json.dumps([dict(u) for u in units]))

    def test_pictures_without_a_message_say_so(self):
        aid = self.new_analysis()
        self.assertIn('No messages were found in the screenshots', flash(self.upload(aid, 'Screenshots.json', json.dumps(pictures()))))
        self.assertEqual(self.store.count_units(aid), 0)

    def test_the_server_itself_takes_neither_the_picture_nor_the_database(self):
        self.assertIn('picture', REFUSALS['.png'])
        aid = self.new_analysis()
        for name, data in (('shot.png', b'\x89PNG\r\n\x1a\n' + bytes(64)), ('chat.db', b'SQLite format 3\0' + bytes(512))):
            said = flash(self.upload(aid, name, data, 'application/octet-stream'))
            self.assertNotIn('Imported', said, name)
        self.assertEqual(self.store.count_units(aid), 0)

    def test_the_page_carries_the_reader_the_cards_and_the_language_choice(self):
        aid = self.new_analysis()
        page = self.client.get(f'/analysis/{aid}/analytics').text
        for part in ('/static/device-read.js?v=', 'data-max-units="', 'data-pic-lang', 'Screenshots', 'iMessage and SMS', 'Names and numbers are not shown or kept.'):
            self.assertIn(part, page)
        for name in ('device-read.js', 'chatdb.js', 'flatten.js', 'ocr/tesseract.min.js', 'ocr/worker.min.js', 'ocr/tesseract-core-simd-lstm.wasm.js'):
            r = self.client.get('/static/' + name)
            self.assertEqual(r.status_code, 200, name)
        policy = self.client.get('/static/ocr/worker.min.js').headers['content-security-policy']
        script_src = next(p for p in policy.split(';') if p.strip().startswith('script-src'))
        self.assertNotIn('unsafe-inline', script_src)
        self.assertNotIn('jsdelivr', policy)                    # nothing is fetched from another site by the page

    def test_only_the_listed_language_files_are_served_and_each_is_fetched_once(self):
        class Reply:
            def __init__(self):
                self.data = [b'words', b'']

            def read(self, n):
                return self.data.pop(0)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'FELIXA_TEXT_DATA_DIR': d}), mock.patch('urllib.request.urlopen', return_value=Reply()) as fetch:
            for bad in ('xxx.traineddata.gz', 'eng.traineddata', '..%2Fapp.py'):
                self.assertEqual(self.client.get('/text-data/' + bad).status_code, 404, bad)
            fetch.assert_not_called()
            for _ in range(2):
                self.assertEqual(self.client.get('/text-data/eng.traineddata.gz').content, b'words')
            self.assertEqual(fetch.call_count, 1)
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'FELIXA_TEXT_DATA_DIR': d}), mock.patch('urllib.request.urlopen', side_effect=OSError('offline')):
            self.assertEqual(self.client.get('/text-data/pol.traineddata.gz').status_code, 404)
            self.assertEqual(list(Path(d).iterdir()), [])
        self.assertEqual(set(text_data.LANGUAGES), set(__import__('re').findall(r'<option value="(\w+)"', (STATIC.parent / 'templates' / '_pic_language.html').read_text(encoding='utf-8'))))


if __name__ == '__main__':
    unittest.main()
