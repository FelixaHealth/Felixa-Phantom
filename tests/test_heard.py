"""The speech model never hears the long silences of a recording, so it cannot write words over them (static/whisper/heard.js), run with node."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which('node')

# Made in the page's language, at 16 kHz.
SOUNDS = '''
const R = 16000; let seed = 7;
const rnd = () => (seed = (seed * 48271) % 2147483647) / 2147483647;
const gauss = () => Math.sqrt(-2 * Math.log(rnd())) * Math.cos(2 * Math.PI * rnd());
const make = (seconds, f) => Float32Array.from({ length: seconds * R }, (_, i) => f(i / R));
const voice = (t) => Math.max(0, Math.sin(2 * Math.PI * 3 * t)) * (Math.sin(2 * Math.PI * 220 * t) + 0.5 * Math.sin(2 * Math.PI * 660 * t));      // syllables
const kept = (a) => heard(a).spoken.length / R;
const sounds = {
  silence: make(4, () => 0),
  hiss: make(4, () => gauss() * 0.002),
  loud_hiss: make(4, () => gauss() * 0.02),
  hum: make(4, (t) => 0.01 * Math.sin(2 * Math.PI * 50 * t)),
  hiss_after_dead_silence: make(5, (t) => (t > 0.25 && t < 4.25 ? gauss() * 0.002 : 0)),
  voice: make(4, (t) => 0.2 * voice(t)),
  very_quiet_voice: make(4, (t) => 0.002 * voice(t)),
  voice_over_noise: make(4, (t) => 0.1 * voice(t) + gauss() * 0.02),
};
const seconds = Object.fromEntries(Object.entries(sounds).map(([n, a]) => [n, kept(a)]));
// 2 s of voice at 10 s and 2 s more at 40 s, in a minute that is otherwise a faint hiss
const talk = make(60, (t) => ((t >= 10 && t < 12) || (t >= 40 && t < 42) ? 0.2 * voice(t) : gauss() * 0.0005));
const original = talk.slice();
const { spoken, at } = heard(talk);
const half = spoken.length / R / 2;
const same = (n, w) => original[Math.round(w * R)] === spoken[Math.round(n * R)];
console.log(JSON.stringify({ seconds, total: spoken.length / R, first: at(0), second: at(half + 0.5), end: at(spoken.length / R, true),
  moved: same(half + 0.5, at(half + 0.5)), short_pause: kept(make(6, (t) => (t < 2 || t > 3 ? 0.2 * voice(t) : 0))), nobody: heard(make(2, () => 0)).at(1) }));
'''


@unittest.skipUnless(NODE, 'node is not installed')
class Heard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = 'import { heard } from ' + json.dumps((ROOT / 'static' / 'whisper' / 'heard.js').as_uri()) + ';' + SOUNDS
        done = subprocess.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
        assert done.returncode == 0, done.stderr
        cls.got = json.loads(done.stdout)

    def test_nothing_is_left_of_silence_hiss_or_hum(self):
        for sound in ('silence', 'hiss', 'loud_hiss', 'hum', 'hiss_after_dead_silence'):
            self.assertEqual(self.got['seconds'][sound], 0, sound)
        self.assertEqual(self.got['nobody'], 0)

    def test_a_voice_stays_whole_quiet_or_in_noise(self):
        for sound in ('voice', 'very_quiet_voice', 'voice_over_noise'):
            self.assertGreater(self.got['seconds'][sound], 3.9, sound)
        self.assertGreater(self.got['short_pause'], 5.9)

    def test_long_silences_go_and_the_times_are_put_back(self):
        got = self.got
        self.assertLess(got['total'], 9)                      # two stretches of 2 s with a little around each, not a minute
        self.assertTrue(8.5 < got['first'] <= 10, got['first'])
        self.assertTrue(38.5 < got['second'] < 42, got['second'])
        self.assertTrue(42 <= got['end'] < 43.5, got['end'])
        self.assertTrue(got['moved'])                         # the sound at that time is the sound that was there

    def test_the_speech_worker_uses_it(self):
        worker = (ROOT / 'static' / 'whisper' / 'worker.js').read_text(encoding='utf-8')
        self.assertIn("from './heard.js'", worker)
        self.assertIn('transcribe(asr, spoken,', worker)
        self.assertIn('at(p.start)', worker)
