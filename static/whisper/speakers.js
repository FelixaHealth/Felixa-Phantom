// Who is speaking in a recording, worked out on this device. groupVoices (below) is the usual way: the voice model in worker.js gives each phrase a
// fingerprint of the voice. labelSpeakers needs no model and is the fallback when that model cannot be loaded. For each phrase Whisper found, this measures the voice (its pitch and the shape of its sound, MFCC) and groups phrases that sound alike:
// "Speaker 1", "Speaker 2" ... in the order they first speak. It can mix up voices that sound alike, so the page calls them a best guess.
// labelSpeakers(audio, segments) -> an array with one number per segment (0 = Speaker 1), or null when the recording sounds like one person.

const SR = 16000, FRAME = 400, HOP = 160, NFFT = 512, NMEL = 26, NCEP = 13;
const MIN_SECONDS = 0.8;            // shorter phrases are too short to measure a voice: they take the label of their nearest phrase
const GROUP_SECONDS = 1.5;          // a phrase must be this long to start a speaker of its own; a shorter one joins the speaker it sounds most like
const MAX_SPEAKERS = 6;
const JOIN_BELOW = 3.0;             // two groups closer than this (average distance) are the same voice; tuned on recordings of several voices (same voice: 1 to 3, different voices: 4 to 6)
const PITCH_WEIGHT = 2.2;           // one octave of pitch difference counts as this much distance

const hamming = new Float32Array(FRAME).map((_, i) => 0.54 - 0.46 * Math.cos((2 * Math.PI * i) / (FRAME - 1)));

function fft(re, im) {              // in place, length a power of two
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = (-2 * Math.PI) / len, wr = Math.cos(ang), wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let cr = 1, ci = 0;
      for (let k = 0; k < len / 2; k++) {
        const a = i + k, b = a + len / 2;
        const tr = re[b] * cr - im[b] * ci, ti = re[b] * ci + im[b] * cr;
        re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti;
        const nr = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = nr;
      }
    }
  }
}

const mel = (hz) => 2595 * Math.log10(1 + hz / 700);
const unmel = (m) => 700 * (10 ** (m / 2595) - 1);
const filters = (() => {            // triangular mel filters over the first half of the spectrum
  const pts = Array.from({ length: NMEL + 2 }, (_, i) => unmel((mel(SR / 2) * i) / (NMEL + 1)));
  const bins = pts.map((hz) => Math.floor(((NFFT + 1) * hz) / SR));
  return Array.from({ length: NMEL }, (_, m) => {
    const f = new Float32Array(NFFT / 2 + 1);
    for (let k = bins[m]; k < bins[m + 1]; k++) f[k] = (k - bins[m]) / Math.max(1, bins[m + 1] - bins[m]);
    for (let k = bins[m + 1]; k < bins[m + 2]; k++) f[k] = (bins[m + 2] - k) / Math.max(1, bins[m + 2] - bins[m + 1]);
    return f;
  });
})();
const dct = Array.from({ length: NCEP }, (_, c) => Float32Array.from({ length: NMEL }, (_, m) => Math.cos((Math.PI * c * (m + 0.5)) / NMEL)));

function pitch(frame) {             // Hz of the strongest repeat in 70..400 Hz, or 0 when the frame is not voiced
  const lo = Math.floor(SR / 400), hi = Math.floor(SR / 70);
  let zero = 0;
  for (let i = 0; i < frame.length; i++) zero += frame[i] * frame[i];
  if (zero < 1e-9) return 0;
  let best = 0, bestLag = 0;
  for (let lag = lo; lag <= hi; lag++) {
    let s = 0;
    for (let i = 0; i + lag < frame.length; i++) s += frame[i] * frame[i + lag];
    if (s > best) { best = s; bestLag = lag; }
  }
  return best / zero > 0.35 ? SR / bestLag : 0;
}

function features(audio, start, end) {   // [12 MFCC means, log2 pitch] of the speech inside [start, end] seconds, or null
  const pad = Math.min(0.25, 0.12 * (end - start));      // a phrase's edges are the least certain, and may hold the other speaker's last or first word
  start += pad; end -= pad;
  const a = Math.max(0, Math.floor(start * SR)), b = Math.min(audio.length, Math.floor(Math.min(end, start + 30) * SR));
  if (b - a < MIN_SECONDS * SR) return null;
  const frames = [];
  for (let p = a; p + FRAME <= b; p += HOP) {
    let e = 0;
    for (let i = 0; i < FRAME; i++) e += audio[p + i] * audio[p + i];
    frames.push({ p, e });
  }
  if (frames.length < 10) return null;
  const sorted = frames.map((f) => f.e).sort((x, y) => x - y);
  const gate = 0.06 * sorted[Math.floor(sorted.length * 0.9)];
  const voiced = frames.filter((f) => f.e > gate);
  if (voiced.length < 8) return null;
  const sum = new Float64Array(NCEP), pitches = [];
  const re = new Float32Array(NFFT), im = new Float32Array(NFFT), x = new Float32Array(FRAME);
  for (const f of voiced) {
    for (let i = 0; i < FRAME; i++) x[i] = (audio[f.p + i] - (i ? 0.97 * audio[f.p + i - 1] : 0)) * hamming[i];
    re.fill(0); im.fill(0); re.set(x); fft(re, im);
    const power = new Float32Array(NFFT / 2 + 1).map((_, k) => re[k] * re[k] + im[k] * im[k]);
    const logmel = filters.map((flt) => { let s = 0; for (let k = 0; k < flt.length; k++) s += flt[k] * power[k]; return Math.log(s + 1e-10); });
    for (let c = 0; c < NCEP; c++) { let s = 0; for (let m = 0; m < NMEL; m++) s += dct[c][m] * logmel[m]; sum[c] += s; }
    const hz = pitch(audio.subarray(f.p, f.p + FRAME));
    if (hz) pitches.push(hz);
  }
  const mfcc = Array.from(sum).slice(1).map((v) => v / voiced.length);
  pitches.sort((m, n) => m - n);
  const f0 = pitches.length >= 5 ? Math.log2(pitches[Math.floor(pitches.length / 2)]) : null;
  return { mfcc, f0 };
}

function distance(u, v) {
  let s = 0;
  for (let i = 0; i < u.mfcc.length; i++) s += (u.mfcc[i] - v.mfcc[i]) ** 2;
  let d = Math.sqrt(s) / 6;         // 6 is about how far two different voices sit apart in the first twelve coefficients
  if (u.f0 !== null && v.f0 !== null) d = Math.hypot(d, (PITCH_WEIGHT * (u.f0 - v.f0)));
  return d;
}

export function labelSpeakers(audio, segments, options = {}) {
  const join = options.join ?? JOIN_BELOW;
  const feats = segments.map((s) => (s.end > s.start ? features(audio, s.start, s.end) : null));
  const long = (i) => segments[i].end - segments[i].start >= GROUP_SECONDS;
  const known = feats.map((f, i) => (f && long(i) ? i : -1)).filter((i) => i >= 0);
  if (known.length < 2) return null;
  let groups = known.map((i) => ({ members: [i] }));
  const between = (g, h) => { let s = 0; for (const i of g.members) for (const j of h.members) s += distance(feats[i], feats[j]); return s / (g.members.length * h.members.length); };
  for (;;) {                        // join the two closest groups until none are alike enough, never leaving more than MAX_SPEAKERS
    let bi = -1, bj = -1, bd = Infinity;
    for (let i = 0; i < groups.length; i++) for (let j = i + 1; j < groups.length; j++) { const d = between(groups[i], groups[j]); if (d < bd) { bd = d; bi = i; bj = j; } }
    if (bi < 0 || (bd > join && groups.length <= MAX_SPEAKERS)) break;
    groups[bi].members.push(...groups[bj].members);
    groups.splice(bj, 1);
  }
  if (groups.length < 2) return null;
  return spread(segments.length, groups.map((g) => g.members), (i) => !!feats[i],
    (i, members) => members.reduce((a, j) => a + distance(feats[i], feats[j]), 0) / members.length);
}

// From groups of long phrases to one speaker number for every phrase. measured(i): the phrase has a voice of its own to compare; far(i, members): how
// unlike a group it sounds (the less the closer).
function spread(count, groups, measured, far) {
  const label = new Array(count).fill(-1);
  groups.forEach((members, n) => members.forEach((i) => { label[i] = n; }));
  for (let i = 0; i < count; i++) {      // a short phrase joins the speaker it sounds most like
    if (label[i] >= 0 || !measured(i)) continue;
    let best = -1, bd = Infinity;
    groups.forEach((members, n) => { const d = far(i, members); if (d < bd) { bd = d; best = n; } });
    label[i] = best;
  }
  for (let i = 0; i < count; i++) {      // a phrase too short to measure follows the phrase before it, or the one after
    if (label[i] >= 0) continue;
    let near = -1;
    for (let k = 1; k < count && near < 0; k++) { if (label[i - k] >= 0) near = label[i - k]; else if (label[i + k] >= 0) near = label[i + k]; }
    label[i] = near < 0 ? 0 : near;
  }
  const order = [];                 // "Speaker 1" is whoever speaks first
  for (const l of label) if (!order.includes(l)) order.push(l);
  return label.map((l) => order.indexOf(l));
}

// The better method, used when the voice model is there (worker.js): it gives each phrase a fingerprint of the voice, and phrases whose fingerprints
// point the same way are one speaker. prints: a list of numbers per phrase, or null; seconds: each phrase's length. Same answer as labelSpeakers.
// options.count: how many people spoke, when the person in front of the screen says so.
const VOICE_ALIKE = 0.38;           // cosine similarity: two groups of phrases at least this alike are one speaker (tuned on 26 real readers; at 0.5 one person was often heard as two)
const VOICE_MAX = MAX_SPEAKERS;     // the recording window offers this many to choose from
const VOICE_SEED = 1.5;             // seconds: a phrase this long can start a speaker of its own; a shorter one joins the speaker it sounds most like
const VOICE_PHRASES = 600;          // an hour of talk is a thousand phrases or more: the longest this many set out the speakers, the rest join them
const LITTLE_SECONDS = 3;           // a "speaker" with a single phrase shorter than this is more likely an odd one (a laugh, noise, two voices at once) ...
const LITTLE_SHARE = 0.04;          // ... and in a long recording so is one heard for less than this share of the talk (at most LITTLE_MOST seconds) ...
const LITTLE_MOST = 30;
const LITTLE_ALIKE = 0.1;           // ... so it joins the speaker it sounds most like, unless it sounds nothing like any of them

export function groupVoices(prints, seconds, options = {}) {
  const alike = options.alike ?? VOICE_ALIKE, seed = options.seed ?? VOICE_SEED, near = options.near ?? LITTLE_ALIKE, share = options.share ?? LITTLE_SHARE;
  const count = options.count > 0 ? Math.min(VOICE_MAX, Math.floor(options.count)) : 0;
  if (count === 1) return prints.map(() => 0);
  const units = prints.map((p) => {
    if (!p || !p.length) return null;
    let n = 0;
    for (const v of p) n += v * v;
    n = Math.sqrt(n) || 1;
    return Float32Array.from(p, (v) => v / n);
  });
  const dot = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; };
  let long = units.map((u, i) => (u && seconds[i] >= seed ? i : -1)).filter((i) => i >= 0);
  if (count && long.length < count) long = units.map((u, i) => (u ? i : -1)).filter((i) => i >= 0);
  if (long.length > VOICE_PHRASES) long = long.sort((a, b) => seconds[b] - seconds[a]).slice(0, VOICE_PHRASES).sort((a, b) => a - b);
  if (long.length < 2) return null;
  const total = long.reduce((s, i) => s + seconds[i], 0);
  const little = Math.max(options.little ?? LITTLE_SECONDS, Math.min(LITTLE_MOST, share * total));
  const n = long.length;
  const sim = long.map((i) => Float64Array.from(long, (j) => dot(units[i], units[j])));
  // join the two most alike groups (by the average over their phrases), over and over, keeping the order of the joins
  const size = long.map(() => 1), heard = long.map((i) => seconds[i]), alive = long.map(() => true), joins = [];
  let groups = n, big = heard.filter((h) => h >= little).length;
  const states = [{ groups, big }];
  const table = sim.map((row) => row.slice());
  while (groups > 1) {
    let bi = -1, bj = -1, bs = -Infinity;
    for (let i = 0; i < n; i++) {
      if (!alive[i]) continue;
      const row = table[i];
      for (let j = i + 1; j < n; j++) if (row[j] > bs && alive[j]) { bs = row[j]; bi = i; bj = j; }
    }
    const a = size[bi], b = size[bj];
    for (let k = 0; k < n; k++) table[bi][k] = table[k][bi] = (a * table[bi][k] + b * table[bj][k]) / (a + b);
    big -= (heard[bi] >= little) + (heard[bj] >= little) - (heard[bi] + heard[bj] >= little);
    size[bi] += size[bj]; heard[bi] += heard[bj]; alive[bj] = false; groups--;
    joins.push({ into: bi, from: bj, alike: bs });
    states.push({ groups, big });
  }
  // where to stop: at the first join of two groups too unalike to be one voice, or, when the number of people is known, at the last step that
  // still has that many groups of real length
  let stop = 0;
  if (count) {
    for (let k = 0; k < states.length; k++) if (states[k].big === count) stop = k;
    if (states[stop].big !== count) stop = Math.max(0, n - count);
  } else {
    while (stop < joins.length && (joins[stop].alike >= alike || states[stop].groups > VOICE_MAX)) stop++;
  }
  const members = long.map((_, k) => [k]);
  for (let k = 0; k < stop; k++) { const { into, from } = joins[k]; members[into] = members[into].concat(members[from]); members[from] = null; }
  let left = members.map((m, row) => (m ? { members: m, row, heard: m.reduce((s, k) => s + seconds[long[k]], 0) } : null)).filter(Boolean);
  // how alike two of the groups that are left are: the average over their phrases
  const between = (g, h) => { let s = 0; for (const i of g.members) for (const j of h.members) s += sim[i][j]; return s / (g.members.length * h.members.length); };
  for (;;) {                        // fold the little groups into the speaker they sound most like
    const real = left.filter((g) => g.heard >= little);
    if (!real.length) break;
    let odd = null, into = null;
    for (const g of left) {
      if (count ? left.length <= count || real.includes(g) : !(g.heard < little && (g.members.length === 1 || g.heard < share * total))) continue;
      const others = real.filter((h) => h !== g);
      if (!others.length) continue;
      const best = others.map((h) => ({ h, s: between(g, h) })).reduce((a, b) => (b.s > a.s ? b : a));
      if (count || best.s >= near) { odd = g; into = best.h; break; }
    }
    if (!odd) break;
    into.members = into.members.concat(odd.members); into.heard += odd.heard;
    left = left.filter((g) => g !== odd);
  }
  if (left.length < 2) return null;
  const chosen = left.map((g) => g.members.map((k) => long[k]));
  return spread(prints.length, chosen, (i) => !!units[i], (i, list) => -list.reduce((s, j) => s + dot(units[i], units[j]), 0) / list.length);
}

// Whisper hands over phrases of several sentences; a person usually changes at a sentence end. This cuts each phrase into sentences and gives each
// the share of the phrase's time that its letters take (the model gives no finer times here), so each sentence can be labelled on its own.
export function splitSentences(parts) {
  const out = [];
  for (const p of parts) {
    const pieces = (p.text.match(/[^.!?]+[.!?]+["')\]]*\s*|[^.!?]+$/g) || [p.text]).map((t) => t.trim()).filter(Boolean);
    const letters = pieces.reduce((n, t) => n + t.length, 0) || 1;
    let at = p.start;
    for (const text of pieces) {
      const end = at + ((p.end - p.start) * text.length) / letters;
      out.push({ text, start: at, end });
      at = end;
    }
  }
  return out;
}
