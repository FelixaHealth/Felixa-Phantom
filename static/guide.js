/* First-open guide. It opens once per device on the Home page, after the Welcome screen, and ends by asking for a workplace.
   "Skip" and "Done" both remember that it was seen. Open the Home page with ?guide=1 to see it again. */
(function () {
  'use strict';
  var KEY = 'phantom.guide.seen';
  var forced = /(^|[?&])guide=1(&|$)/.test(location.search);
  var seen = false; try { seen = localStorage.getItem(KEY) === '1'; } catch (e) { /* no storage: ask every time */ }
  if (seen && !forced) { return; }
  /* only the Home page, where the empty-state card offers "Create your first workplace" */
  var start = document.querySelector('a[href$="/new"].btn-gold');
  if (!start && !forced) { return; }
  var newUrl = start ? start.getAttribute('href') : '/new';
  var demoForm = document.querySelector('form[action$="/demo"]');

  var I = {
    eye: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    chat: '<path d="M4 5h16v11H8l-4 4z"/><path d="M8 9h8M8 12h5"/>',
    wave: '<path d="M3 12h3l3-7 4 14 3-7h5"/>',
    flag: '<path d="M5 21V4M5 4h11l-2 4 2 4H5"/>'
  };
  var steps = [
    { ic: 'eye', h: 'Welcome to Phantom', p: 'Phantom reads an environment chat and shows where the conversation changes, who ends up as the target, and what tends to come next.' },
    { ic: 'plus', h: 'Set up an environment', p: 'An environment is the community or team you look after. Name it once, and every chat you add belongs to it.' },
    { ic: 'chat', h: 'Add a conversation', p: 'Paste a chat or upload an export. Phantom reads it on this device and keeps the results here.' },
    { ic: 'wave', h: 'Read the picture', p: 'Phantom marks the moments the tone turns, so you can step in before the conflict hardens.' },
    { ic: 'flag', h: 'Start with your workplace', p: 'Set up your first workplace now, or look around with demo data first.', last: true }
  ];
  var i = 0, box, card;

  function done() { try { localStorage.setItem(KEY, '1'); } catch (e) { /* nothing to remember with */ } if (box) { box.remove(); box = null; } document.removeEventListener('keydown', onKey); }
  function onKey(e) { if (e.key === 'Escape') { done(); } }
  function el(tag, cls, html) { var n = document.createElement(tag); if (cls) { n.className = cls; } if (html != null) { n.innerHTML = html; } return n; }
  function draw() {
    var s = steps[i]; card.textContent = '';
    card.appendChild(el('div', 'pg-ic', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' + I[s.ic] + '</svg>'));
    var h = el('h2'); h.id = 'px-guide-h'; h.textContent = s.h; card.appendChild(h);
    var p = el('p'); p.textContent = s.p; card.appendChild(p);
    var dots = el('div', 'pg-dots'); steps.forEach(function (_, k) { dots.appendChild(el('i', k === i ? 'on' : '')); }); card.appendChild(dots);
    var row = el('div', 'pg-row');
    if (i > 0) { var b = el('button'); b.type = 'button'; b.textContent = 'Back'; b.setAttribute('data-act', 'back'); b.onclick = function () { i--; draw(); }; row.appendChild(b); }
    if (!s.last) {
      var n = el('button', 'pg-go'); n.type = 'button'; n.textContent = 'Next'; n.setAttribute('data-act', 'next'); n.onclick = function () { i++; draw(); }; row.appendChild(n); card.appendChild(row);
      var k = el('button', 'pg-skip'); k.type = 'button'; k.textContent = 'Skip the guide'; k.setAttribute('data-act', 'x'); k.onclick = done; card.appendChild(k); n.focus();
    } else {
      var w = el('button', 'pg-go'); w.type = 'button'; w.textContent = 'Set up my workplace'; w.setAttribute('data-act', 'plus'); w.onclick = function () { done(); location.href = newUrl; }; row.appendChild(w);
      if (demoForm) { var d = el('button'); d.type = 'button'; d.textContent = 'Try the demo'; d.setAttribute('data-act', 'spark'); d.onclick = function () { done(); demoForm.submit(); }; row.appendChild(d); }
      card.appendChild(row);
      var l = el('button', 'pg-skip'); l.type = 'button'; l.textContent = 'Not now'; l.setAttribute('data-act', 'x'); l.onclick = done; card.appendChild(l); w.focus();
    }
  }
  function open() {
    var css = document.createElement('link'); css.rel = 'stylesheet'; css.href = '/static/guide.css'; document.head.appendChild(css);
    box = el('div'); box.id = 'px-guide'; box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-labelledby', 'px-guide-h');
    card = el('div', 'pg-card'); box.appendChild(card); document.body.appendChild(box); document.addEventListener('keydown', onKey); draw();
  }
  /* wait for the Welcome screen and any sign-in window to go before the guide opens */
  var tries = 0;
  (function wait() {
    var blocked = document.documentElement.classList.contains('wl-on') || document.querySelector('dialog[open]');
    if (!blocked) { open(); return; }
    if (++tries < 240) { setTimeout(wait, 500); }
  })();
})();
