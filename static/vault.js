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
  /* A passkey locks this device's sign-in behind the fingerprint, face or PIN of the device. The passkey stays on the device; nothing about it is sent to a server. */
  var PK = 'phantom.passkey';
  function b64(buf) { var s = ''; new Uint8Array(buf).forEach(function (c) { s += String.fromCharCode(c); }); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
  function unb64(t) { t = t.replace(/-/g, '+').replace(/_/g, '/'); while (t.length % 4) { t += '='; } var s = atob(t), a = new Uint8Array(s.length); for (var i = 0; i < s.length; i++) { a[i] = s.charCodeAt(i); } return a; }
  function rand(n) { var a = new Uint8Array(n); crypto.getRandomValues(a); return a; }
  var passkeyOk = !!(window.PublicKeyCredential && navigator.credentials && navigator.credentials.create);
  function passkeyId() { try { return localStorage.getItem(PK) || ''; } catch (e) { return ''; } }
  function passkeyMake() {
    return navigator.credentials.create({ publicKey: { rp: { name: 'Felixa Phantom' }, user: { id: rand(16), name: 'this-device', displayName: 'This device' }, challenge: rand(32),
      pubKeyCredParams: [{ type: 'public-key', alg: -7 }, { type: 'public-key', alg: -257 }], timeout: 60000, attestation: 'none',
      authenticatorSelection: { residentKey: 'preferred', userVerification: 'required', authenticatorAttachment: 'platform' } } })
      .then(function (c) { try { localStorage.setItem(PK, b64(c.rawId)); } catch (e) { throw e; } });
  }
  function passkeyCheck() {
    var id = passkeyId();
    return navigator.credentials.get({ publicKey: { challenge: rand(32), allowCredentials: [{ type: 'public-key', id: unb64(id) }], userVerification: 'required', timeout: 60000 } });
  }
  var panel = document.querySelector('[data-passkey]');
  if (panel) {
    var drawPk = function () {
      panel.textContent = '';
      var on = !!passkeyId(), p = document.createElement('p');
      p.textContent = !passkeyOk ? 'This browser cannot make a passkey.' : on ? 'Passkey lock is on: this device asks for your fingerprint, face or PIN before it opens your workspace.' : 'Passkey lock is off.';
      panel.appendChild(p);
      if (passkeyOk) {
        var b = document.createElement('button'); b.type = 'button'; b.className = 'btn quiet'; b.textContent = on ? 'Turn passkey lock off' : 'Lock this device with a passkey';
        b.addEventListener('click', function () {
          if (on) { try { localStorage.removeItem(PK); } catch (e) {} drawPk(); return; }
          passkeyMake().then(drawPk).catch(function () { p.textContent = 'The passkey was not made. Nothing changed.'; });
        });
        panel.appendChild(b);
      }
      var f = document.createElement('button'); f.type = 'button'; f.className = 'btn quiet'; f.textContent = 'Sign out of this device';
      f.addEventListener('click', function () {
        if (!window.confirm('Sign out of this device? Your workspace stays on it. You will need your access code to open it again.')) { return; }
        try { localStorage.removeItem('phantom.licence'); localStorage.removeItem(PK); } catch (e) {}
        fetch('/vault/close', { method: 'POST', credentials: 'same-origin' }).then(function () { location.href = '/vault/open'; });
      });
      var q = document.createElement('p'); q.appendChild(f); panel.appendChild(q);
    };
    drawPk();
  }
  var open = document.querySelector('[data-vault-open]');
  if (open) {
    var runOpen = function () {
    var msg = document.getElementById('vault-msg'), choose = document.getElementById('vault-choose');
    var show = function (text) { if (text) { msg.textContent = text; } choose.hidden = false; };
    var licensed = open.hasAttribute('data-licence'), KEY = 'phantom.licence';
    var codeBox = document.getElementById('lic-code'), pausedBox = document.getElementById('lic-paused'), why = document.getElementById('lic-why');
    var token = function () { try { return localStorage.getItem(KEY) || ''; } catch (e) { return ''; } };
    var askCode = function (text) {
      choose.hidden = true; if (pausedBox) { pausedBox.hidden = true; }
      msg.textContent = text || 'Welcome.'; codeBox.hidden = false;
    };
    var showPaused = function (text, blobAvailable) {
      choose.hidden = true; codeBox.hidden = true; pausedBox.hidden = false;
      msg.textContent = 'Access paused'; why.textContent = text || 'Access is paused.';
      document.getElementById('lic-backup').hidden = !blobAvailable;
    };
    var start = function (blob) {
      msg.textContent = 'Opening your workspace.'; choose.hidden = true;
      var headers = {}; if (licensed) { headers['X-Phantom-Licence'] = token(); }
      fetch('/vault/open', { method: 'POST', body: blob || new Blob([]), credentials: 'same-origin', headers: headers })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, status: r.status, j: j }; }); })
        .then(function (x) {
          if (x.ok) { location.href = safeNext(); return; }
          if (licensed && x.status === 401 && x.j && x.j.error === 'code_needed') { try { localStorage.removeItem(KEY); } catch (e) {} askCode('Enter the code the Felixa team sent you.'); return; }
          if (licensed && x.status === 402) { get('workspace').then(function (b) { pendingBlob = b || null; showPaused(x.j.status && x.j.status.message, !!b); }); return; }
          show((x.j && x.j.error) || 'The workspace could not be opened.');
        })
        .catch(function () { show('The server could not be reached.'); });
    };
    var pendingBlob = null;
    var lockBox = document.getElementById('lic-lock'), lostBox = document.getElementById('lic-lost');
    var openWorkspace = function () { get('workspace').then(function (b) { start(b || null); }).catch(function () { start(null); }); };
    var unlock = function () {
      msg.textContent = 'Unlock with your passkey.';
      passkeyCheck().then(openWorkspace).catch(function () { msg.textContent = 'The passkey was not accepted. Try again.'; });
    };
    var askLock = function () { choose.hidden = true; codeBox.hidden = true; lockBox.hidden = false; msg.textContent = 'Welcome back.'; unlock(); };
    if (licensed) {
      document.getElementById('lic-unlock').addEventListener('click', unlock);
      document.getElementById('lic-forget').addEventListener('click', function () { try { localStorage.removeItem(KEY); localStorage.removeItem(PK); } catch (e) {} lockBox.hidden = true; askCode('Enter your code.'); });
      document.getElementById('lic-lost-open').addEventListener('click', function () { codeBox.hidden = true; lostBox.hidden = false; msg.textContent = 'Lost your code?'; });
      document.getElementById('lic-lost-back').addEventListener('click', function () { lostBox.hidden = true; askCode(''); });
      document.getElementById('lic-lost-go').addEventListener('click', function () {
        var mail = document.getElementById('lic-mail').value.trim(), master = (open.getAttribute('data-master') || '').replace(/\/+$/, '');
        if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(mail)) { msg.textContent = 'Enter a valid e-mail address.'; return; }
        msg.textContent = 'Sending.';
        fetch(master + '/api/license/reissue', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: mail, product: 'phantom' }) })
          .then(function (r) { msg.textContent = r.status === 429 ? 'Too many tries. Try again in an hour.' : r.ok ? 'If that address is on file, a new code is on its way. It can take a few minutes.' : 'Enter a valid e-mail address.'; })
          .catch(function () { msg.textContent = 'The Felixa team cannot be reached. Try again soon.'; });
      });
    }
    if (licensed) {
      /* what follows a device token, whether a code or an e-mail sign-in (member.js) gave it: keep it, offer the passkey lock once, open the workspace */
      var signedIn = function (tok) {
        try { localStorage.setItem(KEY, tok); } catch (e) { msg.textContent = 'This browser cannot keep your sign-in.'; return; }
        var proceed = function () { get('workspace').then(function (b) { start(b || null); }).catch(function () { start(null); }); };
        var pkBox = document.getElementById('lic-pk');
        if (passkeyOk && !passkeyId() && pkBox) {            /* offer the passkey lock once, right after the code is accepted */
          codeBox.hidden = true; pkBox.hidden = false; msg.textContent = 'Signed in.';
          document.getElementById('lic-pk-no').onclick = function () { pkBox.hidden = true; proceed(); };
          document.getElementById('lic-pk-yes').onclick = function () {
            passkeyMake().then(function () { pkBox.hidden = true; proceed(); })
              .catch(function () { msg.textContent = 'The passkey was not made. You can set it up later in Settings.'; setTimeout(function () { pkBox.hidden = true; proceed(); }, 1800); });
          };
          return;
        }
        proceed();
      };
      document.addEventListener('phantom-signed-in', function (e) { signedIn(e.detail); });
      document.getElementById('lic-go').addEventListener('click', function () {
        var code = document.getElementById('lic-input').value;
        fetch('/vault/activate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: code }), credentials: 'same-origin' })
          .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
          .then(function (x) {
            if (!x.ok) { msg.textContent = (x.j && x.j.error) || 'The code could not be used.'; return; }
            signedIn(x.j.token);
          })
          .catch(function () { msg.textContent = 'The Felixa team cannot be reached. Try again soon.'; });
      });
      document.getElementById('lic-again').addEventListener('click', function () { try { localStorage.removeItem(KEY); } catch (e) {} askCode('Enter a new code.'); });
    }
    document.getElementById('vault-new').addEventListener('click', function () { start(null); });
    document.getElementById('vault-file').addEventListener('change', function (e) { if (e.target.files[0]) { start(e.target.files[0]); } });
    if (new URLSearchParams(location.search).get('choose')) { show('Choose how to open your workspace.'); return; }
    if (licensed && new URLSearchParams(location.search).get('paused')) { showPaused('', true); return; }
    if (licensed && !token()) { askCode(''); return; }
    if (licensed && token() && passkeyId() && passkeyOk) { askLock(); return; }
    get('workspace').then(function (b) { if (b) { start(b); } else { show(''); msg.textContent = 'Welcome.'; } })
      .catch(function () { show('This browser cannot keep a workspace. Restore one from a backup file.'); });
    };
    /* the Welcome screen comes first; Start (or Enter) begins the sign-in, so nobody is sent on before they have seen it */
    if (document.documentElement.classList.contains('wl-on')) { document.addEventListener('phantom-welcome-start', runOpen, { once: true }); } else { runOpen(); }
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
