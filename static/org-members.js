/* The Members card on the Organization page: who can sign in. The Felixa master keeps the accounts; this asks it through this app's server.
   Everything is built with text nodes, so nothing a person typed can run as code. */
(function () {
  var root = document.querySelector('[data-orgmem]');
  if (!root) { return; }
  var list = root.querySelector('[data-om-list]'), inviteBtn = root.querySelector('[data-om-invite]');
  var dlg = document.getElementById('om-dlg'), form = dlg.querySelector('[data-om-form]');
  var roleSel = form.querySelector('[data-om-role]'), noteBox = form.querySelector('[data-om-note]'), errBox = form.querySelector('[data-om-err]');
  var title = dlg.querySelector('#om-dlg-h'), fName = form.querySelector('[data-om-f-name]'), fMail = form.querySelector('[data-om-f-mail]'), goBtn = form.querySelector('[data-om-go]');
  var icons = {}; [].forEach.call(root.querySelectorAll('template[data-om-icons]'), function (t) { [].forEach.call(t.content.querySelectorAll('[data-ic]'), function (i) { icons[i.getAttribute('data-ic')] = i; }); });
  var data = null, mode = null, target = null;
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) { e.className = cls; } if (text !== undefined) { e.textContent = text; } return e; }
  function icon(name) { var s = el('span', 'om-ic'); if (icons[name]) { s.appendChild(icons[name].cloneNode(true)); } return s; }
  function call(method, url, body) {
    return fetch(window.appPath ? window.appPath(url) : url, { method: method, headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined, credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) {
        if (r.status === 401) { location.href = window.appPath ? window.appPath('/vault/open') : '/vault/open'; return new Promise(function () {}); }
        return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, j: j }; });
      });
  }
  function pick(email) { var h = 0, i; for (i = 0; i < email.length; i++) { h = (h * 31 + email.charCodeAt(i)) >>> 0; } return (h % 7) + 1; }
  function badge(role) {
    var kind = role === 'Admin' ? 'admin' : role === 'Collaborator' ? 'mod' : 'member', b = el('span', 'om-role ' + kind);
    b.appendChild(icon(kind === 'admin' ? 'crown' : kind === 'mod' ? 'shield' : 'users')); b.appendChild(el('span', '', role)); return b;
  }
  function row(m) {
    var li = el('li', 'om-row'), img = el('img', 'om-av'); img.src = (window.appPath ? window.appPath('/static/avatar-') : '/static/avatar-') + pick(m.email || m.name || '') + '.svg'; img.alt = ''; img.width = 56; img.height = 56; li.appendChild(img);
    li.appendChild(el('b', 'om-name', m.name || m.email)); li.appendChild(badge(m.role));
    var waiting = m.status === 'invited', st = el('span', 'om-st ' + (waiting ? 'wait' : 'on')); st.setAttribute('role', 'img'); st.setAttribute('aria-label', waiting ? 'Invited, waiting' : 'Active');
    if (waiting) { st.appendChild(icon('clock')); } li.appendChild(st);
    var mine = data.can_manage && (m.role !== 'Admin' || data.can_admin), acts = el('span', 'om-acts');
    if (mine) {
      var ed = el('button', 'om-b edit'); ed.type = 'button'; ed.setAttribute('aria-label', 'Change the role of ' + (m.name || m.email)); ed.appendChild(icon('pencil')); ed.addEventListener('click', function () { open('edit', m); });
      var rm = el('button', 'om-b del'); rm.type = 'button'; rm.setAttribute('aria-label', (waiting ? 'Cancel the invitation of ' : 'Remove ') + (m.name || m.email)); rm.appendChild(icon('trash'));
      rm.addEventListener('click', function () { if (window.confirm((waiting ? 'Cancel the invitation of ' : 'Remove ') + (m.name || m.email) + '?')) { change('remove', { email: m.email }); } });
      acts.appendChild(ed); acts.appendChild(rm);
      var sw = el('div', 'sw-form sw-org'), yes = el('button', 'sw-rm'); yes.type = 'button'; yes.hidden = true; yes.setAttribute('aria-label', rm.getAttribute('aria-label')); yes.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M10 7V4h4v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/></svg>'; yes.appendChild(document.createTextNode('Remove')); yes.addEventListener('click', function () { change('remove', { email: m.email }); }); sw.appendChild(yes); li.appendChild(sw);
    }
    if (mine) {                                                                     // on a phone the row itself opens it, and a swipe removes it
      var go = el('span', 'row-go'); go.setAttribute('aria-hidden', 'true'); go.innerHTML = '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 18 6-6-6-6"/></svg>'; li.appendChild(go);
      li.tabIndex = 0;
      var deeper = function (e) { if (window.matchMedia('(max-width:700px)').matches && !e.target.closest('button,a')) { open('edit', m); } };
      li.addEventListener('click', deeper); li.addEventListener('keydown', function (e) { if (e.key === 'Enter') { deeper(e); } });
    }
    li.appendChild(acts); return li;
  }
  function draw(err) {
    list.textContent = '';
    if (err) { list.appendChild(el('li', 'om-load', err)); inviteBtn.hidden = true; return; }
    inviteBtn.hidden = !data.can_manage;
    data.members.forEach(function (m) { list.appendChild(row(m)); });
  }
  function reload() {
    return call('GET', '/settings/members.json').then(function (x) {
      if (!x.ok) { data = null; draw((x.j && x.j.error) || 'The members could not be loaded.'); } else { data = x.j; draw(); }
    }).catch(function () { data = null; draw('The server could not be reached.'); });
  }
  function change(action, body, then) {
    return call('POST', '/settings/members/' + action, body).then(function (x) {
      if (!x.ok) { fail((x.j && x.j.error) || 'That did not work.'); return reload(); }
      if (then) { then(x.j); }
      return reload();
    }).catch(function () { fail('The server could not be reached.'); });
  }
  function fail(t) { if (dlg.open) { errBox.textContent = t; errBox.hidden = false; } else { window.alert(t); } }
  function roles(current) {
    roleSel.textContent = '';
    ['Collaborator', 'Guest'].concat(data.can_admin || current === 'Admin' ? ['Admin'] : []).forEach(function (r) { var o = el('option', '', r); o.value = r; if (r === current) { o.selected = true; } roleSel.appendChild(o); });
  }
  function open(kind, m) {
    mode = kind; target = m || null; errBox.hidden = true; noteBox.hidden = true; noteBox.textContent = ''; goBtn.hidden = false;
    var add = kind === 'invite'; title.textContent = add ? 'Invite' : 'Change the role'; fName.hidden = fMail.hidden = !add;
    form.elements.name.value = ''; form.elements.email.value = ''; roles(add ? 'Collaborator' : m.role); goBtn.textContent = add ? 'Send the invitation' : 'Save'; goBtn.setAttribute('data-act', add ? 'send' : 'save');
    if (dlg.showModal) { dlg.showModal(); } else { dlg.setAttribute('open', ''); }
  }
  function linkNote(email, a) {
    noteBox.textContent = ''; noteBox.hidden = false;
    if (a.existing || !a.token) { noteBox.appendChild(el('p', '', email + ' already has an account, so they were added.')); return; }
    var url = location.origin + (window.appPath ? window.appPath('/vault/join') : '/vault/join') + '?token=' + encodeURIComponent(a.token);
    noteBox.appendChild(el('p', '', 'Send this link to ' + email + '. It works for ' + a.hours + ' hours and once.'));
    var inp = el('input'); inp.readOnly = true; inp.value = url; inp.setAttribute('aria-label', 'Invitation link'); inp.addEventListener('focus', function () { inp.select(); }); noteBox.appendChild(inp);
    var copy = el('button', 'btn', 'Copy the link'); copy.type = 'button'; copy.setAttribute('data-act', 'copy');
    copy.addEventListener('click', function () { var ok = function () { copy.textContent = 'Copied'; copy.setAttribute('data-act', 'check'); }; if (navigator.clipboard && navigator.clipboard.writeText) { navigator.clipboard.writeText(url).then(ok, function () { inp.select(); }); } else { inp.select(); } });
    noteBox.appendChild(copy);
  }
  form.addEventListener('submit', function (ev) {
    ev.preventDefault(); errBox.hidden = true;
    if (mode === 'invite') {
      var email = form.elements.email.value.trim();
      change('add', { name: form.elements.name.value, email: email, role: roleSel.value }, function (a) { goBtn.hidden = true; linkNote(email.toLowerCase(), a); });
    } else if (target) {
      change('update', { email: target.email, role: roleSel.value }, function () { dlg.close(); });
    }
  });
  dlg.querySelector('[data-om-cancel]').addEventListener('click', function () { dlg.close(); });
  inviteBtn.addEventListener('click', function () { open('invite'); });
  reload();
})();
