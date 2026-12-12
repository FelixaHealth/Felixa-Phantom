(() => {
  const root = document.documentElement;
  const toggle = document.getElementById('theme-toggle');
  const paint = () => { if (toggle) toggle.setAttribute('aria-pressed', root.dataset.theme === 'dark' ? 'true' : 'false'); };
  if (toggle) toggle.addEventListener('click', () => {
    const next = root.dataset.theme === 'dark' ? 'light' : 'dark';
    root.dataset.theme = next;
    try { localStorage.setItem('felixa-theme', next); } catch (e) {}
    paint();

  const flash = document.getElementById('flash');       // a message after a redirect: move focus to it so it is read and the page does not restart at the top
  if (flash) flash.focus();
  });
  paint();

  const help = document.getElementById('help-dialog');
  document.querySelectorAll('[data-help-open]').forEach(b => b.addEventListener('click', () => { if (help && help.showModal) help.showModal(); }));
  document.querySelectorAll('[data-help-close]').forEach(b => b.addEventListener('click', () => help && help.close()));
  if (help) help.addEventListener('click', e => { if (e.target === help) help.close(); });

  document.querySelectorAll('.dropzone').forEach(zone => {
    const input = zone.querySelector('input[type=file]'), picked = zone.querySelector('.dz-picked');
    const show = () => { picked.textContent = [...input.files].map(f => f.name).join(', '); zone.classList.toggle('has-files', input.files.length > 0); };
    input.addEventListener('change', show);
    // A file that is chosen or dropped is added at once: the button below the page used to be the only way, and people waited for Next to appear.
    input.addEventListener('change', () => { const form = zone.closest('form'); if (form && input.files.length && form.dataset.autosubmit !== 'off') { zone.classList.add('busy'); picked.textContent = 'Adding ' + [...input.files].map(f => f.name).join(', ') + '…'; form.requestSubmit(); } });
    ['dragenter', 'dragover'].forEach(n => zone.addEventListener(n, () => zone.classList.add('drag')));
    ['dragleave', 'drop'].forEach(n => zone.addEventListener(n, () => zone.classList.remove('drag')));
    show();
  });
})();

// Other: a text box that appears when "Other" is chosen in a select, a radio group or a checkbox group.
(() => {
  const wraps = new Set([...document.querySelectorAll('[data-other]')].map(el => el.dataset.other));
  const refresh = () => wraps.forEach(name => {
    const wrap = document.getElementById(name + '_wrap'); if (!wrap) return;
    const controls = [...document.querySelectorAll(`[data-other="${name}"]`)];
    const on = controls.some(el => el.tagName === 'SELECT' ? el.value === 'Other' : el.checked && el.value === 'Other');
    wrap.hidden = !on;
    wrap.querySelectorAll('input,textarea').forEach(i => { i.required = on; });
  });
  document.addEventListener('change', e => { if (e.target.closest('[data-other]')) refresh(); });
  // Radios of one group share a name; the group's Other box must also react when another radio is picked.
  document.querySelectorAll('input[type=radio]').forEach(r => r.addEventListener('change', refresh));
  const offer = document.getElementById('discord-offer');
  if (offer) { const d = document.querySelector('input[name=channel][value=Discord]'); if (d) d.addEventListener('change', () => { offer.hidden = !d.checked; }); }
  refresh();
})();

// Typing a number for the volume chooses that option.
document.querySelectorAll('input[name=volume_custom]').forEach(n => n.addEventListener('input', () => {
  const radio = document.querySelector('input[name=volume][value=custom]'); if (radio) radio.checked = true;
}));

// Time frame: the person's own time zone, so "20:00" means 20:00 where they are. The server turns it into UTC.
(() => {
  const tz = document.querySelector('input[name=tz_offset]'), label = document.getElementById('tz-label');
  if (!tz) return;
  const behind = new Date().getTimezoneOffset();                     // minutes to add to local time to get UTC
  tz.value = String(behind);
  const ahead = -behind, h = Math.floor(Math.abs(ahead) / 60), m = Math.abs(ahead) % 60;
  if (label) label.textContent = ahead === 0 ? 'UTC' : `UTC${ahead > 0 ? '+' : '-'}${h}${m ? ':' + String(m).padStart(2, '0') : ''}`;
})();

// Setup: an empty time zone box starts with this computer's own zone, when it is on the list.
(() => {
  const box = document.querySelector('input[data-tz-auto]');
  if (!box || box.value) return;
  let zone = '';
  try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) { return; }
  const list = document.getElementById('zone-list');
  if (zone && list && [...list.options].some((o) => o.value === zone)) box.value = zone;
})();

// "New analytics" in the side tab jumps to the box that asks before it replaces the messages: open it.
(() => {
  const open = () => { if (location.hash === '#new') { const d = document.querySelector('details.new-confirm'); if (d) { d.open = true; d.querySelector('summary').focus(); } } };
  open(); addEventListener('hashchange', open);
})();

// Edit workplace sits in the workplace page: "Edit" in the side bar opens it, and Cancel closes it.
(() => {
  const box = document.getElementById('edit-details');
  if (!box) return;
  const sync = () => { if (location.hash === '#edit') { box.open = true; box.scrollIntoView({ block: 'start' }); } };
  sync(); addEventListener('hashchange', sync);
  box.querySelectorAll('[data-edit-close]').forEach((b) => b.addEventListener('click', () => { box.open = false; if (location.hash === '#edit') history.replaceState(null, '', location.pathname); }));
})();

// Dashboard: choosing a workplace, a kind or a platform applies at once.
(() => { document.querySelectorAll('select[data-nav]').forEach((s) => s.addEventListener('change', () => s.form.requestSubmit())); })();
(() => { document.querySelectorAll('#dash-form select[data-auto]').forEach((s) => s.addEventListener('change', () => s.form.requestSubmit())); })();

// Tabs: the results page shows one panel at a time. A link to a part inside another panel (#alerts, #vc-flagged) switches to that panel first.
(() => {
  const bar = document.querySelector('[data-tabs]'); if (!bar) return;
  const panels = [...document.querySelectorAll('.tabpanel')]; const tabs = [...bar.querySelectorAll('[role=tab]')];
  document.documentElement.classList.add('js-tabs'); let current = null;
  const route = () => {
    let id = ''; try { id = decodeURIComponent(location.hash.slice(1)); } catch (e) { id = ''; }
    const alias = { 'tab-alerts': 'tab-act', 'tab-badges': 'tab-act', 'tab-guidance': 'tab-act', 'tab-signals': 'tab-understand', 'tab-vibe': 'tab-understand' };   // the names of the tabs before they were merged
    if (alias[id]) id = alias[id];
    const el = id && document.getElementById(id);
    const inside = el && el.closest('.tabpanel');
    if (!inside && current) return;                                  // #main, a stray fragment: leave the tab that is open
    const panel = inside || panels[0]; current = panel;
    panels.forEach((p) => { p.hidden = p !== panel; });
    tabs.forEach((t) => { const on = t.getAttribute('href') === '#' + panel.id; t.classList.toggle('on', on); t.setAttribute('aria-selected', String(on)); });
    if (el && el !== panel) el.scrollIntoView({ block: 'start' });
  };
  window.addEventListener('hashchange', route); route();
})();

// Settings: the theme choice (system, light or dark), kept in this browser.
(() => {
  const radios = [...document.querySelectorAll('input[name="theme-choice"]')]; if (!radios.length) return;
  const root = document.documentElement;
  let saved = ''; try { saved = localStorage.getItem('felixa-theme') || ''; } catch (e) { saved = ''; }
  const now = saved === 'light' || saved === 'dark' ? saved : 'system';
  radios.forEach((r) => { r.checked = r.value === now; r.addEventListener('change', () => {
    try { if (r.value === 'system') localStorage.removeItem('felixa-theme'); else localStorage.setItem('felixa-theme', r.value); } catch (e) {}
    if (r.value === 'system') delete root.dataset.theme; else root.dataset.theme = r.value;
  }); });
})();

// Badges and alerts: the Dashboard / Trends switch, and the "Compare to" menu that reloads with its choice.
(() => {
  document.querySelectorAll('select[data-submit], input[type=file][data-submit]').forEach((s) => s.addEventListener('change', () => s.form.submit()));
  document.querySelectorAll('[data-act]').forEach((box) => {
    const buttons = [...box.querySelectorAll('[data-act-view]')];
    buttons.forEach((b) => b.addEventListener('click', () => {
      const trends = b.dataset.actView === 'trends';
      buttons.forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
      document.querySelectorAll('.act-dash').forEach((el) => { el.hidden = trends; });
    }));
  });
})();


// Upload rows: highlight while a file is dragged over; the file input covers the row, so a drop is a choice.
(() => {
  document.querySelectorAll('[data-drop]').forEach((row) => {
    ['dragenter', 'dragover'].forEach((t) => row.addEventListener(t, () => row.classList.add('drag')));
    ['dragleave', 'drop'].forEach((t) => row.addEventListener(t, () => row.classList.remove('drag')));
  });
})();


// Side menu: the menu button folds it away (the page then uses the whole window) and opens it again. It is open on every visit, on a phone too; the arrow folds it, and the choice is kept for the visit.
(() => {
  const btns = [...document.querySelectorAll('[data-menu]')]; if (!btns.length) return;
  const root = document.documentElement;
  const paint = () => btns.forEach((b) => b.setAttribute('aria-expanded', String(root.dataset.side === 'open')));
  const set = (open) => { root.dataset.side = open ? 'open' : 'folded'; try { sessionStorage.setItem('phantom-side', open ? 'open' : 'folded'); } catch (e) { /* the choice is only kept for the visit */ } paint(); };
  btns.forEach((b) => b.addEventListener('click', () => set(root.dataset.side !== 'open')));
  document.querySelectorAll('#side a.side-link').forEach((l) => l.addEventListener('click', () => { if (window.innerWidth <= 900) { try { sessionStorage.setItem('phantom-side', 'folded'); } catch (e) { /* kept for the visit only */ } } }));   // on a phone the menu covers the page: choosing a page closes it for the next one
  document.querySelectorAll('[data-menu-close]').forEach((el) => el.addEventListener('click', () => set(false)));     // the dark area beside the phone menu
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && window.innerWidth <= 900 && root.dataset.side === 'open') set(false); });
  paint();
})();

// The Track dropdown in the results row closes when anything else is tapped.
document.addEventListener('click', e => { document.querySelectorAll('.rn-more[open]').forEach(d => { if (!d.contains(e.target)) d.removeAttribute('open'); }); });

// Back to the top: a round arrow that appears once the page has been scrolled down.
(() => {
  const btn = document.querySelector('[data-to-top]');
  if (!btn) return;
  const sync = () => { btn.hidden = window.scrollY < 400; };
  window.addEventListener('scroll', sync, { passive: true });
  btn.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
  sync();
})();

// High Risk, Over time: tapping a bar opens that day's exact messages.
document.addEventListener('click', e => {
  const g = e.target.closest && e.target.closest('.hr-bar'); if (!g) return;
  if (g.dataset.href) { window.location.href = g.dataset.href; return; }
  const box = document.getElementById('hr-days'), day = document.getElementById('hr-day-' + g.dataset.day);
  if (box) box.open = true; if (day) { day.open = true; day.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
});

// Graphs with a legend that switches series on and off: Empathy, Conflict, Escalation and High Risk behaviours. The choice is kept for each graph.
(() => {
  document.querySelectorAll('ul[data-toggle]').forEach((ul) => {
    const key = 'felixa-g:' + ul.dataset.toggle;
    const svgs = () => {
      if (ul.dataset.scope === 'panel') { const p = ul.closest('.panel'); return p ? [...p.querySelectorAll('svg')] : []; }
      const after = ul.dataset.dir === 'after';
      let el = after ? ul.nextElementSibling : ul.previousElementSibling;
      for (let k = 0; el && k < 4; k++, el = after ? el.nextElementSibling : el.previousElementSibling) {
        const found = el.matches('svg') ? [el] : [...el.querySelectorAll('svg')];
        if (found.length) return found;
      }
      return [];
    };
    let off = [];
    try { off = JSON.parse(localStorage.getItem(key) || '[]'); } catch (e) { off = []; }
    const apply = () => {
      const all = svgs();
      ul.querySelectorAll('[data-g]').forEach((li) => {
        const g = li.dataset.g, hide = off.includes(g);
        li.classList.toggle('off', hide); li.setAttribute('aria-pressed', String(!hide));
        all.forEach((s) => s.querySelectorAll('[data-g="' + g + '"]').forEach((e) => { e.style.display = hide ? 'none' : ''; }));
      });
    };
    ul.querySelectorAll('[data-g]').forEach((li) => {
      li.setAttribute('role', 'button'); li.tabIndex = 0;
      const flip = () => { const g = li.dataset.g; off = off.includes(g) ? off.filter((x) => x !== g) : off.concat(g); try { localStorage.setItem(key, JSON.stringify(off)); } catch (e) {} apply(); };
      li.addEventListener('click', flip);
      li.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); flip(); } });
    });
    apply();
  });
})();

// Back to the previous view: when the reader came from a page of this app, go back to exactly where they were (the same view, the same place on the page).
document.addEventListener('click', e => {
  const a = e.target.closest && e.target.closest('a[data-back]'); if (!a) return;
  let same = false;
  try { same = !!document.referrer && new URL(document.referrer).host === location.host && history.length > 1; } catch (err) { same = false; }
  if (same) { e.preventDefault(); history.back(); }
});

// A slider that sets the time frame of a graph: it shows its label while it moves and reloads the page at the new value when it is let go.
document.querySelectorAll('[data-slider]').forEach((box) => {
  const input = box.querySelector('input[type=range]'), out = box.querySelector('output');
  const values = box.dataset.values.split(','), labels = box.dataset.labels.split('|');
  const ticks = box.querySelectorAll('.tf-ticks span');
  const show = () => { out.textContent = (labels[+input.value] || '').replace('Message by message', 'Each message'); ticks.forEach((t, i) => t.classList.toggle('on', i === +input.value)); };
  input.addEventListener('input', show);
  input.addEventListener('change', () => { const u = new URL(location.href); u.searchParams.set(box.dataset.param, values[+input.value]); location.href = u.toString(); });
  ticks.forEach((t, i) => t.addEventListener('click', () => { input.value = i; show(); input.dispatchEvent(new Event('change')); }));
  show();
});

// Changing a view option or a slider reloads the page; keep the reader where they were instead of jumping to the top.
(() => {
  const KEY = 'felixa-keep-scroll';
  const keep = () => { try { sessionStorage.setItem(KEY, JSON.stringify({ path: location.pathname, y: window.scrollY })); } catch (e) { /* private mode */ } };
  document.addEventListener('click', (e) => { if (e.target.closest('.tf-ticks span, .inc-gap button') || e.target.closest('a[href^="?"]:not([href*="page="])')) keep(); });     // every link that only changes the options of this page
  document.querySelectorAll('[data-slider] input[type=range]').forEach((r) => r.addEventListener('change', keep, true));
  try {
    const saved = JSON.parse(sessionStorage.getItem(KEY) || 'null');
    sessionStorage.removeItem(KEY);
    if (saved && saved.path === location.pathname) {
      const go = () => window.scrollTo(0, saved.y);
      go();
      window.addEventListener('load', go);
    }
  } catch (e) { /* nothing saved */ }
})();

// Felixa Phantom as an app: the service worker makes the browser offer to install it, and the Install button of the side menu does it.
(() => {
  if ('serviceWorker' in navigator && (location.protocol === 'https:' || ['localhost', '127.0.0.1'].includes(location.hostname))) navigator.serviceWorker.register('/sw.js').catch(() => {});
  let offer = null;
  const buttons = document.querySelectorAll('[data-install]');
  window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); offer = e; buttons.forEach((b) => { b.hidden = false; }); });
  window.addEventListener('appinstalled', () => { offer = null; buttons.forEach((b) => { b.hidden = true; }); });
  buttons.forEach((b) => b.addEventListener('click', async () => { if (!offer) return; offer.prompt(); await offer.userChoice.catch(() => {}); offer = null; b.hidden = true; }));
})();

// Side menu: switch between light and dark mode (the choice is kept in this browser, as on the Settings page).
(() => {
  const btn = document.querySelector('[data-theme-switch]'); if (!btn) return;
  const root = document.documentElement, label = btn.querySelector('.ts-label');
  const dark = () => root.dataset.theme ? root.dataset.theme === 'dark' : !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  const paint = () => { btn.setAttribute('aria-pressed', dark() ? 'true' : 'false'); if (label) label.textContent = dark() ? 'Light mode' : 'Dark mode'; };
  btn.addEventListener('click', () => {
    const next = dark() ? 'light' : 'dark';
    root.dataset.theme = next;
    try { localStorage.setItem('felixa-theme', next); } catch (e) {}
    paint();
  });
  paint();
})();

// Side menu: group folding, search, Collapse all / Expand all, "/" to search, and the animated logo (press to pause or play; paused when the person asks the browser for less motion).
(() => {
  const side = document.getElementById('side'), q = document.getElementById('sx-q'), all = document.getElementById('sx-all'); if (!side || !q || !all) return;
  const groups = () => [...side.querySelectorAll('.sx-g')];
  const body = (b) => document.getElementById(b.getAttribute('aria-controls'));
  const setOpen = (b, open) => { b.setAttribute('aria-expanded', String(open)); const c = body(b); if (c) c.hidden = !open; };
  const sync = () => { all.textContent = groups().some((b) => b.getAttribute('aria-expanded') === 'true') ? 'Collapse all' : 'Expand all'; };
  const none = document.createElement('div'); none.className = 'sx-none sx-hide'; none.setAttribute('role', 'status'); none.textContent = 'No matching items';
  side.querySelector('.side-nav').appendChild(none);
  const was = new Map(), txt = (e) => (e.textContent || '').toLowerCase();
  groups().forEach((b) => b.addEventListener('click', () => { setOpen(b, b.getAttribute('aria-expanded') !== 'true'); sync(); }));
  const filter = () => {
    const s = q.value.trim().toLowerCase(); let any = false;
    side.querySelectorAll('.side-nav > .side-link, .side-nav > .side-wp').forEach((e) => { const m = !s || txt(e).includes(s); e.classList.toggle('sx-hide', !m); if (m) any = true; });
    groups().forEach((b) => {
      const c = body(b); if (!c) return;
      if (s && !was.has(b.id)) was.set(b.id, b.getAttribute('aria-expanded') === 'true');
      const gm = !s || txt(b).includes(s); let shown = 0;
      [...c.children].forEach((ch) => { const m = gm || txt(ch).includes(s); ch.classList.toggle('sx-hide', !m); if (m) shown++; });
      const vis = !s || gm || shown > 0; b.classList.toggle('sx-hide', !vis); c.classList.toggle('sx-hide', !vis);
      if (vis) any = true;
      if (s && vis) setOpen(b, true); else if (!s && was.has(b.id)) { setOpen(b, was.get(b.id)); was.delete(b.id); }
    });
    none.classList.toggle('sx-hide', any || !s); sync();
  };
  q.addEventListener('input', filter);
  q.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && q.value.trim()) { const f = [...side.querySelectorAll('.side-nav a.side-link')].find((x) => x.offsetParent); if (f) f.click(); }
    if (e.key === 'Escape') { q.value = ''; filter(); q.blur(); }
  });
  all.addEventListener('click', () => { q.value = ''; filter(); const open = all.textContent === 'Expand all'; groups().forEach((b) => setOpen(b, open)); sync(); });
  document.addEventListener('keydown', (e) => {
    if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target, tag = t && t.tagName; if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (t && t.isContentEditable)) return;
    e.preventDefault(); if (document.documentElement.dataset.side !== 'open') document.querySelector('[data-menu]').click(); q.focus();
  });
  sync();
  const v = document.getElementById('sx-logo');
  if (v) {
    const toggle = () => { if (v.paused) v.play().catch(() => {}); else v.pause(); };
    v.addEventListener('click', toggle); v.tabIndex = 0; v.setAttribute('role', 'button');
    v.addEventListener('keydown', (e) => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); toggle(); } });
    try { if (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) { v.removeAttribute('autoplay'); v.pause(); } } catch (e) {}
  }
})();
