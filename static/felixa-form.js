/* Felixa request form: one design for the free trial and for access requests, in Hermit and in Phantom (docs: Felixa-Free-Trial / Felixa-Access-Form).
   FelixaForm.open({mode:'trial'|'access', logo, onSubmit(data) -> Promise, onBack()}). It draws a full-screen layer inside a shadow root, so the page's own styles cannot touch it. */
(function () {
  var CSS = `
*{box-sizing:border-box}.page{background:#242e22;color:#fafafa;font:15px/1.45 Arial,sans-serif;margin:auto;max-width:1170px;padding:32px 4%;color-scheme:dark}header,.row,footer,label.pick{display:flex;align-items:center;gap:14px}header{gap:24px;margin-bottom:28px}.brand img{width:150px;height:150px;object-fit:cover;position:absolute;left:-23px;top:-23px}.brand{position:relative;width:104px;height:104px;flex:none}h1,h2,p{margin:0}h1{font-size:clamp(29px,4vw,42px);letter-spacing:-1.5px;color:#fff3cd}h2{font-size:20px;letter-spacing:-.4px}p,small{color:#b6b6bd}small{font-size:13px;display:block}form{display:grid;grid-template-columns:39fr 55fr;gap:22px}section,dialog{background:#242e22;border:1px solid #46563f;border-radius:20px;padding:26px}b,output{color:#ffd55e}[hidden]{display:none!important}label{display:block;font-weight:600;cursor:pointer}.field{margin-top:18px}input:not([type=checkbox],[type=radio]),textarea{display:block;width:100%;background:#060607;border:1px solid #505054;border-radius:10px;margin-top:6px;padding:12px;font:inherit;color:white}textarea{resize:vertical}input:focus-visible,textarea:focus-visible,button:focus-visible{outline:2px solid #ffcb41;outline-offset:3px}input[type=checkbox]{width:18px;height:18px;margin:0;flex:none;accent-color:#ffcb41}hr{border:none;border-top:1px solid #303035;margin:26px 0 20px}.goals{display:flex;flex-wrap:wrap;gap:9px;margin-top:15px}.goals label{border:1px solid #39393e;border-radius:10px;padding:11px;font-size:14px;gap:9px}.goals label:has(:checked){border-color:#d9ac44;background:#261f11}.row{justify-content:space-between;margin-bottom:12px}output{font-size:13px}.item{padding:12px 0;border-top:1px solid #29292c}.item small{font-weight:400;margin-top:2px}.item b{margin-left:auto;font-size:13px;font-weight:500;text-align:right}.item:has(:checked) span{color:#ffdc78}footer{grid-column:1/-1;justify-content:space-between}button{cursor:pointer;border-radius:32px;border:1px solid #edb948;background:linear-gradient(#a66520,#452607);color:white;font:bold 16px Arial;padding:15px 42px}button:hover{filter:brightness(1.18)}dialog{width:min(92%,470px);color:white}dialog::backdrop{background:#000c}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}dialog p{margin:15px 0}
@media(max-width:850px){form{display:block}section{margin-bottom:16px;padding:19px}footer{flex-direction:column-reverse;text-align:center}button[type=submit]{width:100%}header{gap:12px}.page{padding-top:16px}.item{gap:10px!important}.row{flex-wrap:wrap;gap:4px}}
.sizes{display:grid;grid-template-columns:1fr 1fr}.sizes input{margin:0;accent-color:#ffcb41;width:17px;height:17px}.sizes label{white-space:nowrap}.field small{font-weight:400}section{min-width:0}.item{padding:16px 0}

.page{background:#242e22}header{gap:18px}header b{font-size:12px;letter-spacing:3px;color:#8bdab2}section{background:#242e22;border-color:#46563f;box-shadow:none}.band{background:linear-gradient(100deg,#133027,#0c1916);padding:10px 14px;border-radius:10px;margin:18px 0 6px;display:flex;align-items:center;gap:10px;color:#abedcd;font-size:17px}.band img{position:static;width:38px;mix-blend-mode:screen}.item{padding:14px 10px;border-radius:8px;border:0;border-bottom:1px solid #ffffff10}.item:hover{background:#ffffff06}.item:has(:checked){background:#eabe5310}.item small{line-height:1.45}.item input{accent-color:#ebc478}.item:first-of-type{margin-top:12px}button{background:linear-gradient(#ffdf91,#dca34e);color:#201407;box-shadow:0 3px 16px #e2ae4822}aside{margin-top:22px;color:#c4c4c9;font-size:14px;border-left:2px solid #78cca3;padding:6px 14px}aside b{color:#96dfbc}.row{flex-wrap:wrap}output{color:#efc884} @media(max-width:600px){h1{font-size:27px}header b{letter-spacing:2px}section{padding:16px}.item{padding:14px 4px}input:not([type=checkbox],[type=radio]),textarea{font-size:16px}}

:host{all:initial}.layer{position:fixed;inset:0;z-index:2147483000;overflow:auto;background:#242e22;-webkit-overflow-scrolling:touch}.page{min-height:100%}
.back{background:none;border:0;padding:0 0 14px;margin:0;color:#ffd55e;font:15px Arial,sans-serif;text-decoration:underline;text-underline-offset:3px;border-radius:0;cursor:pointer;width:auto}.back:hover{filter:none}.back{position:relative;z-index:2}header>div:last-child{position:relative;z-index:1}.brand img{pointer-events:none}
.bad{color:#ffb3a8}button.ib{position:relative;display:flex;align-items:center;justify-content:center;width:30px;height:30px;padding:0;border-radius:50%;text-decoration:none}button.ib::after{content:"";position:absolute;inset:-8px}button[type=submit].ib{width:30px;margin-left:auto}.back.ib{margin:0 0 14px;border:1px solid #edb948}button[disabled]{opacity:.5;cursor:wait}
`;
  var CATALOGUE = [
['Vibe Check','A snapshot of the overall mood of your community\u2019s conversations.'],
['Sentiment','A breakdown of messages by positive, neutral and negative tone.'],
['Heated language','Exchanges flagged for increasingly intense or hostile language.'],
['Empathy','Examples of replies that acknowledge someone\u2019s feelings or offer support.'],
['Badges & Alerts','Badges highlighting positive interactions and alerts for exchanges that may need attention.'],
['High Risk','Messages flagged for possible serious concerns, such as threats or discriminatory language, for you to review.'],
['Report','A community report summarizing key findings from the conversations reviewed.']];
  var KEYS = { 'Vibe Check': 'vibe', 'Sentiment': 'sentiment', 'Heated language': 'heated', 'Empathy': 'empathy', 'Badges & Alerts': 'badges', 'High Risk': 'highrisk', 'Report': 'pdf' };
  var GOALS = ['Trust & Safety', 'Gaming', 'Online community', 'Research', 'Relationships', 'Other'];
  var host = null;
  function close() { if (host) { host.remove(); host = null; document.documentElement.style.overflow = ''; } }
  function open(o) {
    close(); o = o || {};
    var trial = o.mode === 'trial', logo = o.logo || '', title = trial ? 'Free trial' : 'Request access', lead = o.lead || (trial ? 'Your 14-day trial starts now.' : '');
    host = document.createElement('div'); host.id = 'felixa-form'; var root = host.attachShadow({ mode: 'open' });
    root.innerHTML = '<style>' + CSS + '</style><div class="layer"><div class="page">' + `<button type="button" class="back ib" id="ffBack" aria-label="Back" title="Back"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 12H5"/><path d="m11 6-6 6 6 6"/></svg></button>
<header><div class=brand><img src="${logo}" alt="Felixa Phantom" width=210 height=210></div><div><h1>${title}</h1><p>${lead}</p></div></header>
<form autocomplete=off id=request method=dialog>
<section><h2>Your details</h2><small>All three fields are required.</small>
<label class=field>Name <b>*</b><input name=person autocomplete=off maxlength=80 required pattern=".*\\S.*"></label>
<label class=field>Organization name <b>*</b><input name=org autocomplete=off maxlength=80 required pattern=".*\\S.*"></label>
<label class=field>E-mail address <b>*</b><input name=email autocomplete=off type=email required pattern=".+@.+\\..+"></label>
<hr><h2>What are your goals?</h2><p>Select all that apply.</p><div class=goals id=goals></div>
<label hidden id=extra style="margin-top:16px">Tell us about your goal<textarea name=detail rows=3 disabled></textarea></label>
<hr><h2 id="sizeQ">How many people are in your group or community?</h2>
<div class="goals sizes" role="radiogroup" aria-labelledby="sizeQ"><label class="pick"><input type="radio" name="size" value="0\u20135">0\u20135</label><label class="pick"><input type="radio" name="size" value="6\u201320">6\u201320</label><label class="pick"><input type="radio" name="size" value="21\u2013100">21\u2013100</label><label class="pick"><input type="radio" name="size" value="101+">101+</label></div>
<label class="field" id="exact" hidden>Estimated number of people <small>Optional for larger communities</small><input disabled type="number" min="101" step="1" name="estimate" inputmode="numeric" placeholder="e.g. 1,000"></label>
<hr><h2>Admin access</h2>
<label class="field">How many people will use Phantom as admins?<input name="admins" type="number" min="0" step="1" inputmode="numeric" placeholder="e.g. 2"></label>
<label class="field">How many devices will they use in total?<input name="devices" type="number" min="0" step="1" inputmode="numeric" placeholder="e.g. 3"></label></section>
<section><div class=row><h2>What would you like to receive?</h2><output id=count aria-live=polite></output></div><p>Choose each feature you want to request.</p><div id=list></div><aside><b>Community privacy</b><br>Please leave member names, user IDs and private messages out of this request.</aside></section>
<footer><small role="status" id="statusText"></small><button type="submit" class="ib" aria-label="Send" title="Send"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/></svg></button></footer></form>` + '</div></div>';
    document.body.appendChild(host); document.documentElement.style.overflow = 'hidden';
    var $ = function (q) { return root.querySelector(q); };
    var form = $('form'), otherText = form.elements.detail, status = $('#statusText'), other, busy = false;
    function choice(rootEl, name, value, description) {
      var l = document.createElement('label'), c = document.createElement('input'), s = document.createElement('span');
      l.className = 'pick'; c.type = 'checkbox'; c.name = name; c.value = value; s.textContent = value; l.append(c, s);
      if (description) { l.classList.add('item'); var d = document.createElement('small'); d.textContent = description; s.append(d); }
      rootEl.append(l); return c;
    }
    GOALS.forEach(function (g) { other = choice($('#goals'), 'goal', g); });
    CATALOGUE.forEach(function (pair) { if (pair[0] === 'Report') { $('#list').append(document.createElement('hr')); } choice($('#list'), 'feature', pair[0], pair[1]); });
    var extra = $('#extra'), count = $('#count'), exact = $('#exact');
    function update() {
      exact.hidden = form.elements.estimate.disabled = form.elements.namedItem('size').value !== '101+';
      extra.hidden = !other.checked; otherText.disabled = !other.checked; otherText.required = other.checked;
      otherText.setCustomValidity(other.checked && !otherText.value.trim() ? 'Please explain your goal.' : '');
      count.value = new FormData(form).getAll('feature').length + ' of ' + CATALOGUE.length + ' selected';
    }
    form.oninput = update; update();
    function say(t, bad) { status.textContent = t || ''; status.className = bad ? 'bad' : ''; }
    $('#ffBack').addEventListener('click', function () { if (busy) { return; } close(); if (o.onBack) { o.onBack(); } });
    form.onsubmit = function (e) {
      e.preventDefault(); if (busy) { return; }
      var fd = new FormData(form), n = function (k) { var v = fd.get(k); return v === null || v === '' ? undefined : Number(v); };
      var data = { name: String(fd.get('person') || '').trim(), org_name: String(fd.get('org') || '').trim(), email: String(fd.get('email') || '').trim(),
        profile: { goals: fd.getAll('goal'), detail: other.checked ? String(fd.get('detail') || '').trim() : undefined, size: fd.get('size') || undefined, estimate: n('estimate'), admins: n('admins'), devices: n('devices'), features: fd.getAll('feature') } };
      data.options = data.profile.features.map(function (f) { return KEYS[f]; }).filter(Boolean);
      busy = true; var btn = $('button[type=submit]'); btn.disabled = true; say(trial ? 'Setting up your trial ...' : 'Sending ...');
      Promise.resolve(o.onSubmit ? o.onSubmit(data) : null).then(function (r) {
        busy = false; btn.disabled = false;
        if (r && r.error) { say(r.error, true); return; }
        say(''); close(); if (o.onDone) { o.onDone(r, data); }
      }, function () { busy = false; btn.disabled = false; say('Cannot reach Felixa. Check the connection and try again.', true); });
    };
    var first = form.elements.person; if (first) { first.focus({ preventScroll: true }); }
    return { close: close };
  }
  window.FelixaForm = { open: open, close: close };
})();
