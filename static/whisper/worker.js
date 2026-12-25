// Speech-to-text inside the page: Whisper (transformers.js) runs in this worker, on the person's own device. The recording is never sent anywhere.
// The model files come from this app's own address (/whisper-models/), once per device; the browser keeps them afterwards.
import { pipeline, AutoModel, AutoProcessor, env } from './transformers.js';
import { groupVoices, labelSpeakers, splitSentences } from './speakers.js';
import { heard } from './heard.js';

env.allowLocalModels = false;
// Next to this file's own folder (<base>/static/whisper/), so it also works behind the website, where the app lives under /phantom/app and not at the site root.
env.remoteHost = new URL('../../whisper-models/', import.meta.url).href;
env.useBrowserCache = true;
env.useWasmCache = false;       // the runtime is loaded from its own address, not from a blob: address the page rules do not allow
env.backends.onnx.wasm.wasmPaths = {
  mjs: new URL('./ort-wasm-simd-threaded.mjs', import.meta.url).href,
  wasm: new URL('./ort-wasm-simd-threaded.wasm', import.meta.url).href,
};
env.backends.onnx.wasm.numThreads = 1;
env.backends.onnx.wasm.proxy = false;

let loaded = null, loadedName = '';

// The voice model (WeSpeaker ResNet34, CC BY 4.0, 7 MB): it turns a stretch of speech into a fingerprint of the voice, to tell the speakers apart.
const VOICES = 'onnx-community/wespeaker-voxceleb-resnet34-LM';
const SHORTEST = 8000, LONGEST = 10 * 16000;      // samples: less than half a second says too little about a voice, and ten seconds say enough
let voices = null;

// Counts the bytes of a model's files as they arrive, for the page to show.
function downloading() {
  const files = new Map();
  return (p) => {
    if (p.status === 'progress' && p.file) files.set(p.file, { loaded: p.loaded || 0, total: p.total || 0 });
    else if (p.status === 'done' && p.file && files.has(p.file)) { const f = files.get(p.file); f.loaded = f.total; }
    let have = 0, all = 0;
    files.forEach((f) => { have += f.loaded; all += f.total; });
    if (all) postMessage({ type: 'download', loaded: have, total: all });
  };
}

// A long recording is turned into text five minutes at a time, so that an hour of it needs no more memory than a few minutes do and the page can
// say how far it is. Each cut is made where it is quietest near the five-minute mark, so that no word is split.
const PIECE = 5 * 60 * 16000, NEAR = 15 * 16000;
function quietest(audio, from, to) {
  let best = to, low = Infinity;
  for (let i = from; i + 3200 <= to; i += 800) {
    let e = 0;
    for (let j = i; j < i + 3200; j++) e += audio[j] * audio[j];
    if (e < low) { low = e; best = i + 1600; }
  }
  return best;
}

async function transcribe(asr, audio, language, report) {
  const phrases = [];
  for (let from = 0; from < audio.length;) {
    const to = audio.length - from <= PIECE + NEAR ? audio.length : quietest(audio, from + PIECE - NEAR, from + PIECE + NEAR);
    const piece = from === 0 && to === audio.length ? audio : audio.slice(from, to);
    const out = await asr(piece, { chunk_length_s: 30, stride_length_s: 5, return_timestamps: true, task: 'transcribe', language });
    const at = from / 16000, length = piece.length / 16000;
    const chunks = out.chunks && out.chunks.length ? out.chunks : [{ text: out.text, timestamp: [0, length] }];
    for (const c of chunks) {
      const t = Array.isArray(c.timestamp) ? c.timestamp : [];
      const start = Number.isFinite(t[0]) ? t[0] : 0;
      const text = (c.text || '').trim();
      if (text) phrases.push({ text, start: at + start, end: at + (Number.isFinite(t[1]) ? t[1] : length) });
    }
    from = to;
    report(from / 16000);
  }
  return phrases;
}

// One fingerprint per phrase (null for a phrase too short to tell).
async function voicePrints(audio, parts, report) {
  if (!voices) voices = Promise.all([AutoProcessor.from_pretrained(VOICES), AutoModel.from_pretrained(VOICES, { dtype: 'q8', device: 'wasm', progress_callback: downloading() })]);
  let processor, model;
  try { [processor, model] = await voices; } catch (e) { voices = null; throw e; }
  const prints = [];
  for (const [n, p] of parts.entries()) {
    if (n && n % 20 === 0) report(n);
    const a = Math.max(0, Math.floor(p.start * 16000)), b = Math.min(audio.length, Math.floor(p.end * 16000), a + LONGEST);
    if (b - a < SHORTEST) { prints.push(null); continue; }
    const out = await model(await processor(audio.slice(a, b)));
    prints.push(Array.from(out.last_hidden_state.data));
  }
  return prints;
}

async function load(model) {
  if (loaded && loadedName === model) return loaded;
  loaded = await pipeline('automatic-speech-recognition', model, { dtype: 'q8', device: 'wasm', progress_callback: downloading() });
  loadedName = model;
  return loaded;
}

self.onmessage = async (event) => {
  const { id, model, language, audio } = event.data;
  try {
    const seconds = audio.length / 16000;
    const round = (n) => Math.round(n * 10) / 10;
    const { spoken, at } = heard(audio);        // the model never hears the long silences; all that follows works on what is left
    if (!spoken.length) { postMessage({ id, type: 'done', seconds: round(seconds), sentences: [], prints: [] }); return; }
    const asr = await load(model);
    postMessage({ id, type: 'ready' });
    const phrases = await transcribe(asr, spoken, language || 'english', (done) => postMessage({ id, type: 'progress', stage: 'words', done: at(done, true), total: seconds }));
    const parts = splitSentences(phrases);
    let who = null, prints = null;
    try {
      prints = await voicePrints(spoken, parts, (done) => postMessage({ id, type: 'progress', stage: 'voices', done, total: parts.length }));
      who = groupVoices(prints, parts.map((p) => p.end - p.start));
    } catch (e) {                                                              // no voice model: the simpler guess from the sound; the phrases are kept either way
      prints = null;
      try { who = labelSpeakers(spoken, parts); } catch (again) { who = null; }
    }
    postMessage({ id, type: 'done', seconds: round(seconds), sentences: parts.map((p, i) => ({ text: p.text, start: round(at(p.start)), end: round(at(p.end, true)), speaker: who ? who[i] + 1 : null })), prints });      // the recording window groups the prints again when told how many people spoke
  } catch (error) {
    postMessage({ id, type: 'error', message: String((error && error.message) || error) });
  }
};
