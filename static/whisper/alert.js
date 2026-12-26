// Heated moments while the recording runs. The speech is turned into text on this device, a few seconds at a time, and read with the word rules (the
// same kind of list as rules.py: English, no context); a voice that turns much louder than it has been counts too. Nothing is sent anywhere, and the
// text is not kept. A signal to look, not a verdict: a word can be misheard, quoted or joked.
import { step } from '../report.js?live=1';
import { pipeline, env } from './transformers.js';

env.allowLocalModels = false;
env.remoteHost = new URL('../../whisper-models/', import.meta.url).href;
env.useBrowserCache = true;
env.useWasmCache = false;
env.backends.onnx.wasm.wasmPaths = { mjs: new URL('./ort-wasm-simd-threaded.mjs', import.meta.url).href, wasm: new URL('./ort-wasm-simd-threaded.wasm', import.meta.url).href };
env.backends.onnx.wasm.numThreads = 1;
env.backends.onnx.wasm.proxy = false;

const LONGEST = 6, LEAST = 0.8, GAP = 0.6;

let parts = [], have = 0, quiet = 0, floor, waiting = 0, chain = Promise.resolve();
let levels = [], loudFor = 0, loudSaid = -99, clock = 0;
let loud = false, paces = [];      // a raised voice since the last words; how fast this conversation usually talks (words a second of voice)
let tension = 0, sent = 0, sentAt = 0;      // the live line: the same scoring as the report
function level(v) { tension = v; if (Math.abs(v - sent) >= 0.05 || (!v && sent)) { sent = v; sentAt = clock; postMessage({ level: v }); } }
// a computer with room to spare hears with the larger model (fewer misheard words); a phone keeps the small one, and so does anything the larger fails on
const ROOMY = !/iPhone|iPad|Android|Mobile/.test(navigator.userAgent) && navigator.hardwareConcurrency >= 8;
const hearer = (name) => pipeline('automatic-speech-recognition', name, { dtype: 'q8', device: 'wasm' });
let slowly = 0, asr = ROOMY ? hearer('Xenova/whisper-base').catch(() => hearer('Xenova/whisper-tiny')) : hearer('Xenova/whisper-tiny');
asr.then(() => postMessage({ ready: true }), () => postMessage({ failed: true }));

// T and T': the mood cools or someone shows irritation, before anyone is attacked. They lift the live line to yellow and never to red.
const EARLY = /\b(ugh|whatever|seriously|are you kidding|come on|not again|here we go again|forget it|never mind|if you say so|give me a break|you always|you never|i('m| am) (so )?(annoyed|frustrated|upset|angry|fed up|sick of))\b/i;
export const read = (text) => { const h = step(0, text, false).hits[0]; return h ? h[0] : null; };      // the report's word lists, so the two never differ

function quick(said, seconds) {
  const n = said.split(/\s+/).filter(Boolean).length;
  if (n < 4 || seconds < 1.5) return 0;
  const usual = [...paces].sort((x, y) => x - y)[paces.length >> 1], pace = n / seconds;
  paces.push(pace); if (paces.length > 40) paces.shift();
  if (paces.length < 4) return 0;
  return n >= 6 && pace > Math.max(3.5, usual * 1.3) ? 1 : pace < Math.min(2.2, usual * 0.7) ? -1 : 0;
}

async function words(audio, raised, hushed) {
  const model = await asr, started = performance.now();
  const out = await model(audio, { language: 'english', task: 'transcribe' });
  // the larger model must keep up: twice slower than half the speech it reads (and over 2.5 seconds) and the small one takes over
  const took = (performance.now() - started) / 1000;
  if (ROOMY && slowly < 2 && took > Math.max(2.5, audio.length / 16000 / 2) && ++slowly === 2) asr = hearer('Xenova/whisper-tiny');
  const said = String(out.text || '').replace(/’/g, "'"), next = step(tension, said, false);
  const speed = quick(said.trim(), audio.length / 16000), fast = speed > 0;
  level(!next.hits.length && !next.calm.length && (EARLY.test(said) || fast) ? Math.max(next.tension, Math.min(4, tension + 1)) : next.tension);
  if (fast) postMessage({ kind: 'Fast talk' });
  if (said.trim() && !/^\s*[\[(][^\])]*[\])]\s*$/.test(said)) postMessage({ line: said.trim(), kinds: next.hits.map((h) => h[0]), calm: next.calm.length > 0, early: EARLY.test(said), loud: raised, fast, slower: speed < 0, quieter: hushed });
  const kind = read(out.text || '');
  if (kind) postMessage({ kind });
}

function flush(rate) {
  const all = new Float32Array(have); let at = 0;
  for (const p of parts) { all.set(p, at); at += p.length; }
  parts = []; have = 0;
  if (all.length < LEAST * rate || waiting > 2) return;        // the device is behind: skip rather than fall further back
  const audio = new Float32Array(Math.floor(all.length * 16000 / rate)), step = rate / 16000;
  for (let i = 0; i < audio.length; i++) { const a = Math.floor(i * step), b = Math.max(a + 1, Math.floor((i + 1) * step)); let s = 0; for (let j = a; j < b; j++) s += all[j]; audio[i] = s / (b - a); }
  let top = 0; for (const v of audio) top = Math.max(top, Math.abs(v));
  if (top > 0.005 && top < 0.6) for (let i = 0; i < audio.length; i++) audio[i] *= 0.8 / top;
  let power = 0; for (const v of all) power += v * v;
  const hushed = levels.length > 40 && Math.sqrt(power / all.length) < [...levels].sort((a, b) => a - b)[levels.length >> 1] * 0.6;
  waiting++;
  const raised = loud; loud = false;
  chain = chain.then(() => words(audio, raised, hushed)).catch((e) => postMessage({ error: String((e && e.message) || e).slice(0, 80) })).then(() => { waiting--; });
}

// much louder than this conversation has been: more than twice the middle level of the speech so far, for most of a second
function loudness(rms, seconds) {
  if (levels.length > 40) {
    const middle = [...levels].sort((a, b) => a - b)[levels.length >> 1];
    loudFor = rms > Math.max(0.02, middle * 1.7) ? loudFor + seconds : Math.max(0, loudFor - seconds);
    if (loudFor > 0.5 && clock - loudSaid > 8) { loudSaid = clock; loudFor = 0; loud = true; level(Math.min(10, tension + 2)); postMessage({ kind: 'Raised voice' }); }
  }
  if (!loudFor) { levels.push(rms); if (levels.length > 600) levels.shift(); }
}

self.onmessage = ({ data: { pcm, rate } }) => {
  let sum = 0; for (const v of pcm) sum += v * v;
  const rms = Math.sqrt(sum / pcm.length), seconds = pcm.length / rate;
  clock += seconds;
  floor = floor === undefined ? Math.min(rms, 0.01) : rms < floor ? rms : floor * 1.005 + 0.00002;
  if (rms > Math.max(0.006, floor * 2.5)) { parts.push(pcm); have += pcm.length; quiet = 0; loudness(rms, seconds); } else quiet += seconds;
  if (quiet > 10 && tension && clock - sentAt >= 1) level(tension < 0.2 ? 0 : tension * 0.97);      // a long silence cools it slowly
  if (have >= LONGEST * rate || (quiet >= GAP && have)) flush(rate);
};
