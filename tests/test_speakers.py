"""Telling the speakers of a recording apart: the grouping of the voice fingerprints (static/whisper/speakers.js), run with node."""
import json
import math
import random
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which('node')


def voice(person, spread, rng):
    """A made-up fingerprint: each person points their own way, each phrase a little off it."""
    return [(1.0 if i == person else 0.0) + rng.gauss(0, spread) for i in range(32)]


@unittest.skipUnless(NODE, 'node is not installed')
class Voices(unittest.TestCase):
    def group(self, prints, seconds):
        script = ("import { groupVoices } from " + json.dumps((ROOT / 'static' / 'whisper' / 'speakers.js').as_uri()) + ";"
                  "let s=''; process.stdin.on('data', d => s += d); process.stdin.on('end', () => { const x = JSON.parse(s);"
                  "console.log(JSON.stringify(groupVoices(x.prints, x.seconds))); });")
        done = subprocess.run([NODE, '--input-type=module', '-e', script], input=json.dumps({'prints': prints, 'seconds': seconds}),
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


if __name__ == '__main__':
    unittest.main()
