/* Sign in with e-mail on the sign-in page: e-mail and password, then the passcode of the person's authenticator app. The device token that comes back goes to vault.js,
   which carries on as it does after a code (the passkey offer, then the workspace). Nothing about the person is kept in this browser except that token. */
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var open = $('mem-open');
  if (!open) { return; }
  var codeBox = $('lic-code'), mail = $('lic-member'), pass = $('lic-passcode'), msg = $('vault-msg'), ticket = '';
  var fg = $('lic-forgot');
  function show(which) { codeBox.hidden = which !== 'code'; mail.hidden = which !== 'mail'; pass.hidden = which !== 'pass'; if (fg) { fg.hidden = which !== 'forgot'; } }
  function post(url, body) {
    return fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), credentials: 'same-origin' })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, status: r.status, j: j }; }); });
  }
  /* a device that knows the e-mail shows it locked, with the passkey first */
  var EK = 'phantom.email';
  function who() { try { return localStorage.getItem(EK) || ''; } catch (e) { return ''; } }
  function known(on) { mail.classList.toggle('back', on); $('mem-who').hidden = !on; $('mem-mail').hidden = on; $('lic-member').querySelector('h1').textContent = on ? 'Welcome back' : 'Sign in'; if (on) { $('mem-who-mail').textContent = who(); $('mem-mail').value = who(); } }
  known(!!who());
  $('mem-notyou').addEventListener('click', function () { try { localStorage.removeItem(EK); } catch (e) { /* private mode */ } $('mem-mail').value = ''; known(false); $('mem-mail').focus(); });
  /* "Keep me signed in" unticked: the device token lives for this browser session only */
  var LK = 'phantom.licence';
  try { if (localStorage.getItem('phantom.temp') === '1' && sessionStorage.getItem('phantom.alive') !== '1') { localStorage.removeItem(LK); localStorage.removeItem('phantom.temp'); } } catch (e) { /* private mode */ }
  function done(token) {
    try { var keep = $('mem-keep'); if (keep && !keep.checked) { localStorage.setItem('phantom.temp', '1'); sessionStorage.setItem('phantom.alive', '1'); } else { localStorage.removeItem('phantom.temp'); } } catch (e) { /* private mode */ }
    try { if ($('mem-mail').value.trim()) { localStorage.setItem(EK, $('mem-mail').value.trim()); } } catch (e) { /* private mode */ }
    show(''); $('mem-pw').value = ''; $('mem-code').value = ''; ticket = ''; msg.textContent = 'Signed in.';
    document.dispatchEvent(new CustomEvent('phantom-signed-in', { detail: token }));
  }
  function answer(x, again) {
    if (x.ok && x.j.step === 'code') { ticket = x.j.ticket; $('mem-pw').value = ''; show('pass'); msg.textContent = ''; $('mem-code').focus(); return; }
    if (x.ok && x.j.token) { done(x.j.token); return; }
    if (x.j && x.j.code === 'again') { ticket = ''; show('mail'); }
    msg.textContent = (x.j && x.j.error) || again;
  }
  open.addEventListener('click', function () { show('mail'); msg.textContent = ''; $('mem-mail').focus(); });
  $('mem-eye').addEventListener('click', function () { var s = $('mem-pw').type === 'password'; $('mem-pw').type = s ? 'text' : 'password'; $('mem-eye').setAttribute('aria-label', s ? 'Hide password' : 'Show password'); $('mem-eye').setAttribute('title', $('mem-eye').getAttribute('aria-label')); });
  $('mem-back').addEventListener('click', function () { show('code'); msg.textContent = ''; });
  if (fg) {
    $('mem-forgot').addEventListener('click', function () { show('forgot'); msg.textContent = ''; $('fg-msg').textContent = ''; $('fg-mail').value = $('mem-mail').value; $('fg-mail').focus(); });
    $('fg-back').addEventListener('click', function () { show('mail'); msg.textContent = ''; });
    fg.addEventListener('submit', function (e) {
      e.preventDefault();
      var email = $('fg-mail').value.trim(), out = $('fg-msg');
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(email)) { out.textContent = 'Write a valid e-mail.'; return; }
      out.textContent = 'Sending.';
      post('/vault/member/forgot', { email: email }).then(function (x) {
        out.textContent = x.ok ? (x.j.mail === false ? 'E-mail is not set up here. Ask your administrator for a reset link.' : 'If that address has an account, a link is on its way. It works once and expires in 2 hours.') : (x.j && x.j.error) || 'That did not work. Try again in a minute.';
      }).catch(function () { out.textContent = 'The server could not be reached. Try again.'; });
    });
  }
  $('mem-set').addEventListener('click', function () { location.href = 'https://www.felixahealth.com/phantom/'; });
  $('mem-code-back').addEventListener('click', function () { ticket = ''; show('mail'); msg.textContent = ''; });
  mail.addEventListener('submit', function (e) {
    e.preventDefault();
    var email = $('mem-mail').value.trim(), pw = $('mem-pw').value;
    if (!email || !pw) { msg.textContent = 'Enter your e-mail and your password.'; return; }
    msg.textContent = 'Signing in.';
    post('/vault/member/signin', { email: email, password: pw }).then(function (x) { answer(x, 'You could not be signed in.'); })
      .catch(function () { msg.textContent = 'The server could not be reached. Try again.'; });
  });
  pass.addEventListener('submit', function (e) {
    e.preventDefault();
    var code = $('mem-code').value.replace(/\s+/g, '');
    if (!/^\d{6}$/.test(code)) { msg.textContent = 'Enter the 6 digits from your authenticator app.'; return; }
    msg.textContent = 'Checking.';
    post('/vault/member/code', { ticket: ticket, code: code }).then(function (x) { answer(x, 'That passcode is not right.'); })
      .catch(function () { msg.textContent = 'The server could not be reached. Try again.'; });
  });
})();
