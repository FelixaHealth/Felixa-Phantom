/* The Members card, in Settings and on the Workplace page: who can sign in to this organisation. The Felixa master keeps the accounts; this page asks it, through this app's server, and shows the answer.
   Everything is built with text nodes, so nothing a person typed can run as code. */
(function () {
  var root = document.querySelector('[data-members]');
  if (!root) { return; }
  var data = null, note = null, error = '';
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) { e.className = cls; } if (text !== undefined) { e.textContent = text; } return e; }
  function call(method, url, body) {
    return fetch(url, { method: method, headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined, credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) {
        if (r.status === 401) { location.href = '/vault/open?next=' + encodeURIComponent(location.pathname); return new Promise(function () {}); }
        return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, j: j }; });
      });
  }
  function day(ts) { return ts ? new Date(ts * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : ''; }
  function reload() {
    return call('GET', '/settings/members.json').then(function (x) {
      if (!x.ok) { error = (x.j && x.j.error) || 'The members could not be loaded.'; data = null; } else { data = x.j; error = ''; }
      draw();
    }).catch(function () { error = 'The server could not be reached.'; data = null; draw(); });
  }
  function change(action, body, then) {
    error = ''; note = null;
    return call('POST', '/settings/members/' + action, body).then(function (x) {
      if (!x.ok) { error = (x.j && x.j.error) || 'That did not work.'; return reload(); }
      if (then) { then(x.j); }
      return reload();
    }).catch(function () { error = 'The server could not be reached.'; draw(); });
  }
  function link(token) { return location.origin + '/vault/join?token=' + encodeURIComponent(token); }
  function invited(email, a) {              /* what to tell the person who invites: the link, or that the person already had an account */
    if (a.existing || !a.token) { note = { text: email + ' already has an account, so they were added. They sign in with the e-mail and password they have.' }; return; }
    note = { email: email, link: link(a.token), hours: a.hours, passcode: a.passcode };
  }
  function noteBox() {
    var box = el('div', 'mem-note');
    if (!note.link) { box.appendChild(el('p', '', note.text)); return box; }
    box.appendChild(el('p', '', 'Send this link to ' + note.email + '. It works for ' + note.hours + ' hours and once. They choose a password' + (note.passcode ? ' and add Felixa Phantom to their authenticator app.' : '.')));
    var inp = el('input'); inp.readOnly = true; inp.value = note.link; inp.setAttribute('aria-label', 'Invitation link'); inp.addEventListener('focus', function () { inp.select(); });
    box.appendChild(inp);
    var row = el('div', 'row'), copy = el('button', 'btn quiet', 'Copy the link'); copy.type = 'button'; copy.setAttribute('data-act', 'copy');
    copy.addEventListener('click', function () {
      var ok = function () { copy.textContent = 'Copied'; copy.setAttribute('data-act', 'check'); };
      if (navigator.clipboard && navigator.clipboard.writeText) { navigator.clipboard.writeText(note.link).then(ok, function () { inp.select(); }); } else { inp.select(); try { document.execCommand('copy'); ok(); } catch (e) { /* the text is selected */ } }
    });
    var mail = el('a', 'btn quiet', 'Write the e-mail'); mail.setAttribute('data-act', 'mail');
    mail.href = 'mailto:' + encodeURIComponent(note.email).replace(/%40/g, '@') + '?subject=' + encodeURIComponent('Your invitation to Felixa Phantom') + '&body=' + encodeURIComponent('You are invited to Felixa Phantom. Open this link to choose your password:\n\n' + note.link + '\n\nThe link works for ' + note.hours + ' hours.');
    row.appendChild(copy); row.appendChild(mail); box.appendChild(row);
    return box;
  }
  function roleSelect(m) {
    var s = el('select'); s.setAttribute('aria-label', 'Role of ' + m.email);
    ['Admin', 'Collaborator', 'Guest'].forEach(function (r) { if (r === 'Admin' && !data.can_admin && m.role !== 'Admin') { return; } var o = el('option', '', r); o.value = r; if (r === m.role) { o.selected = true; } s.appendChild(o); });
    s.addEventListener('change', function () { change('update', { email: m.email, role: s.value }); });
    return s;
  }
  function row(m) {
    var li = el('li', 'mem-row'), who = el('div', 'mem-who'), name = el('strong', '', m.name);
    if (m.email === data.you) { name.appendChild(el('span', 'mem-you', 'you')); }
    who.appendChild(name); who.appendChild(el('small', '', m.email)); li.appendChild(who);
    var meta = el('div', 'mem-meta'), mine = data.can_manage && (m.role !== 'Admin' || data.can_admin);
    meta.appendChild(mine ? roleSelect(m) : el('span', '', m.role));
    meta.appendChild(el('span', m.status === 'invited' ? 'mem-state wait' : 'mem-state', m.status === 'invited' ? 'Invited' : 'Active'));
    if (m.status === 'invited' && m.expires) { meta.appendChild(el('span', '', 'link works until ' + day(m.expires))); }
    if (m.status !== 'invited' && m.last_active) { meta.appendChild(el('span', '', 'last here ' + day(m.last_active))); }
    li.appendChild(meta);
    if (mine) {
      var act = el('div', 'mem-meta');
      if (m.status === 'invited') {
        var again = el('button', 'btn quiet', 'New link'); again.type = 'button'; again.setAttribute('data-act', 'refresh');
        again.addEventListener('click', function () { change('invite', { email: m.email }, function (a) { invited(m.email, a); }); }); act.appendChild(again);
      }
      var gone = el('button', 'btn quiet', m.status === 'invited' ? 'Cancel the invitation' : 'Remove'); gone.type = 'button'; gone.setAttribute('data-act', m.status === 'invited' ? 'x' : 'minus');
      gone.addEventListener('click', function () { if (window.confirm((m.status === 'invited' ? 'Cancel the invitation of ' : 'Remove ') + m.email + '?')) { change('remove', { email: m.email }); } });
      act.appendChild(gone); li.appendChild(act);
    }
    return li;
  }
  function addForm() {
    var f = el('form', 'mem-add'); f.noValidate = true;
    var n = el('input'); n.placeholder = 'Name'; n.setAttribute('aria-label', 'Name'); n.autocomplete = 'off'; n.maxLength = 80;
    var e = el('input'); e.type = 'email'; e.placeholder = 'E-mail'; e.setAttribute('aria-label', 'E-mail'); e.autocomplete = 'off';
    var r = el('select'); r.setAttribute('aria-label', 'Role');
    ['Collaborator', 'Guest'].concat(data.can_admin ? ['Admin'] : []).forEach(function (v) { var o = el('option', '', v); o.value = v; r.appendChild(o); });
    [n, e].forEach(function (i) { i.className = 'field-input'; i.style.cssText = 'padding:10px 12px;border-radius:10px;border:1px solid var(--line2);background:var(--field);color:var(--ink);font:inherit;width:100%'; });
    var go = el('button', 'btn primary', 'Add this member'); go.type = 'submit'; go.setAttribute('data-act', 'plus');
    var act = el('div', 'actions'); act.appendChild(el('span')); act.appendChild(go);
    f.appendChild(el('h3', '', 'Add a member')); f.appendChild(n); f.appendChild(e); f.appendChild(r); f.appendChild(act);
    f.addEventListener('submit', function (ev) {
      ev.preventDefault();
      var email = e.value.trim();
      change('add', { name: n.value, email: email, role: r.value }, function (a) { invited(email.toLowerCase(), a); });
    });
    return f;
  }
  function draw() {
    root.textContent = '';
    if (error) { root.appendChild(el('p', 'mem-err', error)); }
    if (!data) { return; }
    if (note) { root.appendChild(noteBox()); }
    var list = el('ul', 'mem-list');
    data.members.forEach(function (m) { list.appendChild(row(m)); });
    root.appendChild(list);
    if (data.can_manage) { root.appendChild(addForm()); }
    else { root.appendChild(el('p', 'small-note', 'Only an admin can change this list.')); }
    if (data.can_manage && !data.can_admin) { root.appendChild(el('p', 'small-note', 'An admin has to add or change another admin.')); }
  }
  /* On the Workplace page the card sits in a tab that starts hidden: ask the master only once the tab is opened. */
  var tab = root.closest('.tabpanel');
  if (tab && tab.hidden && window.MutationObserver) {
    var watch = new MutationObserver(function () { if (!tab.hidden) { watch.disconnect(); reload(); } });
    watch.observe(tab, { attributes: true, attributeFilter: ['hidden'] });
  } else { reload(); }
})();
