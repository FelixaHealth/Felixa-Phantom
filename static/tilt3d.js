/* True 3D charts: a stage that turns when dragged, nudged with the buttons or the arrow keys. Bars are CSS cuboids, so text stays real text. */
(function () {
  'use strict';
  var still = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function setup(el) {
    var flat = el.hasAttribute('data-flat');
    var rx = flat ? 16 : 40, ry = flat ? -22 : -14, home = { x: rx, y: ry };
    var fit = el.querySelector('.t3d-fit'), view = el.querySelector('.t3d-view'), world = el.querySelector('.t3d-world');
    var w = parseFloat(el.getAttribute('data-w')) || 0;
    function paint() {
      el.style.setProperty('--rx', rx + 'deg');
      el.style.setProperty('--ry', ry + 'deg');
    }
    function size() {
      if (!fit || !w) return;
      var room = el.clientWidth - 40, k = clamp(room / (w + 120), 0.35, 1.25);
      fit.style.setProperty('--k', k.toFixed(3));
    }
    function nudge(dx, dy) { ry = clamp(ry + dx, -80, 80); rx = clamp(rx + dy, 0, 80); paint(); }
    paint(); size();
    if (window.ResizeObserver) new ResizeObserver(size).observe(el); else addEventListener('resize', size);
    var drag = null;
    view.addEventListener('pointerdown', function (e) {
      drag = { x: e.clientX, y: e.clientY, touch: e.pointerType === 'touch' };
      if (!drag.touch) view.setPointerCapture(e.pointerId);
      el.classList.add('held');
    });
    view.addEventListener('pointermove', function (e) {
      if (!drag) return;
      var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      drag.x = e.clientX; drag.y = e.clientY;
      nudge(dx * 0.45, drag.touch ? 0 : -dy * 0.35);
    });
    function up() { drag = null; el.classList.remove('held'); }
    view.addEventListener('pointerup', up); view.addEventListener('pointercancel', up);
    el.addEventListener('keydown', function (e) {
      var m = { ArrowLeft: [-8, 0], ArrowRight: [8, 0], ArrowUp: [0, 6], ArrowDown: [0, -6] }[e.key];
      if (m) { e.preventDefault(); nudge(m[0], m[1]); }
      if (e.key === 'Home') { rx = home.x; ry = home.y; paint(); }
    });
    el.addEventListener('click', function (e) {
      var b = e.target.closest && e.target.closest('[data-tilt]');
      if (!b) return;
      var d = b.getAttribute('data-tilt');
      if (d === 'reset') { rx = home.x; ry = home.y; paint(); return; }
      nudge(d === 'left' ? -12 : d === 'right' ? 12 : 0, d === 'up' ? 8 : d === 'down' ? -8 : 0);
    });
    if (!still && !flat) {
      el.classList.add('t3d-in');
    }
  }
  function boot() { document.querySelectorAll('[data-t3d]').forEach(setup); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
