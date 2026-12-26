// The Radar screen: each person is a dot; the further from the middle, the more heated their latest message. Replays the chat message by message.
(() => {
  const src = document.getElementById('rdr-data'); if (!src) return;
  const D = JSON.parse(src.textContent), M = D.messages, P = D.people, N = M.length;
  const $ = (id) => document.getElementById(id), svg = $('rdr-svg'), tl = $('rdr-tl'), at = $('rdr-at'), play = $('rdr-play');
  const NAMES = ['Calm', 'Heated', 'Very heated', 'Toxic', 'High Risk'], COL = ['#4f9a6e', '#E2B649', '#EF9F27', '#E24B4A', '#000'];
  const SHOWN = Math.min(P.length, 12), RECENT = 12;          // twelve people are drawn; a dot cools after twelve messages of silence
  const worst = P.map(() => 0), said = P.map(() => 0);
  M.forEach((m) => { worst[m[0]] = Math.max(worst[m[0]], m[1]); said[m[0]]++; });
  const WHO = P.map((_, i) => i).sort((a, b) => worst[b] - worst[a] || said[b] - said[a] || a - b).slice(0, SHOWN);          // anyone with a toxic or High Risk message is drawn first
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const ang = (i) => (-90 + i * 360 / SHOWN) * Math.PI / 180, pos = (i, r) => [350 + r * Math.cos(ang(i)), 350 + r * Math.sin(ang(i))];

  const rad = (level) => 134 + level * 44;                  // calm sits far enough out that twelve dots do not overlap
  let o = '';
  [4, 3, 2, 1, 0].forEach((l) => { o += `<circle cx="350" cy="350" r="${rad(l)}" fill="none" stroke="${l ? COL[l === 4 ? 3 : l] : '#4f9a6e'}" stroke-opacity=".35" stroke-width="2"${l === 4 ? ' stroke-dasharray="4 8"' : ''}/>`; });
  for (let i = 0; i < SHOWN; i++) { const [x, y] = pos(i, 320); o += `<line x1="350" y1="350" x2="${x}" y2="${y}" stroke="#E2B649" stroke-opacity=".12"/>`; }
  for (let i = 0; i < SHOWN; i++) o += `<g class="rdr-dot" id="rdr-d${i}"><circle r="27" fill="#0a0804" stroke="#4f9a6e" stroke-width="4"/><text y="6" text-anchor="middle" font-size="19" font-weight="700" fill="#FFF3C4">${esc(P[WHO[i]].slice(0, 4))}</text></g>`;
  svg.innerHTML = o; svg.setAttribute('viewBox', '8 8 684 684');

  const lanes = Math.min(SHOWN, 6), H = 100, lh = H / (lanes + 1), w = 700 / N;
  let t = '';
  M.forEach((m, k) => {
    t += `<rect x="${k * w}" y="0" width="${w + .3}" height="${lh - 1}" fill="${COL[m[1]]}" opacity="${m[1] ? 1 : .35}"/>`;
    if (WHO.indexOf(m[0]) >= 0 && WHO.indexOf(m[0]) < lanes) t += `<rect x="${k * w}" y="${(WHO.indexOf(m[0]) + 1) * lh}" width="${w + .3}" height="${lh - 1}" fill="${COL[m[1]]}" opacity="${m[1] ? 1 : .5}"/>`;
  });
  tl.innerHTML = t + `<line id="rdr-cur" y1="0" y2="${H}" stroke="currentColor" stroke-width="2"/>`;

  let n = 1, running = !(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches), timer = 0;
  const draw = () => {
    at.value = n;
    for (let i = 0; i < SHOWN; i++) {
      let level = 0;
      for (let k = n - 1; k >= 0 && k >= n - RECENT; k--) if (M[k][0] === WHO[i]) { level = M[k][1]; break; }
      const [x, y] = pos(i, rad(level)), d = $('rdr-d' + i), speaking = M[n - 1][0] === WHO[i];
      d.style.transform = `translate(${x}px,${y}px) scale(${speaking ? 1.25 : 1})`;
      d.firstChild.setAttribute('stroke', level === 4 ? '#fff' : speaking ? '#FFF3C4' : COL[level]);
      d.firstChild.setAttribute('fill', level ? COL[level] : '#0a0804');
    }
    const m = M[n - 1];
    $('rdr-now').innerHTML = `<b>${esc(P[m[0]])}</b>${m[2] ? ' ' + esc(m[2]) : ''}${m[1] ? ` <em class="l${m[1]}">${NAMES[m[1]]}</em>` : ''} <span>${esc(m[3])}</span>`;
    const c = $('rdr-cur'); c.setAttribute('x1', (n - .5) * w); c.setAttribute('x2', (n - .5) * w);
  };
  const run = (on) => {
    running = on; clearInterval(timer); play.textContent = on ? '❚❚' : '▶'; play.setAttribute('aria-label', on ? 'Pause' : 'Play');
    if (on) timer = setInterval(() => { n = n >= N ? 1 : n + 1; draw(); }, 1000 / Number($('rdr-speed').value));
  };
  const jump = (k) => { n = Math.max(1, Math.min(N, k)); run(false); draw(); };
  play.addEventListener('click', () => run(!running));
  $('rdr-speed').addEventListener('change', () => run(running));
  at.addEventListener('input', () => jump(Number(at.value)));
  tl.addEventListener('click', (e) => { const r = tl.getBoundingClientRect(); jump(1 + Math.floor((e.clientX - r.left) / r.width * N)); });

  const count = P.map(() => [0, 0, 0]);
  M.forEach((m) => { count[m[0]][0]++; if (m[1] === 3) count[m[0]][1]++; if (m[1] === 4) count[m[0]][2]++; });
  $('rdr-people').innerHTML = P.map((p, i) => `<div><b>${esc(p)}</b><span>${count[i][0]} messages</span>${count[i][1] ? `<em class="l3">${count[i][1]} toxic</em>` : ''}${count[i][2] ? `<em class="l4">${count[i][2]} High Risk</em>` : ''}</div>`).join('');
  const bad = M.map((m, k) => [m, k]).filter(([m]) => m[1] >= 3);
  $('rdr-toxic').innerHTML = bad.length ? bad.map(([m, k]) => `<button type="button" data-k="${k + 1}"><b>${esc(P[m[0]])}</b><span>${esc(m[3])}</span><em class="l${m[1]}">${NAMES[m[1]]}</em></button>`).join('') : '<div>No toxic messages found.</div>';
  $('rdr-toxic').addEventListener('click', (e) => { const b = e.target.closest('[data-k]'); if (b) { jump(Number(b.dataset.k)); svg.scrollIntoView({ block: 'nearest' }); } });
  document.querySelectorAll('.rdr-tabs button').forEach((b) => b.addEventListener('click', () => {
    document.querySelectorAll('.rdr-tabs button').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    ['people', 'toxic'].forEach((k) => { $('rdr-' + k).hidden = k !== b.dataset.t; });
  }));
  draw(); run(running);
})();
