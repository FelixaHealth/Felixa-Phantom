"""Telling the speakers of a recording apart: the grouping of the voice fingerprints (static/whisper/speakers.js), run with node."""
import json
import math
import random
import shutil
import subprocess
import unittest
from pathlib import Path

import recordings

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which('node')


def voice(person, spread, rng):
    """A made-up fingerprint: each person points their own way, each phrase a little off it."""
    return [(1.0 if i == person else 0.0) + rng.gauss(0, spread) for i in range(32)]


@unittest.skipUnless(NODE, 'node is not installed')
class Voices(unittest.TestCase):
    def group(self, prints, seconds, **options):
        script = ("import { groupVoices } from " + json.dumps((ROOT / 'static' / 'whisper' / 'speakers.js').as_uri()) + ";"
                  "let s=''; process.stdin.on('data', d => s += d); process.stdin.on('end', () => { const x = JSON.parse(s);"
                  "console.log(JSON.stringify(groupVoices(x.prints, x.seconds, x.options))); });")
        done = subprocess.run([NODE, '--input-type=module', '-e', script], input=json.dumps({'prints': prints, 'seconds': seconds, 'options': options}),
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_each_voice_is_one_speaker_numbered_by_who_talks_first(self):
        rng = random.Random(1)
        who = [2, 0, 2, 1, 0, 1, 2, 0]
        got = self.group([voice(p, 0.08, rng) for p in who], [3.0] * len(who))
        self.assertEqual(got, [0, 1, 0, 2, 1, 2, 0, 1])

    def test_one_voice_is_not_split(self):
        rng = random.Random(2)
        self.assertIsNone(self.group([voice(0, 0.1, rng) for _ in range(10)], [3.0] * 10))

    def test_a_short_answer_joins_the_voice_it_sounds_like_and_an_unmeasured_one_follows_its_neighbour(self):
        rng = random.Random(3)
        prints = [voice(0, 0.05, rng), voice(1, 0.05, rng), voice(0, 0.05, rng), voice(1, 0.05, rng), voice(0, 0.2, rng), None]
        self.assertEqual(self.group(prints, [3.0, 3.0, 3.0, 3.0, 0.8, 0.2]), [0, 1, 0, 1, 0, 0])

    def test_one_odd_noise_is_not_a_new_speaker(self):
        rng = random.Random(4)
        odd = [0.0] * 32
        odd[0], odd[5] = 0.4, math.sqrt(1 - 0.16)                  # a little like the first voice, not enough to be taken for it
        prints = [voice(0, 0.03, rng), voice(1, 0.03, rng), voice(0, 0.03, rng), voice(1, 0.03, rng), odd]
        self.assertEqual(self.group(prints, [4.0, 4.0, 4.0, 4.0, 1.8]), [0, 1, 0, 1, 0])

    def test_the_number_of_people_can_be_said(self):
        rng = random.Random(5)
        who = [0, 1, 2, 0, 1, 2, 0, 1, 2]
        prints = [voice(p, 0.45, rng) for p in who]                 # voices that sound so uneven that the count is in doubt
        got = self.group(prints, [4.0] * len(who), count=3)
        self.assertEqual(len(set(got)), 3)
        self.assertEqual(len(set(self.group(prints, [4.0] * len(who), count=2))), 2)
        self.assertEqual(self.group(prints, [4.0] * len(who), count=1), [0] * len(who))

    def test_said_count_is_not_spent_on_one_odd_noise(self):
        rng = random.Random(6)
        odd = [0.0] * 32
        odd[9] = 1.0                                                 # nothing like anybody: a door, a cough
        who = [0, 1, 0, 1, 0, 1]
        prints = [voice(p, 0.03, rng) for p in who] + [odd]
        got = self.group(prints, [4.0] * len(who) + [1.5], count=2)
        self.assertEqual(got[:6], [0, 1, 0, 1, 0, 1])

    def test_a_long_recording_folds_stray_groups_into_the_people_who_talk(self):
        rng = random.Random(7)
        who = [i % 3 for i in range(900)]                            # about an hour of three people
        prints = [voice(p, 0.08, rng) for p in who]
        seconds = [4.0] * len(who)
        for i in (50, 400, 401, 700):                                # a few odd phrases, a little like the first voice
            stray = [0.0] * 32
            stray[0], stray[7] = 0.4, math.sqrt(1 - 0.16)
            prints[i], who[i] = stray, 0
        got = self.group(prints, seconds)
        self.assertEqual(len(set(got)), 3)
        self.assertEqual(got, who)


class AnHourOfRecording(unittest.TestCase):
    def read(self, name):
        return (ROOT / name).read_text(encoding='utf-8')

    def test_the_window_records_sixty_minutes(self):
        self.assertIn('MAX_SECONDS = 60 * 60', self.read('static/recorder.js'))
        self.assertIn('data-rec-bar max="3600"', self.read('templates/analytics.html'))

    def test_the_page_sends_as_much_sound_as_the_app_keeps(self):
        self.assertIn(f'sound.size <= {recordings.MAX_AUDIO_BYTES}', self.read('static/voice-browser.js'))
        self.assertGreater(recordings.MAX_AUDIO_BYTES, 60 * 60 * 32000 // 8 * 2)      # an hour at the rate asked for, with room to spare

    def test_an_unsaved_recording_keeps_the_page_when_the_visit_is_dropped(self):
        self.assertIn('window.PhantomHold && window.PhantomHold()', self.read('static/vault.js'))
        self.assertIn('window.PhantomHold = held', self.read('static/recorder.js'))

if __name__ == '__main__':
    unittest.main()
