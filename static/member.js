/* Sign in with e-mail on the sign-in page: e-mail and password, then the passcode of the person's authenticator app. The device token that comes back goes to vault.js,
   which carries on as it does after a code (the passkey offer, then the workspace). Nothing about the person is kept in this browser except that token. */
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var open = $('mem-open');
  if (!open) { return; }
  var codeBox = $('lic-code'), mail = $('lic-member'), pass = $('lic-passcode'), msg = $('vault-msg'), ticket = '';
  function show(which) { codeBox.hidden = which !== 'code'; mail.hidden = which !== 'mail'; pass.hidden = which !== 'pass'; }
  function post(url, body) {
    return fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), credentials: 'same-origin' })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, status: r.status, j: j }; }); });
  }
  function done(token) {
    show(''); $('mem-pw').value = ''; $('mem-code').value = ''; ticket = ''; msg.textContent = 'Signed in.';
    document.dispatchEvent(new CustomEvent('phantom-signed-in', { detail: token }));
  }
  function answer(x, again) {
    if (x.ok && x.j.step === 'code') { ticket = x.j.ticket; $('mem-pw').value = ''; show('pass'); msg.textContent = 'One more step.'; $('mem-code').focus(); return; }
    if (x.ok && x.j.token) { done(x.j.token); return; }
    if (x.j && x.j.code === 'again') { ticket = ''; show('mail'); }
    msg.textContent = (x.j && x.j.error) || again;
  }
  open.addEventListener('click', function () { show('mail'); msg.textContent = 'Sign in with your e-mail.'; $('mem-mail').focus(); });
  $('mem-back').addEventListener('click', function () { show('code'); msg.textContent = 'Welcome.'; });
  $('mem-set').addEventListener('click', function () { show(''); ticket = ''; document.dispatchEvent(new CustomEvent('phantom-setup')); });
  $('mem-code-back').addEventListener('click', function () { ticket = ''; show('mail'); msg.textContent = 'Sign in with your e-mail.'; });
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
