/* The device vault: the workspace lives on this device; the server keeps it only while you are using it (see vault.py). */
(function () {
  var DB = 'phantom-vault', STORE = 'kv';
  function idb() {
    return new Promise(function (res, rej) {
      var r = indexedDB.open(DB, 1);
      r.onupgradeneeded = function () { r.result.createObjectStore(STORE); };
      r.onsuccess = function () { res(r.result); };
      r.onerror = function () { rej(r.error); };
    });
  }
  function get(key) {
    return idb().then(function (d) {
      return new Promise(function (res, rej) {
        var q = d.transaction(STORE).objectStore(STORE).get(key);
        q.onsuccess = function () { res(q.result); };
        q.onerror = function () { rej(q.error); };
      });
    });
  }
  function put(key, value) {
    return idb().then(function (d) {
      return new Promise(function (res, rej) {
        var t = d.transaction(STORE, 'readwrite');
        t.objectStore(STORE).put(value, key);
        t.oncomplete = function () { res(); };
        t.onerror = function () { rej(t.error); };
      });
    });
  }
  function safeNext() {
    var n = new URLSearchParams(location.search).get('next') || '/';
    return n.charAt(0) === '/' && n.charAt(1) !== '/' ? n : '/';
  }
  var open = document.querySelector('[data-vault-open]');
  if (open) {
    var msg = document.getElementById('vault-msg'), choose = document.getElementById('vault-choose');
    var show = function (text) { if (text) { msg.textContent = text; } choose.hidden = false; };
    var start = function (blob) {
      msg.textContent = 'Opening your workspace.'; choose.hidden = true;
      fetch('/vault/open', { method: 'POST', body: blob || new Blob([]), credentials: 'same-origin' })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (x) { if (x.ok) { location.href = safeNext(); } else { show((x.j && x.j.error) || 'The workspace could not be opened.'); } })
        .catch(function () { show('The server could not be reached.'); });
    };
    document.getElementById('vault-new').addEventListener('click', function () { start(null); });
    document.getElementById('vault-file').addEventListener('change', function (e) { if (e.target.files[0]) { start(e.target.files[0]); } });
    if (new URLSearchParams(location.search).get('choose')) { show('Choose how to open your workspace.'); return; }
    get('workspace').then(function (b) { if (b) { start(b); } else { show(''); msg.textContent = 'Welcome.'; } })
      .catch(function () { show('This browser cannot keep a workspace. Restore one from a backup file.'); });
    return;
  }
  var etag = null, busy = false;
  function sync() {
    if (busy) { return; }
    busy = true;
    fetch('/vault/export', { credentials: 'same-origin', cache: 'no-store', headers: etag ? { 'If-None-Match': etag } : {} })
      .then(function (r) {
        if (r.status === 304) { return null; }
        if (r.status === 401) { location.href = '/vault/open?next=' + encodeURIComponent(location.pathname + location.search); return null; }
        if (!r.ok) { return null; }
        var tag = r.headers.get('ETag');
        return r.blob().then(function (b) { return put('workspace', b); }).then(function () { etag = tag; });
      })
      .catch(function () {}).then(function () { busy = false; });
  }
  setTimeout(sync, 800);
  setInterval(sync, 15000);
  document.addEventListener('visibilitychange', function () { if (document.visibilityState === 'hidden') { sync(); } });
  window.addEventListener('pagehide', sync);
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-vault-close]');
    if (!b) { return; }
    e.preventDefault();
    sync();
    setTimeout(function () { fetch('/vault/close', { method: 'POST', credentials: 'same-origin' }).then(function () { location.href = '/vault/open?choose=1'; }); }, 600);
  });
})();
