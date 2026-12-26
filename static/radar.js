// The Radar screen: one spoke for each kind of detection. The shape shows how many of the latest messages had it, and moves as the chat plays.
(() => {
  const src = document.getElementById('rdr-data'); if (!src) return;
  const D = JSON.parse(src.textContent), M = D.messages, K = D.kinds, N = M.length;
  const $ = (id) => document.getElementById(id), svg = $('rdr-svg'), tl = $('rdr-tl'), at = $('rdr-at'), play = $('rdr-play');
  const COL = ['#EF9F27', '#e8705a', '#c48be0', '#ff5a5a', '#ffffff', '#6fd39b'], INK = ['#b26f0c', '#c2452f', '#8a4fb0', '#c92a2a', '#111111', '#22824f'];
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const has = (k, i) => (M[k][0] >> i) & 1;
  const W = Math.min(N, Math.max(10, Math.round(N / 10)));          // "the latest messages"
  const run = K.map((_, i) => { const a = [0]; for (let k = 0; k < N; k++) a.push(a[k] + has(k, i)); return a; });
  const inWindow = (i, end) => run[i][end] - run[i][Math.max(0, end - W)];
  let top = 1; for (let i = 0; i < K.length; i++) for (let n = 1; n <= N; n++) top = Math.max(top, inWindow(i, n));
  const CX = 350, CY = 280, R = 190;
  const pos = (i, r) => { const a = (-90 + i * 360 / K.length) * Math.PI / 180; return [CX + r * Math.cos(a), CY + r * Math.sin(a)]; };
  const ring = (r) => K.map((_, i) => pos(i, r).map((v) => v.toFixed(1)).join(',')).join(' ');

  let o = [1, .75, .5, .25].map((s) => `<polygon points="${ring(R * s)}" fill="none" stroke="#E2B649" stroke-opacity=".22" stroke-width="1.5"/>`).join('');
  K.forEach((_, i) => { const [x, y] = pos(i, R); o += `<line x1="${CX}" y1="${CY}" x2="${x}" y2="${y}" stroke="#E2B649" stroke-opacity=".18"/>`; });
  o += '<polygon id="rdr-shape" fill="#E2B649" fill-opacity=".28" stroke="#FBE7A1" stroke-width="3" stroke-linejoin="round"/>';
  K.forEach((name, i) => {
    const [x, y] = pos(i, R + 34), anchor = Math.abs(x - CX) < 5 ? 'middle' : x > CX ? 'start' : 'end';
    o += `<circle id="rdr-p${i}" r="8" fill="${COL[i]}"/><g text-anchor="${anchor}" transform="translate(${anchor === 'middle' ? x : x > CX ? x - 16 : x + 16} ${i === 0 ? y - 8 : i === 3 ? y + 14 : y})"><text id="rdr-n${i}" font-size="25" font-weight="700" fill="${COL[i]}">${esc(name)}</text><text id="rdr-v${i}" y="27" font-size="23" fill="#E8D9A8"></text></g>`;
  });
  svg.innerHTML = o;

  const BUCKETS = Math.min(N, 60), LX = 150, BW = (700 - LX) / BUCKETS, LH = 38;
  let t = '';
  K.forEach((name, i) => {
    const per = Array.from({ length: BUCKETS }, (_, b) => { const a = Math.floor(b * N / BUCKETS), z = Math.floor((b + 1) * N / BUCKETS); return run[i][z] - run[i][a]; });
    const peak = Math.max(1, ...per), total = run[i][N], y = i * LH;
    t += `<text x="0" y="${y + 24}" font-size="19" font-weight="700" fill="${INK[i]}">${esc(name)} ${total}</text><line x1="${LX}" x2="700" y1="${y + 32}" y2="${y + 32}" stroke="currentColor" stroke-opacity=".15"/>`;
    per.forEach((v, b) => { if (v) { const h = 6 + 24 * v / peak; t += `<rect x="${LX + b * BW}" y="${y + 32 - h}" width="${Math.max(2, BW - 1.5)}" height="${h}" rx="1.5" fill="${INK[i]}"/>`; } });
  });
  tl.innerHTML = t + `<line id="rdr-cur" y1="0" y2="${K.length * LH}" stroke="currentColor" stroke-width="2.5"/>`;

  let n = 1, running = false, timer = 0;
  const tags = (k) => K.map((name, i) => (has(k, i) ? `<em style="background:${INK[i]}">${esc(name)}</em>` : '')).join('');
  const found = () => {
    const rows = [];
    for (let k = n - 1; k >= 0 && rows.length < 30; k--) if (M[k][0]) rows.push(`<button type="button" data-k="${k + 1}">${tags(k)}<span>${M[k][2] ? `<b>${esc(M[k][2])}</b> ` : ''}${esc(M[k][3])}</span></button>`);
    $('rdr-found').innerHTML = rows.join('') || '<div>Nothing detected up to here.</div>';
  };
  const draw = () => {
    at.value = n;
    const pts = [];
    K.forEach((_, i) => {
      const now = inWindow(i, n), before = inWindow(i, Math.max(0, n - W)), r = R * Math.sqrt(now / top), [x, y] = pos(i, r);
      pts.push(`${x},${y}`);
      const p = $('rdr-p' + i); p.setAttribute('cx', x); p.setAttribute('cy', y); p.setAttribute('r', has(n - 1, i) ? 15 : 7); p.setAttribute('opacity', now ? 1 : 0);
      $('rdr-v' + i).textContent = `${now}${n > W && now > before ? ' ▲' : n > W && now < before ? ' ▼' : ''}`;
      $('rdr-n' + i).setAttribute('opacity', now ? 1 : .55);
    });
    $('rdr-shape').setAttribute('points', pts.join(' '));
    $('rdr-when').textContent = `Message ${n} of ${N}${M[n - 1][1] ? ' · ' + M[n - 1][1] : ''} · last ${Math.min(n, W)}`;
    const x = LX + (n / N) * (700 - LX), c = $('rdr-cur'); c.setAttribute('x1', x); c.setAttribute('x2', x);
    found();
  };
  const go = (on) => {
    running = on; clearInterval(timer); play.textContent = on ? '❚❚' : '▶'; play.setAttribute('aria-label', on ? 'Pause' : 'Play');
    if (on) timer = setInterval(() => { if (n >= N) { go(false); return; } n++; draw(); }, 1000 / Number($('rdr-speed').value));          // stops at the end, so the last picture stays
  };
  const jump = (k) => { n = Math.max(1, Math.min(N, k)); go(false); draw(); };
  play.addEventListener('click', () => { if (!running && n >= N) n = 1; go(!running); draw(); });
  $('rdr-speed').addEventListener('change', () => go(running));
  at.addEventListener('input', () => jump(Number(at.value)));
  tl.addEventListener('click', (e) => { const r = tl.getBoundingClientRect(), x = (e.clientX - r.left) / r.width * 700; jump(Math.round((x - LX) / (700 - LX) * N)); });
  $('rdr-found').addEventListener('click', (e) => { const b = e.target.closest('[data-k]'); if (b) { jump(Number(b.dataset.k)); svg.scrollIntoView({ block: 'nearest' }); } });
  n = 1; draw(); go(!(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches));
})();
