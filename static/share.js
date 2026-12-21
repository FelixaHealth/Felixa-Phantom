/* Sharing chats for training, the same way as Felixa Hermit: opt-in, from this device straight to the Felixa master. The Phantom server only hands over the chat text when you tap Share and keeps no copy.
   The master address is in <meta name="phantom-master">; this script is only loaded when the organisation's setup allows sharing. */
(function () {
  var meta = document.querySelector('meta[name="phantom-master"]');
  var M = (meta && meta.content || '').replace(/\/+$/, '');
  if (!M) { return; }
  var KEY = 'phantom.contrib';
  function load() { try { return JSON.parse(localStorage.getItem(KEY) || 'null') || {}; } catch (e) { return {}; } }
  function agreed(st) { return st.answer === 'yes' && !!st.token; }
  function save(v) { try { localStorage.setItem(KEY, JSON.stringify(v)); } catch (e) {} }
  function api(method, path, body, token) {
    var h = {};
    if (body) { h['Content-Type'] = 'application/json'; }
    if (token) { h['Authorization'] = 'Bearer ' + token; }
    return fetch(M + path, { method: method, headers: h, body: body ? JSON.stringify(body) : undefined })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, json: j }; }); });
  }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) { e.className = cls; } if (text) { e.textContent = text; } return e; }
  function button(text, cls, act, fn) { var b = el('button', cls || 'btn quiet', text); b.type = 'button'; b.setAttribute('data-act', act); b.addEventListener('click', fn); return b; }
  function clear(n) { while (n.firstChild) { n.removeChild(n.firstChild); } }

  /* The terms come from the master as plain text: a line wrapped in ** is a title, a line that starts with "- " is a bullet, and a blank line ends a paragraph.
     A line that starts with # (the older form) is a title too. Built with text nodes only, so nothing in the terms can run as markup. */
  function terms(box, text) {
    var list = null, para = null;
    String(text || '').split(/\r?\n/).forEach(function (raw) {
      var line = raw.replace(/\s+$/, ''), m;
      if (!line.trim()) { list = null; para = null; return; }
      if ((m = line.match(/^\s*\*\*(.+?)\*\*\s*$/)) || (m = line.match(/^\s*#{1,6}\s+(.+)$/))) {
        list = null; para = null; var h = el('p', 'share-h'); h.appendChild(el('strong', '', m[1])); box.appendChild(h); return;
      }
      if ((m = line.match(/^\s*[-*]\s+(.+)$/))) { if (!list) { list = el('ul', 'share-list'); box.appendChild(list); } list.appendChild(el('li', '', m[1])); para = null; return; }
      list = null;
      if (!para) { para = el('p', 'share-p'); box.appendChild(para); } else { para.appendChild(document.createTextNode(' ')); }
      para.appendChild(document.createTextNode(line.trim()));
    });
  }

  /* the first-run question */
  function ask(done) {
    api('GET', '/api/contribute/terms?product=phantom').then(function (t) {
      if (t.status !== 200 || !t.json.text) { return; }
      var d = el('dialog', 'share-dialog'), box = el('div', 'share-box');
      box.appendChild(el('h2', '', 'Help improve Felixa?'));
      var tx = el('div', 'share-terms'); terms(tx, t.json.text); box.appendChild(tx);
      var msg = el('p', 'share-msg'); box.appendChild(msg);
      var row = el('div', 'share-row');
      row.appendChild(button('Yes, I agree', 'btn-gold', 'check', function () {
        msg.textContent = 'Saving your answer.';
        api('POST', '/api/contribute/register', { consent: true, terms_version: t.json.version, terms_hash: t.json.hash, product: 'phantom' }).then(function (r) {
          if (r.status === 201 || r.status === 200) { save({ answer: 'yes', install_id: r.json.install_id, token: r.json.token }); d.close(); d.remove(); done(); }
          else { msg.textContent = 'The Felixa team could not be reached. Try again.'; }
        }).catch(function () { msg.textContent = 'The Felixa team could not be reached. Try again.'; });
      }));
      row.appendChild(button('No thanks', 'btn quiet', 'x', function () { save({ answer: 'no' }); d.close(); d.remove(); done(); }));
      box.appendChild(row); d.appendChild(box); document.body.appendChild(d);
      if (d.showModal) { d.showModal(); } else { d.setAttribute('open', ''); }
    }).catch(function () {});
  }

  /* the card after an analysis */
  function card(host) {
    var st = load(); if (!agreed(st)) { return; }
    var aid = host.getAttribute('data-aid');
    clear(host); host.hidden = false;
    host.appendChild(el('h2', '', 'Share this chat to improve Felixa'));
    host.appendChild(el('p', '', 'Names are replaced with P1, P2 and so on, and contact details are masked, before anyone reads it. It goes to the Felixa team and is not kept on this server.'));
    var lab = el('label', 'share-rights'), cb = document.createElement('input'); cb.type = 'checkbox';
    lab.appendChild(cb); lab.appendChild(document.createTextNode(' I have the right to share this chat')); host.appendChild(lab);
    var out = el('p', 'share-msg'); out.setAttribute('role', 'status');
    var go = button('Share this chat', 'btn-gold', 'send', function () {
      if (!cb.checked) { out.textContent = 'Tick the box first.'; return; }
      go.disabled = true; out.textContent = 'Sending.';
      fetch('/analysis/' + encodeURIComponent(aid) + '/share.json', { credentials: 'same-origin', cache: 'no-store' })
        .then(function (r) { return r.ok ? r.json() : Promise.reject(); })
        .then(function (c) { return api('POST', '/api/contribute/chat', { messages: c.messages, rights: true }, st.token); })
        .then(function (r) {
          if (r.status === 202) { out.textContent = 'Shared. It is queued. Thank you.'; }
          else if (r.status === 200 && r.json.duplicate) { out.textContent = 'This chat was already shared.'; }
          else if (r.status === 401) { save({ answer: 'no' }); out.textContent = 'Your sharing was switched off. Open Settings to change it.'; }
          else if (r.status === 429) { out.textContent = 'You reached today’s limit. Try again tomorrow.'; go.disabled = false; }
          else { out.textContent = (r.json && r.json.error) || 'The chat could not be shared.'; go.disabled = false; }
        })
        .catch(function () { out.textContent = 'The Felixa team could not be reached. Nothing was kept. Try again.'; go.disabled = false; });
    });
    host.appendChild(go); host.appendChild(out);
  }

  /* settings */
  function settings(host) {
    function draw() {
      var st = load(); clear(host);
      var line = function (k, v) { var p = el('p', 'share-line'); p.appendChild(el('span', '', k + ': ')); p.appendChild(el('strong', '', v)); host.appendChild(p); };
      line('Status', agreed(st) ? 'Agreed' : 'Not agreed');
      if (agreed(st)) {
        line('Install', st.install_id || '');
        var shared = el('strong', '', '…'); var p = el('p', 'share-line'); p.appendChild(el('span', '', 'Chats shared: ')); p.appendChild(shared); host.appendChild(p);
        api('GET', '/api/contribute/status', null, st.token).then(function (r) { if (r.status === 200) { shared.textContent = String(r.json.shared_chats); } else if (r.status === 401) { save({ answer: 'no' }); draw(); } }).catch(function () { shared.textContent = '?'; });
      }
      var row = el('p', 'share-row');
      row.appendChild(button(agreed(st) ? 'Change my answer' : 'Agree to share', 'btn quiet', agreed(st) ? 'pencil' : 'check', function () { ask(draw); }));
      if (agreed(st)) {
        row.appendChild(button('Stop sharing and delete what I shared', 'btn quiet', 'minus', function () {
          if (!window.confirm('Stop sharing and delete the chats you shared? Models that were already trained cannot be un-trained.')) { return; }
          api('POST', '/api/contribute/revoke', {}, st.token).then(function () { save({ answer: 'no' }); draw(); }).catch(function () { window.alert('The Felixa team could not be reached. Try again.'); });
        }));
      }
      host.appendChild(row);
      host.appendChild(el('p', 'small-note', 'Deleting removes your shared chats from the queue. Models that were already trained cannot be un-trained.'));
    }
    draw();
  }

  function init() {
    var cards = document.querySelectorAll('[data-share-card]'), sets = document.querySelectorAll('[data-share-settings]');
    var render = function () { Array.prototype.forEach.call(cards, card); Array.prototype.forEach.call(sets, settings); };
    var st = load();
    if (st.answer) { render(); return; }
    var waitWelcome = function () {                        /* the first-run welcome screen goes first; the question comes after it */
      var seen = false; try { seen = !!sessionStorage.getItem('phantom-welcomed'); } catch (e) { seen = true; }
      if (document.getElementById('welcome') && !seen) { setTimeout(waitWelcome, 400); } else { ask(render); }
    };
    waitWelcome();
  }
  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', init); } else { init(); }
})();
