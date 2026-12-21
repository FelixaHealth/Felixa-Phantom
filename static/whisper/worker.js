// Speech-to-text inside the page: Whisper (transformers.js) runs in this worker, on the person's own device. The recording is never sent anywhere.
// The model files come from this app's own address (/whisper-models/), once per device; the browser keeps them afterwards.
import { pipeline, env } from './transformers.js';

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

async function load(model) {
  if (loaded && loadedName === model) return loaded;
  const files = new Map();
  loaded = await pipeline('automatic-speech-recognition', model, {
    dtype: 'q8',
    device: 'wasm',
    progress_callback: (p) => {
      if (p.status === 'progress' && p.file) files.set(p.file, { loaded: p.loaded || 0, total: p.total || 0 });
      else if (p.status === 'done' && p.file && files.has(p.file)) { const f = files.get(p.file); f.loaded = f.total; }
      let have = 0, all = 0;
      files.forEach((f) => { have += f.loaded; all += f.total; });
      if (all) postMessage({ type: 'download', loaded: have, total: all });
    },
  });
  loadedName = model;
  return loaded;
}

self.onmessage = async (event) => {
  const { id, model, language, audio } = event.data;
  try {
    const asr = await load(model);
    postMessage({ id, type: 'ready' });
    const out = await asr(audio, { chunk_length_s: 30, stride_length_s: 5, return_timestamps: true, task: 'transcribe', language: language || 'english' });
    const parts = (out.chunks && out.chunks.length ? out.chunks.map((c) => c.text) : [out.text]).map((t) => (t || '').trim()).filter(Boolean);
    postMessage({ id, type: 'done', sentences: parts });
  } catch (error) {
    postMessage({ id, type: 'error', message: String((error && error.message) || error) });
  }
};
