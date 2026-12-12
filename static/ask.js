/* Ask Felixa: one question in, one answer out. The conversation lives on this page only; the last few turns go back with each question and nothing is stored. */
(function () {
  var box = document.querySelector('[data-ask]');
  if (!box) { return; }
  var aid = box.getAttribute('data-aid'), log = document.getElementById('ask-log'), form = document.getElementById('ask-form'), input = document.getElementById('ask-input');
  var chips = document.getElementById('ask-chips'), history = [], busy = false;
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) { e.className = cls; } if (text) { e.textContent = text; } return e; }
  function bubble(role, text, pages) {
    var b = el('div', 'ask-msg ask-' + role);
    b.appendChild(el('p', '', text));
    if (pages && pages.length) {
      var row = el('p', 'ask-pages'); row.appendChild(el('span', '', 'See: '));
      pages.forEach(function (p, i) {
        if (typeof p[1] !== 'string' || p[1].charAt(0) !== '/' || p[1].charAt(1) === '/') { return; }     /* only addresses inside this app */
        if (i) { row.appendChild(document.createTextNode(' · ')); }
        var a = el('a', '', p[0]); a.href = p[1]; row.appendChild(a);
      });
      b.appendChild(row);
    }
    log.appendChild(b); b.scrollIntoView({ block: 'nearest' });
    return b;
  }
  function ask(q) {
    q = (q || '').trim();
    if (!q || busy) { return; }
    busy = true; input.value = ''; chips.hidden = true;
    bubble('you', q);
    var wait = bubble('felixa', 'Reading your results…'); wait.classList.add('ask-wait');
    fetch('/analysis/' + encodeURIComponent(aid) + '/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin',
      body: JSON.stringify({ question: q, history: history.slice(-6) }) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (x) {
        wait.remove();
        if (!x.ok) { bubble('felixa', (x.j && x.j.error) || 'That did not work. Try again.'); return; }
        history.push({ role: 'user', text: q }, { role: 'felixa', text: x.j.text });
        bubble('felixa', x.j.text, x.j.pages);
      })
      .catch(function () { wait.remove(); bubble('felixa', 'I could not answer just now. Try again in a moment.'); })
      .then(function () { busy = false; input.focus(); });
  }
  form.addEventListener('submit', function (e) { e.preventDefault(); ask(input.value); });
  chips.addEventListener('click', function (e) { var b = e.target.closest('[data-q]'); if (b) { ask(b.getAttribute('data-q')); } });
  bubble('felixa', 'Hello. I can explain what your results show and what to try next. Pick a question or ask your own.');
})();
