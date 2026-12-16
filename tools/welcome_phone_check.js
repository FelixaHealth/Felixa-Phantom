// Checks that the Welcome screen of Felixa Phantom shows its deciphering text on an upright phone: the heading and the two lines first appear as gold code and
// turn into the real words, left to right, before the Start button comes. (On a wide screen the supplied intro video does this; this check also confirms the video still plays there.)
// It serves static/ and templates/_welcome.html from a local node server: no Flask, no login. Run: node tools/welcome_phone_check.js
// (needs Playwright; one line per step and a JSON summary; exit code 1 if a step failed; WELCOME_SHOTS=<dir> keeps screenshots)
const fs = require('fs'), path = require('path'), http = require('http');
const { chromium } = require('playwright');
const ROOT = path.join(__dirname, '..'), SHOTS = process.env.WELCOME_SHOTS || ''; if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
const body = fs.readFileSync(path.join(ROOT, 'templates', '_welcome.html'), 'utf8');
const page = `<!doctype html><html class="wl-on"><head><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/static/welcome.css"><style>body{margin:0;background:#fff}</style></head><body><p>the app behind</p>${body}<script src="/static/welcome-parallel.js"></script><script src="/static/welcome.js"></script></body></html>`;
const mime = { '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.webp': 'image/webp', '.mp4': 'video/mp4' };
const srv = http.createServer((q, r) => {
  const u = q.url.split('?')[0]; if (u === '/') { r.writeHead(200, { 'Content-Type': 'text/html' }); return r.end(page); }
  const f = path.join(ROOT, u); if (!f.startsWith(path.join(ROOT, 'static') + path.sep) || !fs.existsSync(f)) { r.writeHead(404); return r.end(); }
  const st = fs.statSync(f), rg = q.headers.range, h = { 'Content-Type': mime[path.extname(f)] || 'application/octet-stream', 'Accept-Ranges': 'bytes' };
  if (rg) { const m = /bytes=(\d+)-(\d*)/.exec(rg), s = +m[1], e = m[2] ? +m[2] : st.size - 1; r.writeHead(206, { ...h, 'Content-Range': `bytes ${s}-${e}/${st.size}`, 'Content-Length': e - s + 1 }); fs.createReadStream(f, { start: s, end: e }).pipe(r); }
  else { r.writeHead(200, { ...h, 'Content-Length': st.size }); fs.createReadStream(f).pipe(r); }
});
const results = [];
async function step(name, fn) {
  try { await fn(); results.push({ name, ok: true }); console.log('PASS  ' + name); }
  catch (e) { const m = String(e && e.message || e).split('\n').slice(0, 3).join(' | '); results.push({ name, ok: false, error: m }); console.log('FAIL  ' + name + '\n      ' + m); }
}
const ok = (c, m) => { if (!c) throw new Error(m || 'assertion failed'); };
// the three text bands of the upright layout, in pixels of the 1080 x 1812 drawing (heading, first line, second line)
const BANDS = { head: [346, 1158, 730, 1216], l1: [304, 1276, 776, 1308], l2: [230, 1332, 846, 1364] };
const count = (p) => p.evaluate((B) => {
  const c = document.getElementById('wl-stage'), g = c.getContext('2d'), out = {};
  for (const k in B) { const [x0, y0, x1, y1] = B[k], d = g.getImageData(x0, y0, x1 - x0, y1 - y0).data; let gold = 0, light = 0;
    for (let i = 0; i < d.length; i += 4) { const r = d[i], gr = d[i + 1], b = d[i + 2], a = d[i + 3]; if (a < 120) continue;
      if (r > 200 && gr > 150 && b < 140 && r - b > 90) gold++; else if (r > 150 && gr > 150 && b > 150) light++; }
    out[k] = { gold, light }; }
  return out; }, BANDS);
(async () => {
  await new Promise(r => srv.listen(0, '127.0.0.1', r)); const base = 'http://127.0.0.1:' + srv.address().port + '/';
  const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
  const open = async (w, h, mobile) => { const ctx = await browser.newContext({ viewport: { width: w, height: h }, isMobile: !!mobile, hasTouch: !!mobile, deviceScaleFactor: 1 }), p = await ctx.newPage();
    p.errors = []; p.on('pageerror', e => p.errors.push(String(e))); await p.goto(base); p.t0 = Date.now(); return p; };
  const at = async (p, s) => { const w = s * 1000 - (Date.now() - p.t0); if (w > 0) await p.waitForTimeout(w); };

  for (const [w, h] of [[360, 740], [390, 844], [430, 932]]) {
    await step('Upright phone ' + w + ' px: the heading and both lines show gold code first, then the real words, then Start', async () => {
      const p = await open(w, h, true);
      await at(p, 0.3); const s0 = await count(p);
      await at(p, 1.6); const s1 = await count(p); if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'pt-' + w + '-1.6s.png') });
      await at(p, 2.4); const s2 = await count(p);
      ok(s1.l1.gold > 15 && s1.l2.gold > 15, 'no gold code in the two lines at 1.6 s: ' + JSON.stringify(s1));
      ok(s1.head.gold + s1.head.light > 5, 'the heading shows nothing at 1.6 s: ' + JSON.stringify(s1.head));
      ok(s0.l1.gold + s0.l1.light + s0.l2.gold + s0.l2.light < 10, 'the lines are already there at 0.3 s: ' + JSON.stringify(s0));
      ok(s2.l2.gold > 5, 'the second line is not still deciphering at 2.4 s: ' + JSON.stringify(s2.l2));
      await at(p, 6.5); const s3 = await count(p); if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'pt-' + w + '-6.5s.png') });
      ok(s3.head.light > 150 && s3.l1.light > 40 && s3.l2.light > 60, 'the real words are not complete at 6.5 s: ' + JSON.stringify(s3));
      ok(s3.head.gold + s3.l1.gold + s3.l2.gold < 8, 'gold code is still left at 6.5 s: ' + JSON.stringify(s3));
      ok(await p.evaluate(() => !document.getElementById('wl-start').hidden), 'Start is not shown at 6.5 s');
      ok(!p.errors.length, p.errors.join(' | ')); await p.context().close();
    });
  }
  await step('Upright phone: Start is hidden while the text is deciphering, and a tap on it leaves the Welcome screen', async () => {
    const p = await open(390, 844, true); await at(p, 1.5);
    ok(await p.evaluate(() => document.getElementById('wl-start').hidden), 'Start is shown while the text is still code');
    await at(p, 6); await p.evaluate(() => document.getElementById('wl-start').click()); await p.waitForTimeout(700);
    ok(await p.evaluate(() => !document.documentElement.classList.contains('wl-on')), 'the Welcome screen is still on after Start'); await p.context().close();
  });
  await step('Reduced motion on an upright phone: the finished words show at once', async () => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, reducedMotion: 'reduce' }), p = await ctx.newPage(); await p.goto(base); await p.waitForTimeout(1500);
    const s = await count(p); ok(s.head.light > 150 && s.l1.light > 40 && s.l2.light > 60 && s.l1.gold + s.l2.gold < 8, 'the words are not complete: ' + JSON.stringify(s)); await ctx.close();
  });
  await step('Wide screen: the supplied intro video still plays', async () => {
    const p = await open(1280, 800, false); await at(p, 2);
    const t = await p.evaluate(() => document.getElementById('wl-intro').currentTime); ok(t > 1, 'the intro video is at ' + t + ' s after 2 s'); await p.context().close();
  });
  await browser.close(); srv.close();
  const failed = results.filter(r => !r.ok);
  console.log(JSON.stringify({ steps: results.length, failed: failed.length, failures: failed.map(f => f.name) }));
  process.exit(failed.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
