/* Welcome screen: shown once per visit (per browser tab). It has its own script, so it can never lock anyone out of the app.
   The head script (theme.js) puts the class wl-on on the page before the first paint; Start (or Enter) takes it off.
   The animation itself is in welcome-parallel.js; this file only starts and ends the screen. */
(function () {
  var w = document.getElementById('welcome'), go = document.getElementById('wl-start');
  if (!w || !go) return;
  var root = document.documentElement, done = false;
  function start() {
    if (done) return; done = true;
    try { sessionStorage.setItem('phantom-welcomed', '1'); } catch (e) { /* private mode */ }
    w.classList.add('wl-out'); root.classList.remove('wl-on');
    try { if (window.__wlStop) window.__wlStop(); } catch (e) { /* no animation */ }
    try { document.dispatchEvent(new Event('phantom-welcome-start')); } catch (e) { /* old browser */ }
    setTimeout(function () { if (done) w.classList.remove('wl-out'); }, 460);
  }
  go.addEventListener('click', start);
  w.addEventListener('keydown', function (e) { if (e.key === 'Tab') { e.preventDefault(); if (!go.hidden) go.focus(); } });
  /* the button in Settings shows the Welcome screen again without reloading the page */
  window.__showWelcome = function (viaKey) {
    if (root.classList.contains('wl-on')) return;
    var side = document.getElementById('side'); if (side) document.body.classList.remove('menu-open');
    root.classList.add('wl-on'); done = false;
    try { if (window.__wlPlay) window.__wlPlay(); } catch (e) { /* no animation */ }
    if (viaKey) { try { go.focus(); } catch (e) { /* not focusable */ } }
  };
  document.addEventListener('click', function (e) {
    var t = e.target && e.target.closest && e.target.closest('[data-show-welcome]');
    if (t) { e.preventDefault(); window.__showWelcome(); }
  });
  document.addEventListener('keydown', function (e) {
    if ((e.key === 'Enter' || e.key === ' ') && root.classList.contains('wl-on') && !w.classList.contains('wl-out')) { e.preventDefault(); start(); }
  });
})();
