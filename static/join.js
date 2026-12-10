/* Where the link of an invitation lands: who it is for, a password, then the key for the authenticator app. Only the server of this app is asked; it asks the Felixa master. */
(function () {
  var $ = function (id) { return document.getElementById(id); }, msg = $('j-msg');
  var token = new URLSearchParams(location.search).get('token') || '';
  function say(t) { msg.textContent = t || ''; }
  function post(url, body) {
    return fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), credentials: 'same-origin' })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return [r, j]; }); });
  }
  /* 1. who the invitation is for */
  post('/vault/member/invitation', { token: token })
    .then(function (a) {
      if (!a[0].ok) { say(a[1].error || 'This invitation is not valid any more.'); return; }
      $('j-lead').textContent = 'Join ' + a[1].organization;
      $('j-who').textContent = a[1].email;
      $('j-email').value = a[1].email;
      $('j-rule').textContent = 'At least ' + a[1].min_password + ' characters.';
      $('j-form').hidden = false; $('j-pw').focus();
    })
    .catch(function () { say('The server could not be reached. Try again.'); });
  /* 2. a password, then the key for the authenticator app */
  $('j-form').addEventListener('submit', function (e) {
    e.preventDefault(); say('');
    if (!$('j-pw').value) { say('Choose a password first.'); return; }
    $('j-go').disabled = true;
    post('/vault/member/accept', { token: token, password: $('j-pw').value }).then(function (a) {
      $('j-go').disabled = false;
      if (!a[0].ok) { say(a[1].error || 'That did not work. Try again.'); return; }
      $('j-pw').value = ''; $('j-form').hidden = true; $('j-who').hidden = true; $('j-done').hidden = false; $('j-lead').textContent = 'Account created';
      if (a[1].secret) { $('j-key').value = a[1].secret; $('j-uri').href = a[1].uri; $('j-keyblock').hidden = false; $('j-plain').hidden = true; }
    }).catch(function () { $('j-go').disabled = false; say('The server could not be reached. Try again.'); });
  });
  $('j-signin').addEventListener('click', function () { location.href = '/vault/open'; });
})();
