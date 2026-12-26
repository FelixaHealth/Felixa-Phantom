// The short report of one recording: how tension moved, where it rose and eased, and what was said at those moments. Made on this device from the
// recording's own transcript and sound, shown on the recording's page and downloaded as a Word file. Word lists (English) and volume, not a verdict.
// The same file is served by Felixa Hermit (engine/server/ptb_app/voice_report.js).

const KINDS = [
  // the word lists of Phantom's reader (rules.py, taunts.py) joined with the first live list
  ['Threat', 5, /\b(i( will|'ll) (find|kill|hurt|destroy|crush) you|you('re| are) dead|watch your back|you('ll| will) regret|kill yourself|kys)\b/i],
  ['Insult', 3, /\b(idiot(s|ic)?|stupid|dumb(ass)?|morons?|losers?|trash|garbage|useless|clowns?|noobs?|pathetic|worthless|jerks?|assholes?|bitch|disgusting|subhuman|vermin|uninstall|waste of space|you('re| are) a joke|you('re| are) the problem)\b/i],
  ['Hostile words', 2, /\b(shut up|get lost|go away(?! (for|on|next|this|to|from|with)\b)|back off|piss off|screw you|fuck you|hate you|fight me|how dare you|you should be ashamed|shame on you|what('s| is) wrong with you|nobody likes you|no one likes you|everyone hates you|nobody wants you|you have no friends|everyone laughs at you|leave (this|the) (server|team|group)|go back to your country|report you|nobody asked|who asked|stop talking)\b/i],
  ['Blaming', 1, /\b(you always|you never|your fault|because of you|you people)\b/i],
  ['Put-down', 1, /\b(whatever you say|typical|ridiculous|what a genius|good job,? genius|nice going|thanks for nothing|wow,? so helpful|do you even (care|listen)|you('re| are) being (a child|childish)|not my problem|who cares|i don'?t care|i know better|someone had to say it|must be nice)\b/i],
  ['Frustration', 1, /\b(sick of|fed up|furious|i('m| am) (so )?(angry|mad|done)|so annoying|driving me (crazy|mad)|losing my (mind|temper)|can'?t believe|for god'?s? sake)\b/i],
  ['Swearing', 1, /\b(fuck(ing|ed)?|bullshit|shit(ty)?|wtf|damn(ed)?|crap|hell no|piss(ed)?|sucks?)\b/i],
];
const CALM = [
  ['Apology', /\b(i('m| am) (so )?sorry|i apologi[sz]e|my bad|my fault|forgive me)\b/i],
  ['Calming words', /\b(calm down together|let's (all )?(calm down|take a (break|breath)|talk about it)|no worries|it('s| is) (ok|okay|alright)|take your time)\b/i],
  ['Agreement', /\b(you're right|you are right|fair (point|enough)|i understand|i see your point|i agree|good point)\b/i],
  ['Thanks', /\b(thank you|thanks|appreciate it|well done|good job)\b/i],
];
const ABOUT_ONESELF = /\b(i'm|i am|i feel)( so| such)?( an?)? (idiot|stupid|dumb|loser|trash|useless|pathetic|worthless)\b/gi;
const REPORTED = /\b(he|she|they|someone|somebody)( just)? (called|said|told|wrote)\b/i;      // what someone else said is not an attack here
const BRUSH_OFF = /\b(sorry,? but|sorry you feel|sorry not sorry|thanks for nothing)\b/i;

export const clock = (s) => { const n = Math.max(0, Math.floor(s || 0)); return (n >= 3600 ? Math.floor(n / 3600) + ':' : '') + String(Math.floor(n / 60) % 60).padStart(2, '0') + ':' + String(n % 60).padStart(2, '0'); };

// the lines that were said much louder than this conversation's usual voice (samples are -1..1)
export function loudLines(lines, samples, rate) {
  const level = lines.map((l, i) => {
    const from = Math.floor(l.start * rate), to = Math.min(samples.length, Math.floor((lines[i + 1] ? lines[i + 1].start : l.end || l.start + 6) * rate));
    let sum = 0, n = 0;
    for (let j = from; j < to; j++) if (Math.abs(samples[j]) > 0.01) { sum += samples[j] * samples[j]; n++; }
    return n > rate / 4 ? Math.sqrt(sum / n) : 0;
  });
  const voiced = level.filter(Boolean).sort((a, b) => a - b), middle = voiced[voiced.length >> 1] || 0;
  return level.map((v) => voiced.length > 3 && v > Math.max(0.1, middle * 2.2));
}

// one stretch of speech moves the tension: heated wording and a raised voice add, calming words take away, and each new stretch lets older heat fade
export function step(tension, words, loud) {
  const text = String(words || '').replace(/’/g, "'").replace(ABOUT_ONESELF, '');
  const hits = REPORTED.test(text) ? [] : KINDS.filter(([, , rx]) => rx.test(text)).map(([k, w]) => [k, w]);
  if (loud) hits.push(['Raised voice', 2]);
  if (BRUSH_OFF.test(text)) hits.push(['Brush-off', 1]);
  const calm = hits.length ? [] : CALM.filter(([, rx]) => rx.test(text)).map(([k]) => k);
  const heat = hits.reduce((n, h) => n + h[1], 0);
  return { hits, calm, tension: Math.max(0, Math.min(10, tension * 0.8 + heat - (calm.length ? 2 : 0))) };
}

// lines: [{start, who, text}] -> the moments, the tension after each line, and what it adds up to
export function analyse(lines, loud = []) {
  let tension = 0, high = false, peak = { value: 0, at: 0 };
  const points = [], moments = [], counts = {};
  lines.forEach((l, i) => {
    const before = tension, { hits, calm, tension: now } = step(before, l.text, loud[i]);
    tension = now;
    const at = { start: l.start, who: l.who, text: l.text };
    hits.forEach(([k]) => { counts[k] = (counts[k] || 0) + 1; });
    if (hits.length) moments.push({ ...at, kind: hits.map((h) => h[0]).join(', '), turn: !high && tension >= 2 ? 'Escalation' : tension > before && high ? 'Escalation continues' : '' });
    if (calm.length && before > 0.5) moments.push({ ...at, kind: calm.join(', '), turn: 'De-escalation' });
    if (!high && tension >= 2) high = true;
    else if (high && tension < 1) { high = false; if (!calm.length) moments.push({ ...at, kind: 'No heated wording for a while', turn: 'Cooled down' }); }
    if (tension > peak.value) peak = { value: tension, at: l.start };
    points.push({ t: l.start, v: tension });
  });
  return { points, moments, counts, peak, end: tension };
}

export function summary(rep, lines) {
  if (!lines.length) return ['No speech was found in this recording.'];
  const heated = rep.moments.filter((m) => m.turn !== 'De-escalation' && m.turn !== 'Cooled down');
  if (!heated.length) return ['No insults, threats, swearing or raised voices were found. The conversation stayed level.'];
  const first = heated[0], out = [`Tension first rose at ${clock(first.start)}${first.who ? ', when Speaker ' + first.who + ' spoke' : ''} (${first.kind.toLowerCase()}).`];
  out.push(`It peaked at ${clock(rep.peak.at)}.`);
  const eased = rep.moments.filter((m) => m.turn === 'De-escalation' || m.turn === 'Cooled down').length;
  out.push(rep.end < 1 ? (eased ? 'It had settled by the end.' : 'The wording was level again by the end.') : 'It was still tense at the end.');
  return out;
}

function chart(rep, seconds, colour) {
  const c = document.createElement('canvas'), W = 1200, H = 420, L = 90, R = 20, T = 20, B = 50;
  c.width = W; c.height = H;
  const g = c.getContext('2d'), end = Math.max(seconds || 0, rep.points.length ? rep.points[rep.points.length - 1].t : 0, 1);
  const x = (t) => L + (t / end) * (W - L - R), y = (v) => T + (1 - v / 10) * (H - T - B);
  g.fillStyle = '#fff'; g.fillRect(0, 0, W, H);
  g.font = '26px sans-serif'; g.fillStyle = '#555'; g.strokeStyle = '#ddd'; g.lineWidth = 2;
  [[0, 'Calm'], [5, 'Tense'], [10, 'Heated']].forEach(([v, name]) => { g.beginPath(); g.moveTo(L, y(v)); g.lineTo(W - R, y(v)); g.stroke(); g.fillText(name, 4, y(v) + 8); });
  g.fillText('00:00', L, H - 14); g.textAlign = 'right'; g.fillText(clock(end), W - R, H - 14); g.textAlign = 'left';
  g.strokeStyle = colour; g.lineWidth = 6; g.lineJoin = 'round'; g.beginPath(); g.moveTo(x(0), y(0));
  let last = 0;
  rep.points.forEach((p) => { g.lineTo(x(p.t), y(last)); g.lineTo(x(p.t), y(p.v)); last = p.v; });
  g.lineTo(x(end), y(last)); g.stroke();
  rep.moments.forEach((m) => {
    const p = rep.points.filter((q) => q.t <= m.start).pop(); if (!p) return;
    g.fillStyle = m.turn === 'De-escalation' || m.turn === 'Cooled down' ? '#2b9d55' : '#c02418';
    g.beginPath(); g.arc(x(m.start), y(p.v), 11, 0, 7); g.fill();
  });
  return c;
}

// ---- the Word file: a .docx is a zip of a few XML parts; stored without compression ----
const CRC = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
function zip(files) {
  const bytes = new TextEncoder(), parts = [], index = [];
  let at = 0;
  for (const [name, data] of files) {
    const n = bytes.encode(name), d = typeof data === 'string' ? bytes.encode(data) : data;
    let crc = 0xffffffff; for (const b of d) crc = CRC[(crc ^ b) & 255] ^ (crc >>> 8); crc = (crc ^ 0xffffffff) >>> 0;
    const head = (size, fill) => { const v = new DataView(new ArrayBuffer(size)); fill(v); return new Uint8Array(v.buffer); };
    const local = head(30, (v) => { v.setUint32(0, 0x04034b50, true); v.setUint16(4, 20, true); v.setUint16(12, 33, true); v.setUint32(14, crc, true); v.setUint32(18, d.length, true); v.setUint32(22, d.length, true); v.setUint16(26, n.length, true); });
    index.push(head(46, (v) => { v.setUint32(0, 0x02014b50, true); v.setUint16(4, 20, true); v.setUint16(6, 20, true); v.setUint16(14, 33, true); v.setUint32(16, crc, true); v.setUint32(20, d.length, true); v.setUint32(24, d.length, true); v.setUint16(28, n.length, true); v.setUint32(42, at, true); }), n);
    parts.push(local, n, d); at += local.length + n.length + d.length;
  }
  const size = index.reduce((s, p) => s + p.length, 0), end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true); end.setUint32(12, size, true); end.setUint32(16, at, true);
  return new Blob([...parts, ...index, new Uint8Array(end.buffer)], { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' });
}

const SL = String.fromCharCode(47);      // no text here may start with a slash: the website rewrites those
const xml = (s) => String(s).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const run = (text, o = '') => `<w:r><w:rPr>${o}</w:rPr><w:t xml:space="preserve">${xml(text)}</w:t></w:r>`;
const para = (runs, size) => `<w:p><w:pPr><w:spacing w:after="100" /></w:pPr>${runs}</w:p>`;
const heading = (text, size) => para(run(text, `<w:b/><w:sz w:val="${size}" />`));
const cell = (text, width, bold) => `<w:tc><w:tcPr><w:tcW w:w="${width}" w:type="dxa" /></w:tcPr>${para(run(text, (bold ? '<w:b/>' : '') + '<w:sz w:val="18" />'))}</w:tc>`;

export function docx(head, rep, lines, png) {
  const widths = [800, 1100, 1700, 2000, 3400];
  const row = (cells, bold) => `<w:tr>${cells.map((c, i) => cell(c, widths[i], bold)).join('')}</w:tr>`;
  const borders = ['top', 'left', 'bottom', 'right', 'insideH', 'insideV'].map((s) => `<w:${s} w:val="single" w:sz="4" w:color="CCCCCC" />`).join('');
  const cx = 5700000, cy = Math.round(cx * 420 / 1200);
  const picture = `<w:p><w:r><w:drawing><wp:inline><wp:extent cx="${cx}" cy="${cy}" /><wp:docPr id="1" name="Tension over time" /><a:graphic xmlns:a="http:${SL}${SL}schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http:${SL}${SL}schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic xmlns:pic="http:${SL}${SL}schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="1" name="chart.png" /><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="rIdChart" /><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0" /><a:ext cx="${cx}" cy="${cy}" /></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>`;
  const found = Object.entries(rep.counts).map(([k, n]) => `${k}: ${n}`).join(', ') || 'Nothing heated';
  const body = heading(head.name, 32) + para(run([head.date, clock(head.seconds), head.speakers].filter(Boolean).join(' · ')))
    + summary(rep, lines).map((s) => para(run(s))).join('') + para(run(found, '<w:b/>'))
    + heading('Tension over time', 26) + picture + para(run('Red points are heated moments, green points are where it eased.', '<w:sz w:val="16" />'))
    + heading('Moments', 26) + (rep.moments.length
      ? `<w:tbl><w:tblPr><w:tblW w:w="9000" w:type="dxa" /><w:tblBorders>${borders}</w:tblBorders></w:tblPr><w:tblGrid>${widths.map((w) => `<w:gridCol w:w="${w}" />`).join('')}</w:tblGrid>${row(['Time', 'Speaker', 'Turn', 'What', 'Words'], true)}${rep.moments.map((m) => row([clock(m.start), m.who ? 'Speaker ' + m.who : '', m.turn, m.kind, m.text])).join('')}</w:tbl>`
      : para(run('None.')))
    + para(run('Made automatically from English word lists and voice volume. It can miss sarcasm, quiet hostility and calm that carries no words, and it can mistake a quote or a joke. Speaker numbers can be wrong. Check the sound before acting on any line.', '<w:i/><w:sz w:val="16" />'));
  const ns = `http:${SL}${SL}schemas.openxmlformats.org${SL}`, rels = `${ns}package/2006/relationships`, office = `${ns}officeDocument/2006/relationships`;
  return zip([
    ['[Content_Types].xml', `<?xml version="1.0" encoding="UTF-8"?><Types xmlns="${ns}package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml" /><Default Extension="xml" ContentType="application/xml" /><Default Extension="png" ContentType="image/png" /><Override PartName="${SL}word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml" /></Types>`],
    ['_rels/.rels', `<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="${rels}"><Relationship Id="rId1" Type="${office}/officeDocument" Target="word/document.xml" /></Relationships>`],
    ['word/_rels/document.xml.rels', `<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="${rels}"><Relationship Id="rIdChart" Type="${office}/image" Target="media/chart.png" /></Relationships>`],
    ['word/document.xml', `<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="${ns}wordprocessingml/2006/main" xmlns:r="${office}" xmlns:wp="${ns}drawingml/2006/wordprocessingDrawing"><w:body>${body}<w:sectPr><w:pgSz w:w="11906" w:h="16838" /><w:pgMar w:top="1100" w:right="1100" w:bottom="1100" w:left="1100" /></w:sectPr></w:body></w:document>`],
    ['word/media/chart.png', png],
  ]);
}

// Draws the report into `box`, with the button that downloads it. rec: {name, date, seconds, lines:[{start, who, text}], sound: () => Promise<Blob|null>}
export async function show(box, rec, colour) {
  box.textContent = 'Making the report…'; box.hidden = false;
  let loud = [];
  try {
    const blob = await rec.sound();
    if (blob) {
      const Context = window.OfflineAudioContext || window.webkitOfflineAudioContext;
      const audio = await new Context(1, 1, 16000).decodeAudioData(await blob.arrayBuffer());
      loud = loudLines(rec.lines, audio.getChannelData(0), audio.sampleRate);
    }
  } catch (e) { /* the sound cannot be read here: the report is made from the words alone */ }
  const rep = analyse(rec.lines, loud), canvas = chart(rep, rec.seconds, colour);
  const speakers = new Set(rec.lines.map((l) => l.who).filter(Boolean)).size;
  const head = { name: rec.name, date: rec.date, seconds: rec.seconds, speakers: speakers ? speakers + (speakers === 1 ? ' speaker' : ' speakers') : '' };
  const png = Uint8Array.from(atob(canvas.toDataURL('image/png').split(',')[1]), (ch) => ch.charCodeAt(0));
  const file = docx(head, rep, rec.lines, png);
  box.textContent = '';
  const add = (tag, text, style) => { const e = document.createElement(tag); if (text) e.textContent = text; if (style) e.style.cssText = style; box.appendChild(e); return e; };
  summary(rep, rec.lines).forEach((s) => add('p', s, 'margin:0 0 4px'));
  canvas.style.cssText = 'width:100%;height:auto;border-radius:8px'; canvas.setAttribute('role', 'img'); canvas.setAttribute('aria-label', 'Tension over time'); box.appendChild(canvas);
  rep.moments.forEach((m) => add('p', `${clock(m.start)} · ${m.who ? 'Speaker ' + m.who + ' · ' : ''}${m.turn ? m.turn + ' · ' : ''}${m.kind}: “${m.text}”`, 'margin:0;padding:4px 0;border-top:1px solid rgba(128,128,128,.25);font-size:13px'));
  const link = add('a', '', `display:inline-flex;align-items:center;gap:6px;margin-top:6px;height:32px;padding:0 14px;border-radius:999px;background:${colour};color:${colour === '#f7a21b' ? '#2b1a12' : '#fff'};font-weight:700;font-size:13px;text-decoration:none`);
  link.href = URL.createObjectURL(file); link.download = rec.name.replace(/[\\/:*?"<>|]+/g, ' ').trim() + ' report.docx';
  link.textContent = 'Word ↓'; link.setAttribute('aria-label', 'Download the report as a Word file');
}
