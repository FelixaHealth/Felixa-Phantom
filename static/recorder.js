// The recording window, in four steps: it listens to the microphone, you stop and listen back, the sound is turned into text on this device, and you say
// who is speaking on each line (a best guess from the sound is filled in). A recording file can be chosen instead of the microphone. Nothing is sent
// until Save, which keeps the recording and its text inside the app, under a name, in a folder; nothing is written to the computer as a file.
(() => {
  const win = document.getElementById('rec-win');
  if (!win) return;
  document.body.appendChild(win);      // outside the Source window, which is itself a closed dialog until it is opened
  const $ = (s) => win.querySelector(s);
  const here = (document.currentScript && document.currentScript.src) || location.href;
  const SR = 16000, MAX_SECONDS = 60 * 60, SPEAKERS = 6, COLORS = ['#14572b', '#b7791f', '#7a5230', '#8a9a5b', '#c2410c', '#6b6b5c'];
  const two = (n) => String(n).padStart(2, '0');
  const clock = (sec) => { sec = Math.max(0, Math.floor(sec)); const h = Math.floor(sec / 3600); return (h ? h + ':' : '') + two(Math.floor(sec / 60) % 60) + ':' + two(sec % 60); };
  const AC = window.AudioContext || window.webkitAudioContext;
  const el = { time: $('.rec-time'), wave: $('.rec-wave'), dot: $('.rec-dot'), state: $('[data-rec-state]'), help: $('[data-rec-help]'), bar: $('[data-rec-bar]'), tr: $('[data-rec-tr]'),
    lang: $('[data-rec-lang]'), model: $('[data-rec-model]'), name: $('[data-rec-name]'), folder: $('[data-rec-folder]'), where: $('[data-rec-where]'), file: $('[data-rec-file]'),
    pause: $('[data-rec-pause]'), stop: $('[data-rec-stop]'), retry: $('[data-rec-retry]'), clear: $('[data-rec-clear]'), pick: $('[data-rec-pick]'), play: $('[data-rec-play]'),
    read: $('[data-rec-read]'), people: $('[data-rec-people]'), save: $('[data-rec-save]'), go: $('[data-rec-go]'), cancel: $('[data-rec-cancel]') };
  const open = (d) => { d.hidden = false; if (!d.open) { if (d.showModal) d.showModal(); else d.setAttribute('open', ''); } };
  const shut = (d) => { if (d.close) { try { d.close(); } catch (e) {} } d.removeAttribute('open'); d.hidden = true; };

  const UNSAVED = 'Continue saves the recording and its text in the folder above, then goes on to the analysis.';
  let S = null;                        // the take in the window
  let speaker = null, source = null;   // playing back: the audio output and what is sounding now
  let lock = null;                     // keeps the screen on while recording and while turning into text: a phone that locks stops both

  async function awake(on) {
    try {
      if (on && !lock && navigator.wakeLock) { lock = await navigator.wakeLock.request('screen'); lock.addEventListener('release', () => { lock = null; }); }
      else if (!on && lock) { const held = lock; lock = null; await held.release(); }
    } catch (e) { /* not every browser can; the recording goes on */ }
  }
  const working = () => !!(S && ((S.mr && S.mr.state !== 'inactive') || S.busy));

  const fresh = () => ({ stream: null, mr: null, ctx: null, tick: null, ran: 0, since: 0, blobs: [], blob: null, filename: '', name: '', chosen: false, endedAt: 0,
    pcm: null, seconds: 0, lines: null, busy: false, saving: null, saved: false, kept: null });
  const say = (t) => { el.where.textContent = t; };
  const big = (state, help) => { el.state.textContent = state; el.help.textContent = help || ''; el.help.hidden = !help; };
  const time = (sec) => { el.time.textContent = clock(sec); };
  const button = (b, label) => { if (SHOWN[label]) b.querySelector('.rec-ib').innerHTML = SHOWN[label]; b.querySelector('.rec-cap').textContent = label; b.setAttribute('aria-label', label); b.title = label; };

  const SHOWN={"Pause": "<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M8 5v14M16 5v14\" /></svg>", "Resume": "<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M7 4l13 8-13 8z\" /></svg>", "Play": "<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M7 4l13 8-13 8z\" /></svg>", "Stop": "<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><rect x=\"6\" y=\"6\" width=\"12\" height=\"12\" rx=\"2\" fill=\"currentColor\" /></svg>", "Beep on": "<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0\" /></svg>", "Beep off": "<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M8.7 3A6 6 0 0 1 18 8c0 2.6.4 4.5 1 6M17 17H3s3-2 3-9c0-.7.1-1.4.3-2M10.3 21a1.94 1.94 0 0 0 3.4 0M3 3l18 18\" /></svg>"};      /* the icon that goes with a button's name, where the name changes */
  function stage(name) {
    win.dataset.stage = name;
    win.querySelectorAll('[data-on]').forEach((b) => { b.hidden = !b.dataset.on.split(' ').includes(name); });
    [el.read, el.play, el.pick, el.clear, el.lang, el.model].forEach((b) => { b.disabled = false; });      // a step never starts with what the last one greyed out
    el.dot.classList.remove('on');
  }

  // ---- playing back -----------------------------------------------------------------
  function stopPlay() {
    if (source) { source.onended = null; try { source.stop(); } catch (e) {} source = null; }
    button(el.play, 'Play'); el.play.classList.remove('on');
    el.tr.querySelectorAll('.rec-ts.on').forEach((b) => b.classList.remove('on'));
  }

  const floats = (take, from, to) => { const part = take.pcm.subarray(from, to), out = new Float32Array(part.length); for (let i = 0; i < part.length; i++) out[i] = part[i] / 32768; return out; };

  function play(take, from, to, done) {
    stopPlay();
    const audio = floats(take, Math.max(0, Math.floor(from * SR)), Math.min(take.pcm.length, Math.ceil(to * SR)));
    if (!audio.length || !AC) return false;
    speaker = speaker || new AC();
    if (speaker.resume) speaker.resume();
    const sound = speaker.createBuffer(1, audio.length, SR);
    sound.getChannelData(0).set(audio);
    source = speaker.createBufferSource(); source.buffer = sound; source.connect(speaker.destination);
    source.onended = () => { source = null; stopPlay(); if (done) done(); };
    source.start();
    return true;
  }

  // ---- step 1: listening --------------------------------------------------------------
  // ---- a dot per speaker, while listening ------------------------------------------------
  function dots(count, who) {
    const row = $('[data-rec-heard]');
    row.hidden = false;      // while listening this is the radar, with or without a voice on it
    if (!count) { row.textContent = ''; return; }
    while (row.querySelectorAll('i').length < count) { const d = document.createElement('i'); d.style.background = d.style.color = COLORS[row.querySelectorAll('i').length]; row.insertBefore(d, row.querySelector('span')); }
    let name = row.querySelector('span'); if (!name) { name = document.createElement('span'); row.appendChild(name); }
    [...row.querySelectorAll('i')].forEach((d, i) => d.classList.toggle('now', i === who));
    name.textContent = 'Speaker ' + (who + 1);
  }

  // ---- heated moments: the radar turns red and names it; a beep when the switch is on ----
  let beeping = false; try { beeping = localStorage.getItem('rec.beep') === '1'; } catch (e) { /* private mode */ }
  const beepKey = $('[data-rec-beep]');
  const beepShow = () => { beepKey.classList.toggle('beeping', beeping); beepKey.setAttribute('aria-pressed', String(beeping)); button(beepKey, beeping ? 'Beep on' : 'Beep off'); };
  function beep(take) {
    if (!beeping || !take.ctx || take.tension >= 5 || performance.now() < (take.calmUntil || 0)) return;
    const at = take.ctx.currentTime, osc = take.ctx.createOscillator(), vol = take.ctx.createGain();
    osc.frequency.value = 880; vol.gain.setValueAtTime(0.25, at); vol.gain.exponentialRampToValueAtTime(0.001, at + 0.25);
    osc.connect(vol); vol.connect(take.ctx.destination); osc.start(at); osc.stop(at + 0.25);
    take.deaf = performance.now() + 400;          // the app does not listen to its own beep
  }
  function alarm(take, kind) {
    const now = performance.now(), again = take.alarmed && now - take.alarmed < 60000;
    take.alarmed = now; take.alarms = (take.alarms || 0) + 1;
    take.alarm = (again ? 'Escalating: ' : '') + kind + ' \u00b7 ' + take.alarms;
    take.alarmUntil = now + 4000;
    win.classList.remove('alert'); void win.offsetWidth; win.classList.add('alert');
    el.state.textContent = take.alarm; beep(take);
  }
  function calm() { win.classList.remove('alert'); }

  // ---- the live tension line under the radar. Green: calm. Yellow: tension building (T, T', a first attack). Red: heated, and time to slow down ----
  const BANDS = [[5, 'Heated', '#c0392b'], [0.8, 'Building', '#e2ac00'], [0, 'Calm', '#2f8f57']], band = (n) => BANDS.find((b) => n >= b[0]);
  // a soft low tone at each turn of the breath: rising to breathe in (4 seconds), falling to breathe out (6 seconds)
  function breath(take, from, to) {
    if (!beeping || !take.ctx) return;
    const at = take.ctx.currentTime, osc = take.ctx.createOscillator(), vol = take.ctx.createGain();
    osc.frequency.setValueAtTime(from, at); osc.frequency.linearRampToValueAtTime(to, at + 0.8);
    vol.gain.setValueAtTime(0.001, at); vol.gain.linearRampToValueAtTime(0.14, at + 0.3); vol.gain.exponentialRampToValueAtTime(0.001, at + 0.9);
    osc.connect(vol); vol.connect(take.ctx.destination); osc.start(at); osc.stop(at + 0.95);
    take.deaf = performance.now() + 1000;          // the app does not listen to its own tone
  }
  function heard(text, tags) { const p = win.querySelector('.rec-heard'); if (!p) return; p.textContent = ''; [].concat(tags || []).forEach((v) => { if (!v) return; const b = document.createElement('b'); b.textContent = v; p.appendChild(b); }); p.appendChild(document.createTextNode(text)); }
  /* the moment: 1 tension (T), 2 incident (I), 3 escalation (E: hostility answered or repeated), 0 calm; calming words, or a voice slowing or dropping, step it down */
  function moment(take,x){
    var k=x.kinds||[], hit=k.some(function(v){ return v==='Insult'||v==='Threat'||v==='Hostile words'; }), was=take.stage||0, now=performance.now(), next=was;
    if(hit){ next=was>=2?3:2; }
    else if(x.calm){ next=was>1?1:0; take.eased=now; }
    else if(was&&(x.quieter||x.slower)&&!k.length&&!x.early){ next=was-1; take.eased=now; }
    else if(x.early||x.loud||x.fast||x.over||k.length){ next=Math.max(1,was); }
    else if(was&&(take.still=(take.still||0)+1)>=4){ next=0; take.eased=now; }
    if(hit||x.early||x.loud||x.fast||x.over||k.length){ take.still=0; take.hitAt=now; }
    if(next>was) take.eased=0;
    take.stage=next; take.tension=[0.4,2,3.5,8][next]; x.stage=next; x.hit=hit; x.eased=next<was;
  }
  function marks(x){
    var out=[];
    (x.kinds||[]).forEach(function(v){ var t=v==='Insult'||v==='Threat'?v:'Heated language'; if(out.indexOf(t)<0) out.push(t); });
    if(x.early&&!out.length) out.push('Tension');
    if(x.calm) out.push('Calm move');
    if(x.loud) out.push('Louder'); if(x.quieter) out.push('Quieter'); if(x.fast) out.push('Faster'); if(x.slower) out.push('Slower');
    return out;
  }
  function tensionLine(take, ROW) {
    let box = win.querySelector('.rec-heat');
    if (!box) {
      box = document.createElement('div'); box.className = 'rec-heat';
      box.innerHTML = '<b class="rec-level" role="status"><\u002fb><div class="rec-calm" role="status" hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 11V6a2 2 0 0 0-4 0M14 10V4a2 2 0 0 0-4 0v2M10 10.5V6a2 2 0 0 0-4 0v8M18 8a2 2 0 0 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.86-5.99-2.34l-3.6-3.6a2 2 0 0 1 2.83-2.82L7 15" /><\u002fsvg><b><\u002fb><\u002fdiv><canvas aria-hidden="true"><\u002fcanvas><p class="rec-heard" role="status"><\u002fp>';
      ROW.after(box);
    }
    box.hidden = false;
    const wait = take.ctx && take.ctx.state !== 'running' ? 'Tap to start listening' : take.heatFailed ? 'Live marks unavailable on this device' : take.heatOn ? '' : 'Loading the listener\u2026';
    if (wait) { const l = box.querySelector('.rec-level'); l.hidden = false; l.textContent = wait; l.dataset.at = 'Wait'; box.querySelector('.rec-calm').hidden = true; delete win.dataset.level; return; }
    const now = performance.now(), v = take.tension || 0, [, word, ink] = band(v);
    if (take.since && now - (take.sampled || 0) >= 1000) { take.sampled = now; take.levels.push(v); if (take.levels.length > 120) take.levels.shift(); }
    /* a stage nobody feeds cools by itself: escalation after half a minute, the rest a little later */
    if (take.stage && now - (take.hitAt || 0) > (take.stage === 3 ? 30000 : 25000)) { take.stage = take.stage === 3 ? 1 : 0; take.tension = [0.4, 2][take.stage]; take.eased = now; take.hitAt = now; }
    const st = take.since ? take.stage || 0 : 0, easing = !!take.eased && now - take.eased < 8000 && st < 3, label = box.querySelector('.rec-level'), palm = box.querySelector('.rec-calm');
    label.hidden = st > 0 && !easing; palm.hidden = !label.hidden; label.textContent = easing ? 'De-escalation' : word; label.dataset.at = easing ? 'Calm' : word;
    palm.dataset.k = st === 3 ? 'red' : 'yellow';
    if (st === 3) {                                   // escalation only: paced breathing
      if (!take.calmFrom || now > take.calmUntil) { take.calmFrom = now; take.half = null; }
      take.calmUntil = now + 2000;
      const inward = (now - take.calmFrom) % 10000 < 4000;
      if (take.half !== inward) { take.half = inward; palm.querySelector('b').textContent = inward ? 'Escalation \u00b7 breathe in' : 'Escalation \u00b7 breathe out'; breath(take, inward ? 262 : 392, inward ? 392 : 262); }
    } else { take.calmUntil = 0; take.half = null; if (st) palm.querySelector('b').textContent = st === 2 ? 'Incident' : 'Tension'; }
    win.dataset.level = label.hidden ? (st === 3 ? 'heated' : 'building') : 'calm';
    const c = box.querySelector('canvas'), g = c.getContext('2d'), w = c.width = c.clientWidth * 2 || 600, h = c.height = c.clientHeight * 2 || 80, y = (n) => h - 4 - (n / 10) * (h - 8);
    g.lineWidth = 2;
    [[0.8, 'rgba(226,172,0,.45)'], [5, 'rgba(192,57,43,.4)']].forEach(([n, col]) => { g.strokeStyle = col; g.beginPath(); g.moveTo(0, y(n)); g.lineTo(w, y(n)); g.stroke(); });
    const past = take.levels.concat(v), dx = w / 120;
    g.lineWidth = 6; g.lineCap = 'round';
    past.forEach((n, i) => { if (!i) return; const x = w - (past.length - 1 - i) * dx; g.strokeStyle = band(n)[2]; g.beginPath(); g.moveTo(x - dx, y(past[i - 1])); g.lineTo(x, y(n)); g.stroke(); });
    box.dataset.ink = ink;
  }

  function follow(take, sound) {
    if (!window.Worker || !take.ctx.createScriptProcessor) return;
    try {
      take.live = new Worker(new URL('whisper/live.js' + new URL(here).search, here), { type: 'module' });
      take.live.onmessage = (e) => { if (S !== take) return; if (e.data.overlap) { take.overAt = performance.now(); if (!take.stage) { take.stage = 1; take.tension = 2; } take.hitAt = take.overAt; take.tags = (take.tags || []).filter((v) => v !== 'Speaking at once').concat('Speaking at once'); heard(take.line || '', take.tags); return; } dots(e.data.count, e.data.who); };
      take.heat = new Worker(new URL('whisper/alert.js' + new URL(here).search, here), { type: 'module' });
      take.heat.onerror = () => { take.heatOn = false; take.heatFailed = true; };
      take.heat.onmessage = (e) => { if (S !== take) return; if (e.data.failed) take.heatFailed = true; if (e.data.ready) { take.heatOn = true; take.levels = []; } if (e.data.kind) alarm(take, e.data.kind); if (e.data.error) heard(e.data.error, 'Error');
        if (e.data.line) { const x = e.data; x.over = performance.now() - (take.overAt || -1e9) < 4000; moment(take, x); take.line = x.line; take.tags = marks(x).concat(x.over ? ['Speaking at once'] : []); heard(take.line, take.tags); } };
      take.tap = take.ctx.createScriptProcessor(4096, 1, 1);
      take.tap.onaudioprocess = (e) => { if (!take.since || !take.live || performance.now() < (take.deaf || 0)) return;
        const msg = { pcm: new Float32Array(e.inputBuffer.getChannelData(0)), rate: take.ctx.sampleRate };
        take.live.postMessage(msg); take.heat.postMessage(msg);
      };
      sound.connect(take.tap); take.tap.connect(take.ctx.destination);
    } catch (e) { take.heatFailed = true; /* no dots on this device; the recording goes on */ }
  }

  win.addEventListener('click', () => { if (S && S.ctx && S.ctx.state !== 'running' && S.ctx.resume) S.ctx.resume(); });

  function release(take) {
    if (!take) return;
    if (take.tap) { take.tap.onaudioprocess = null; take.tap.disconnect(); take.tap = null; }
    if (take.live) { take.live.terminate(); take.live = null; }
    if (take.heat) { take.heat.terminate(); take.heat = null; }
    calm();
    awake(false);
    clearInterval(take.tick);
    if (take.stream) take.stream.getTracks().forEach((t) => t.stop());
    if (take.ctx) { try { take.ctx.close(); } catch (e) {} }
    take.stream = null; take.ctx = null;
  }

  function drop() {
    stopPlay();
    const old = S; S = null;          // first, so a recording that ends now is ignored
    if (old && old.busy && window.PhantomVoice) window.PhantomVoice.stop();
    if (old && old.mr && old.mr.state !== 'inactive') { try { old.mr.stop(); } catch (e) {} }
    release(old);
  }

  const elapsed = (take) => (take.ran + (take.since ? performance.now() - take.since : 0)) / 1000;

  // a voice is a sound well above the room's own steady noise; it is shown for a moment after the last word, so the line does not flicker between words
  function hears(take, an) {
    const buf = new Uint8Array(an.fftSize); an.getByteTimeDomainData(buf);
    let sum = 0; for (const v of buf) sum += ((v - 128) / 128) ** 2;
    const rms = Math.sqrt(sum / buf.length);
    take.floor = take.floor === undefined ? Math.min(rms, 0.01) : rms < take.floor ? rms : take.floor * 1.005 + 0.00002;
    if (rms > Math.max(0.006, take.floor * 2.5)) take.heard = performance.now();
    return !!take.heard && performance.now() - take.heard < 900;
  }

  function paintWave(an, seen, voice) {
    const c = el.wave, g = c.getContext('2d'), w = c.width, h = c.height, buf = new Uint8Array(an.fftSize);
    an.getByteTimeDomainData(buf);
    let peak = 0; for (const v of buf) peak = Math.max(peak, Math.abs(v - 128) / 128);
    seen.push([peak, voice]); if (seen.length > 48) seen.shift();
    g.clearRect(0, 0, w, h);
    seen.forEach(([v, on], i) => { const bh = Math.max(3, v * h * 1.6), x = i * (w / 48); g.fillStyle = on ? '#7bd08f' : '#8b867c'; g.fillRect(x, (h - bh) / 2, Math.max(2, w / 48 - 2), bh); });
  }

  const why = (e) => {
    const name = (e && e.name) || '';
    if (name === 'NotAllowedError' || name === 'SecurityError') return ['The microphone is blocked for this page.', 'Click the icon beside the web address, set Microphone to Allow, then press Try again. Or choose a recording file.'];
    if (name === 'NotFoundError' || name === 'OverconstrainedError') return ['No microphone was found.', 'Connect a microphone, then press Try again. Or choose a recording file.'];
    if (name === 'NotReadableError' || name === 'AbortError') return ['The microphone is busy.', 'Close the other app that is using it, then press Try again. Or choose a recording file.'];
    return ['The microphone did not start.', 'Press Try again, or choose a recording file.'];
  };

  function blocked(state, help) {
    stage('blocked'); el.bar.hidden = true; big(state, help); say('');
    el.pick.disabled = false;
  }

  async function start() {
    drop();
    const take = S = fresh();
    const old = win.querySelector('.rec-heat'); if (old) old.hidden = true; if (win.querySelector('.rec-heard')) heard('', '');
    stage('wait'); dots(0); time(0); el.bar.hidden = true; big('Waiting for the microphone\u2026', 'Allow microphone access to begin recording.'); say('');
    if (!window.PhantomVoice) { blocked('Speech to text does not work in this browser.', 'Close this window and add the recording file with the upload button, or use another browser.'); el.retry.hidden = true; el.pick.hidden = true; return; }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) { blocked('This browser cannot record.', 'Choose a recording file instead.'); el.retry.hidden = true; return; }
    // the audio listener is started here, inside the tap: a phone may leave one that starts later asleep, and then nothing is heard live
    let early = null; try { early = new AC(); if (early.resume) early.resume(); } catch (e) { early = null; }
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch (e) { if (early) early.close(); if (S === take) blocked(...why(e)); return; }
    if (S !== take) { stream.getTracks().forEach((t) => t.stop()); if (early) early.close(); return; }      // closed while the browser was still asking
    take.stream = stream;
    try {
      take.mr = new MediaRecorder(stream, { audioBitsPerSecond: 32000 });
      take.mr.ondataavailable = (e) => { if (e.data && e.data.size) take.blobs.push(e.data); };
      take.mr.onstop = () => finished(take);
      take.mr.start(1000);
    } catch (e) { release(take); blocked('This browser cannot record.', 'Choose a recording file instead.'); el.retry.hidden = true; return; }
    take.since = performance.now();
    let an = null; const seen = [];
    try { take.ctx = early || new AC(); if (take.ctx.resume) take.ctx.resume(); an = take.ctx.createAnalyser(); an.fftSize = 2048; const sound = take.ctx.createMediaStreamSource(stream); sound.connect(an); follow(take, sound); } catch (e) { an = null; }     // the moving line only
    take.tick = setInterval(() => {
      if (S !== take) return;
      const sec = elapsed(take); time(sec); el.bar.value = sec;
      if (an && take.since && take.ctx.state === 'running') {
        const voice = hears(take, an), said = voice ? '\u25cf Voice detected' : 'Listening, no voice';
        paintWave(an, seen, voice); win.classList.toggle('voice', voice);
        const hot = performance.now() < (take.alarmUntil || 0);
        if (!hot) calm();
        if (!hot && el.state.textContent !== said) el.state.textContent = said;
      }
      tensionLine(take, $('[data-rec-heard]'));
      if (sec >= MAX_SECONDS) stopRecording();
    }, 200);
    awake(true);
    stage('listen'); el.dot.classList.add('on'); el.bar.max = MAX_SECONDS; el.bar.value = 0; el.bar.hidden = false;
    button(el.pause, 'Pause'); el.pause.classList.remove('on'); el.stop.disabled = false;
    big('\u25cf Listening', 'Up to 60 minutes. Keep this window open.');
  }

  function pause() {
    const take = S; if (!take || !take.mr) return;
    if (take.mr.state === 'recording') {
      take.mr.pause(); win.classList.remove('voice'); take.ran += performance.now() - take.since; take.since = 0;
      el.dot.classList.remove('on'); el.pause.classList.add('on'); button(el.pause, 'Resume'); big('Paused', 'Press Resume to go on.');
    } else if (take.mr.state === 'paused') {
      take.mr.resume(); take.since = performance.now();
      el.dot.classList.add('on'); el.pause.classList.remove('on'); button(el.pause, 'Pause'); big('\u25cf Listening', 'Keep this window open. Press Stop and review when you are done.');
    }
  }

  function stopRecording() {
    const take = S; if (!take || !take.mr || take.mr.state === 'inactive') return;
    take.ran = elapsed(take) * 1000; take.since = 0; el.stop.disabled = true; win.classList.remove('voice');
    take.mr.stop();
  }

  const defaultName = (ms) => { const d = new Date(ms); return 'Recording ' + d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }) + ', ' + two(d.getHours()) + ':' + two(d.getMinutes()); };

  function finished(take) {
    release(take);
    if (S !== take) return;
    const mime = take.mr.mimeType || 'audio/webm';
    take.blob = new Blob(take.blobs, { type: mime });
    take.filename = 'recording.' + (/mp4/.test(mime) ? 'm4a' : /ogg/.test(mime) ? 'ogg' : 'webm');
    take.endedAt = Date.now(); take.name = defaultName(take.endedAt - take.ran);
    review(take);
  }

  // ---- step 2: listening back --------------------------------------------------------
  async function review(take) {
    stage('review'); el.bar.hidden = true; say(''); big('Reading the recording\u2026');
    el.read.disabled = true; el.play.disabled = true;
    try {
      const audio = await window.PhantomVoice.samples(await take.blob.arrayBuffer());
      if (S !== take) return;
      const pcm = new Int16Array(audio.length);
      for (let i = 0; i < audio.length; i++) pcm[i] = Math.max(-1, Math.min(1, audio[i])) * 32767;
      take.pcm = pcm; take.seconds = audio.length / SR;
    } catch (e) {
      if (S === take) big('This browser cannot read ' + (take.chosen ? take.name : 'the recording') + '.', 'Convert it to MP3 or WAV, or record again.');
      return;
    }
    time(take.seconds);
    if (take.seconds < 0.6) { big('The recording is empty.', 'Press Record again.'); return; }
    big(take.chosen ? take.name : 'Recording ready', clock(take.seconds) + ' long. ' + (take.seconds >= MAX_SECONDS - 1 && !take.chosen ? 'That is the 60 minute limit. ' : '') + 'Listen to it, then turn it into text.');
    el.read.disabled = false; el.play.disabled = false;
  }

  function playAll() {
    const take = S; if (!take || !take.pcm) return;
    if (el.play.classList.contains('on')) { stopPlay(); return; }
    if (play(take, 0, take.seconds)) { el.play.classList.add('on'); button(el.play, 'Stop'); }
  }

  // ---- step 3: turning it into text --------------------------------------------------
  async function read() {
    const take = S; if (!take || !take.pcm || take.busy) return;
    const V = window.PhantomVoice;
    take.busy = true; stopPlay();
    const minutes = Math.round(take.seconds / 60);
    const busy = () => { el.bar.hidden = true; big('Turning it into text\u2026', 'This happens on this device and can take ' + (minutes > 15 ? 'as long as the recording or longer. Plug the device in and keep' : 'a few minutes. Keep') + ' this window open.'); };
    const bar = (done, all) => { el.bar.max = all || 1; el.bar.value = done; el.bar.hidden = false; };
    stage('working'); say(''); busy(); awake(true);
    try {
      const done = await V.run(floats(take, 0, take.pcm.length), el.model.value, el.lang.value, (kind, m) => {
        if (S !== take) return;
        if (kind === 'download') { big('Downloading the speech model once\u2026', (m.loaded / 1048576).toFixed(0) + ' of ' + (m.total / 1048576).toFixed(0) + ' MB'); bar(m.loaded, m.total); }
        else if (kind === 'progress' && m.stage === 'voices') { big('Telling the voices apart\u2026', m.done + ' of ' + m.total + ' lines. Keep this window open.'); bar(m.done, m.total); }
        else if (kind === 'progress' && minutes > 5) { big('Turning it into text\u2026', Math.min(minutes, Math.round(m.done / 60)) + ' of ' + minutes + ' minutes done. Keep this window open.'); bar(m.done, m.total); }
        else busy();
      });
      if (S !== take) return;
      take.lines = (done.sentences || []).map((s, i) => ({ text: s.text, start: s.start || 0, end: s.end || 0, print: done.prints ? done.prints[i] : null,
        who: Math.min(SPEAKERS, Math.max(1, s.speaker || 1)) })).filter((s) => s.text && /[\p{L}\p{N}]/u.test(s.text));
      take.edited = false; el.people.value = '0';
    } catch (e) {
      take.busy = false; awake(false);
      if (S !== take) return;
      stage('review'); el.bar.hidden = true; big('The speech model could not run here.', (e.message || e) + ' Try the Fast model, or another browser.');
      return;
    }
    take.busy = false; awake(false); el.bar.hidden = true;
    if (!take.lines.length) { stage('review'); big('No speech was heard.', 'Press Record again.'); return; }
    words(take);
  }

  // Stops the text being made; the recording stays, to be listened to or tried again.
  function cancel() {
    const take = S; if (!take || !take.busy) return;
    window.PhantomVoice.stop(); take.busy = false; awake(false); review(take);
  }

  // ---- step 4: who is speaking, then Save --------------------------------------------
  function words(take) {
    stage('words'); el.tr.textContent = '';
    take.lines.forEach((line) => {
      const li = document.createElement('li'); li.className = 'rec-ln';
      const ts = document.createElement('button'); ts.type = 'button'; ts.className = 'rec-ts'; ts.textContent = clock(line.start);
      ts.setAttribute('aria-label', 'Play from ' + clock(line.start)); ts.title = 'Play this line';
      ts.addEventListener('click', () => { if (ts.classList.contains('on')) { stopPlay(); return; } if (play(take, line.start, Math.max(line.end, line.start + 1))) ts.classList.add('on'); });
      const who = document.createElement('select'); who.className = 'rec-who'; who.setAttribute('aria-label', 'Who is speaking at ' + clock(line.start));
      for (let n = 1; n <= SPEAKERS; n++) { const o = document.createElement('option'); o.value = String(n); o.textContent = 'Speaker ' + n; who.appendChild(o); }
      who.value = String(line.who); who.style.backgroundColor = COLORS[line.who - 1];
      who.addEventListener('change', () => { line.who = Number(who.value); who.style.backgroundColor = COLORS[line.who - 1]; take.edited = true; });
      const tx = document.createElement('span'); tx.textContent = line.text;
      li.append(ts, who, tx); el.tr.appendChild(li);
    });
    el.tr.scrollTop = 0;
    el.people.parentNode.hidden = take.lines.filter((l) => l.print).length < 2; el.people.disabled = false;
    el.name.value = take.name; el.name.readOnly = false; el.folder.disabled = false; el.folder.selectedIndex = 0;
    el.save.disabled = false; el.go.disabled = false; say(UNSAVED);
    if (take.send) { take.send = false; el.go.click(); }      // "Send to analytics" pressed before there was text
  }

  // Told how many people spoke (or asked to work it out again), the lines are grouped again by their voices; nothing is transcribed twice.
  async function regroup() {
    const take = S; if (!take || !take.lines || take.saved) return;
    if (take.edited && !window.confirm('Sort every line again? Changes you made to single lines are replaced.')) { el.people.value = String(take.people || 0); return; }
    try {
      const { groupVoices } = await import(new URL('whisper/speakers.js', here).href);
      if (S !== take) return;
      const count = Number(el.people.value);
      const who = groupVoices(take.lines.map((l) => l.print), take.lines.map((l) => l.end - l.start), { count });
      take.lines.forEach((l, i) => { l.who = who ? who[i] + 1 : 1; });
      take.people = count; take.edited = false;
      el.tr.querySelectorAll('.rec-who').forEach((s, i) => { s.value = String(take.lines[i].who); s.style.backgroundColor = COLORS[take.lines[i].who - 1]; });
    } catch (e) { say('Could not sort the lines again: ' + (e.message || e)); }
  }

  const sentences = (take) => take.lines.map((l) => ({ text: l.text, start: Math.round(l.start * 10) / 10, end: Math.round(l.end * 10) / 10, speaker: l.who }));

  // Keeps the recording in the app. True once it is there. A press while it is still on its way waits for that same save.
  function save() {
    const take = S, V = window.PhantomVoice;
    if (!take || !take.lines || !V) return Promise.resolve(false);
    if (take.saved) return Promise.resolve(true);
    if (!take.saving) take.saving = send(take, V).finally(() => { take.saving = null; });
    return take.saving;
  }

  async function send(take, V) {
    const name = el.name.value.trim() || take.name, folder = el.folder.value;      // as they were at the press
    el.save.disabled = true; say('Saving in the app\u2026');
    try {
      const bytes = await take.blob.arrayBuffer();
      const digest = V.toHex(await crypto.subtle.digest('SHA-256', bytes));
      take.kept = await V.keep({ name, folder_id: folder, sentences: JSON.stringify(sentences(take)),
        recorded: V.localStamp(take.endedAt || Date.now()), seconds: String(Math.round(take.seconds * 10) / 10), digest }, take.blob, take.filename);
      take.saved = true;
      if (S !== take) return true;      // the window has moved on to another recording
      el.name.value = take.kept.name; el.name.readOnly = true; el.folder.disabled = true;
      el.tr.querySelectorAll('.rec-who').forEach((s) => { s.disabled = true; }); el.people.disabled = true;
      say(take.kept.note);
    } catch (e) { if (S === take) { el.save.disabled = false; say('Could not save: ' + (e.message || e)); } }
    return take.saved;
  }

  async function goOn() {
    const take = S;
    if (await save() && S === take) location.href = appPath(take.kept.next);
  }

  const unsaved = () => S && !S.saved && (S.mr && S.mr.state !== 'inactive' || S.lines || (S.blob && !S.chosen && S.seconds > 1));

  // Something in this window would be lost by leaving the page: vault.js then stays here even if the server has to be signed in to again.
  const held = () => !!(S && !S.saved && (unsaved() || S.busy || (S.blob && !S.chosen)));
  window.PhantomHold = held;
  window.addEventListener('beforeunload', (e) => { if (held()) { e.preventDefault(); e.returnValue = ''; } });
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && working()) awake(true); });

  function again() {
    if (unsaved() && !window.confirm('Clear this recording and start a new one? It is not saved, so its sound and text are lost.')) return;
    start();
  }

  function choose(file) {
    if (!file) return;
    if (unsaved() && !window.confirm('Use this file instead? The recording here is not saved, so its sound and text are lost.')) return;
    drop();
    const take = S = fresh();
    take.chosen = true; take.blob = file; take.filename = file.name; take.name = file.name.replace(/\.[^.]+$/, '') || 'Recording'; take.endedAt = file.lastModified || Date.now();
    time(0); review(take);
  }

  function close() {
    if (unsaved() && !window.confirm('Close this window? The recording is not saved, so its sound and text are lost.')) return;
    drop(); shut(win);
  }

  // the language and model boxes follow the Source window's own choices
  (() => {
    const V = window.PhantomVoice; if (!V) return;
    V.lang.querySelectorAll('option').forEach((o) => { const n = document.createElement('option'); n.value = o.value; n.textContent = o.textContent; el.lang.appendChild(n); });
    el.lang.value = V.lang.value; el.model.value = V.pick.value;
    el.lang.addEventListener('change', () => { V.lang.value = el.lang.value; V.lang.dispatchEvent(new Event('change')); });
    el.model.addEventListener('change', () => { V.pick.value = el.model.value; V.pick.dispatchEvent(new Event('change')); });
  })();

  el.pause.addEventListener('click', pause); el.stop.addEventListener('click', stopRecording); el.retry.addEventListener('click', start);
  el.clear.addEventListener('click', again); el.play.addEventListener('click', playAll); el.read.addEventListener('click', () => { if (S) S.send = false; read(); });
  $('[data-rec-send]').addEventListener('click', () => { if (!S) return; S.send = true; read(); });
  el.people.addEventListener('change', regroup);
  el.save.addEventListener('click', save); el.go.addEventListener('click', goOn); el.cancel.addEventListener('click', cancel);
  el.pick.addEventListener('click', () => el.file.click());
  el.file.addEventListener('change', () => { const f = el.file.files[0]; el.file.value = ''; choose(f); });
  $('[data-rec-x]').addEventListener('click', close);
  win.addEventListener('cancel', (e) => { e.preventDefault(); close(); });
  beepShow();
  beepKey.addEventListener('click', () => { beeping = !beeping; try { localStorage.setItem('rec.beep', beeping ? '1' : '0'); } catch (e) { /* private mode */ } beepShow(); if (S) beep(S); });
  window.PhantomRec = { open: () => { open(win); if (!S || S.saved || !S.blob && !(S.mr && S.mr.state !== 'inactive')) start(); } };

  // The microphone at the top of every page. On this page it opens the window; from any other it leads here with ?record=1, which opens it once.
  document.querySelectorAll('[data-quick-rec]').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); window.PhantomRec.open(); }));
  const address = new URL(location.href);
  if (address.searchParams.has('record')) {
    address.searchParams.delete('record');      // a reload or a bookmark must not start the microphone by itself
    history.replaceState(history.state, '', address.pathname + address.search + address.hash);
    window.PhantomRec.open();
  }
})();
