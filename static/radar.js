// The Radar screen: a turning globe on a scope. Each person with a detection is a point that flashes; it appears when the chat, replayed, reaches that message.
(() => {
  const src = document.getElementById('rdr-data'); if (!src) return;
  const D = JSON.parse(src.textContent), M = D.messages, K = D.kinds, N = M.length;
  const $ = (id) => document.getElementById(id), cv = $('rdr-globe'), tl = $('rdr-tl'), at = $('rdr-at'), play = $('rdr-play');
  const COL = ['#f6c453', '#ff6b57', '#fffdf8'], INK = ['var(--gold-lo)', 'var(--red)', 'var(--ink)'];          // the app's own gold, red and ink
  const FONT = getComputedStyle(document.body).fontFamily;
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const has = (k, i) => (M[k][0] >> i) & 1;
  const run = K.map((_, i) => { const a = [0]; for (let k = 0; k < N; k++) a.push(a[k] + has(k, i)); return a; });
  const still = !!(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);

  // one point for each person who has a detection, spread evenly over the globe (golden-angle spiral)
  const people = [...new Set(M.filter((m) => m[0]).map((m) => m[2]))];
  const spot = new Map(people.map((p, i) => {
    const y = people.length === 1 ? 0 : (1 - 2 * (i + .5) / people.length) * .82, r = Math.sqrt(1 - y * y), a = i * 2.399963;
    return [p, [r * Math.cos(a), y, r * Math.sin(a)]];
  }));
  const worstBit = (mask) => (mask & 4 ? 2 : mask & 2 ? 1 : 0);

  const LX = 70, LH = 22, BUCKETS = Math.min(N, 60);
  let width = 0;
  const cursor = () => { const x = LX + (n / N) * (width - LX), c = $('rdr-cur'); if (c) { c.setAttribute('x1', x); c.setAttribute('x2', x); } };
  const timeline = () => {          // drawn at the width it has, so the words are the same size on a phone and a computer
    width = (tl.clientWidth || 340) - 20; const BW = (width - LX) / BUCKETS;
    tl.setAttribute('viewBox', `0 0 ${width} ${K.length * LH}`);
    let t = '';
    K.forEach((name, i) => {
      const per = Array.from({ length: BUCKETS }, (_, b) => { const a = Math.floor(b * N / BUCKETS), z = Math.floor((b + 1) * N / BUCKETS); return run[i][z] - run[i][a]; });
      const peak = Math.max(1, ...per), y = i * LH;
      t += `<text x="0" y="${y + 16}" font-size="12.5" font-weight="700" fill="${INK[i]}">${esc(name)}</text><line x1="${LX}" x2="${width}" y1="${y + 19}" y2="${y + 19}" stroke="currentColor" stroke-opacity=".15"/>`;
      per.forEach((v, b) => { if (v) { const h = 4 + 14 * v / peak; t += `<rect x="${LX + b * BW}" y="${y + 19 - h}" width="${Math.max(2, BW - 1.5)}" height="${h}" rx="1" fill="${INK[i]}"/>`; } });
    });
    tl.innerHTML = t + `<line id="rdr-cur" y1="0" y2="${K.length * LH}" stroke="currentColor" stroke-width="2"/>`;
  };

  let n = 1, running = false, timer = 0, points = new Map(), lockAt = -1, lockTime = 0, turn = 0, drag = null, last = 0, hits = [];
  const tags = (k) => K.map((name, i) => (has(k, i) ? `<em style="background:${INK[i]}">${esc(name)}</em>` : '')).join('');
  const state = () => {
    points = new Map();
    for (let k = 0; k < n; k++) if (M[k][0]) {
      const p = points.get(M[k][2]) || { level: 0, times: 0, k };
      p.level = Math.max(p.level, worstBit(M[k][0])); p.times++; p.k = k; points.set(M[k][2], p);
    }
    let newest = -1;
    for (let k = n - 1; k >= 0; k--) if (M[k][0]) { newest = k; break; }
    if (newest !== lockAt) { lockAt = newest; lockTime = performance.now(); }
  };
  const found = () => {
    const rows = [];
    for (let k = n - 1; k >= 0 && rows.length < 30; k--) if (M[k][0]) rows.push(`<button type="button" data-k="${k + 1}">${tags(k)}<span>${M[k][2] ? `<b>${esc(M[k][2])}</b> ` : ''}${esc(M[k][3])}</span></button>`);
    $('rdr-found').innerHTML = rows.join('') || '<div>Nothing detected up to here.</div>';
  };
  const draw = () => {
    at.value = n; state(); found();
    $('rdr-count').innerHTML = K.map((name, i) => `<b style="color:${INK[i]}">● ${esc(name)} ${run[i][n]}</b>`).join('');
    $('rdr-lock').innerHTML = lockAt < 0 ? 'Scanning…' : `${tags(lockAt)}<span><b>${esc(M[lockAt][2])}</b> ${esc(M[lockAt][3])}</span>`;
    cursor();
  };

  // ---- the globe ----
  const g = cv.getContext('2d'), TILT = .42, ct = Math.cos(TILT), st = Math.sin(TILT);
  const project = ([x, y, z], a, c, R) => {          // turn about the upright axis, then tip the globe towards the viewer
    const x1 = x * Math.cos(a) + z * Math.sin(a), z1 = z * Math.cos(a) - x * Math.sin(a);
    const y2 = y * ct - z1 * st, z2 = y * st + z1 * ct, k = 1 + z2 * .12;
    return [c + x1 * R * k, c - y2 * R * k, z2];
  };
  const line = (pts, c, R, alpha) => {
    for (let i = 1; i < pts.length; i++) {
      const a = project(pts[i - 1], turn, c, R), b = project(pts[i], turn, c, R);
      g.strokeStyle = `rgba(232,162,27,${(a[2] + b[2] > 0 ? alpha : alpha * .28)})`; g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke();
    }
  };
  const circle = (fn) => Array.from({ length: 49 }, (_, i) => fn(i / 48 * Math.PI * 2));
  const GRID = [
    ...[-60, -30, 0, 30, 60].map((d) => { const l = d * Math.PI / 180; return circle((a) => [Math.cos(l) * Math.cos(a), Math.sin(l), Math.cos(l) * Math.sin(a)]); }),
    ...[0, 30, 60, 90, 120, 150].map((d) => { const l = d * Math.PI / 180; return circle((a) => [Math.cos(a) * Math.cos(l), Math.sin(a), Math.cos(a) * Math.sin(l)]); }),
  ];
  const frame = (now) => {
    const size = cv.clientWidth; if (!size) { requestAnimationFrame(frame); return; }
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    if (cv.width !== Math.round(size * dpr)) { cv.width = cv.height = Math.round(size * dpr); }
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, size, size);
    const dt = Math.min(.1, (now - (last || now)) / 1000); last = now;
    if (!drag && lockAt >= 0 && now - lockTime < 3500) {          // swing the newest detection round to the front
      const [px, , pz] = spot.get(M[lockAt][2]), want = Math.atan2(-px, pz), d = Math.atan2(Math.sin(want - turn), Math.cos(want - turn));
      turn += still ? d : d * Math.min(1, dt * 1.4);
    } else if (!drag && !still) turn += dt * .1;
    const c = size / 2, R = size * .37, O = size * .485;

    // scope: rings, cross hairs, degree ticks
    g.lineWidth = 1;
    [O, O * .9].forEach((r) => { g.strokeStyle = 'rgba(232,162,27,.45)'; g.beginPath(); g.arc(c, c, r, 0, 7); g.stroke(); });
    for (let d = 0; d < 360; d += 6) { const a = d * Math.PI / 180, from = d % 30 ? O * .965 : O * .93; g.strokeStyle = 'rgba(232,162,27,.55)'; g.beginPath(); g.moveTo(c + from * Math.cos(a), c + from * Math.sin(a)); g.lineTo(c + O * Math.cos(a), c + O * Math.sin(a)); g.stroke(); }
    g.strokeStyle = 'rgba(232,162,27,.18)'; g.beginPath(); g.moveTo(c - O, c); g.lineTo(c + O, c); g.moveTo(c, c - O); g.lineTo(c, c + O); g.stroke();

    // the globe
    const glow = g.createRadialGradient(c - R * .3, c - R * .35, R * .1, c, c, R * 1.05);
    glow.addColorStop(0, 'rgba(232,162,27,.34)'); glow.addColorStop(.7, 'rgba(80,100,70,.3)'); glow.addColorStop(1, 'rgba(36,46,34,.1)');
    g.fillStyle = glow; g.beginPath(); g.arc(c, c, R, 0, 7); g.fill();
    GRID.forEach((pts) => line(pts, c, R, .5));
    g.strokeStyle = 'rgba(246,196,83,.8)'; g.lineWidth = 1.5; g.beginPath(); g.arc(c, c, R * 1.01, 0, 7); g.stroke();

    // sweep
    const sweep = still ? -1 : (now / 1000 * .6) % (Math.PI * 2);
    if (!still && g.createConicGradient) {
      const s = g.createConicGradient(sweep, c, c);
      s.addColorStop(0, 'rgba(246,196,83,0)'); s.addColorStop(.8, 'rgba(246,196,83,0)'); s.addColorStop(1, 'rgba(246,196,83,.42)');
      g.fillStyle = s; g.beginPath(); g.arc(c, c, O * .9, 0, 7); g.fill();
      g.strokeStyle = 'rgba(251,231,161,.9)'; g.beginPath(); g.moveTo(c, c); g.lineTo(c + O * .9 * Math.cos(sweep), c + O * .9 * Math.sin(sweep)); g.stroke();
    }

    // where the chat is, in the two free corners
    g.font = `600 11px ${FONT}`; g.fillStyle = '#e8d9a8';
    g.textAlign = 'left'; g.fillText(`${n}/${N}`, 2, 12);
    g.textAlign = 'right'; g.fillText(M[n - 1][1].slice(5), size - 2, 12);

    // flashing points, the far side first
    hits = [];
    const list = [...points].map(([who, p]) => ({ who, p, at: project(spot.get(who), turn, c, R) })).sort((a, b) => a.at[2] - b.at[2]);
    list.forEach(({ who, p, at: [x, y, z] }) => {
      const near = z > 0, blink = still ? 1 : .55 + .45 * Math.sin(now / (p.level === 2 ? 260 : p.level === 1 ? 380 : 520) + p.k);
      const fresh = lockAt >= 0 && M[lockAt][2] === who, r = 3 + p.level * 1.6 + Math.min(3, p.times * .6);
      g.globalAlpha = near ? 1 : .35;
      g.shadowColor = COL[p.level]; g.shadowBlur = 6 + 14 * blink; g.fillStyle = COL[p.level];
      g.beginPath(); g.arc(x, y, r * (.8 + .35 * blink), 0, 7); g.fill(); g.shadowBlur = 0;
      if (p.level === 2) { g.strokeStyle = '#ff6b57'; g.lineWidth = 2; g.beginPath(); g.arc(x, y, r + 3, 0, 7); g.stroke(); }
      if (fresh && !still) {
        const age = ((now - lockTime) / 2000) % 1;
        g.strokeStyle = COL[p.level]; g.lineWidth = 2; g.globalAlpha *= 1 - age; g.beginPath(); g.arc(x, y, r + age * 26, 0, 7); g.stroke(); g.globalAlpha = near ? 1 : .35;
        g.strokeStyle = '#fbe7a1'; g.lineWidth = 1.5; const b = r + 8;
        [[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach(([sx, sy]) => { g.beginPath(); g.moveTo(x + sx * b, y + sy * (b - 5)); g.lineTo(x + sx * b, y + sy * b); g.lineTo(x + sx * (b - 5), y + sy * b); g.stroke(); });
      }
      if (near) { g.font = `700 11px ${FONT}`; g.fillStyle = '#fbf6ec'; g.textAlign = 'left'; g.fillText(who, x + r + 4, y - r); hits.push([x, y, p.k]); }
      g.globalAlpha = 1;
    });
    requestAnimationFrame(frame);
  };
  cv.addEventListener('pointerdown', (e) => { drag = { x: e.clientX, turn, moved: 0 }; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener('pointermove', (e) => { if (drag) { drag.moved = Math.max(drag.moved, Math.abs(e.clientX - drag.x)); turn = drag.turn + (e.clientX - drag.x) / 120; } });
  cv.addEventListener('pointercancel', () => { drag = null; });
  cv.addEventListener('pointerup', (e) => {
    const tap = drag && drag.moved < 6; drag = null; if (!tap) return;
    const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    const hit = hits.find(([px, py]) => Math.hypot(px - x, py - y) < 18);
    if (hit) { go(false); lockAt = hit[2]; lockTime = performance.now(); $('rdr-lock').innerHTML = `${tags(hit[2])}<span><b>${esc(M[hit[2]][2])}</b> ${esc(M[hit[2]][3])}</span>`; }
  });

  const go = (on) => {
    running = on; clearInterval(timer); play.textContent = on ? '❚❚' : '▶'; play.setAttribute('aria-label', on ? 'Pause' : 'Play');
    if (on) timer = setInterval(() => { if (n >= N) { go(false); return; } n++; draw(); }, 2000 / Number($('rdr-speed').dataset.v));          // stops at the end, so the last picture stays
  };
  const jump = (k) => { n = Math.max(1, Math.min(N, k)); go(false); draw(); };
  play.addEventListener('click', () => { if (!running && n >= N) n = 1; go(!running); draw(); });
  $('rdr-speed').addEventListener('click', (e) => {          // one press: the next speed
    const b = e.currentTarget, v = { 1: '2', 2: '4', 4: '1' }[b.dataset.v]; b.dataset.v = v; b.textContent = v + '×'; go(running);
  });
  at.addEventListener('input', () => jump(Number(at.value)));
  tl.addEventListener('click', (e) => { const r = tl.getBoundingClientRect(), x = e.clientX - r.left - 10; jump(Math.round((x - LX) / (width - LX) * N)); });
  $('rdr-found').addEventListener('click', (e) => { const b = e.target.closest('[data-k]'); if (b) { jump(Number(b.dataset.k)); cv.scrollIntoView({ block: 'nearest' }); } });
  window.addEventListener('resize', () => { if (tl.clientWidth && tl.clientWidth - 20 !== width) { timeline(); cursor(); } });
  timeline(); n = 1; draw(); go(!still); requestAnimationFrame(frame);
})();
