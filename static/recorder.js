// The recording window: records the microphone, writes the words as they are spoken (timestamp and speaker on every line) and keeps the recording
// on this device. Speech to text and the speaker guess both run in the browser (the same worker as a chosen file); nothing is uploaded until
// "Continue analytics setup", and then only the sentences are sent.
(() => {
  const win = document.getElementById('rec-win');
  if (!win) return;
  document.body.appendChild(win);      // outside the Source window, which is itself a closed dialog until it is opened
  const here = (() => { try { return document.currentScript.src; } catch (e) { return ''; } })();
  const $ = (s) => win.querySelector(s);
  const SR = 16000, CHUNK = 12 * SR, MAX_SECONDS = 40 * 60, COLORS = ['#14572b', '#b7791f', '#2d6cdf', '#7c4dbd', '#c2410c', '#0e7490'];
  const two = (n) => String(n).padStart(2, '0');
  const clock = (sec) => { sec = Math.max(0, Math.floor(sec)); const h = Math.floor(sec / 3600); return (h ? h + ':' : '') + two(Math.floor(sec / 60) % 60) + ':' + two(sec % 60); };
  const el = { tr: $('[data-rec-tr]'), time: $('.rec-time'), wave: $('.rec-wave'), where: $('[data-rec-where]'), menu: $('[data-rec-menu]'), avs: $('[data-rec-avs]'),
    lang: $('[data-rec-lang]'), model: $('[data-rec-model]'), stop: $('[data-rec-stop]'), save: $('[data-rec-save]'), open: $('[data-rec-open]'), clear: $('[data-rec-clear]'), go: $('[data-rec-go]'), dot: $('.rec-dot') };
  const open = (d) => { d.hidden = false; if (!d.open) { if (d.showModal) d.showModal(); else d.setAttribute('open', ''); } };
  const shut = (d) => { if (d.close) { try { d.close(); } catch (e) {} } d.removeAttribute('open'); d.hidden = true; };

  let S = null;      // the take in progress: { pcm: Int16Array[], total, cursor, parts, labels, busy, stream, ctx, proc, mr, blobs, mime, t0, ended, tick, names, hidden, dir, saved }
  let labeler = null;

  const say = (t) => { el.where.textContent = t; };
  const fresh = () => ({ pcm: [], total: 0, cursor: 0, parts: [], labels: [], busy: false, stream: null, ctx: null, proc: null, mr: null, blobs: [], mime: '', t0: 0, ended: false, tick: null,
    names: {}, hidden: new Set(), dir: S && S.dir || null, saved: false, stopping: false, lastLabel: 0, err: '' });

  const seconds = () => S ? S.total / SR : 0;
  const nameOf = (i) => (S.names[i] || 'Speaker ' + (i + 1));
  const colorOf = (i) => COLORS[i % COLORS.length];

  function draw() {
    el.tr.textContent = '';
    const seen = new Set();
    S.parts.forEach((p, i) => {
      const sp = S.labels[i]; if (sp != null) seen.add(sp);
      if (sp != null && S.hidden.has(sp)) return;
      const li = document.createElement('li'); li.className = 'rec-ln';
      const ts = document.createElement('span'); ts.className = 'rec-ts'; ts.textContent = clock(p.start);
      const av = document.createElement('span'); av.className = 'rec-av'; av.textContent = sp == null ? '·' : String(sp + 1); av.style.background = sp == null ? '#9a9482' : colorOf(sp); av.title = sp == null ? 'Speaker not known yet' : nameOf(sp);
      const tx = document.createElement('span'); tx.textContent = p.text;
      li.append(ts, av, tx); el.tr.appendChild(li);
    });
    el.tr.scrollTop = el.tr.scrollHeight;
    el.avs.textContent = '';
    [...seen].sort().forEach((sp) => { const a = document.createElement('span'); a.className = 'rec-av'; a.textContent = String(sp + 1); a.style.background = colorOf(sp); el.avs.appendChild(a); });
    el.menu.textContent = '';
    [...seen].sort().forEach((sp) => {
      const row = document.createElement('label'); row.className = 'rec-mrow';
      const cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = !S.hidden.has(sp); cb.setAttribute('aria-label', 'Show ' + nameOf(sp));
      cb.addEventListener('change', () => { if (cb.checked) S.hidden.delete(sp); else S.hidden.add(sp); draw(); });
      const dot = document.createElement('span'); dot.className = 'rec-av'; dot.textContent = String(sp + 1); dot.style.background = colorOf(sp);
      const nm = document.createElement('input'); nm.type = 'text'; nm.maxLength = 30; nm.value = nameOf(sp); nm.setAttribute('aria-label', 'Name of speaker ' + (sp + 1));
      nm.addEventListener('change', () => { S.names[sp] = nm.value.trim() || ''; });
      row.append(cb, dot, nm); el.menu.appendChild(row);
    });
    if (!seen.size) { const p = document.createElement('p'); p.className = 'rec-none'; p.textContent = 'Speakers show here once someone has spoken.'; el.menu.appendChild(p); }
  }

  const floatOf = (a, b) => {      // samples [a, b) as 16 kHz floats
    const out = new Float32Array(Math.max(0, b - a)); let at = 0, pos = 0;
    for (const c of S.pcm) { const end = pos + c.length; if (end > a && pos < b) { for (let i = Math.max(a, pos); i < Math.min(b, end); i++) out[at++] = c[i - pos] / 32768; } pos = end; if (pos >= b) break; }
    return out;
  };

  async function relabel() {
    if (!S || !S.parts.length) return;
    try {
      if (!labeler) labeler = await import(new URL('whisper/speakers.js', here).href);
      const audio = floatOf(0, S.total);
      const who = labeler.labelSpeakers(audio, S.parts.map((p) => ({ text: p.text, start: p.start, end: p.end })));
      S.labels = S.parts.map((_, i) => (who && who[i] != null ? who[i] : (S.ended ? 0 : null))); S.lastLabel = Date.now();
    } catch (e) { /* the lines stay without a speaker */ }
  }

  async function transcribe(final) {
    if (!S || S.busy) return;
    const V = window.PhantomVoice;
    let upto = S.total;
    if (!final) {
      if (S.total - S.cursor < CHUNK) return;
      // cut where it is quietest in the last 3 seconds, so a word is not split
      const from = Math.max(S.cursor + 1, S.total - 3 * SR), probe = floatOf(from, S.total); let best = probe.length, low = 1e9;
      for (let i = 0; i + 1600 <= probe.length; i += 800) { let e = 0; for (let j = i; j < i + 1600; j++) e += probe[j] * probe[j]; if (e < low) { low = e; best = i + 800; } }
      upto = from + best;
    }
    if (upto - S.cursor < SR * 0.6) return;
    S.busy = true;
    const from = S.cursor, audio = floatOf(from, upto);
    try {
      const done = await V.run(audio, el.model.value, el.lang.value, (kind, m) => { if (kind === 'download') say('Downloading the speech model once: ' + (m.loaded / 1048576).toFixed(0) + ' of ' + (m.total / 1048576).toFixed(0) + ' MB'); });
      S.cursor = upto;
      const off = from / SR;
      (done.sentences || []).forEach((s) => { if (s.text && /[\p{L}\p{N}]/u.test(s.text)) S.parts.push({ text: s.text, start: off + (s.start || 0), end: off + (s.end || 0) }); S.labels.length = S.parts.length; });
      if (S.dir) say('Folder: ' + S.dir.name); else if (!S.saved) say('Not saved yet. Save keeps the recording and its text in a folder you choose.');
    } catch (e) { S.err = 'The speech model could not run here: ' + e.message; say(S.err); S.cursor = upto; }
    S.busy = false;
    if (S.parts.length && (final || Date.now() - S.lastLabel > 60000)) await relabel();
    draw();
  }

  function paintWave(an) {
    const c = el.wave, g = c.getContext('2d'), w = c.width, h = c.height, buf = new Uint8Array(an.fftSize);
    an.getByteTimeDomainData(buf);
    let peak = 0; for (const v of buf) peak = Math.max(peak, Math.abs(v - 128) / 128);
    S.wave = (S.wave || []).concat(peak).slice(-48);
    g.clearRect(0, 0, w, h); g.fillStyle = '#7bd08f';
    S.wave.forEach((v, i) => { const bh = Math.max(3, v * h * 1.6), x = i * (w / 48); g.fillRect(x, (h - bh) / 2, Math.max(2, w / 48 - 2), bh); });
  }

  async function start() {
    if (S && S.stream) return;
    if (!window.PhantomVoice) { say('Speech to text is not available in this browser. Choose a recording file instead.'); return; }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!navigator.mediaDevices || !AC || !window.MediaRecorder) { say('This browser cannot record. Choose a recording file instead.'); return; }
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch (e) { say('The microphone is not available. Allow it for this page, or choose a recording file instead.'); return; }
    S = fresh(); S.stream = stream; S.t0 = Date.now();
    const ctx = new AC(); S.ctx = ctx;
    if (ctx.resume) ctx.resume();
    const src = ctx.createMediaStreamSource(stream), an = ctx.createAnalyser(); an.fftSize = 512; src.connect(an);
    const proc = ctx.createScriptProcessor(4096, 1, 1); S.proc = proc;
    const ratio = ctx.sampleRate / SR; let acc = 0, cnt = 0, carry = 0;
    proc.onaudioprocess = (e) => {
      if (!S || S.stopping) return;
      const x = e.inputBuffer.getChannelData(0), out = [];
      for (let i = 0; i < x.length; i++) { acc += x[i]; cnt++; carry++; if (carry >= ratio) { out.push(Math.max(-1, Math.min(1, acc / cnt)) * 32767); acc = 0; cnt = 0; carry -= ratio; } }
      const a = Int16Array.from(out); S.pcm.push(a); S.total += a.length;
    };
    src.connect(proc); proc.connect(ctx.destination);
    try { const mr = new MediaRecorder(stream); S.mr = mr; S.mime = mr.mimeType || 'audio/webm'; mr.ondataavailable = (e) => { if (e.data && e.data.size) S.blobs.push(e.data); }; mr.start(1000); } catch (e) { S.mr = null; }
    S.tick = setInterval(() => {
      if (!S || S.stopping) return;
      el.time.textContent = clock(seconds()); paintWave(an);
      if (seconds() >= MAX_SECONDS) stop();
      else transcribe(false);
    }, 250);
    el.stop.disabled = false; el.stop.hidden = false; el.dot.classList.add('on');
    [el.save, el.open, el.clear, el.go].forEach((b) => { b.disabled = true; });
    el.clear.disabled = false;
    el.tr.textContent = ''; el.time.textContent = '00:00'; say('Recording. Keep this window open.'); draw();
  }

  async function stop() {
    if (!S || !S.stream || S.stopping) return;
    S.stopping = true; clearInterval(S.tick); el.dot.classList.remove('on'); el.stop.disabled = true;
    const done = new Promise((r) => { if (S.mr && S.mr.state !== 'inactive') { S.mr.onstop = r; S.mr.stop(); } else r(); });
    try { S.proc.disconnect(); } catch (e) {} S.stream.getTracks().forEach((t) => t.stop()); try { S.ctx.close(); } catch (e) {}
    await done; S.stream = null; S.ended = true; S.endedAt = Date.now();
    say('Writing out the last words…');
    while (S.busy) await new Promise((r) => setTimeout(r, 200));
    await transcribe(true); await relabel(); draw();
    if (!S.parts.length && !S.err) say('No speech was heard.'); else if (!S.err) say(S.dir ? 'Folder: ' + S.dir.name : 'Not saved yet. Save keeps the recording and its text in a folder you choose.');
    [el.save, el.open, el.clear].forEach((b) => { b.disabled = false; }); el.go.disabled = !S.parts.length;
    el.stop.hidden = false;
  }

  const stamp = () => { const d = new Date(S.t0); return d.getFullYear() + two(d.getMonth() + 1) + two(d.getDate()) + '-' + two(d.getHours()) + two(d.getMinutes()); };
  const audioBlob = () => new Blob(S.blobs, { type: S.mime || 'audio/webm' });
  const extOf = () => (/mp4/.test(S.mime) ? 'm4a' : /ogg/.test(S.mime) ? 'ogg' : 'webm');
  const textOf = () => S.parts.map((p, i) => '[' + clock(p.start) + '] ' + (S.labels[i] == null ? 'Speaker' : nameOf(S.labels[i])) + ': ' + p.text).join('\n') + '\n';

  async function save() {
    if (!S || !S.ended) return;
    const base = 'recording-' + stamp(), audio = audioBlob(), text = new Blob([textOf()], { type: 'text/plain' });
    try {
      if (window.showDirectoryPicker) {
        if (!S.dir) S.dir = await window.showDirectoryPicker({ mode: 'readwrite' });
        for (const [name, blob] of [[base + '.' + extOf(), audio], [base + '.txt', text]]) { const f = await S.dir.getFileHandle(name, { create: true }); const w = await f.createWritable(); await w.write(blob); await w.close(); }
        S.saved = true; say('Saved to the folder ' + S.dir.name + ': ' + base + '.' + extOf() + ' and ' + base + '.txt');
      } else {
        for (const [name, blob] of [[base + '.' + extOf(), audio], [base + '.txt', text]]) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); }
        S.saved = true; say('Saved to your Downloads folder: ' + base + '.' + extOf() + ' and ' + base + '.txt');
      }
    } catch (e) { if (e && e.name !== 'AbortError') say('Could not save: ' + (e.message || e)); }
  }

  async function openFolder() {
    if (window.showDirectoryPicker) {
      try { S.dir = await window.showDirectoryPicker({ mode: 'readwrite', startIn: S.dir || 'downloads' }); say('Folder: ' + S.dir.name); } catch (e) { /* closed */ }
    } else say(S && S.saved ? 'Your files are in the Downloads folder of this device (the Files app on a phone).' : 'Nothing is saved yet. Press Save first.');
  }

  function clearIt() {
    if (!S) return;
    if ((S.parts.length || S.total > SR) && !window.confirm('Clear this recording and start a new one? Its audio and text are deleted from this window.' + (S.saved ? ' Files already saved stay where they are.' : ''))) return;
    if (S.stream) { S.stopping = true; clearInterval(S.tick); try { S.mr && S.mr.state !== 'inactive' && S.mr.stop(); } catch (e) {} S.stream.getTracks().forEach((t) => t.stop()); try { S.ctx.close(); } catch (e) {} }
    const dir = S.dir; S = fresh(); S.dir = dir; S.ended = false;
    el.tr.textContent = ''; el.time.textContent = '00:00'; el.dot.classList.remove('on'); el.stop.disabled = true;
    [el.save, el.open, el.clear, el.go].forEach((b) => { b.disabled = true; }); say('Cleared. Press the record button to start again.'); draw();
    start();
  }

  async function goOn() {
    if (!S) return;
    if (S.stream) await stop();
    if (!S.parts.length) return;
    const V = window.PhantomVoice, bytes = await audioBlob().arrayBuffer();
    const digest = V.toHex(await crypto.subtle.digest('SHA-256', bytes.byteLength ? bytes : new TextEncoder().encode(textOf() + S.t0)));
    const items = [{ name: 'Recording ' + stamp(), digest, seconds: Math.round(seconds() * 10) / 10, recorded: V.localStamp(S.endedAt || Date.now()),
      sentences: S.parts.map((p, i) => ({ text: p.text, start: Math.round(p.start * 10) / 10, end: Math.round(p.end * 10) / 10, speaker: S.labels[i] == null ? null : S.labels[i] + 1 })) }];
    const post = document.createElement('form'); post.method = 'post'; post.action = appPath(V.form.dataset.transcript);
    for (const [n, v] of [['items', JSON.stringify(items)], ['back', V.form.querySelector('input[name=back]').value]]) { const f = document.createElement('input'); f.type = 'hidden'; f.name = n; f.value = v; post.appendChild(f); }
    document.body.appendChild(post); post.submit();
  }

  function close() {
    if (S && (S.stream || (S.parts.length && !S.saved)) && !window.confirm(S.stream ? 'Stop the recording and close this window? The text so far is lost unless you saved it.' : 'Close this window? The recording is not saved yet.')) return;
    if (S && S.stream) { S.stopping = true; clearInterval(S.tick); try { S.mr && S.mr.state !== 'inactive' && S.mr.stop(); } catch (e) {} S.stream.getTracks().forEach((t) => t.stop()); try { S.ctx.close(); } catch (e) {} }
    S = null; shut(win);
  }

  // the language and model pills follow the Source window's own choices
  (() => {
    const V = window.PhantomVoice; if (!V) return;
    V.lang.querySelectorAll('option').forEach((o) => { const n = document.createElement('option'); n.value = o.value; n.textContent = o.textContent; el.lang.appendChild(n); });
    el.lang.value = V.lang.value; el.model.value = V.pick.value;
    el.lang.addEventListener('change', () => { V.lang.value = el.lang.value; V.lang.dispatchEvent(new Event('change')); });
    el.model.addEventListener('change', () => { V.pick.value = el.model.value; V.pick.dispatchEvent(new Event('change')); });
  })();
  if (!window.showDirectoryPicker) el.open.title = 'Where the files are';

  el.stop.addEventListener('click', stop); el.save.addEventListener('click', save); el.open.addEventListener('click', openFolder); el.clear.addEventListener('click', clearIt); el.go.addEventListener('click', goOn);
  $('[data-rec-x]').addEventListener('click', close);
  win.addEventListener('cancel', (e) => { e.preventDefault(); close(); });
  window.PhantomRec = { open: () => { open(win); if (!S || (!S.stream && !S.ended)) start(); } };
})();
