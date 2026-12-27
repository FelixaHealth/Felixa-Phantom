/* phones: the frame stays put and only its inside scrolls; the old window scroll calls follow the frame */
(()=>{ const f=document.querySelector('body>.main-col'); if(!f||!window.matchMedia||!matchMedia('(max-width:640px)').matches) return;
  const to=window.scrollTo.bind(window);
  window.scrollTo=(a,b)=>{ if(typeof a==='object') f.scrollTo(a); else f.scrollTo(a,b); to(0,0); };
  try{ Object.defineProperty(window,'scrollY',{configurable:true,get:()=>f.scrollTop}); Object.defineProperty(window,'pageYOffset',{configurable:true,get:()=>f.scrollTop}); }catch(e){}
  f.addEventListener('scroll',()=>window.dispatchEvent(new Event('scroll')),{passive:true});
})();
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
  const top = Number(n.max), note = n.closest('.an-sub') && n.closest('.an-sub').querySelector('[data-vol-note]');   // never more than the source holds
  const over = top > 0 && Number(n.value) > top;
  if (over) n.value = String(top);
  if (note) note.textContent = over ? 'You have ' + top.toLocaleString() + ' messages, so ' + top.toLocaleString() + ' is the most.' : '';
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
  const fpick = fadd && fadd.querySelector('[data-fo-pick]');
  if (fpick) fpick.addEventListener('change', () => { fadd.querySelector('form').action = appPath('/analysis/' + fpick.value + '/folders/add'); });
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
  document.querySelectorAll('select[data-submit], input[type=radio][data-submit], input[type=file][data-submit]:not([data-voice])').forEach((s) => s.addEventListener('change', () => s.form.submit()));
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
  // "Install app" in the menu opens the browser's own install question when it has one, and the steps in Settings otherwise.
  document.querySelectorAll('[data-install-link]').forEach((a) => a.addEventListener('click', async (e) => { if (!offer) return; e.preventDefault(); offer.prompt(); await offer.userChoice.catch(() => {}); offer = null; }));
  // the Install button in Settings: one press asks the browser to install; where a browser cannot be asked (Safari, iPhone) the steps open under "i"
  const now = document.querySelector('[data-install-now]');
  const installed = () => { if (now) { now.textContent = 'Installed'; now.disabled = true; } };
  if (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) installed();
  if (now) now.addEventListener('click', async () => {
    if (!offer) { const steps = now.closest('.set-card').querySelector('.set-i'); if (steps) steps.open = true; return; }
    offer.prompt(); await offer.userChoice.catch(() => {}); offer = null;
  });
  // Apple lets no website install itself: on an iPhone, iPad or Safari the row shows the two taps in place of a button that cannot work
  const ua = navigator.userAgent || '', ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
  const safari = /Safari/.test(ua) && !/Chrome|Chromium|CriOS|Edg|FxiOS|Firefox|Android/.test(ua);
  if (now && !now.disabled && (ios || safari)) { const how = document.createElement('strong'); how.textContent = ios ? 'Share → Home Screen' : 'File → Add to Dock'; now.replaceWith(how); }
  // Decipher is a Mac app: elsewhere its button says so and opens its page
  const dcp = document.querySelector('[data-decipher]');
  if (dcp && (ios || !/Macintosh/.test(ua))) { dcp.textContent = 'Mac only'; dcp.href = '/decipher'; dcp.removeAttribute('download'); dcp.classList.replace('primary', 'quiet'); }
  window.addEventListener('appinstalled', installed);
  window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); offer = e; buttons.forEach((b) => { b.hidden = false; }); });
  window.addEventListener('appinstalled', () => { offer = null; buttons.forEach((b) => { b.hidden = true; }); });
  buttons.forEach((b) => b.addEventListener('click', async () => { if (!offer) return; offer.prompt(); await offer.userChoice.catch(() => {}); offer = null; b.hidden = true; }));
})();

// Side menu: switch between light and dark mode (the choice is kept in this browser, as on the Settings page).
(() => {
  const btn = document.querySelector('[data-theme-switch]'); if (!btn) return;
  const root = document.documentElement;
  const dark = () => root.dataset.theme ? root.dataset.theme === 'dark' : !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  const paint = () => { const name = dark() ? 'Light mode' : 'Dark mode'; btn.setAttribute('aria-pressed', dark() ? 'true' : 'false'); btn.setAttribute('aria-label', name); btn.title = name; };
  btn.addEventListener('click', () => {
    const next = dark() ? 'light' : 'dark';
    root.dataset.theme = next;
    try { localStorage.setItem('felixa-theme', next); } catch (e) {}
    paint();
  });
  paint();
})();

// Side menu: Results, Live and Settings fold and open ("Collapse all" / "Expand all" does both), and the floating Felixa logo plays or pauses (paused when the person asks the browser for less motion).
(() => {
  const side = document.getElementById('side'), all = document.getElementById('sx-all'); if (!side || !all) return;
  const heads = [...side.querySelectorAll('.sx-gt')];
  const isOpen = (h) => h.getAttribute('aria-expanded') === 'true';
  const paintAll = () => { const open = heads.some(isOpen); all.textContent = open ? 'Collapse all' : 'Expand all'; all.setAttribute('data-act', open ? 'collapse' : 'expand'); };
  const setOpen = (h, open) => { h.setAttribute('aria-expanded', String(open)); const body = document.getElementById(h.getAttribute('aria-controls')); if (body) body.hidden = !open; paintAll(); };
  heads.forEach((h) => h.addEventListener('click', () => setOpen(h, !isOpen(h))));
  all.addEventListener('click', () => { const open = !heads.some(isOpen); heads.forEach((h) => setOpen(h, open)); });
  if (innerWidth <= 700) heads.forEach((h) => setOpen(h, false));   // on a phone every row starts closed, level with its icon in the strip
  paintAll();
  // On a phone the menu lies over the page: a jump to a part of the Settings page you are already on closes it.
  side.querySelectorAll('a[href^="/settings#"]').forEach((a) => a.addEventListener('click', (e) => { if (!e.defaultPrevented && location.pathname === '/settings' && innerWidth <= 900) { const s = document.querySelector('[data-menu-close]'); if (s) s.click(); } }));
  const v = document.getElementById('sx-logo');
  if (v && v.tagName === 'VIDEO') {
    const label = () => v.setAttribute('aria-label', v.paused ? 'Felixa Phantom. Press to play.' : 'Felixa Phantom. Press to pause.');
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

// Choose a source: the platforms are listed by kind, each with one small round button for each way to add messages (upload, paste, audio, link, connect).
// The rule: a way that is one click away opens its box at once. A way that is not (an export to fetch first) opens a speech bubble under the card with short
// steps, one at a time, and a button for each link that helps; the box appears at the last step. Every source opens the same popup window (same size,
// highlighted in the colour of the source); the voice popup also asks for the microphone. Back closes the popup first.
(() => {
  const root = document.querySelector('[data-sp]');
  if (!root) return;
  let GUIDES = {};
  try { GUIDES = JSON.parse(document.getElementById('src-guides').textContent); } catch (e) { GUIDES = {}; }
  const NAMES = { u: 'Upload', p: 'Paste', t: 'Transcribe', s: 'Link', c: 'Connect', o: 'Add', r: 'Request' };
  const NEED = { u: 'Needs an export first.', t: 'Needs the audio first.', p: 'Needs a step first.', s: 'Needs a step first.' };
  const AUDIO_FROM_EXPORT = ['zoom', 'meet', 'voice'];       // for these, the steps that fetch the file are also the steps for the recording
  const cards = [...root.querySelectorAll('.sp-card')];
  const panel = root.querySelector('[data-sp-panel]'), none = root.querySelector('[data-sp-none]');
  const title = panel.querySelector('[data-sp-title]'), hint = panel.querySelector('[data-sp-hint]');
  const logo = panel.querySelector('[data-sp-logo]');
  const bubble = panel.querySelector('[data-sp-bubble]'), bn = bubble.querySelector('[data-sp-n]'), bt = bubble.querySelector('[data-sp-text]'), links = bubble.querySelector('[data-sp-links]');
  const prev = bubble.querySelector('[data-sp-prev]'), next = bubble.querySelector('[data-sp-next]');
  const forms = [...panel.querySelectorAll('.sp-form')];
  const win = root.closest('dialog');
  let sel = null, way = null;

  // The filter shows only the ways of one kind; a platform with none of them leaves the list, and so does a group with no platform.
  const flt = root.querySelector('[data-sp-flt]');
  flt.addEventListener('change', () => {
    const keep = flt.value;
    cards.forEach(c => {
      let any = false;
      c.querySelectorAll('.sp-q').forEach(q => { q.hidden = !!keep && !keep.includes(q.dataset.way); any = any || !q.hidden; });
      c.hidden = !any;
      const first = c.querySelector('.sp-q:not([hidden])');                // the name opens the first way still shown
      if (first) c.querySelector('.sp-src').dataset.way = first.dataset.way;
    });
    root.querySelectorAll('.sp-group').forEach(g => { g.hidden = !g.querySelector('.sp-card:not([hidden])'); });
    if (none) none.hidden = cards.some(c => !c.hidden);
  });

  // Recording: the sound is put in the file box and handled like any chosen file.
  let rec = null, stream = null, tick = null;
  const msg = panel.querySelector('[data-sp-msg]'), recBtn = panel.querySelector('[data-sp-rec]');
  const say = t => { msg.textContent = t || ''; msg.hidden = !t; };
  const stopRec = () => {
    if (tick) { clearInterval(tick); tick = null; }
    if (rec && rec.state !== 'inactive') rec.stop();
    if (stream) stream.getTracks().forEach(t => t.stop());
    rec = null; stream = null;
    if (recBtn) { recBtn.classList.remove('on'); recBtn.querySelector('span').textContent = 'Record audio'; }
  };
  if (recBtn) recBtn.addEventListener('click', async () => {
    if (window.PhantomRec) { window.PhantomRec.open(); return; }      // the recording window (static/recorder.js)
    if (rec && rec.state === 'recording') { rec.stop(); return; }
    if (!navigator.mediaDevices || !window.MediaRecorder) { say('This browser cannot record. Choose a recording file instead.'); return; }
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks = [], r = new MediaRecorder(stream); rec = r;
      r.ondataavailable = e => { if (e.data && e.data.size) chunks.push(e.data); };
      r.onstop = () => {
        const mine = rec === r;
        if (tick) { clearInterval(tick); tick = null; }
        if (stream) stream.getTracks().forEach(t => t.stop());
        recBtn.classList.remove('on'); recBtn.querySelector('span').textContent = 'Record audio';
        rec = null; stream = null;
        if (!mine || !chunks.length) return;
        const type = r.mimeType || 'audio/webm', ext = /mp4/.test(type) ? 'mp4' : /ogg/.test(type) ? 'ogg' : 'webm';
        const input = panel.querySelector('input[type=file][data-voice], input[type=file][data-submit]');
        try {
          const dt = new DataTransfer(); dt.items.add(new File(chunks, 'recording.' + ext, { type }));
          input.files = dt.files; say('Recording ready. Turning it into text on this computer.');
          input.dispatchEvent(new Event('change', { bubbles: true }));
        } catch (e) { say('Could not use the recording. Choose a recording file instead.'); }
      };
      r.start(); say('');
      recBtn.classList.add('on'); const label = recBtn.querySelector('span'); let sec = 0; label.textContent = 'Stop recording 0:00';
      tick = setInterval(() => { sec++; label.textContent = 'Stop recording ' + Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0'); }, 1000);
    } catch (e) { stopRec(); say('The microphone is not available. Choose a recording file instead.'); }
  });

  // The steps for a source and a way. Only a way that needs something fetched first has steps; the others open their box at once.
  const stepsFor = (key, w) => {
    const g = GUIDES[key]; if (!g || !(g.u || []).length) return { list: [], go: [] };
    if (w === 'u' || (w === 't' && AUDIO_FROM_EXPORT.includes(key))) {
      const list = g.u.slice();
      list.push(w === 'u' ? (g.last || 'Drop the file in the box below, or click the box to choose it.') : 'Press Choose a recording below.');
      return { list, go: g.go || [] };
    }
    return { list: [], go: [] };
  };

  let list = [], goes = [], at = 0;
  const showStep = () => {
    const last = at === list.length - 1;
    bn.textContent = 'Step ' + (at + 1) + ' of ' + list.length;
    bt.textContent = list[at];
    links.textContent = '';
    goes.filter(g => (g[2] || 0) === at).forEach(([label, url]) => {
      if (!/^https:\/\//.test(url)) return;
      const a = document.createElement('a'); a.className = 'sp-link'; a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.textContent = label + ' \u2197'; links.appendChild(a);
    });
    prev.hidden = at === 0; next.hidden = last;
    forms.forEach(f => { f.hidden = f.dataset.way !== way || !(last || way === 'u' || way === 't'); });    // upload and audio show their box at once, with the steps above it
    if (!last) next.focus({ preventScroll: true });
  };
  prev.addEventListener('click', () => { if (at > 0) { at--; showStep(); } });
  next.addEventListener('click', () => { if (at < list.length - 1) { at++; showStep(); } });

  const mark = () => cards.forEach(c => {
    c.classList.toggle('active', c === sel);
    c.querySelectorAll('.sp-q').forEach(q => q.setAttribute('aria-pressed', c === sel && q.dataset.way === way ? 'true' : 'false'));
  });
  const popOpen = () => !!panel.open;
  const reset = () => { stopRec(); say(''); sel = null; way = null; mark(); };
  const closePanel = () => {
    if (!popOpen()) return false;
    panel.close();                                               // the close event below tidies up
    return true;
  };
  panel.addEventListener('close', reset);
  panel.addEventListener('click', e => { if (e.target === panel) closePanel(); });     // a click on the dimmed side closes it

  // The microphone: ask for it here, so the browser's question comes from the window the person is looking at.
  const micRow = panel.querySelector('[data-sp-mic-row]');
  const micText = panel.querySelector('[data-sp-mic-text]'), micBtn = panel.querySelector('[data-sp-mic]');
  const micSay = (state, text) => { if (!micRow) return; micRow.dataset.state = state; micText.textContent = text; micBtn.hidden = state === 'on'; if (recBtn) recBtn.disabled = state !== 'on'; };
  const micShow = state => {
    if (state === 'granted') micSay('on', 'Microphone is on.');
    else if (state === 'denied') micSay('blocked', 'Microphone is blocked. Click the lock beside the address, set Microphone to Allow, then press the button.');
    else micSay('ask', 'Microphone: not asked yet.');
  };
  const micCheck = async () => {
    if (!micRow) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) { micSay('none', 'This browser cannot record. Choose a recording file instead.'); micBtn.hidden = true; if (recBtn) recBtn.disabled = true; return; }
    try { const p = await navigator.permissions.query({ name: 'microphone' }); micShow(p.state); p.onchange = () => micShow(p.state); } catch (e) { micShow('prompt'); }
  };
  if (micBtn) micBtn.addEventListener('click', async () => {
    micBtn.disabled = true; micText.textContent = 'Waiting for your answer in the browser\u2026';
    try { const st = await navigator.mediaDevices.getUserMedia({ audio: true }); st.getTracks().forEach(t => t.stop()); micShow('granted'); }
    catch (e) { micShow(e && (e.name === 'NotAllowedError' || e.name === 'SecurityError') ? 'denied' : 'prompt'); if (!(e && e.name === 'NotAllowedError')) micText.textContent = 'No microphone was found. Connect one, or choose a recording file instead.'; }
    micBtn.disabled = false;
  });

  // The name typed beside Other, or typed to be requested.
  const ask = root.querySelector('[data-sp-ask]'), clean = t => String(t || '').replace(/[\u0000-\u001f<>]/g, ' ').trim().slice(0, 60);
  const rq = panel.querySelector('[data-sp-rq]'), rqm = panel.querySelector('[data-sp-rqm]'), rqs = panel.querySelector('[data-sp-rqs]');
  let saved = '';

  const choose = (card, w) => {
    stopRec(); say('');
    sel = card; way = w; mark();
    const g = GUIDES[card.dataset.key] || { n: card.dataset.name, ph: '' };
    const typed = card.dataset.key === 'other' ? clean(ask.value) : '';
    const name = typed || card.dataset.name;
    title.textContent = w === 'r' ? 'Request a source or feature' : name + ' \u00b7 ' + NAMES[w];
    const source = panel.querySelector('[data-sp-source]');
    if (source) source.value = typed;                             // pasted text is then listed under the typed name
    const slow = panel.querySelector('[data-sp-js]');
    if (slow) slow.hidden = !g.js;
    if (w === 'r') { saved = ''; rq.value = clean(ask.value); rqs.textContent = 'Send'; rqs.disabled = false; rqm.textContent = ''; }
    hint.textContent = w === 'r' ? '' : w === 'c' ? 'Live chats are not ready yet.' : w === 's' && g.js ? card.dataset.line + '. Public pages only.' : w === 'p' ? 'Copy and paste the messages. Works right away.' : card.dataset.line + '. ' + (card.dataset.now.includes(w) ? 'Works right away.' : NEED[w]);
    logo.textContent = ''; const lg = card.querySelector('.src-lg'); if (lg) logo.appendChild(lg.cloneNode(true));
    const brand = card.querySelector('.src-logo'); panel.style.setProperty('--sc', (brand && brand.style.getPropertyValue('--brand')) || '#dc9114');
    panel.querySelectorAll('[data-for]').forEach(el => { el.hidden = el.dataset.for !== card.dataset.key; });     // notes and choices of one source
    const st = stepsFor(card.dataset.key, w);
    list = st.list; goes = st.go; at = 0;
    if (list.length) { bubble.hidden = false; showStep(); }
    else { bubble.hidden = true; forms.forEach(f => { f.hidden = f.dataset.way !== w; }); }
    const ta = panel.querySelector('textarea[name=links]');
    if (ta) { if (!ta.dataset.ph0) ta.dataset.ph0 = ta.placeholder; ta.placeholder = (w === 's' && g.ph) || ta.dataset.ph0; }
    if (!panel.open) { if (panel.showModal) panel.showModal(); else panel.setAttribute('open', ''); }
    panel.querySelector('.sp-pb').scrollTop = 0;
    if (w === 't') micCheck();
    if (!list.length) { const f = panel.querySelector('.sp-form:not([hidden]) textarea'); if (f) f.focus({ preventScroll: true }); }
  };
  cards.forEach(c => c.querySelectorAll('button[data-way]').forEach(b => b.addEventListener('click', () => choose(c, b.dataset.way))));
  root.querySelectorAll('.sp-line').forEach(c => c.querySelectorAll('button[data-way]').forEach(b => b.addEventListener('click', () => choose(c, b.dataset.way))));
  if (ask) ask.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); choose(ask.closest('.sp-line'), 'o'); } });
  panel.querySelectorAll('[data-goto]').forEach(b => b.addEventListener('click', () => choose(sel, b.dataset.goto)));
  // A request goes to the Felixa team. Where there is nobody to send it to (no licence, or no connection), it is kept on this device and can be copied.
  if (rqs) rqs.addEventListener('click', async () => {
    if (saved) {
      const done = () => { rqs.textContent = 'Copied'; }, select = () => { rqm.textContent = 'Select the name and copy it.'; rq.select(); };
      if (navigator.clipboard) navigator.clipboard.writeText('Source request for Felixa Phantom: ' + saved).then(done, select); else select();
      return;
    }
    const n = clean(rq.value);
    if (!n) { rq.focus(); return; }
    rqs.disabled = true; rqm.textContent = 'Sending…';
    let sent = false;
    try { const r = await fetch(appPath('/source-request'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: n }) }); sent = r.ok && !!(await r.json()).sent; } catch (e) {}
    rqs.disabled = false;
    if (sent) { rqs.textContent = 'Sent ✓'; rqs.disabled = true; rqm.textContent = 'The Felixa team has it.'; return; }
    try { const all = JSON.parse(localStorage.getItem('phantom.source-requests') || '[]'); all.push({ name: n, at: new Date().toISOString() }); localStorage.setItem('phantom.source-requests', JSON.stringify(all.slice(-20))); } catch (e) {}
    saved = n; rqs.textContent = 'Copy request';
    rqm.textContent = 'Not sent. Copy it and send it to Felixa.';
  });
  rq && rq.addEventListener('input', () => { if (saved || rqs.disabled) { saved = ''; rqs.textContent = 'Send'; rqs.disabled = false; rqm.textContent = ''; } });
  rq && rq.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); rqs.click(); } });
  panel.querySelector('[data-sp-close]').addEventListener('click', () => closePanel());

  // Text and Voice at the top open the same popup as a tile does. Record goes straight to the recording window (static/recorder.js).
  root.querySelectorAll('.sp-way').forEach(c => { const b = c.querySelector('button[data-way]'); b.addEventListener('click', () => {
    if (c.dataset.key === 'voice' && window.PhantomRec) window.PhantomRec.open(); else choose(c, b.dataset.way);
  }); });

  // The upload box takes every kind of file. Recordings only are turned into text in this browser, as in the Voice popup; anything else goes to the app as it is.
  const add = root.querySelector('[data-sp-add]'), voiceWay = root.querySelector('.sp-way[data-key="voice"]');
  if (add && voiceWay) add.addEventListener('change', e => {
    const input = panel.querySelector('input[type=file][data-voice]');          // absent where this browser cannot do it: the recording is then sent with the form
    const files = [...e.target.files];
    if (!input || !files.length) return;
    const kinds = (input.accept || '').split(',').map(x => x.trim().toLowerCase()).filter(Boolean);
    if (!files.every(f => kinds.some(k => f.name.toLowerCase().endsWith(k)))) return;
    e.stopPropagation();                                                        // heard before the box's own listeners, which would send the file off at once
    const dt = new DataTransfer(); files.forEach(f => dt.items.add(f)); e.target.value = '';
    choose(voiceWay, 't'); input.files = dt.files; input.dispatchEvent(new Event('change', { bubbles: true }));
  }, true);
  if (win) win._closePanel = closePanel;                         // the window's Back and Esc close the panel first
})();

// Analytics: five steps in one row, the same as in the Hermit app (Source, Timeframe and volume, Sensitivity, Run). One step at a time, Back and Next under it.
(() => {
  const board = document.querySelector('[data-an-board]');
  if (!board) return;
  const aid = board.dataset.aid, KEY = 'phantom-an-ok-' + aid;
  let ok = new Set();
  try { ok = new Set(JSON.parse(localStorage.getItem(KEY) || '[]')); } catch (e) { ok = new Set(); }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify([...ok])); } catch (e) {} };
  const form = document.getElementById('an-form');
  const val = n => form.querySelector('[name=' + n + ']');
  // The steps: which windows each shows and which of their choices it needs.
  const STEPS = [
    { c: 'source', wins: ['win-source'], keys: ['source'] },
    { c: 'time', wins: ['win-time', 'win-volume'], keys: ['time', 'volume'] },
    { c: 'sens', wins: ['win-sens'], keys: ['sens'] },
    { c: 'run', wins: [], keys: [] },
  ];
  const tabs = [...board.querySelectorAll('.an-ft')], runPanel = board.querySelector('[data-run-step]');
  const back = board.querySelector('[data-nav=back]'), next = board.querySelector('[data-nav=next]'), hint = board.querySelector('[data-nav-hint]');

  // What each choice says about itself (shown in the Run step).
  const sums = {
    time: () => { const s = val('period'), a = val('period_start'), b = val('period_end'); return (a && a.value) || (b && b.value) ? 'Custom dates' : (s && s.selectedOptions[0] ? s.selectedOptions[0].text : ''); },
    volume: () => { const c = val('volume_custom'), s = val('volume'); const n = c && c.value.trim(); return n && /^\d+$/.test(n) ? Number(n).toLocaleString() + ' messages' : (s && s.selectedOptions[0] ? s.selectedOptions[0].text : ''); },
    sens: () => { const r = form.querySelector('input[name=vibe_sensitivity]:checked'); return r && r.nextElementSibling ? r.nextElementSibling.textContent.trim() : ''; },
  };
  const isOn = k => k === 'source' ? board.dataset.hasSource === '1' : (board.dataset.ran === '1' || ok.has(k));
  const stepOn = i => STEPS[i].keys.length ? STEPS[i].keys.every(isOn) : false;
  const refresh = () => {
    STEPS.forEach((st, i) => { const m = board.querySelector('[data-st="' + st.c + '"]'); if (m) m.textContent = stepOn(i) ? '\u2713' : ''; tabs[i].classList.toggle('done', stepOn(i)); });
    Object.keys(sums).forEach(k => board.querySelectorAll('[data-sum="' + k + '"]').forEach(s => { const t = sums[k](); if (t) s.textContent = t; }));
    markNeeds();
  };
  // What is not set up yet is red on its own row of the Run step; one tap on it goes there.
  const NEED = {
    source: [0, () => board.dataset.hasSource !== '1'], volume: [1, () => board.dataset.hasSource !== '1'],
    sens: [2, () => !lowAllowed()], engine: [3, () => !form.querySelector('input[name=engine]:checked:not(:disabled)')],
  };
  const markNeeds = () => {
    Object.keys(NEED).forEach(k => board.querySelectorAll('.an-sum [data-sum="' + k + '"]').forEach(d => {
      const miss = NEED[k][1]();
      [d, d.previousElementSibling].forEach(x => { x.classList.toggle('an-need', miss); x.title = miss ? 'Not set up yet. Tap to set it.' : ''; });
    }));
    const boxes = [...form.querySelectorAll('input[name=evaluate]')], head = boxes.length && boxes[0].closest('dd');
    if (head) [head.previousElementSibling].forEach(x => x.classList.toggle('an-need', !boxes.some(b => b.checked)));
  };
  board.querySelector('.an-sum')?.addEventListener('click', e => {
    const x = e.target.closest('.an-need'); if (!x) return;
    const d = x.matches('dt') ? x.nextElementSibling : x, n = NEED[d.dataset.sum];
    if (n) go(n[0], true);
  });
  const touch = el => { const w = el.closest('.an-win'); if (w && w.dataset.key && w.dataset.key !== 'source') { ok.add(w.dataset.key); save(); } refresh(); };
  form.addEventListener('change', e => { touch(e.target); gate(); });
  form.addEventListener('input', e => { if (e.target.matches('input[type=number],input[type=date]')) touch(e.target); });

  // The audience (age group and environment) calls for a level. The level follows the recommendation until another one is picked; Relaxed needs a written reason.
  const au = form.querySelector('[data-au]');
  let relaxedOk = !au || au.dataset.relaxedOk === '1', followRec = true, lowAllowed = () => true;
  if (au) {
    const age = val('age_group'), env = val('env_type'), mx = au.querySelector('[data-au-mx]'), why = au.querySelector('[data-au-why]');
    const reasonRow = au.querySelector('[data-au-reason]'), reason = val('sens_reason'), saveB = au.querySelector('[data-au-save]');
    const LV = ['low', 'medium', 'high'], NAME = { low: 'Relaxed', medium: 'Normal', high: 'Strict' };
    const level = () => { const r = form.querySelector('input[name=vibe_sensitivity]:checked'); return r ? r.value : ''; };
    const rec = (a, e) => { const x = a.dataset.add, y = e.dataset.add; return x === '' ? 'high' : LV[Math.max(0, Math.min(2, 1 + Number(x) + Number(y)))]; };
    followRec = level() === au.dataset.rec;
    lowAllowed = () => level() !== 'low' || relaxedOk;
    const paintSave = () => { saveB.textContent = relaxedOk ? '\u2713 Saved' : 'Save'; saveB.disabled = relaxedOk || !reason.value.trim(); };
    const paint = () => {
      const a = age.selectedOptions[0], e = env.selectedOptions[0], r = rec(a, e);
      au.dataset.rec = r;
      au.querySelectorAll('.au-lv').forEach(l => l.classList.toggle('rec', l.querySelector('input').value === r));
      why.textContent = a.dataset.why + ' ' + e.dataset.why + ' Recommended: ' + NAME[r] + '. High Risk is never lowered by a level.';
      reasonRow.hidden = level() !== 'low';
      mx.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.a === age.value && b.dataset.e === env.value)));
      paintSave();
    };
    const table = document.createElement('table');
    table.innerHTML = '<thead><tr><th scope="col">Environment</th></tr></thead><tbody></tbody>';
    [...age.options].forEach(a => { const th = document.createElement('th'); th.scope = 'col'; th.textContent = a.textContent; table.tHead.rows[0].append(th); });
    [...env.options].forEach(e => {
      const tr = table.tBodies[0].insertRow(), th = document.createElement('th'); th.scope = 'row'; th.textContent = e.textContent; tr.append(th);
      [...age.options].forEach(a => {
        const b = document.createElement('button'); b.type = 'button'; b.dataset.a = a.value; b.dataset.e = e.value; b.textContent = NAME[rec(a, e)];
        b.addEventListener('click', () => { age.value = a.value; env.value = e.value; age.dispatchEvent(new Event('change', { bubbles: true })); });
        tr.insertCell().append(b);
      });
    });
    mx.append(table);
    au.querySelector('[data-au-table]').addEventListener('click', ev => { mx.hidden = !mx.hidden; ev.currentTarget.setAttribute('aria-expanded', String(!mx.hidden)); });
    au.addEventListener('change', ev => {
      if (ev.target === age || ev.target === env) {
        if (followRec) { const r = form.querySelector('input[name=vibe_sensitivity][value=' + rec(age.selectedOptions[0], env.selectedOptions[0]) + ']'); if (r) r.checked = true; }
      } else if (ev.target.name === 'vibe_sensitivity') followRec = ev.target.value === au.dataset.rec;
      paint();
    });
    reason.addEventListener('input', () => { relaxedOk = false; paintSave(); gate(); });
    reason.addEventListener('keydown', ev => { if (ev.key === 'Enter') { ev.preventDefault(); saveB.click(); } });
    saveB.addEventListener('click', () => { if (!reason.value.trim()) return; relaxedOk = true; paintSave(); gate(); });
    paint();
  }
  const gate = () => { next.disabled = STEPS[cur].c === 'sens' && !lowAllowed(); };
  form.addEventListener('submit', e => { if (!lowAllowed()) { e.preventDefault(); e.stopImmediatePropagation(); go(2); val('sens_reason').focus(); } });

  // One step at a time: its windows are shown in place (not as pop-ups), the others are closed.
  const all = [...board.parentElement.querySelectorAll('dialog.an-win')];
  let cur = 0;
  const go = (i, focus) => {
    cur = Math.max(0, Math.min(STEPS.length - 1, i));
    const want = STEPS[cur].wins;
    all.forEach(w => { if (want.includes(w.id)) { if (!w.open) { w.show(); if (w.contains(document.activeElement)) document.activeElement.blur(); } } else if (w.open) w.close(); });
    if (runPanel) runPanel.hidden = STEPS[cur].c !== 'run';
    board.dataset.step = String(cur + 1); board.dataset.many = want.length > 1 ? '1' : '0';
    tabs.forEach((t, k) => { t.setAttribute('aria-selected', String(k === cur)); t.tabIndex = k === cur ? 0 : -1; });
    back.disabled = cur === 0; next.hidden = cur === STEPS.length - 1;
    if (hint) hint.textContent = cur === 0 && board.dataset.hasSource !== '1' ? 'Add messages first.' : '';
    const at = document.querySelector('.an-status [data-at]'), doing = document.querySelector('.an-status [data-doing]');
    if (at) at.textContent = (cur + 1) + '/' + STEPS.length;
    if (doing) doing.textContent = ['Choose your chat', 'Set time window', 'Check the level', 'Ready to run'][cur];
    refresh();
    gate();
    if (focus) tabs[cur].focus({ preventScroll: true });
  };
  tabs.forEach((t, k) => t.addEventListener('click', () => go(k)));
  back.addEventListener('click', () => go(cur - 1));
  next.addEventListener('click', () => { if (STEPS[cur].c !== 'source') STEPS[cur].keys.forEach(k => ok.add(k)); save(); go(cur + 1); });
  board.querySelector('.an-fts').addEventListener('keydown', e => {
    const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0; if (!d) return;
    e.preventDefault(); go((cur + d + STEPS.length) % STEPS.length, true);
  });
  // ?step=2 opens on Timeframe (Continue after a recording comes this way) and ?step=4 on Run (a check to start again); the mark is used once, and only when there are messages to work on.
  const address = new URL(location.href), asked = address.searchParams.get('step');
  if (asked !== null) { address.searchParams.delete('step'); history.replaceState(history.state, '', address.pathname + address.search + address.hash); }
  go(asked === '2' && board.dataset.hasSource === '1' ? 1 : 0);
  if (asked === '4' && board.dataset.hasSource === '1') go(3);
})();

// A form with data-confirm asks before it goes.
document.addEventListener('submit', (e) => { const m = e.target.getAttribute && e.target.getAttribute('data-confirm'); if (m && !window.confirm(m)) e.preventDefault(); });

// A kept recording's player: the address is set here so it also works behind the website, where the app sits under /phantom/app.
document.querySelectorAll('audio[data-src]').forEach(a => { a.src = window.appPath ? window.appPath(a.dataset.src) : a.dataset.src; });


// While a message number is being typed, the phone keyboard's arrows must not jump to a dropdown or date field and pop it open.
document.querySelectorAll('input[name=volume_custom]').forEach(n => {
  const hold = (on) => document.querySelectorAll('select[name=period], select[name=volume], input[name=period_start], input[name=period_end]').forEach(el => { el.inert = on; });
  n.addEventListener('focus', () => hold(true)); n.addEventListener('blur', () => hold(false));
});

// New analysis on a phone: when a step is short, Back and Next sit right under it; when it is long, they stay fixed at the bottom.
(() => {
  const flow = document.querySelector('.stage .an-flow'), nav = flow && flow.querySelector('.an-nav'); if (!nav || !window.ResizeObserver) return;
  const place = () => {
    let end = 0;
    flow.querySelectorAll('.an-win[open], .an-rpanel:not([hidden])').forEach(e => { const r = e.getBoundingClientRect(); if (r.height) end = Math.max(end, r.bottom + window.scrollY); });
    flow.classList.toggle('nav-under', end > 0 && end + nav.offsetHeight + 24 < window.innerHeight);
  };
  const soon = () => requestAnimationFrame(place);
  const watch = new ResizeObserver(soon); flow.querySelectorAll('.an-win, .an-rpanel').forEach(e => watch.observe(e));
  new MutationObserver(soon).observe(flow, { attributes: true, attributeFilter: ['data-step'] });
  window.addEventListener('resize', soon); soon();
})();

// The same thing is shown once on a page, and edited where it is shown.
(() => {
  // in an open community row, the name and the icon open the form for name, icon and colour
  document.querySelectorAll('details.cm-d').forEach((d) => {
    const parts = d.querySelectorAll(':scope > summary [data-look]');
    const mark = () => parts.forEach((p) => {
      if (d.open) { p.tabIndex = 0; p.setAttribute('role', 'button'); p.title = 'Change the name, icon and colour'; }
      else { p.removeAttribute('tabindex'); p.removeAttribute('role'); p.removeAttribute('title'); }
    });
    const open = (e, p) => { if (!d.open) return; e.preventDefault(); const dlg = document.getElementById(p.dataset.look); if (dlg && !dlg.open) dlg.showModal(); };
    parts.forEach((p) => {
      p.addEventListener('click', (e) => open(e, p));
      p.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') open(e, p); });
    });
    d.addEventListener('toggle', mark); mark();
  });
  const main = document.getElementById('main'); if (!main) return;
  // the last step of the breadcrumb is the page's own heading; a heading that the picked tab already says is left to screen readers
  const crumb = main.querySelector('.crumbs [aria-current="page"]');
  if (crumb) { crumb.hidden = true; const sep = crumb.previousElementSibling; if (sep) sep.hidden = true; }
  const back = main.querySelector('.views .back');
  if (back) main.querySelectorAll('.crumbs a').forEach((a) => { if (back.textContent.includes(a.textContent.trim())) { a.hidden = true; const sep = a.previousElementSibling; if (sep) sep.hidden = true; } });
  const h1 = main.querySelector('h1');
  if (h1 && [...main.querySelectorAll('a.on, a[aria-current="page"], a[aria-current="true"]')].some((a) => a.textContent.trim() === h1.textContent.trim())) h1.classList.add('sr-only');
  // the community's name: the page's own heading keeps it, else the "Chat" line, else the breadcrumb, else the picker at the top
  const pick = document.getElementById('wp-pick'), opt = pick && pick.selectedOptions[0];
  if (pick) pick.closest('.wp-pick').classList.add('icon-only');   // the top bar shows the building and the arrow on every page
  if (!opt || !/^\d+$/.test(opt.value)) return;
  const name = opt.textContent.trim(), says = (el) => el && el.getClientRects().length && el.textContent.trim() === name;
  const places = [...main.querySelectorAll('h1, h2, .cm-name, .cmc-name')].filter(says);
  const chat = [...main.querySelectorAll('.scope strong')].find(says), link = [...main.querySelectorAll('.crumbs a')].find(says);
  if (chat) { if (places.length) chat.parentElement.hidden = true; else places.push(chat); }
  if (link) { if (places.length) { link.hidden = true; if (link.nextElementSibling) link.nextElementSibling.hidden = true; } else places.push(link); }
  if (!places.length) return;
})();
/* Phones: a dropdown opens a floating menu over the page, so each one on New analysis shows as one row of buttons instead.
   The select stays in the page, hidden, and keeps the value: a tap sets it and fires the same events as picking from the menu. */
(function () {
  const paint = s => {
    const host = s.closest('label') && !s.closest('label').textContent.replace([...s.options].map(o => o.text).join(''), '').trim() ? s.closest('label') : s;
    let row = s.pickRow;
    if (!row) {
      row = s.pickRow = document.createElement('div'); row.className = 'pick'; row.setAttribute('role', 'group');
      row.setAttribute('aria-label', s.getAttribute('aria-label') || s.name || 'Choose');
      host.classList.add('picked');
    }
    if (row.previousElementSibling !== host) host.after(row);
    if (row.hidden !== host.hidden) row.hidden = host.hidden;
    const opts = [...s.options].filter(o => !(o.disabled && !o.value)), sig = JSON.stringify([s.value, s.disabled, opts.map(o => [o.value, o.text, o.disabled])]);
    if (row.dataset.sig === sig) return;
    row.dataset.sig = sig;
    row.replaceChildren(...opts.map(o => {
      const b = document.createElement('button'); b.type = 'button'; b.title = o.text; b.textContent = o.text.replace(/^Last /, '').replace(/ hours$/, ' h').replace(/^All messages \((.+)\)$/, 'All $1').replace(/ messages$/, '').replace(/^All in this period \(about (.+)\)$/, 'All ~$1').replace(/^All sources$/, 'All'); b.disabled = s.disabled || o.disabled;
      b.setAttribute('aria-pressed', String(o.value === s.value));
      b.addEventListener('click', () => { if (s.value === o.value) return; s.value = o.value; s.dispatchEvent(new Event('input', { bubbles: true })); s.dispatchEvent(new Event('change', { bubbles: true })); paint(s); });
      return b;
    }));
    const on = row.querySelector('[aria-pressed=true]');
    if (on && row.clientWidth) row.scrollLeft = on.offsetLeft - row.offsetLeft - (row.clientWidth - on.offsetWidth) / 2;
  };
  const scan = () => document.querySelectorAll('.an-flow select:not(.sp-flt)').forEach(paint);
  let waiting = false;
  const later = () => { if (!waiting) { waiting = true; setTimeout(() => { waiting = false; scan(); }, 0); } };
  document.addEventListener('change', later, true);
  document.addEventListener('click', later, true);
  new MutationObserver(later).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden', 'disabled'] });
  scan();
})();

/* The words behind the small "i" are part of the page: open them for print and close them after. */
addEventListener('beforeprint',()=>document.querySelectorAll('details.more:not([open])').forEach(d=>{d.open=true;d.dataset.print='1'}));
addEventListener('afterprint',()=>document.querySelectorAll('details.more[data-print]').forEach(d=>{d.open=false;delete d.dataset.print}));
// One row at the top: the path to the page (or its title) sits beside the round buttons, not on a row of its own.
{const slot=document.querySelector('.appbar .bar-mid'),head=slot&&!slot.children.length&&(document.querySelector('main .crumbs')||document.querySelector('main .wp-head'));
if(head){const mark=document.createComment('head');head.before(mark);slot.append(head);addEventListener('beforeprint',()=>mark.after(head));addEventListener('afterprint',()=>slot.append(head))}}

// Relaxed needs a reason: tapping it first shows the box for it, in the same row.
(() => document.addEventListener('click', (e) => {
  const b = e.target.closest && e.target.closest('[data-es-reason]'); if (!b) return;
  const why = b.form.querySelector('.es-why'); why.hidden = !why.hidden; b.setAttribute('aria-expanded', String(!why.hidden));
  const i = why.querySelector('input'); i.required = !why.hidden; if (!why.hidden) i.focus();
}))();

// Each row that can be removed has a small red "<" handle on its right edge: a tap on it, or a swipe to the left anywhere on the row, shows "Remove".
// Neither removes anything; a swipe right, a tap elsewhere or a moment's wait puts the button away.
(() => {
  let x = 0, y = 0, row = null;
  const rows = '.dbx-rows > li, .live-recs li, .orx .cm-list > li, .orx .om-list > li.om-row';
  const away = (b) => { b.hidden = true; clearTimeout(b.t); };
  const show = (b) => {
    document.querySelectorAll('.sw-rm:not([hidden])').forEach((o) => { if (o !== b) away(o); });
    b.hidden = false; clearTimeout(b.t); b.t = setTimeout(() => { b.hidden = true; }, 8000);
  };
  // A thumb moves in an arc: the swipe counts as soon as it goes clearly more sideways than up or down.
  const move = (t) => {
    if (!row || !t) return;
    const dx = t.clientX - x, dy = t.clientY - y;
    if (Math.abs(dx) < 40 || Math.abs(dx) < Math.abs(dy) * 1.2) return;
    const b = row.querySelector('.sw-rm'); row = null;
    if (b) (dx < 0 ? show : away)(b);
  };
  document.addEventListener('touchstart', (e) => {
    const t = e.touches[0]; row = e.touches.length === 1 && e.target.closest ? e.target.closest(rows) : null;
    document.querySelectorAll('.sw-rm:not([hidden])').forEach((b) => { if (!row || !row.contains(b)) away(b); });
    if (row) { x = t.clientX; y = t.clientY; }
  }, { passive: true });
  document.addEventListener('touchmove', (e) => move(e.touches[0]), { passive: true });
  document.addEventListener('touchend', (e) => { move(e.changedTouches[0]); row = null; }, { passive: true });

  const cues = () => document.querySelectorAll(rows).forEach((li) => {
    if (!li.querySelector('.sw-rm') || li.querySelector(':scope > .sw-cue')) return;
    const c = document.createElement('button');
    c.type = 'button'; c.className = 'sw-cue';
    c.setAttribute('aria-label', 'Show the remove button');
    c.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="m15 18-6-6 6-6"/></svg>';
    c.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); const b = li.querySelector('.sw-rm'); if (b) show(b); });
    li.appendChild(c);
  });
  cues();
  new MutationObserver(cues).observe(document.body, { childList: true, subtree: true });
})();

/* Run step: "+" swaps the folder list for a name box; the folder is made when the run starts. */
(function () {
  const b = document.querySelector('[data-fold-add]');
  if (!b) return;
  const row = b.closest('.an-fold'), name = row.querySelector('input[name=run_folder_name]');
  b.addEventListener('click', () => {
    const on = name.hidden;
    name.hidden = !on; if (!on) name.value = '';
    row.classList.toggle('naming', on); b.setAttribute('aria-pressed', String(on)); b.textContent = on ? '×' : '+';
    if (on) name.focus();
  });
  name.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); name.blur(); } });
})();

/* sensitivity: a slider with one colour per level; the words under it stay as the choice itself */
(() => {
  const ORDER = ['high', 'medium', 'low'];
  document.querySelectorAll('.au-lvs, .su-levels').forEach(box => {
    const radios = [...box.querySelectorAll('input[type=radio]')], by = v => radios.find(r => r.value === v);
    const r = document.createElement('input'); r.type = 'range'; r.className = 'lv-range'; r.min = '0'; r.max = '2'; r.step = '1'; r.setAttribute('aria-label', 'Sensitivity, from Strict to Relaxed');
    const sync = () => { const on = radios.find(x => x.checked), v = on ? on.value : 'medium'; r.value = String(ORDER.indexOf(v)); r.dataset.lv = box.dataset.lv = v; };
    r.addEventListener('input', e => { e.stopPropagation(); const t = by(ORDER[+r.value]); if (t) { t.checked = true; t.dispatchEvent(new Event('change', { bubbles: true })); } sync(); });
    r.addEventListener('change', e => e.stopPropagation());
    box.before(r); (box.closest('form') || box).addEventListener('change', () => setTimeout(sync, 0)); sync();
  });
})();

/* phones: a slim strip of the side bar stays open until someone hides it */
(() => {
  const sb=document.getElementById('side'); if(!sb) return;
  const PIN='<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/></svg>';
  const X='<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
  const off=()=>{ try{ return localStorage.getItem('rail')==='off'; }catch(e){ return false; } };
  const set=on=>{ try{ localStorage.setItem('rail',on?'on':'off'); }catch(e){} document.documentElement.classList.toggle('rail',on); };
  const rail=document.createElement('nav'); rail.id='rail'; rail.setAttribute('aria-label','Side bar');
  const btn=(label,html,fn)=>{ const b=document.createElement('button'); b.type='button'; b.title=label; b.setAttribute('aria-label',label); b.innerHTML=html; b.addEventListener('click',fn); rail.append(b); return b; };
  sb.querySelectorAll('.side-nav>.sx-g>a.sx-gl, .side-nav>a.side-link').forEach(a=>{ const ic=a.querySelector('svg,img'), label=a.textContent.trim();
    const b=btn(label,ic?ic.outerHTML.replace(/ id="[^"]*"/g,''):label[0],()=>{ location.href=a.href; }); if(a.parentElement.classList.contains('on')||a.classList.contains('on')) b.classList.add('on'); });
  // ">" opens the names beside the same icons; the menu's "<" leaves the icons
  const more=btn('Open the menu','<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>',()=>{ const f=sb.querySelector('.side-fold'); if(f) f.click(); }); more.className='more'; rail.prepend(more);
  const shut=sb.querySelector('.side-fold'); if(shut&&innerWidth<=700) shut.innerHTML=more.innerHTML.replace('M9 5l7 7-7 7','M15 5l-7 7 7 7');
  const x=btn('Hide the side bar',X,()=>set(false)); x.className='x';
  const pin=document.createElement('button'); pin.type='button'; pin.className='side-pin'; pin.title='Keep the side bar open'; pin.setAttribute('aria-label',pin.title); pin.innerHTML=PIN;
  pin.addEventListener('click',()=>{ set(true); const f=sb.querySelector('.side-fold'); if(f) f.click(); });
  sb.prepend(pin); document.body.append(rail); document.documentElement.classList.toggle('rail',!off());
})();
