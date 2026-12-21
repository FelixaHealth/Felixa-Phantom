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
    const ctx = new AC();
    try {
      const decoded = await ctx.decodeAudioData(buffer.slice(0));
      const out = new OfflineAudioContext(1, Math.max(1, Math.ceil(decoded.duration * 16000)), 16000);
      const src = out.createBufferSource();
      src.buffer = decoded;
      src.connect(out.destination);
      src.start();
      return (await out.startRendering()).getChannelData(0);
    } finally { if (ctx.close) ctx.close(); }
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
        else if (m.type === 'done') resolve(m);
        else if (m.type === 'error') reject(new Error(m.message));
      };
      worker.onerror = (e) => reject(new Error(e.message || 'The speech model could not start in this browser.'));
      worker.postMessage({ id, model, language, audio }, [audio.buffer]);
    });
  }

  window.PhantomVoice = { run, pick, lang, toHex, localStamp, form };      // the recording window uses the same speech worker and settings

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
          else say(`Turning ${file.name} (about ${minutes} min) into text on this device${of}. Keep this page open.`);
        });
        items.push({ name: file.name, digest, sentences: done.sentences, seconds: done.seconds, recorded: localStamp(file.lastModified) });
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
    say('Adding the text…', 1);
    const post = document.createElement('form');
    post.method = 'post'; post.action = appPath(form.dataset.transcript);
    for (const [name, value] of [['items', JSON.stringify(items)], ['back', form.querySelector('input[name=back]').value]]) {
      const f = document.createElement('input'); f.type = 'hidden'; f.name = name; f.value = value; post.appendChild(f);
    }
    document.body.appendChild(post);
    post.submit();
  });
})();
