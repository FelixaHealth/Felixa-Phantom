// Speech-to-text writes words even where nobody spoke: "you" for silence, "Thank you." for a faint hiss. So the long stretches that hold no voice are
// taken out before the model hears the recording, and the times of its sentences are put back afterwards. A voice rises and falls all the time,
// syllable by syllable; silence has no level at all, and hiss or hum stays level.
const RATE = 16000, FRAME = 480;      // 30 ms
const FLOOR = 0.0003;                 // quieter than this (about -70 dB) is digital silence, not a quiet voice
const SWING = 1.6;                    // the loud moments are at least this much (4 dB) over the quiet ones: speech is, even in a noise as loud as itself
const WINDOW = 33, STEP = 8, ENOUGH = 8;      // frames: about a second is judged, every quarter second, and needs a quarter second of sound
const AROUND = 0.25 * RATE, GAP = 1.5 * RATE; // kept on each side of a voice; a quiet moment shorter than the gap stays as it is

// The level of each frame, without the low rumble of a room.
function levelsOf(audio) {
  const levels = new Float32Array(Math.floor(audio.length / FRAME));
  let before = audio.length ? audio[0] : 0, out = 0;
  for (let f = 0; f < levels.length; f++) {
    let energy = 0;
    for (let i = f * FRAME; i < (f + 1) * FRAME; i++) { out = audio[i] - before + 0.95 * out; before = audio[i]; energy += out * out; }
    levels[f] = Math.sqrt(energy / FRAME);
  }
  return levels;
}

// Where somebody could be speaking: [from, to] in samples, in order.
function voiced(audio) {
  const levels = levelsOf(audio), found = [];
  for (let f = 0; f < levels.length; f += STEP) {
    const sound = levels.slice(f, f + WINDOW).filter((level) => level > FLOOR).sort();
    if (sound.length < ENOUGH) continue;
    const at = (share) => sound[Math.floor(share * (sound.length - 1))];
    if (at(0.95) < SWING * at(0.2)) continue;
    const from = Math.max(0, f * FRAME - AROUND), to = Math.min(audio.length, (f + WINDOW) * FRAME + AROUND);
    const last = found[found.length - 1];
    if (last && from - last[1] < GAP) last[1] = to; else found.push([from, to]);
  }
  return found;
}

// The voiced stretches moved together at the front of `audio` itself (an hour of sound is too big to hold twice on a phone). `spoken` is that front,
// empty when nobody spoke; `at` turns a time in it back into the time in the recording (`ending` for the end of something).
export function heard(audio) {
  const pieces = [];
  let length = 0;
  for (const [from, to] of voiced(audio)) {
    pieces.push({ now: length / RATE, was: from / RATE, seconds: (to - from) / RATE });
    if (from !== length) audio.copyWithin(length, from, to);
    length += to - from;
  }
  function at(time, ending) {
    let piece = pieces[0];
    for (const next of pieces) { if (ending ? next.now < time : next.now <= time) piece = next; else break; }
    return piece ? piece.was + Math.max(0, Math.min(time - piece.now, piece.seconds)) : 0;
  }
  return { spoken: audio.subarray(0, length), at };
}
