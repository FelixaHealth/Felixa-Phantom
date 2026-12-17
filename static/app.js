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
    const alias = { 'tab-alerts': 'tab-act', 'tab-badges': 'tab-act', 'tab-guidance': 'tab-act', 'tab-signals': 'tab-understand', 'tab-vibe': 'tab-understand', 'tab-folders': 'folders', 'tab-members': 'members' };   // the names of the tabs before they were merged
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

// Workplace page: the pencil beside the name, the + of the folders and the pencil of a folder open a small form in a dialog; the minus of a folder asks before it removes.
(() => {
  const show = (d) => { if (!d || d.open) return; if (typeof d.showModal === 'function') d.showModal(); else d.setAttribute('open', ''); };
  document.querySelectorAll('[data-dialog]').forEach((b) => b.addEventListener('click', () => show(document.getElementById(b.dataset.dialog))));
  if (/[?&]look=1\b/.test(location.search)) show(document.getElementById('wp-look'));           // the pencil of the Workplaces list arrives here
  document.querySelectorAll('dialog.wp-dialog').forEach((d) => {
    d.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', () => d.close()));
    d.addEventListener('click', (e) => { if (e.target === d) d.close(); });                      // a click on the dimmed page behind it closes it
  });
  const edit = document.getElementById('fo-edit');
  if (edit) document.querySelectorAll('[data-fo-edit]').forEach((b) => b.addEventListener('click', () => {
    const f = edit.querySelector('form'), name = f.elements.namedItem('name');
    f.action = appPath(b.dataset.action); name.value = b.dataset.name;                                   // the one dialog is filled with the folder that was chosen
    f.querySelectorAll('input[name=icon]').forEach((r) => { r.checked = r.value === b.dataset.icon; });
    f.querySelectorAll('input[name=color]').forEach((r) => { r.checked = r.value === b.dataset.color; });
    show(edit); name.focus();
  }));
  const fadd = document.getElementById('fo-add');
  if (fadd) document.querySelectorAll('[data-fo-add]').forEach((b) => b.addEventListener('click', () => {
    const f = fadd.querySelector('form'); f.action = appPath(b.dataset.action); f.reset(); show(fadd); f.elements.namedItem('name').focus();
  }));
  document.querySelectorAll('[data-fo-no]').forEach((b) => b.addEventListener('click', () => { const d = b.closest('details'); if (d) { d.open = false; d.querySelector('summary').focus(); } }));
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
  document.querySelectorAll('select[data-submit], input[type=file][data-submit]:not([data-voice])').forEach((s) => s.addEventListener('change', () => s.form.submit()));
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


// Side menu: the menu button folds it away (the page then uses the whole window) and opens it again. It is open on a computer and closed on a phone at the start of a visit; the button opens it, the arrow folds it, and the choice is kept for the visit.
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
  if (g.dataset.href) { window.location.href = appPath(g.dataset.href); return; }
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

// Side menu: Results folds and opens (its heading and "Collapse all" / "Expand all" do the same thing), and the Felixa Infinity logo plays or pauses (paused when the person asks the browser for less motion).
(() => {
  const side = document.getElementById('side'), all = document.getElementById('sx-all'), res = document.getElementById('g-res'); if (!side || !all || !res) return;
  const body = document.getElementById(res.getAttribute('aria-controls'));
  const setOpen = (open) => { res.setAttribute('aria-expanded', String(open)); if (body) body.hidden = !open; all.textContent = open ? 'Collapse all' : 'Expand all'; };
  res.addEventListener('click', () => setOpen(res.getAttribute('aria-expanded') !== 'true'));
  all.addEventListener('click', () => setOpen(res.getAttribute('aria-expanded') !== 'true'));
  setOpen(res.getAttribute('aria-expanded') === 'true');
  const v = document.getElementById('sx-logo');
  if (v && v.tagName === 'VIDEO') {
    const label = () => v.setAttribute('aria-label', v.paused ? 'Play Felixa Infinity' : 'Pause Felixa Infinity');
    const toggle = () => { if (v.paused) v.play().catch(() => {}); else v.pause(); };
    v.addEventListener('click', toggle); v.tabIndex = 0; v.setAttribute('role', 'button');
    v.addEventListener('keydown', (e) => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); toggle(); } });
    v.addEventListener('pause', label); v.addEventListener('play', label);
    try { if (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) { v.removeAttribute('autoplay'); v.pause(); } } catch (e) { /* the logo just plays */ }
    label();
  }
})();

// Add a community: with no place chosen, say so beside the question and take the person to it (a hidden radio cannot show the browser's own message).
(() => {
  const form = document.querySelector('form.np-form'); if (!form) return;
  const err = document.getElementById('np-err'), where = document.getElementById('np-where');
  form.addEventListener('submit', (e) => {
    if (form.querySelector('input[name=platform]:checked')) return;
    e.preventDefault(); err.hidden = false; where.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  form.querySelectorAll('input[name=platform]').forEach((r) => r.addEventListener('change', () => { err.hidden = true; }));
})();

// Choose a source: a window of its own, opened from a coloured tab in the Upload step. It always opens on the list, every view has a way back,
// the Request list is folded, and a guide bubble walks through the chosen way to add messages one step at a time.
(() => {
  const box = document.querySelector('[data-sources]');
  if (!box) return;
  const data = document.getElementById('src-guides');
  let GUIDES = {};
  try { GUIDES = JSON.parse(data ? data.textContent : '{}'); } catch (e) { GUIDES = {}; }
  const dlg = box.closest('dialog'), opener = document.querySelector('[data-src-open]'), list = box.querySelector('.src-list'), view = box.querySelector('.src-view');
  if (dlg && dlg.parentNode !== document.body) document.body.appendChild(dlg);   // the window lives on the page itself, so it opens even from inside a folded step
  const rows = [...box.querySelectorAll('.src-row')], panels = [...box.querySelectorAll('.src-panel')];
  const q = box.querySelector('[data-src-q]'), none = box.querySelector('.src-none'), want = new Set();
  const METHODS = {
    u: { name: 'Upload', input: '.dropzone' },
    p: { name: 'Paste', input: 'textarea[name=raw_text]' },
    t: { name: 'Transcribe', input: '.an-voicebox .an-btn' },
    s: { name: 'Scrape', input: 'textarea[name=links]' },
  };
  const AUDIO_FROM_EXPORT = ['zoom', 'meet', 'voice'];      // for these, the steps that fetch the file are also the steps for the recording

  const filter = () => {
    const t = q.value.trim().toLowerCase();
    rows.forEach(r => { r.hidden = !((!t || r.dataset.q.includes(t)) && [...want].every(k => r.dataset.opts.includes(k))); });
    const active = !!t || want.size > 0;
    box.querySelectorAll('.src-group').forEach(g => {
      const hit = !!g.querySelector('.src-row:not([hidden])');
      g.hidden = !hit;
      if (g.tagName === 'DETAILS') g.open = active && hit;      // the Request list stays folded until a search or filter finds something in it
    });
    none.hidden = rows.some(r => !r.hidden);
  };
  const showList = () => { view.hidden = true; panels.forEach(p => { p.hidden = true; }); list.hidden = false; };
  q.addEventListener('input', filter);
  box.querySelectorAll('.src-f').forEach(b => b.addEventListener('click', () => {
    const on = b.getAttribute('aria-pressed') !== 'true';
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    on ? want.add(b.dataset.f) : want.delete(b.dataset.f);
    filter();
  }));
  rows.forEach(r => r.addEventListener('click', () => {
    list.hidden = true; view.hidden = false;
    panels.forEach(p => { p.hidden = p.id !== r.dataset.view; });
    const back = view.querySelector('.src-panel:not([hidden]) .src-back'); if (back) back.focus();
  }));
  box.querySelectorAll('[data-src-list]').forEach(b => b.addEventListener('click', () => { showList(); q.focus(); }));
  box.querySelectorAll('[data-src-close]').forEach(b => b.addEventListener('click', () => dlg.close()));
  dlg.querySelectorAll('[data-src-close]').forEach(b => { if (!box.contains(b)) b.addEventListener('click', () => dlg.close()); });
  dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });          // a click on the dark background closes the window
  dlg.addEventListener('close', () => { showList(); if (opener) opener.focus({ preventScroll: true }); });   // next time it opens on the list
  if (opener) opener.addEventListener('click', () => {
    showList(); q.value = ''; want.clear(); box.querySelectorAll('.src-f').forEach(b => b.setAttribute('aria-pressed', 'false')); filter();
    if (typeof dlg.showModal === 'function') dlg.showModal(); else dlg.setAttribute('open', '');
    q.focus({ preventScroll: true });
  });

  // "Guide me step by step" is remembered and shared by every source.
  const KEY = 'phantom-source-guide';
  const guideBoxes = [...box.querySelectorAll('[data-src-guide]')];
  let guideOn = true;
  try { guideOn = localStorage.getItem(KEY) !== '0'; } catch (e) {}
  guideBoxes.forEach(c => {
    c.checked = guideOn;
    c.addEventListener('change', () => {
      guideOn = c.checked;
      guideBoxes.forEach(o => { o.checked = guideOn; });
      try { localStorage.setItem(KEY, guideOn ? '1' : '0'); } catch (e) {}
    });
  });

  // What to do, one step at a time, for a source and a way of adding it.
  const stepsFor = (key, way) => {
    const g = GUIDES[key]; if (!g) return [];
    const n = g.n, out = [], go = g.go || [];
    if (way === 'u' || (way === 't' && AUDIO_FROM_EXPORT.includes(key) && (g.u || []).length)) {
      (g.u && g.u.length ? g.u : ['Get the export file from ' + n + '.']).forEach(x => out.push({ x }));
      if (way === 'u') out.push({ t: 'Drop the file here', x: 'Drop it in the box, or click the box to choose it. It is read on this computer.', a: 'input' });
      else out.push({ t: 'Choose the recording', x: 'Press Choose a recording. It is turned into text on this computer. Nothing is uploaded.', a: 'input' });
    } else if (way === 'p') {
      out.push({ x: 'Open ' + n + ' and select the messages you want read.' }, { x: 'Copy them. On a Mac press Cmd+C, on Windows press Ctrl+C.' },
        { t: 'Paste them here', x: 'One message per line. Then press Add text.', a: 'input' });
    } else if (way === 's') {
      out.push({ x: 'Open the public page on ' + n + '.' }, { x: 'Copy its address from the top of your browser.' },
        { t: 'Paste the address here', x: 'One address per line, up to 5. Then press the button under the box.' + (g.js ? ' ' + n + ' loads many comments after the page opens, so a link may read only the post itself. For every comment, paste them or upload an export.' : ''), a: 'input' });
    } else {
      out.push({ x: 'Find the audio or video file you want read.' },
        { t: 'Choose the recording', x: 'Press Choose a recording. It is turned into text on this computer. Nothing is uploaded.', a: 'input' });
    }
    if (go.length && (way === 'u' || way === 't')) out[0].go = go;
    return out;
  };

  // The bubble.
  let bubble = null, cur = null;
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
  const clearHl = () => document.querySelectorAll('.gb-hl').forEach(e => e.classList.remove('gb-hl'));
  const end = done => {
    if (!bubble || bubble.hidden) return;
    const input = done && cur ? cur.card.querySelector(METHODS[cur.way].input) : null;
    bubble.hidden = true; clearHl(); cur = null;
    if (input && input.matches('textarea')) input.focus();
  };
  const place = () => {
    if (!cur || bubble.hidden) return;
    const r = cur.target.getBoundingClientRect(), w = Math.min(350, window.innerWidth - 24);
    bubble.style.width = w + 'px';
    const h = bubble.offsetHeight;
    const fitsBelow = r.bottom + 16 + h <= window.innerHeight, fitsAbove = r.top - 16 - h >= 0;
    const onInput = !!cur.steps[cur.i].a;                         // the box to fill in stays clear: the bubble sits above a step that only talks
    const below = onInput ? (fitsBelow || !fitsAbove) : !fitsAbove;
    const left = Math.max(12, Math.min(r.left + 20, window.innerWidth - w - 12));
    bubble.style.top = (window.scrollY + (below ? r.bottom + 16 : r.top - 16 - h)) + 'px';
    bubble.style.left = (window.scrollX + left) + 'px';
    bubble.dataset.side = below ? 'below' : 'above';
    bubble.querySelector('.gb-arrow').style.left = Math.max(16, Math.min(r.left + 44 - left, w - 32)) + 'px';
  };
  const build = () => {
    bubble = el('div', 'gb'); bubble.setAttribute('role', 'dialog'); bubble.setAttribute('aria-label', 'Step by step guide'); bubble.hidden = true;
    bubble.append(el('span', 'gb-arrow'), el('p', 'gb-kicker'), el('h5', 'gb-title'), el('p', 'gb-text'), el('div', 'gb-links'));
    const x = el('button', 'gb-x', '×'); x.type = 'button'; x.setAttribute('aria-label', 'Close the guide');
    const dots = el('span', 'gb-dots'), btns = el('span', 'gb-btns'), foot = el('div', 'gb-foot');
    const back = el('button', 'gb-back', 'Back'), next = el('button', 'gb-next', 'Next');
    back.type = 'button'; next.type = 'button';
    btns.append(back, next); foot.append(dots, btns); bubble.append(x, foot);
    document.body.appendChild(bubble);
    x.addEventListener('click', () => end(false));
    back.addEventListener('click', () => cur && step(cur.i - 1));
    next.addEventListener('click', () => { if (!cur) return; cur.i === cur.steps.length - 1 ? end(true) : step(cur.i + 1); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && !bubble.hidden) end(false); });
    window.addEventListener('resize', place);
  };
  const step = i => {
    cur.i = i;
    const s = cur.steps[i], last = i === cur.steps.length - 1, g = GUIDES[cur.key];
    cur.target = (s.a === 'input' && cur.card.querySelector(METHODS[cur.way].input)) || cur.card.querySelector('.an-from') || cur.card.querySelector('summary');
    clearHl(); cur.target.classList.add('gb-hl');
    bubble.querySelector('.gb-kicker').textContent = g.n + ' · ' + METHODS[cur.way].name + ' · step ' + (i + 1) + ' of ' + cur.steps.length;
    const title = bubble.querySelector('.gb-title'); title.textContent = s.t || ''; title.hidden = !s.t;
    bubble.querySelector('.gb-text').textContent = s.x;
    const links = bubble.querySelector('.gb-links'); links.textContent = '';
    (s.go || []).forEach(([label, url]) => {
      if (!/^https:\/\//.test(url)) return;
      const a = el('a', '', label + ' ↗'); a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; links.appendChild(a);
    });
    const dots = bubble.querySelector('.gb-dots'); dots.textContent = '';
    cur.steps.forEach((_, k) => { const d = el('i'); if (k === i) d.className = 'on'; dots.appendChild(d); });
    bubble.querySelector('.gb-back').hidden = i === 0;
    bubble.querySelector('.gb-next').textContent = last ? 'Done' : 'Next';
    bubble.hidden = false;
    cur.target.scrollIntoView({ block: 'center' });
    place();
    bubble.querySelector('.gb-next').focus({ preventScroll: true });
  };
  const start = (key, way, cardEl) => {
    if (!bubble) build();
    const steps = stepsFor(key, way);
    if (!steps.length) return;
    cur = { key, way, card: cardEl, steps, i: 0, target: null };
    step(0);
  };

  // A small strip at the top of the chosen card says where the messages come from and can bring the guide back.
  const tag = (cardEl, key, way) => {
    document.querySelectorAll('.an-from').forEach(e => e.remove());
    const g = GUIDES[key], strip = el('div', 'an-from'), t = el('span', 'an-from-t', 'Adding from '), b = el('b', '', g.n);
    t.appendChild(b);
    const how = el('button', 'an-from-how', 'Show me how'), x = el('button', 'an-from-x', '×');
    how.type = 'button'; x.type = 'button'; x.setAttribute('aria-label', 'Clear the source');
    how.addEventListener('click', () => start(key, way, cardEl));
    x.addEventListener('click', () => { strip.remove(); end(false); });
    strip.append(t, how, x);
    cardEl.querySelector('summary').after(strip);
    const ta = cardEl.querySelector('textarea[name=links]');
    if (ta) { if (!ta.dataset.ph0) ta.dataset.ph0 = ta.placeholder; ta.placeholder = (way === 's' && g.ph) || ta.dataset.ph0; }
  };
  box.querySelectorAll('.src-way').forEach(b => b.addEventListener('click', () => {
    const panel = b.closest('.src-panel'), cardEl = document.getElementById(b.dataset.open);
    if (!cardEl) return;
    const key = panel.dataset.key, way = b.dataset.way;
    dlg.close();                                                  // the window closes and the chosen way opens on the page behind it
    cardEl.open = true;
    tag(cardEl, key, way);
    setTimeout(() => {                                            // wait for the folded card to leave the page
      if (guideOn) start(key, way, cardEl);
      else { cardEl.scrollIntoView({ block: 'nearest' }); const f = cardEl.querySelector(METHODS[way].input); if (f && f.matches('textarea')) f.focus({ preventScroll: true }); }
    }, 80);
  }));
  document.querySelectorAll('details[name=upmethod]').forEach(d => d.addEventListener('toggle', () => { if (cur && !cur.card.open) end(false); }));
})();

// Analytics: six coloured tabs, each opens a window with a Back button; the list on the side shows what is set up (green) and what is not yet (yellow).
(() => {
  const board = document.querySelector('[data-an-board]');
  if (!board) return;
  const aid = board.dataset.aid, KEY = 'phantom-an-ok-' + aid, REOPEN = 'phantom-an-reopen';
  const keys = ['source', 'time', 'volume', 'sens', 'health', 'engine'];
  let ok = new Set();
  try { ok = new Set(JSON.parse(localStorage.getItem(KEY) || '[]')); } catch (e) { ok = new Set(); }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify([...ok])); } catch (e) {} };
  const form = document.getElementById('an-form');
  const val = n => form.querySelector('[name=' + n + ']');

  // What each tab says about its current choice.
  const sums = {
    time: () => { const s = val('period'), a = val('period_start'), b = val('period_end'); return (a && a.value) || (b && b.value) ? 'Custom dates' : (s && s.selectedOptions[0] ? s.selectedOptions[0].text : ''); },
    volume: () => { const c = val('volume_custom'), s = val('volume'); const n = c && c.value.trim(); return n && /^\d+$/.test(n) ? Number(n).toLocaleString() + ' messages' : (s && s.selectedOptions[0] ? s.selectedOptions[0].text : ''); },
    sens: () => { const r = form.querySelector('input[name=vibe_sensitivity]:checked'); return r && r.nextElementSibling ? r.nextElementSibling.textContent : ''; },
    health: () => { const all = form.querySelectorAll('input[name=evaluate]'), on = form.querySelectorAll('input[name=evaluate]:checked'); return on.length + ' of ' + all.length + ' chosen'; },
    engine: () => { const s = val('engine'); return s && s.selectedOptions[0] ? s.selectedOptions[0].text.split(' — ')[0] : ''; },
  };
  const isOn = k => k === 'source' ? board.dataset.hasSource === '1' : (board.dataset.ran === '1' || ok.has(k));
  const refresh = () => {
    let n = 0;
    keys.forEach(k => {
      const on = isOn(k); if (on) n++;
      board.querySelectorAll('[data-light="' + k + '"]').forEach(l => { l.dataset.on = on ? '1' : '0'; });
      board.querySelectorAll('[data-state="' + k + '"]').forEach(s => { s.textContent = on ? 'Set up' : 'Not set up yet'; });
      if (sums[k]) board.querySelectorAll('[data-sum="' + k + '"]').forEach(s => { const t = sums[k](); if (t) s.textContent = t; });
    });
    const pc = board.querySelector('[data-pc]'), bar = board.querySelector('[data-bar]');
    if (pc) pc.textContent = n;
    if (bar) bar.style.width = Math.round(n / keys.length * 100) + '%';
  };
  const touch = el => { const w = el.closest('.an-win'); if (w && w.dataset.key && w.dataset.key !== 'source') { ok.add(w.dataset.key); save(); } refresh(); };
  form.addEventListener('change', e => touch(e.target));
  form.addEventListener('input', e => { if (e.target.matches('input[type=number],input[type=date]')) touch(e.target); });

  // Windows: a scrim behind, Back and Done inside, Esc and a click outside close the top one.
  const scrim = document.createElement('div'); scrim.className = 'an-scrim'; scrim.hidden = true; document.body.appendChild(scrim);
  let stack = [];
  const open = (id, opener) => {
    const w = document.getElementById(id); if (!w || w.open) return;
    w.show(); w._opener = opener || null; stack.push(w);
    scrim.hidden = false; document.body.classList.add('an-lock');
    const body = w.querySelector('.an-wbody'); if (body) body.scrollTop = 0;
    const b = w.querySelector('[data-win-close]'); if (b) b.focus({ preventScroll: true });
  };
  const close = (w, done) => {
    if (!w || !w.open) return;
    w.close(); stack = stack.filter(x => x !== w);
    if (done && w.dataset.key && w.dataset.key !== 'source') { ok.add(w.dataset.key); save(); }
    if (!stack.length) { scrim.hidden = true; document.body.classList.remove('an-lock'); }
    refresh();
    if (w._opener && w._opener.isConnected) w._opener.focus({ preventScroll: true });
  };
  const top = () => stack[stack.length - 1];
  document.addEventListener('click', e => {
    const o = e.target.closest('[data-win-open]');
    if (o && board.contains(o)) { e.preventDefault(); open(o.dataset.winOpen, o); return; }
    const c = e.target.closest('[data-win-close]'); if (c) { close(c.closest('.an-win'), false); return; }
    const d = e.target.closest('[data-win-done]'); if (d) { close(d.closest('.an-win'), true); }
  });
  scrim.addEventListener('click', () => close(top(), false));
  document.addEventListener('keydown', e => {
    const w = top(); if (!w) return;
    const src = document.getElementById('src-dialog'), bubble = document.querySelector('.gb');
    if (e.key === 'Escape') {
      if ((src && src.open) || (bubble && !bubble.hidden)) return;       // those close themselves first
      e.preventDefault(); close(w, false); return;
    }
    if (e.key === 'Tab' && !(src && src.open)) {                          // keep Tab inside the window
      const f = [...w.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),select:not([disabled]),textarea:not([disabled]),summary,[tabindex]:not([tabindex="-1"])')].filter(x => x.offsetParent !== null);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (!w.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
      else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });

  // Adding messages reloads the page: the Source window opens again where the person was.
  const sw = document.getElementById('win-source');
  if (sw) sw.addEventListener('submit', () => { try { sessionStorage.setItem(REOPEN, 'win-source'); } catch (e) {} });
  refresh();
  let again = null;
  try { again = sessionStorage.getItem(REOPEN); sessionStorage.removeItem(REOPEN); } catch (e) {}
  if (again) open(again, board.querySelector('[data-win-open="' + again + '"]'));
})();
