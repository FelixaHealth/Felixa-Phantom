// Voice recordings are turned into text in the browser (Whisper, in a worker): the recording stays on the device and only the sentences are sent.
// A browser that cannot do this sends the recording to the server instead, as before.
(() => {
  const stamp = (() => { try { return new URL(document.currentScript.src).searchParams.get('v') || ''; } catch (e) { return ''; } })();      // changes with every release, so a device never keeps an old worker
  const form = document.querySelector('form.an-voicebox');
  const input = form && form.querySelector('input[type=file][data-voice]');
  if (!input) return;
  const AC = window.AudioContext || window.webkitAudioContext;
  const capable = !!(window.Worker && window.WebAssembly && AC && window.OfflineAudioContext && window.crypto && crypto.subtle);
  const status = form.querySelector('.vb-status');
  const bar = form.querySelector('.vb-bar');
  const pick = form.querySelector('.vb-model');
  const lang = form.querySelector('.vb-lang');
  const MB = (n) => (n / 1048576).toFixed(0) + ' MB';
  const phone = window.matchMedia && matchMedia('(pointer:coarse)').matches;
  try { pick.value = localStorage.getItem('phantom-whisper') || (phone ? 'Xenova/whisper-tiny' : 'Xenova/whisper-base'); } catch (e) {}
  if (!pick.value) pick.value = 'Xenova/whisper-tiny';
  pick.addEventListener('change', () => { try { localStorage.setItem('phantom-whisper', pick.value); } catch (e) {} });
  try { lang.value = localStorage.getItem('phantom-whisper-lang') || 'english'; } catch (e) {}
  if (!lang.value) lang.value = 'english';
  lang.addEventListener('change', () => { try { localStorage.setItem('phantom-whisper-lang', lang.value); } catch (e) {} });
  const say = (text, fraction) => {
    status.textContent = text;
    status.hidden = !text;
    if (fraction == null) { bar.hidden = true; } else { bar.hidden = false; bar.value = fraction; }
  };
  if (!capable) { input.removeAttribute('data-voice'); input.setAttribute('data-submit', ''); input.addEventListener('change', () => form.submit()); return; }

  const toHex = (buffer) => [...new Uint8Array(buffer)].map((b) => b.toString(16).padStart(2, '0')).join('');
  async function samples(buffer) {
    // Decoded straight at 16 kHz: at the device's own rate an hour of sound needs over half a gigabyte, more than a phone gives one page.
    const decoded = await new OfflineAudioContext(1, 1, 16000).decodeAudioData(buffer.slice(0));
    const first = decoded.getChannelData(0);
    if (decoded.numberOfChannels < 2) return first;
    const out = new Float32Array(first);
    for (let c = 1; c < decoded.numberOfChannels; c++) { const other = decoded.getChannelData(c); for (let i = 0; i < out.length; i++) out[i] += other[i]; }
    for (let i = 0; i < out.length; i++) out[i] /= decoded.numberOfChannels;
    return out;
  }

  const two = (n) => String(n).padStart(2, '0');
  // When the recording ended, by this device's clock (a recorded file is saved when it stops). The server works out the start from the length.
  const localStamp = (ms) => { const d = new Date(ms || Date.now()); return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ${two(d.getHours())}:${two(d.getMinutes())}:${two(d.getSeconds())}`; };

  let worker = null, nextId = 1;
  function run(audio, model, language, onProgress) {
    if (!worker) worker = new Worker('/static/whisper/worker.js' + (stamp ? '?v=' + stamp : ''), { type: 'module' });
    const id = nextId++;
    return new Promise((resolve, reject) => {
      worker.onmessage = (e) => {
        const m = e.data;
        if (m.type === 'download') onProgress('download', m);
        else if (m.id !== id) return;
        else if (m.type === 'ready') onProgress('ready', m);
        else if (m.type === 'progress') onProgress('progress', m);
        else if (m.type === 'done') resolve(m);
        else if (m.type === 'error') reject(new Error(m.message));
      };
      worker.onerror = (e) => reject(new Error(e.message || 'The speech model could not start in this browser.'));
      worker.postMessage({ id, model, language, audio }, [audio.buffer]);
    });
  }

  const stop = () => { if (worker) { worker.terminate(); worker = null; } };      // the next run starts a new one

  // Keeps one recording inside the app: its sound, name, folder and sentences. Resolves with the app's answer {name, url, next, note}.
  async function keep(fields, sound, filename) {
    const body = new FormData();
    for (const [name, value] of Object.entries(fields)) body.append(name, value);
    if (sound && sound.size && sound.size <= 45000000) body.append('audio', sound, filename);
    const post = () => fetch(appPath(form.dataset.save), { method: 'POST', body, credentials: 'same-origin' });
    let r = await post();
    if (r.status === 401 && window.PhantomReopen && await window.PhantomReopen()) r = await post();      // the server restarted meanwhile
    let answer = null;
    try { answer = await r.json(); } catch (e) { /* not an answer of this route */ }
    if (!r.ok || !answer || !answer.url) throw new Error((answer && answer.error) || 'the app did not accept it (' + r.status + ').');
    if (window.PhantomSync) window.PhantomSync();                // the device vault: copy the workspace to this device now
    return answer;
  }

  window.PhantomVoice = { run, stop, samples, pick, lang, toHex, localStamp, form, keep };      // the recording window uses the same speech worker and settings

  input.addEventListener('change', async () => {
    const files = [...input.files];
    if (!files.length) return;
    input.disabled = true;
    const items = [], problems = [];
    try {
      for (let i = 0; i < files.length; i++) {
        const file = files[i], of = files.length > 1 ? ` (${i + 1} of ${files.length})` : '';
        say(`Reading ${file.name}${of}…`);
        const bytes = await file.arrayBuffer();
        const digest = toHex(await crypto.subtle.digest('SHA-256', bytes));
        let audio;
        try { audio = await samples(bytes); } catch (e) { problems.push(file.name); continue; }
        const minutes = Math.max(1, Math.round(audio.length / 16000 / 60));
        say(`Loading the speech model${of}…`, 0);
        const done = await run(audio, pick.value, lang.value, (kind, m) => {
          if (kind === 'download') say(`Downloading the speech model once: ${MB(m.loaded)} of ${MB(m.total)}`, m.total ? m.loaded / m.total : 0);
          else if (kind === 'progress' && m.stage === 'voices') say(`Telling the voices apart in ${file.name}${of}: ${m.done} of ${m.total} lines. Keep this page open.`, m.done / m.total);
          else if (kind === 'progress' && minutes > 5) say(`Turning ${file.name} into text on this device${of}: ${Math.min(minutes, Math.round(m.done / 60))} of ${minutes} min. Keep this page open.`, Math.min(1, m.done / 60 / minutes));
          else say(`Turning ${file.name} (about ${minutes} min) into text on this device${of}. Keep this page open.`);
        });
        items.push({ file, digest, sentences: done.sentences, seconds: done.seconds, recorded: localStamp(file.lastModified) });
      }
    } catch (error) {
      say('The speech model could not run here: ' + error.message + ' Try the smaller model, or another browser.');
      input.disabled = false; input.value = '';
      return;
    }
    if (!items.length) {
      say(`This browser cannot read ${problems.join(', ')}. Convert it to MP3 or WAV and try again.`);
      input.disabled = false; input.value = '';
      return;
    }
    say('Saving in the app…', 1);
    let last = null;
    try {
      for (const item of items) {
        last = await keep({ name: item.file.name.replace(/\.[^.]+$/, ''), sentences: JSON.stringify(item.sentences), seconds: String(item.seconds || ''), recorded: item.recorded, digest: item.digest }, item.file, item.file.name);
      }
    } catch (error) {
      say('Could not save: ' + error.message);
      input.disabled = false; input.value = '';
      return;
    }
    location.href = appPath(last.next);
  });
})();
