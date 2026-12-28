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
    var n = new URLSearchParams(location.search).get('next') || String.fromCharCode(47);
    n = n.charCodeAt(0) === 47 && n.charCodeAt(1) !== 47 ? n : String.fromCharCode(47);
    return window.appPath ? window.appPath(n) : n;      /* behind the website the way back into the app keeps its /phantom/app base */
  }
  /* A passkey locks this device's sign-in behind the fingerprint, face or PIN of the device. The passkey stays on the device; nothing about it is sent to a server. */
  var PK = 'phantom.passkey';
  function b64(buf) { var s = ''; new Uint8Array(buf).forEach(function (c) { s += String.fromCharCode(c); }); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
  function unb64(t) { t = t.replace(/-/g, '+').replace(/_/g, '/'); while (t.length % 4) { t += '='; } var s = atob(t), a = new Uint8Array(s.length); for (var i = 0; i < s.length; i++) { a[i] = s.charCodeAt(i); } return a; }
  function rand(n) { var a = new Uint8Array(n); crypto.getRandomValues(a); return a; }
  var passkeyOk = !!(window.PublicKeyCredential && navigator.credentials && navigator.credentials.create);
  /* Whether this device has a fingerprint, face or PIN lock that a passkey can use. Without one, making a passkey can only fail, so nothing offers it. A browser that cannot say is trusted. */
  var platformKey = !passkeyOk ? Promise.resolve(false)
    : (PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable ? PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable().catch(function () { return true; }) : Promise.resolve(true));
  /* What went wrong, in plain words. A browser says NotAllowedError both for a prompt that was closed and for one that timed out; the others are named. */
  function passkeyWhy(err, making) {
    var n = err && err.name;
    try { console.warn('Phantom passkey: ' + (n || 'error') + (err && err.message ? ' - ' + err.message : '')); } catch (e) { /* no console */ }
    if (n === 'NotAllowedError') { return making ? 'The passkey prompt was closed or timed out.' : 'The passkey prompt was closed or timed out. Tap Use passkey to try again, or sign in with your e-mail, or use a code instead.'; }
    if (n === 'InvalidStateError') { return 'A passkey prompt is already open. Finish it or close it first.'; }
    if (n === 'SecurityError') { return 'A passkey cannot be used at this address.'; }
    if (n === 'NotSupportedError') { return 'This device cannot make a passkey.'; }
    return 'The passkey did not work' + (n ? ' (' + n + ').' : '.');
  }
  function passkeyId() { try { return localStorage.getItem(PK) || ''; } catch (e) { return ''; } }
  function passkeyMake() {
    /* the name is what the browser's own passkey window shows for it, so it names the product */
    return navigator.credentials.create({ publicKey: { rp: { name: 'Felixa Phantom' }, user: { id: rand(16), name: 'Felixa Phantom', displayName: 'Felixa Phantom' }, challenge: rand(32),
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
      var slot = document.createElement('p'); panel.appendChild(slot);               /* the lock button, put here once the device is known to hold a passkey */
      var f = document.createElement('button'); f.type = 'button'; f.className = 'btn quiet'; f.textContent = 'Sign out of this device'; f.setAttribute('data-act', 'logout');
      f.addEventListener('click', function () {
        if (!window.confirm('Sign out of this device? Your workspace stays on it. You will need your access code to open it again.')) { return; }
        try { localStorage.removeItem('phantom.licence'); localStorage.removeItem(PK); } catch (e) {}
        fetch('/vault/close', { method: 'POST', credentials: 'same-origin' }).then(function () { location.href = '/vault/open'; });
      });
      var q = document.createElement('p'); q.appendChild(f); panel.appendChild(q);
      if (passkeyOk) {
        platformKey.then(function (can) {
          if (!can && !on) { p.textContent = 'This device has no fingerprint, face or PIN lock that a passkey can use.'; return; }
          var b = document.createElement('button'); b.type = 'button'; b.className = 'btn quiet'; b.textContent = on ? 'Turn passkey lock off' : 'Lock this device with a passkey'; b.setAttribute('data-act', on ? 'unlock' : 'lock');
          b.addEventListener('click', function () {
            if (on) { try { localStorage.removeItem(PK); } catch (e) {} drawPk(); return; }
            b.disabled = true;
            passkeyMake().then(drawPk).catch(function (e) { b.disabled = false; p.textContent = passkeyWhy(e, true) + ' Nothing changed.'; });
          });
          slot.appendChild(b);
        });
      }
    };
    drawPk();
  }
  var open = document.querySelector('[data-vault-open]');
  if (!open) {                      /* an app page opened without the sign-in of this launch (an old session cookie is still there): ask first */
    try { if (localStorage.getItem('phantom.licence') && sessionStorage.getItem('phantom-unlocked') !== '1') { location.replace('/vault/open?next=' + encodeURIComponent(location.pathname + location.search)); } } catch (e) { /* no storage: nothing to ask */ }
  }
  if (open) {
    var runOpen = function () {
    var msg = document.getElementById('vault-msg'), choose = document.getElementById('vault-choose');
    var show = function (text) { if (text) { msg.textContent = text; } choose.hidden = false; };
    var licensed = open.hasAttribute('data-licence'), KEY = 'phantom.licence';
    var codeBox = document.getElementById('lic-code'), pausedBox = document.getElementById('lic-paused'), why = document.getElementById('lic-why');
    var token = function () { try { return localStorage.getItem(KEY) || ''; } catch (e) { return ''; } };
    var setupBox = document.getElementById('lic-setup'), trialBox = document.getElementById('lic-trial'), loginBox = document.getElementById('lic-login');
    var SCREENS = ['lic-setup', 'lic-trial', 'lic-code', 'lic-member', 'lic-passcode', 'lic-forgot', 'lic-ask', 'lic-wait', 'lic-lost', 'lic-login', 'lic-pk', 'lic-paused', 'lic-terms'];
    var hideScreens = function () {
      choose.hidden = true; SCREENS.forEach(function (id) { var e = document.getElementById(id); if (e) { e.hidden = true; } });
      if (typeof poll !== 'undefined' && poll) { clearInterval(poll); poll = null; }
    };
    var codeFrom = 'setup', trialCtx = null;          /* where the code screen's Back goes; the trial the code belongs to, when it came from Start free trial */
    var askSetup = function () { if (new URLSearchParams(location.search).get('start') === '1' && setupBox) { hideScreens(); msg.textContent = ''; setupBox.hidden = false; } else { showSignIn(); } };
    document.addEventListener('phantom-setup', function () { askSetup(); });
    var askCode = function (text) {
      hideScreens();
      var cp = document.getElementById('lic-code-p'); if (cp) { cp.textContent = 'Write the code your administrator gave you.'; }
      msg.textContent = text || ''; codeBox.hidden = false;
    };
    var showPaused = function (text, blobAvailable) {
      choose.hidden = true; codeBox.hidden = true; pausedBox.hidden = false;
      msg.textContent = 'Access paused'; why.textContent = text || 'Access is paused.';
      document.getElementById('lic-backup').hidden = !blobAvailable;
    };
    /* The Felixa agreement, accepted once before the workspace opens. The words come from the master exactly as written. */
    var showTerms = function (t, blob) {
      hideScreens(); msg.textContent = '';
      var box = document.getElementById('lic-terms'), mail = document.getElementById('tm-mail'), go = document.getElementById('tm-go');
      var list = document.getElementById('tm-boxes'), notes = document.getElementById('tm-notes');
      var ticks = function () { return Array.prototype.slice.call(list.querySelectorAll('input:not([data-optional])')); };
      /* the optional answer about training is kept where static/share.js looks for it; one "yes" given before is never undone here */
      var kept = function () { try { return JSON.parse(localStorage.getItem('phantom.contrib') || 'null') || {}; } catch (e) { return {}; } };
      var sharing = function () { var s = kept(); return s.answer === 'yes' && !!s.token; };
      var keep = function (a) {
        if (!a && sharing()) { return; }
        try { localStorage.setItem('phantom.contrib', JSON.stringify(a ? { answer: 'yes', install_id: a.install_id, token: a.token } : { answer: 'no' })); } catch (e) { /* no storage */ }
      };
      var ready = function () { go.disabled = !(ticks().every(function (c) { return c.checked; }) && (mail.hidden || /\S@\S+\.\S/.test(mail.value))); };
      document.getElementById('tm-intro').textContent = t.intro; list.textContent = ''; notes.textContent = '';
      var addBox = function (b, name) {
        var row = document.createElement('label'), c = document.createElement('input'), s = document.createElement('span'), a = document.createElement('a');
        row.className = 'tm-box'; c.type = 'checkbox'; c.name = name; c.onchange = ready;
        s.textContent = b.text; a.href = b.url; a.target = '_blank'; a.rel = 'noopener'; a.textContent = 'Read';
        s.appendChild(a); row.appendChild(c); row.appendChild(s); list.appendChild(row);
        return c;
      };
      t.boxes.forEach(function (b) { addBox(b, b.key); });
      var opt = null;
      if (t.training) { opt = addBox(t.training, 'training'); opt.setAttribute('data-optional', ''); }
      t.notes.forEach(function (n) { var p = document.createElement('p'); p.textContent = n; notes.appendChild(p); });
      mail.hidden = !!t.email; mail.oninput = ready; ready(); box.hidden = false;
      document.getElementById('tm-back').onclick = function () { box.hidden = true; showSignIn(); };
      go.onclick = function () {
        var boxes = {}; ticks().forEach(function (c) { boxes[c.name] = c.checked; });
        var share = opt && opt.checked ? t.training.hash : '';
        go.disabled = true; msg.textContent = '';
        fetch('/vault/terms', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-Phantom-Licence': token() }, body: JSON.stringify({ sharing: sharing(), boxes: boxes, email: mail.value.trim(), training: share }) })
          .then(function (r) { return r.json().then(function (j) { if (!r.ok) { throw new Error(j.error || 'Something went wrong. Try again.'); } if (opt) { keep(j.training); } }); })
          .then(function () { box.hidden = true; start(blob); })
          .catch(function (e) { msg.textContent = e.message; ready(); });
      };
    };
    var tries = 0;
    var start = function (blob) {
      msg.textContent = 'Opening your workspace.'; choose.hidden = true;
      var headers = {}; if (licensed) { headers['X-Phantom-Licence'] = token(); }
      fetch('/vault/open', { method: 'POST', body: blob || new Blob([]), credentials: 'same-origin', headers: headers })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, status: r.status, j: j }; }); })
        .then(function (x) {
          if (x.ok) { location.href = safeNext(); return; }
          if (licensed && x.status === 401 && x.j && x.j.error === 'code_needed') { try { localStorage.removeItem(KEY); } catch (e) {} askCode('Enter the code the Felixa team sent you.'); return; }
          if (licensed && x.status === 409 && x.j && x.j.error === 'terms_needed') { showTerms(x.j.terms, blob); return; }
          if (licensed && x.status === 402) { get('workspace').then(function (b) { pendingBlob = b || null; showPaused(x.j.status && x.j.status.message, !!b); }); return; }
          if (licensed && x.status === 503 && tries < 6) { tries += 1; msg.textContent = ((x.j && x.j.error) || 'The Felixa team cannot be reached.') + ' Trying again.'; setTimeout(function () { start(blob); }, 5000); return; }          /* the saved activation stays */
          show((x.j && x.j.error) || 'The workspace could not be opened.');
        })
        .catch(function () { show('The server could not be reached.'); });
    };
    var pendingBlob = null;
    var lostBox = document.getElementById('lic-lost');
    var openWorkspace = function () { get('workspace').then(function (b) { start(b || null); }).catch(function () { start(null); }); };
    /* The passkey window opens when its button is pressed, which every browser accepts (Safari refuses a prompt nobody asked for). */
    var unlocking = false;
    var flagOk = function () { try { sessionStorage.setItem('phantom-unlocked', '1'); } catch (e) { /* no session storage */ } };
    var isOk = function () { try { return sessionStorage.getItem('phantom-unlocked') === '1'; } catch (e) { return false; } };
    /* the one sign-in page: e-mail and password, a code, or the device passkey. Shown at every launch of a set-up device and from Sign in on a new one. */
    var showSignIn = function () {
      hideScreens(); msg.textContent = ''; codeBox.hidden = false;
      var openMail = function () { var mo = document.getElementById('mem-open'); if (mo) { mo.click(); } };
      if (document.readyState === 'complete') { openMail(); } else { window.addEventListener('load', openMail, { once: true }); }          /* member.js is a separate file that loads after this one */
    };
    var gate = showSignIn;
    var unlock = function () {
      if (unlocking) { return; }                          /* a prompt is open already; a second one would only be refused */
      if (!(token() && passkeyId() && passkeyOk)) { msg.textContent = 'No passkey is saved on this device yet. Sign in with your email and password first, then choose to add one.'; return; }
      unlocking = true;
      var key = document.getElementById('mem-pk'); if (key) { key.disabled = true; }
      msg.textContent = 'Use your fingerprint, face or PIN.';
      passkeyCheck().then(function () { flagOk(); hideScreens(); openWorkspace(); }).catch(function (e) {
        unlocking = false; if (key) { key.disabled = false; }
        msg.textContent = passkeyWhy(e, false);
      });
    };
    if (licensed) {
      document.getElementById('mem-pk').addEventListener('click', unlock);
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
        flagOk();
        try { localStorage.setItem(KEY, tok); } catch (e) { msg.textContent = 'This browser cannot keep your sign-in.'; return; }
        var proceed = function () { get('workspace').then(function (b) { start(b || null); }).catch(function () { start(null); }); };
        var pkBox = document.getElementById('lic-pk');
        if (!(passkeyOk && !passkeyId() && pkBox)) { proceed(); return; }
        platformKey.then(function (can) {
          if (!can) { proceed(); return; }                   /* nothing on this device could hold the passkey */
          codeBox.hidden = true; pkBox.hidden = false; msg.textContent = '';           /* offer the passkey lock once, right after the sign-in */
          var yes = document.getElementById('lic-pk-yes'), no = document.getElementById('lic-pk-no'), pkMsg = document.getElementById('lic-pk-msg');
          no.onclick = function () { pkBox.hidden = true; proceed(); };
          yes.onclick = function () {
            yes.disabled = true; no.disabled = true; pkMsg.textContent = 'Use your fingerprint, face or PIN.';
            passkeyMake().then(function () { pkBox.hidden = true; proceed(); })
              .catch(function (e) { yes.disabled = false; no.disabled = false; pkMsg.textContent = passkeyWhy(e, true) + ' Try again, or tap Not now. Settings has it later.'; });
          };
          try { yes.focus(); } catch (e) { /* not focusable */ }
        });
      };
      document.addEventListener('phantom-signed-in', function (e) { signedIn(e.detail); });
      document.getElementById('lic-go').addEventListener('click', function () {
        var code = document.getElementById('lic-input').value;
        fetch('/vault/activate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: code }), credentials: 'same-origin' })
          .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
          .then(function (x) {
            if (!x.ok) { msg.textContent = (x.j && x.j.error) || 'The code could not be used.'; return; }
            if (trialCtx) { try { localStorage.setItem(KEY, x.j.token); } catch (e) { msg.textContent = 'This browser cannot keep your sign-in.'; return; } flagOk(); showLogin(x.j.token); return; }          /* a new trial: choose the login first */
            signedIn(x.j.token);
          })
          .catch(function () { msg.textContent = 'The Felixa team cannot be reached. Try again soon.'; });
      });
      /* The first screen: Start free trial or Sign in. The trial needs no approval: the master makes the organisation, sends the code at once (or shows it when it cannot send mail),
         and follows the trial's end. The code opens the app; then the new person chooses a password for next time. When trials are switched off, Start becomes a request. */
      var trialMode = true;
      var region = function () { try { return /^America\//.test(Intl.DateTimeFormat().resolvedOptions().timeZone || '') ? 'US' : 'EU'; } catch (e) { return 'EU'; } };
      var trialDays = 0;
      var postJson = function (url, body) { return fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), credentials: 'same-origin' }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j || {} }; }); }); };
      var showTrial = function () {
        if (!trialMode) { askAccess(); return; } hideScreens(); msg.textContent = '';
        if (!window.FelixaForm) { askSetup(); msg.textContent = 'The form did not load. Reload the page and try again.'; return; }
        window.FelixaForm.open({ mode: 'trial', logo: '/logo-anim.webp?v=2', lead: trialDays ? 'Your ' + trialDays + '-day trial starts now.' : 'Your trial starts now.',
          onBack: function () { askSetup(); },
          onSubmit: function (d) { return postJson('/vault/signup', { org_name: d.org_name, contact_name: d.name, contact_email: d.email, region: region(), profile: d.profile, options: d.options }).then(function (x) { if (!x.ok || !(x.j.code || x.j.mailed)) { return { error: x.j.error || 'That did not work. Try again.' }; } return { j: x.j }; }); },
          onDone: function (r, d) { var j = (r && r.j) || {}; trialCtx = { email: d.email }; codeFrom = 'setup'; askCode('');
            document.getElementById('lic-code-p').textContent = j.code ? 'Your code is ready. Press Activate to start your trial.' : 'We sent a code to ' + d.email + '. Write it here and press Activate.';
            document.getElementById('lic-input').value = j.code ? String(j.code) : ''; document.getElementById(j.code ? 'lic-go' : 'lic-input').focus(); } });
      };
      document.getElementById('su-go').addEventListener('click', showTrial);
      document.getElementById('su-req').addEventListener('click', function () { askAccess(); });
      document.getElementById('mem-trial').addEventListener('click', function () { document.getElementById('su-go').click(); });
      document.getElementById('mem-req').addEventListener('click', function () { askAccess(); });                 /* "Request access" on the sign-in page: the shared request form */
      document.getElementById('su-back').addEventListener('click', function () { askSetup(); });
      document.getElementById('mem-back').addEventListener('click', function () { codeFrom = 'signin'; askCode(''); });         /* "I have a code" on the sign-in page (member.js also shows the code box) */
      document.getElementById('lic-code-back').addEventListener('click', function () { trialCtx = null; if (codeFrom === 'signin') { showSignIn(); } else { askSetup(); } });
      trialBox.addEventListener('submit', function (e) {
        e.preventDefault();
        var who = document.getElementById('su-name').value.trim(), org = document.getElementById('su-org').value.trim() || who, mail = document.getElementById('su-mail').value.trim(), go = document.getElementById('su-start');
        if (!who) { msg.textContent = 'Write your name.'; document.getElementById('su-name').focus(); return; }
        if (!/^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(mail)) { msg.textContent = 'Write a valid e-mail.'; document.getElementById('su-mail').focus(); return; }
        go.disabled = true; msg.textContent = 'Setting up.';
        fetch('/vault/signup', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ org_name: org, contact_name: who, contact_email: mail, region: region() }), credentials: 'same-origin' })
          .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
          .then(function (x) {
            go.disabled = false;
            if (!x.ok || !(x.j.code || x.j.mailed)) { msg.textContent = (x.j && x.j.error) || 'That did not work. Try again.'; return; }
            trialCtx = { email: mail }; codeFrom = 'setup'; askCode('');
            document.getElementById('lic-code-p').textContent = x.j.code ? 'Your code is ready. Press Activate to start your trial.' : 'We sent a code to ' + mail + '. Write it here and press Activate.';
            document.getElementById('lic-input').value = x.j.code ? String(x.j.code) : ''; document.getElementById((x.j.code ? 'lic-go' : 'lic-input')).focus();
          })
          .catch(function () { go.disabled = false; msg.textContent = 'The Felixa team cannot be reached. Try again soon.'; });
      });
      /* the first login of a new trial: e-mail (the contact's) and a password, for the next sign-in; changed later in Settings */
      var showLogin = function (tok) {
        hideScreens(); msg.textContent = ''; loginBox.hidden = false;
        document.getElementById('lg-mail').value = trialCtx ? trialCtx.email : ''; document.getElementById('lg-skip').hidden = true; document.getElementById('lg-pw').focus();
        document.getElementById('lg-skip').onclick = function () { trialCtx = null; signedIn(tok); };
        var pwBox = document.getElementById('lg-pw'), bar = document.getElementById('lg-bar'), eye = document.getElementById('lg-eye'), agree = document.getElementById('lg-agree'), go = document.getElementById('lg-go'), wording = null;
        pwBox.oninput = function () { bar.style.setProperty('--w', Math.min(100, pwBox.value.length / 12 * 100) + '%'); };
        eye.onclick = function () { var hide = pwBox.type === 'password'; pwBox.type = hide ? 'text' : 'password'; eye.title = hide ? 'Hide password' : 'Show password'; eye.setAttribute('aria-label', eye.title); };
        document.getElementById('lg-about').hidden = true; agree.textContent = '';
        var ticks = function () { return Array.prototype.slice.call(agree.querySelectorAll('input:not([data-optional]):not(.allbox)')); };
        var ready = function () { var on = ticks().every(function (c) { return c.checked; }), a = agree.querySelector('.all input'); if (a) { var o = agree.querySelector('input[data-optional]'); a.checked = on && ticks().length > 0 && (!o || o.checked); } go.disabled = !!wording && !on; };
        var kept = function () { try { return JSON.parse(localStorage.getItem('phantom.contrib') || 'null') || {}; } catch (e) { return {}; } };
        fetch('/vault/terms-text', { credentials: 'same-origin', headers: { 'X-Phantom-Licence': tok } }).then(function (r) { return r.ok ? r.json() : { needed: false }; }).then(function (t) {
          if (!t.needed) { return; }
          wording = t;
          var all = document.createElement('label'), allBox = document.createElement('input'), allText = document.createElement('span');
          all.className = 'ck all'; allBox.type = 'checkbox'; allText.textContent = 'Tick all';
          allBox.className = 'allbox'; allBox.onchange = function () { Array.prototype.slice.call(agree.querySelectorAll('input:not(.allbox)')).forEach(function (c) { c.checked = allBox.checked; }); ready(); };
          all.appendChild(allBox); all.appendChild(allText); agree.appendChild(all);
          var rows = t.boxes.map(function (b) { return [b.key, b.text, b.url, false]; });
          if (t.training) { rows.push(['training', t.training.text, t.training.url, true]); }
          rows.forEach(function (x) {
            var l = document.createElement('label'), c = document.createElement('input'), s = document.createElement('span'), a = document.createElement('a');
            l.className = 'ck'; c.type = 'checkbox'; c.name = x[0]; c.onchange = ready; if (x[3]) { c.setAttribute('data-optional', ''); }
            s.textContent = x[1]; a.href = x[2]; a.target = '_blank'; a.rel = 'noopener'; a.title = 'Read'; a.className = 'rd'; a.textContent = '\u2197';
            l.appendChild(c); l.appendChild(s); l.appendChild(a); agree.appendChild(l);
          });
          Array.prototype.slice.call(agree.querySelectorAll('input')).forEach(function (c) { c.checked = true; });
          var about = document.getElementById('lg-about'); about.hidden = false; about.title = t.notes.join(' '); ready();
        }).catch(function () {});
        var accept = function () {
          if (!wording) { return Promise.resolve(true); }
          var boxes = {}; ticks().forEach(function (c) { boxes[c.name] = c.checked; });
          var opt = agree.querySelector('input[data-optional]'), share = opt && opt.checked && wording.training ? wording.training.hash : '';
          var sharing = kept().answer === 'yes' && !!kept().token;
          return fetch('/vault/terms', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-Phantom-Licence': tok }, body: JSON.stringify({ sharing: sharing, boxes: boxes, email: document.getElementById('lg-mail').value, training: share }) })
            .then(function (r) { return r.json().then(function (j) {
              if (!r.ok) { msg.textContent = j.error || 'Something went wrong. Try again.'; return false; }
              if (opt) { try { if (j.training) { localStorage.setItem('phantom.contrib', JSON.stringify({ answer: 'yes', install_id: j.training.install_id, token: j.training.token })); } else if (!sharing) { localStorage.setItem('phantom.contrib', JSON.stringify({ answer: 'no' })); } } catch (e) { /* no storage */ } }
              return true;
            }); });
        };
        loginBox.onsubmit = function (e) {
          e.preventDefault();
          var pw = pwBox.value;
          if (pw.length < 12) { msg.textContent = 'Use a password of at least 12 characters.'; return; }
          if (wording && !ticks().every(function (c) { return c.checked; })) { msg.textContent = 'Tick the three boxes to continue.'; return; }
          go.disabled = true; msg.textContent = 'Saving.';
          fetch('/vault/member/setup', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Phantom-Licence': tok }, body: JSON.stringify({ password: pw }), credentials: 'same-origin' })
            .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, status: r.status, j: j }; }); })
            .then(function (x) {
              if (x.ok && x.j.ok) {
                pwBox.value = ''; msg.textContent = '';
                return accept().then(function (ok) { if (ok) { trialCtx = null; signedIn(tok); } else { go.disabled = false; document.getElementById('lg-skip').hidden = false; } });
              }
              go.disabled = false;
              msg.textContent = (x.j && x.j.error) || 'The login could not be saved.';
              if (x.status === 409) { document.getElementById('lg-skip').hidden = false; }
            })
            .catch(function () { go.disabled = false; msg.textContent = 'The Felixa team cannot be reached. Try again soon.'; });
        };
      };
      /* Ask for access: the form, the confirm step, then waiting for the Felixa team's answer */
      var RQ = 'phantom.req', askBox = document.getElementById('lic-ask'), waitBox = document.getElementById('lic-wait'), poll = null, optBoxes = [], optsLoaded = false;
      var rqGet = function () { try { return JSON.parse(localStorage.getItem(RQ) || 'null'); } catch (e) { return null; } };
      var rqPut = function (o) { try { if (o) { localStorage.setItem(RQ, JSON.stringify(o)); } else { localStorage.removeItem(RQ); } } catch (e) { /* kept for this visit only */ } };
      var hideAll = function () { hideScreens(); setupBox.hidden = true; codeBox.hidden = true; askBox.hidden = true; waitBox.hidden = true; choose.hidden = true; if (poll) { clearInterval(poll); poll = null; } };      /* every screen, the sign-in page too: the waiting screen once showed under the sign-in form */
      var money = function (c, cur) { return (cur === 'USD' ? '$' + (c / 100).toFixed(2) : (c / 100).toFixed(2) + ' ' + cur); };
      var loadOpts = function () {
        if (optsLoaded) { return; } optsLoaded = true;
        fetch('/vault/options', { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
          if (!j || !Array.isArray(j.items)) { return; }
          var fs = document.getElementById('rq-opts'), per = { month: 'per month', year: 'per year', once: 'one time' }, cur = /^[A-Z]{3}$/.test(String(j.currency || '')) ? j.currency : 'USD', n = 0;
          j.items.slice(0, 20).forEach(function (i) {
            if (!i || typeof i.key !== 'string' || !/^[a-z]{2,20}$/.test(i.key) || typeof i.label !== 'string' || !i.label) { return; }
            if (!n) { var lg = document.createElement('legend'); lg.textContent = 'What would you like to use?'; fs.appendChild(lg); }
            n += 1;
            var lab = document.createElement('label'), cb = document.createElement('input'), t = document.createElement('span'), b = document.createElement('b'), pr = document.createElement('span');
            lab.className = 'opt'; cb.type = 'checkbox'; t.className = 'ot'; pr.className = 'op'; b.textContent = i.label.slice(0, 80); t.appendChild(b);
            if (typeof i.description === 'string' && i.description) { var sm = document.createElement('small'); sm.textContent = i.description.slice(0, 160); t.appendChild(sm); }
            var pc = (typeof i.price_cents === 'number' && isFinite(i.price_cents) && i.price_cents > 0) ? Math.round(i.price_cents) : 0;
            if (i.key === 'analysis') { cb.checked = true; cb.disabled = true; pr.textContent = 'Part of every plan'; } else { pr.textContent = pc ? money(pc, cur) + (per[i.period] ? ' ' + per[i.period] : '') : 'Included'; }
            lab.appendChild(cb); lab.appendChild(t); lab.appendChild(pr); fs.appendChild(lab); optBoxes.push({ cb: cb, key: i.key, label: i.label.slice(0, 80) });
          });
          if (n) { var np = document.createElement('p'); np.className = 'lk-msg'; np.textContent = 'The price shown is for the option on its own. We confirm everything before you pay.'; fs.appendChild(np); fs.hidden = false; }
        }).catch(function () { optsLoaded = false; });
      };
      var picked = function () { return optBoxes.filter(function (b) { return b.cb.checked && !b.cb.disabled; }); };
      var askAccess = function () {
        hideAll(); msg.textContent = '';
        if (!window.FelixaForm) { askSetup(); msg.textContent = 'The form did not load. Reload the page and try again.'; return; }
        window.FelixaForm.open({ mode: 'access', logo: '/logo-anim.webp?v=2',
          onBack: function () { askSetup(); },
          onSubmit: function (d) { return postJson('/vault/request', { name: d.name, email: d.email, org_name: d.org_name, profile: d.profile, options: d.options }).then(function (x) { if (!x.ok || !x.j.request_id) { return { error: x.j.error || 'That did not work. Try again.' }; } rqPut({ id: x.j.request_id, secret: x.j.poll_secret, email: d.email }); return {}; }); },
          onDone: function () { waitReq(); } });
      };
      var checkReq = function (manual) {
        var q = rqGet(), m = document.getElementById('wt-msg'); if (!q) { return; } if (manual) { m.textContent = 'Checking.'; }
        fetch('/vault/request/poll', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: q.id, secret: q.secret }), credentials: 'same-origin' })
          .then(function (r) { return r.json().then(function (j) { return { status: r.status, j: j || {} }; }); })
          .then(function (x) {
            if (x.j.status === 'approved' && x.j.code) { rqPut(null); askCode(''); document.getElementById('lic-code-p').textContent = 'Approved. Your code is filled in. Press Activate to join.'; document.getElementById('lic-input').value = String(x.j.code); document.getElementById('lic-go').focus(); }
            else if (x.j.status === 'denied') { rqPut(null); askSetup(); msg.textContent = 'The Felixa team did not approve this request.'; }
            else if (x.status === 404) { rqPut(null); askSetup(); msg.textContent = 'That request is no longer known. You can send a new one.'; }
            else { m.textContent = manual ? (x.status === 503 ? 'The Felixa team cannot be reached. Try again soon.' : 'Still waiting for the Felixa team.') : ''; }
          }).catch(function () { if (manual) { m.textContent = 'The Felixa team cannot be reached. Try again soon.'; } });
      };
      var waitReq = function () {
        hideAll(); msg.textContent = ''; var q = rqGet() || {}; waitBox.hidden = false; document.getElementById('wt-cancel').hidden = true;
        document.getElementById('wt-p').textContent = 'Your request was sent' + (q.email ? ' for ' + q.email : '') + '. Waiting for the Felixa team to approve it. You can leave this page open or come back later.';
        poll = setInterval(function () { if (!document.hidden) { checkReq(false); } }, 8000); setTimeout(function () { checkReq(false); }, 400);
      };
      window.phantomAskAccess = askAccess;
      var full = document.getElementById('lic-ask-full'); if (full) { full.addEventListener('click', function () { if (rqGet()) { waitReq(); } else { askAccess(); } }); }
      document.getElementById('rq-back').addEventListener('click', function () { askSetup(); });
      document.getElementById('wt-check').addEventListener('click', function () { checkReq(true); });
      document.getElementById('wt-stop').addEventListener('click', function () { document.getElementById('wt-cancel').hidden = false; document.getElementById('wt-no').focus(); });
      document.getElementById('wt-no').addEventListener('click', function () { document.getElementById('wt-cancel').hidden = true; });
      document.getElementById('wt-yes').addEventListener('click', function () { rqPut(null); askSetup(); });
      var rqBody = null;
      askBox.addEventListener('submit', function (e) {
        e.preventDefault();
        var v = { name: document.getElementById('rq-name').value.trim(), email: document.getElementById('rq-mail').value.trim(), org_name: document.getElementById('rq-org').value.trim(), note: document.getElementById('rq-note').value.trim() };
        if (!v.name) { msg.textContent = 'Write your name.'; return; }
        if (!/^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(v.email)) { msg.textContent = 'Write a valid e-mail.'; return; }
        if (!v.org_name) { msg.textContent = 'Write the organisation.'; return; }
        var ch = picked(); v.options = ch.map(function (b) { return b.key; }); rqBody = v; msg.textContent = '';
        document.getElementById('rq-confirm-t').textContent = 'Send your request for "' + v.org_name + '" to the Felixa team?' + (ch.length ? ' You chose: ' + ch.map(function (b) { return b.label; }).join(', ') + '.' : '');
        document.getElementById('rq-confirm').hidden = false; document.getElementById('rq-yes').focus();
      });
      document.getElementById('rq-no').addEventListener('click', function () { document.getElementById('rq-confirm').hidden = true; rqBody = null; });
      document.getElementById('rq-yes').addEventListener('click', function () {
        if (!rqBody) { return; }
        var yes = document.getElementById('rq-yes'), no = document.getElementById('rq-no'); yes.disabled = true; no.disabled = true; msg.textContent = 'Sending.';
        var sent = rqBody;
        fetch('/vault/request', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(sent), credentials: 'same-origin' })
          .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
          .then(function (x) { yes.disabled = false; no.disabled = false;
            if (!x.ok || !x.j.request_id) { document.getElementById('rq-confirm').hidden = true; msg.textContent = (x.j && x.j.error) || 'That did not work. Try again.'; return; }
            rqPut({ id: x.j.request_id, secret: x.j.poll_secret, email: sent.email }); waitReq(); })
          .catch(function () { yes.disabled = false; no.disabled = false; msg.textContent = 'The Felixa team cannot be reached. Try again soon.'; });
      });
      /* Download the app: the browser's one-tap install when it offers one, otherwise the steps for this device (on iPhone they show at once, with the Share menu button) */
      var offer = null, dl = document.getElementById('su-dl'), steps = document.getElementById('su-steps');
      window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); offer = e; });
      window.addEventListener('appinstalled', function () { offer = null; });
      var installSteps = function () {var ua=navigator.userAgent||'', tp=navigator.maxTouchPoints||0, ios=/iPad|iPhone|iPod/.test(ua)||(/Macintosh/.test(ua)&&tp>1), edge=/Edg\//.test(ua), ff=/Firefox|FxiOS/.test(ua), android=/Android/.test(ua), safari=/Safari/.test(ua)&&!/Chrome|CriOS|Edg|FxiOS|Firefox/.test(ua), mac=/Macintosh/.test(ua)&&!ios;
    if(ios){ var l=['Tap the Share button (a box with an arrow) in the address bar or the browser menu.','Scroll down and tap Add to Home Screen.','Tap Add. Phantom opens full screen from your home screen.']; l.push('The list shows Open in Safari and no Add to Home Screen? Tap Open in Safari, then repeat these steps there.'); return l; }
    if(android&&ff) return ['Tap the menu in Firefox.','Tap Install, then Add.'];
    if(android) return ['Tap the menu in Chrome.','Tap Install app (or Add to Home screen), then Install.'];
    if(ff) return ['Firefox on a computer cannot install web apps. Open this page in Chrome, Edge or Safari.'];
    if(mac&&safari) return ['Open the File menu.','Choose Add to Dock, then Add.'];
    return ['Click the install icon at the right end of the address bar, or open the browser menu.','Choose Install Felixa Phantom, then Install.']; };
      var standalone = false; try { standalone = !!(navigator.standalone || (window.matchMedia && matchMedia('(display-mode: standalone)').matches)); } catch (e) { /* no media query */ }
      if (standalone) { dl.hidden = true; } else {
        var ua0 = navigator.userAgent || '', isIos = /iPad|iPhone|iPod/.test(ua0) || (/Macintosh/.test(ua0) && (navigator.maxTouchPoints || 0) > 1);
        var showSteps = function () {
          steps.textContent = ''; var p = document.createElement('p'), ol = document.createElement('ol'), host = steps;
          if (isIos) { host = document.createElement('details'); var sm = document.createElement('summary'); sm.textContent = 'Show the steps'; sm.style.cssText = 'cursor:pointer;font-weight:600;padding:12px 0;color:#b9c4bd'; host.appendChild(sm); steps.appendChild(host); }
          p.textContent = isIos ? 'iPhone and iPad have no one-tap install button. It takes three taps:' : 'Your browser did not offer a one-tap install. Use its menu instead:';
          installSteps().forEach(function (t) { var li = document.createElement('li'); li.textContent = t; ol.appendChild(li); });
          host.appendChild(p); host.appendChild(ol); steps.hidden = false;
        };
        if (isIos && navigator.share) {
          var dls = dl.querySelector('span'); if (dls) { dls.textContent = 'Open the Share menu'; } else { dl.textContent = 'Open the Share menu'; }
          dl.addEventListener('click', function () { try { navigator.share({ title: 'Felixa Phantom', url: location.href.split('#')[0] }).catch(function () {}); } catch (e) { /* the steps stay */ } });
        } else {
          dl.addEventListener('click', function () {
            if (offer) { var o = offer; offer = null; try { o.prompt(); return; } catch (e) { /* show the steps */ } }
            if (isIos) { var dt = steps.querySelector('details'); if (dt) { dt.open = !dt.open; } return; }
            if (!steps.hidden) { steps.hidden = true; return; }
            showSteps();
          });
        }
        if (isIos) { showSteps(); }
      }
      /* the trial length and whether self set-up is on come from the master */
      var mb = (open.getAttribute('data-master') || '').replace(/\/+$/, '');
      if (mb) { fetch(mb + '/api/license/config').then(function (r) { return r.ok ? r.json() : null; }).then(function (c) {
        if (!c) { return; } var d = document.getElementById('su-days'); if (c.trial_days > 0 && d) { d.textContent = 'Try Phantom free for ' + c.trial_days + ' days. No card needed.'; var sgo = document.getElementById('su-go'); if (sgo) { sgo.textContent = 'Start free ' + c.trial_days + '-day trial'; } trialDays = +c.trial_days; var tp = document.getElementById('su-trial-p'); if (tp) { tp.textContent = 'Your ' + c.trial_days + '-day trial starts now. You can add people later.'; } }
        if (c.self_signup === false) { trialMode = false; var sg = document.getElementById('su-go'); if (sg) { sg.hidden = true; } var so = document.getElementById('su-or'); if (so) { so.hidden = true; } if (d) { d.textContent = 'Tell the Felixa team who you are. You get a code once they approve.'; } } }).catch(function () { /* the card keeps its default text */ }); }
      document.getElementById('lic-again').addEventListener('click', function () { try { localStorage.removeItem(KEY); } catch (e) {} askCode('Enter a new code.'); });
    }
    document.getElementById('vault-new').addEventListener('click', function () { start(null); });
    document.getElementById('vault-file').addEventListener('change', function (e) { if (e.target.files[0]) { start(e.target.files[0]); } });
    if (new URLSearchParams(location.search).get('choose')) { show('Choose how to open your workspace.'); return; }
    if (licensed && new URLSearchParams(location.search).get('paused')) { showPaused('', true); return; }
    if (licensed && !token()) { var qs = new URLSearchParams(location.search); if (qs.get('trial') === '1') { showTrial(); } else if (qs.get('start') === '1') { askSetup(); } else { showSignIn(); } return; }
    if (licensed && new URLSearchParams(location.search).get('out') && setupBox) {       /* after Logout: the sign-in page */
      showSignIn();

      return;
    }
    if (licensed && token() && !isOk()) { gate(); return; }
    get('workspace').then(function (b) { if (b || licensed) { start(b || null); } else { show(''); msg.textContent = 'Welcome.'; } })   /* a signed-in device with no saved workspace goes straight to a new one: the first-open guide takes it from there */
     
      .catch(function () { show('This browser cannot keep a workspace. Restore one from a backup file.'); });
    };
    /* the Welcome screen comes first; Start (or Enter) begins the sign-in, so nobody is sent on before they have seen it */
    if (open.hasAttribute('data-licence') && (new URLSearchParams(location.search).get('trial') === '1' || new URLSearchParams(location.search).get('start') === '1')) {         /* the website's Try for free button goes straight to the trial form */
      try { sessionStorage.setItem('phantom-welcomed', '1'); } catch (e) { /* private mode */ }
      document.documentElement.classList.remove('wl-on'); var wl = document.getElementById('welcome'); if (wl) { wl.remove(); }
      runOpen();
    } else if (document.documentElement.classList.contains('wl-on')) { document.addEventListener('phantom-welcome-start', runOpen, { once: true }); } else { runOpen(); }
    return;
  }
  var etag = null, busy = false;
  function sync() {
    if (busy) { return; }
    busy = true;
    fetch('/vault/export', { credentials: 'same-origin', cache: 'no-store', headers: etag ? { 'If-None-Match': etag } : {} })
      .then(function (r) {
        if (r.status === 304) { return null; }
        if (r.status === 401) {
          if (window.PhantomHold && window.PhantomHold()) { return reopen(); }
          location.href = '/vault/open?next=' + encodeURIComponent(location.pathname + location.search); return null;
        }
        if (!r.ok) { return null; }
        var tag = r.headers.get('ETag');
        return r.blob().then(function (b) { return put('workspace', b); }).then(function () { etag = tag; });
      })
      .catch(function () {}).then(function () { busy = false; });
  }
  /* The visit was dropped (the server restarted, or the device slept a long time) while this page holds something not saved yet, such as an hour of
     recording: it is opened again from this device's copy and the page stays where it is. */
  function reopen() {
    return get('workspace').then(function (b) {
      if (!b) { return false; }
      var headers = {}, licence = ''; try { licence = localStorage.getItem('phantom.licence') || ''; } catch (e) { /* no storage */ }
      if (licence) { headers['X-Phantom-Licence'] = licence; }
      return fetch('/vault/open', { method: 'POST', body: b, credentials: 'same-origin', headers: headers }).then(function (r) { if (r.ok) { etag = null; } return r.ok; });
    }).catch(function () { return false; });
  }
  window.PhantomReopen = reopen;
  window.PhantomSync = sync;
  setTimeout(sync, 800);
  setInterval(sync, 15000);
  document.addEventListener('visibilitychange', function () { if (document.visibilityState === 'hidden') { sync(); } });
  window.addEventListener('pagehide', sync);
  /* Settings, Backup: the workspace as one file in the person's own hands, and back again */
  var backup = document.querySelector('[data-backup]');
  if (backup) {
    var part = function (n) { return backup.querySelector('[data-backup-' + n + ']'); };
    var say = function (t) { part('msg').textContent = t || ''; };
    var chosen = null;
    var download = function (again) {
      return fetch('/vault/export?download=1', { credentials: 'same-origin', cache: 'no-store' }).then(function (r) {
        if (r.status === 401 && !again) { return reopen().then(function (ok) { if (!ok) { throw new Error('closed'); } return download(true); }); }
        if (!r.ok) { throw new Error('refused'); }
        return r.blob().then(function (b) {
          var a = document.createElement('a'), url = URL.createObjectURL(b);
          a.href = url; a.download = 'phantom-backup-' + new Date().toISOString().slice(0, 10) + '.zip';
          document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(url); }, 60000);
          say('Backup saved to your downloads.');
        });
      });
    };
    var restore = function (file) {
      if (busy) { setTimeout(function () { restore(file); }, 300); return; }
      busy = true;                                     /* no copy of the old workspace may land on top of the restored one */
      say('Restoring ...');
      var headers = {}, licence = ''; try { licence = localStorage.getItem('phantom.licence') || ''; } catch (e) { /* no storage */ }
      if (licence) { headers['X-Phantom-Licence'] = licence; }
      var back = function (why) { return reopen().then(function () { busy = false; say(why); }); };          /* the file was refused: this device's own copy is opened again */
      fetch('/vault/open', { method: 'POST', body: file, credentials: 'same-origin', headers: headers })
        .then(function (r) {
          if (r.ok) { return put('workspace', file).then(function () { location.reload(); }); }
          return r.json().then(function (j) { return back(r.status === 400 || r.status === 413 ? j.error : 'The backup could not be restored. Try again.'); });
        })
        .catch(function () { return back('The backup could not be restored. Try again.'); });
    };
    part('get').addEventListener('click', function () { say('Preparing the backup ...'); download(false).catch(function () { say('The backup could not be made. Reload the page and try again.'); }); });
    part('put').addEventListener('click', function () { part('file').click(); });
    part('file').addEventListener('change', function () { chosen = this.files[0] || null; this.value = ''; if (chosen) { say(''); part('ask').hidden = false; } });
    part('yes').addEventListener('click', function () { part('ask').hidden = true; if (chosen) { restore(chosen); } });
    part('no').addEventListener('click', function () { part('ask').hidden = true; chosen = null; });
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-vault-close]');
    if (!b) { return; }
    e.preventDefault();
    try { sessionStorage.removeItem('phantom-unlocked'); } catch (err) { /* no session storage */ }          /* Logout: the next open asks for the passkey or the e-mail sign-in */
    sync();
    setTimeout(function () { fetch('/vault/close', { method: 'POST', credentials: 'same-origin' }).then(function () { location.href = '/vault/open'; }); }, 600);
  });
})();
