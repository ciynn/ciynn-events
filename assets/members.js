// Members' area: accounts, profile, For you, member exclusives, directory and account controls.
// Everything goes to the network's own server on the p520 (forms_server/members.py), over HTTPS. It keeps passwords
// only as scrypt hashes and encrypts every account at rest. This browser keeps only a session token.
(function () {
  'use strict';
  var box = document.querySelector('[data-members]');
  if (!box || !box.dataset.api) return;
  var API = box.dataset.api;
  var $ = function (sel, el) { return (el || box).querySelector(sel); };
  var $$ = function (sel, el) { return Array.prototype.slice.call((el || box).querySelectorAll(sel)); };
  var KEY = 'ciynn-for-you', SESSION = 'ciynn-session';
  var ROLE = { undergraduate: 'undergrad', msc: 'undergrad', pgr: 'pgr', postdoc: 'postdoc', staff: 'staff', industry: 'industry' };
  var profile = null, account = null, opened = Date.now();

  function session() { try { var s = JSON.parse(localStorage.getItem(SESSION)); return s && s.expires * 1000 > Date.now() ? s : null; } catch (e) { return null; } }
  function setSession(r) { try { if (r && r.token) localStorage.setItem(SESSION, JSON.stringify({ token: r.token, expires: r.expires })); else localStorage.removeItem(SESSION); } catch (e) {} }
  function api(method, route, body) {
    var s = session(), headers = { 'Content-Type': 'application/json' };
    if (s) headers.Authorization = 'Bearer ' + s.token;
    return fetch(API + route, { method: method, headers: headers, body: body ? JSON.stringify(body) : undefined, credentials: 'omit' })
      .then(function (r) {
        if (route === 'file' || /^file\?/.test(route)) return r.ok ? r.blob() : Promise.reject({ message: 'Couldn’t download that file.' });
        return r.json().then(function (j) {
          if (r.status === 401 && j.error === 'signed-out') { setSession(null); }
          return r.ok ? j : Promise.reject(j);
        });
      }, function () { return Promise.reject({ message: 'Couldn’t reach the members’ server. Please try again in a minute.' }); });
  }
  function setMe(p) {                                          // the header shows the signed-in member's name
    try { if (p) localStorage.setItem('ciynn-me', JSON.stringify({ name: p.full_name || p.username || '' })); else localStorage.removeItem('ciynn-me'); } catch (e) {}
    document.dispatchEvent(new Event('ciynn-auth'));
  }
  function say(el, text, bad) { el.textContent = text; el.classList.toggle('bad', !!bad); el.classList.remove('hidden'); }
  function sayErr(el) { return function (e) { say(el, (e && e.message) || 'Something went wrong. Please try again.', true); }; }
  function show(state) {
    $$('[data-state]').forEach(function (s) { s.classList.toggle('hidden', s.dataset.state !== state); });
    var si = $('[data-tab="signin"]');
    if (state === 'out' && si && location.hash !== '#create') si.click();          // signed out: back to the Sign in tab
  }
  function local() { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } }
  function setLocal(p) { try { localStorage.setItem(KEY, JSON.stringify(p)); } catch (e) {} }

  // ---------------------------------------------------------------- tabs (sign in / create account, member sections)
  $$('[data-tab]').forEach(function (t) {
    t.addEventListener('click', function () {
      var group = t.closest('[data-tabs]');
      $$('[data-tab]', group).forEach(function (x) { x.setAttribute('aria-selected', String(x === t)); });
      $$('[data-panel]', group.parentNode).forEach(function (p) { p.classList.toggle('hidden', p.dataset.panel !== t.dataset.tab); });
      if (t.dataset.tab === 'exclusives') loadExclusives();
      if (t.dataset.tab === 'directory') loadDirectory();
    });
  });
  if (location.hash === '#create') { var c = $('[data-tab="create"]'); if (c) c.click(); }

  // ---------------------------------------------------------------- sign in, create account, forgotten password
  $('[data-signin]').addEventListener('submit', function (ev) {
    ev.preventDefault();
    var f = ev.target, msg = $('[data-msg]', f);
    api('POST', 'login', { email: f.email.value.trim(), password: f.password.value })
      .then(function (r) { setSession(r); f.reset(); start(); }, sayErr(msg));
  });
  var uname = $('[data-create] [name="username"]'), unameMsg = $('[data-username-msg]');
  uname.addEventListener('change', function () {
    var v = uname.value.trim();
    if (!/^[A-Za-z0-9_.-]{3,30}$/.test(v)) { say(unameMsg, '3 to 30 letters, numbers, dots, dashes or underscores.', true); return; }
    api('POST', 'username', { name: v }).then(function (r) { say(unameMsg, r.free ? 'That username is free.' : 'That username is taken.', !r.free); }, function () {});
  });
  $('[data-create]').addEventListener('submit', function (ev) {
    ev.preventDefault();
    var f = ev.target, msg = $('[data-msg]', f);
    if (f.password.value !== f.password2.value) { say(msg, 'The two passwords don’t match.', true); return; }
    if (f.password.value.length < 10) { say(msg, 'Choose a password of at least 10 characters.', true); return; }
    if (!/^[A-Za-z0-9_.-]{3,30}$/.test(f.username.value.trim())) { say(msg, 'Usernames are 3 to 30 letters, numbers, dots, dashes or underscores.', true); return; }
    if (!f.agree.checked) { say(msg, 'Please agree to the privacy notice to create an account.', true); return; }
    api('POST', 'signup', { email: f.email.value.trim(), password: f.password.value, username: f.username.value.trim(),
                            full_name: f.full_name.value.trim(), agree: true, mailing: !!(f.mailing && f.mailing.checked), website: f.website ? f.website.value : '', ms: Date.now() - opened })
      .then(function (r) { if (!r.token) { say(msg, 'Thanks.'); return; } setSession(r); f.reset(); start(); }, sayErr(msg));
  });
  $('[data-forgot]').addEventListener('click', function () {
    var f = $('[data-signin]'), msg = $('[data-msg]', f), email = f.email.value.trim();
    if (!email) { say(msg, 'Type your email above first, then choose “Forgotten your password?” again.', true); return; }
    api('POST', 'forgot', { email: email }).then(function () {
      say(msg, 'Thanks. If there’s an account for that email, the committee will email you a link to choose a new password, usually within a day.');
    }, sayErr(msg));
  });
  var resetToken = (location.hash.match(/^#reset=([A-Za-z0-9_-]{20,})$/) || [])[1];
  $('[data-newpass]').addEventListener('submit', function (ev) {
    ev.preventDefault();
    var f = ev.target, msg = $('[data-msg]', f);
    if (f.password.value.length < 10) { say(msg, 'Choose a password of at least 10 characters.', true); return; }
    api('POST', 'reset', { token: resetToken, password: f.password.value }).then(function (r) {
      setSession(r); history.replaceState(null, '', location.pathname); resetToken = null;
      say(msg, 'Password changed.'); setTimeout(start, 900);
    }, sayErr(msg));
  });

  // ---------------------------------------------------------------- the signed-in area
  var PF = $('[data-profile]');
  function fill(p) {
    $$('input, select, textarea', PF).forEach(function (el) {
      var v = p[el.name];
      if (el.type === 'checkbox' && el.dataset.list !== undefined) el.checked = (v || []).indexOf(el.value) >= 0;
      else if (el.type === 'checkbox') el.checked = !!v;
      else if (Array.isArray(v)) el.value = v.join(', ');
      else el.value = v == null ? '' : v;
    });
    $('[data-hello]').textContent = p.full_name ? p.full_name.split(' ')[0] : p.username;
    var nm = (p.full_name || p.username || '').trim().split(/\s+/);
    $('[data-initials]').textContent = (((nm[0] || '')[0] || '') + (nm.length > 1 ? nm[nm.length - 1][0] : '')).toUpperCase();
    $('[data-username]').textContent = p.username ? '@' + p.username : '';
    toggleNeeds();
    meter(p);
    dirty(false);
  }
  // how much of the profile is filled in: the parts that make suggestions, the directory and mentoring work
  var PARTS = [['status', 'what you do'], ['department', 'department'], ['research_area', 'research area'], ['interests', 'interests'],
               ['bio', 'a short bio'], ['skills', 'skills'], ['career_goals', 'career goals'], ['email_updates', 'which emails you want']];
  function meter(p) {
    var missing = PARTS.filter(function (x) { var v = p[x[0]]; return Array.isArray(v) ? !v.length : !v || v === 'unsaid'; });
    var pc = Math.round(100 * (PARTS.length - missing.length) / PARTS.length), m = $('[data-meter]');
    m.setAttribute('aria-valuenow', pc); m.firstElementChild.style.width = pc + '%';
    $('[data-meter-text]').textContent = pc === 100 ? 'All filled in. Thanks!'
      : pc + '% filled in. Still to add: ' + missing.slice(0, 3).map(function (x) { return x[1]; }).join(', ') + (missing.length > 3 ? ' and more' : '') + '.';
  }
  function dirty(on) { var d = $('[data-dirty]'); if (d) d.hidden = !on; }
  PF.addEventListener('input', function () { dirty(true); });
  PF.addEventListener('change', function () { dirty(true); });
  function collect() {
    var out = {}, lists = {};
    $$('input, select, textarea', PF).forEach(function (el) {
      if (!el.name) return;
      if (el.type === 'checkbox' && el.dataset.list !== undefined) { (lists[el.name] = lists[el.name] || []); if (el.checked) lists[el.name].push(el.value); }
      else if (el.type === 'checkbox') out[el.name] = el.checked;
      else if (el.dataset.csv !== undefined) out[el.name] = el.value.split(',').map(function (s) { return s.trim(); }).filter(Boolean).slice(0, 30);
      else out[el.name] = el.value.trim() === '' ? null : el.value.trim();
    });
    Object.keys(lists).forEach(function (k) { out[k] = lists[k]; });
    if (!out.needs_consent) { out.dietary = null; out.accessibility = null; }
    delete out.username;                                       // usernames are fixed once chosen
    return out;
  }
  function toggleNeeds() {
    var on = $('[name="needs_consent"]', PF).checked;
    $$('[data-needs]', PF).forEach(function (el) { el.disabled = !on; if (!on) el.value = ''; });
  }
  $('[name="needs_consent"]', PF).addEventListener('change', toggleNeeds);

  function syncForYou(p) {                                    // the profile's choices drive suggestions site-wide
    var l = local(), fy = p.for_you || {};
    var merged = { v: 1, interests: p.interests || [], travel: p.travel || 'anywhere', role: ROLE[p.status] || '',
                   learn: fy.learn !== undefined ? fy.learn : !!l.learn, model: fy.model || l.model };
    setLocal(merged);
    return merged;
  }
  function saveForYou() {                                     // and what the browser has learned goes back to the profile
    if (!profile || !session()) return Promise.resolve();
    var l = local();
    return api('POST', 'profile', { profile: { for_you: { learn: !!l.learn, model: l.model || null } } }).catch(function () {});
  }

  PF.addEventListener('submit', function (ev) {
    ev.preventDefault();
    var msg = $('[data-msg]', PF), data = collect();
    data.for_you = { learn: $('[name="learn_toggle"]', PF).checked, model: local().model || null };
    delete data.learn_toggle;
    api('POST', 'profile', { profile: data }).then(function (r) {
      profile = r.profile; syncForYou(profile); setMe(profile); meter(profile); dirty(false); say(msg, 'Saved.');
    }, function (e) { say(msg, 'Couldn’t save: ' + ((e && e.message) || 'please try again.'), true); });
  });

  function pendingNote(list, e) {
    list.innerHTML = '';
    var p = document.createElement('p'); p.className = 'empty';
    p.textContent = (e && e.error === 'pending') ? 'This opens once the committee has approved your account. We check new accounts every few days.'
      : ((e && e.message) || 'Couldn’t load this. Please try again.');
    list.appendChild(p);
  }
  function loadExclusives() {
    var list = $('[data-exclusives]');
    api('GET', 'exclusives').then(function (r) {
      list.textContent = '';
      if (!r.items.length) { list.innerHTML = '<p class="empty">Nothing here yet. Member exclusives (recordings, slides, early places and offers) will appear here.</p>'; return; }
      r.items.forEach(function (x) {
        var a = document.createElement('article'); a.className = 'paper';
        var tag = document.createElement('span'); tag.className = 'tag'; tag.textContent = x.kind; a.appendChild(tag);
        var h = document.createElement('h3'); h.textContent = x.title; a.appendChild(h);
        if (x.summary) { var s = document.createElement('p'); s.className = 'muted'; s.textContent = x.summary; a.appendChild(s); }
        if (x.body) { var b = document.createElement('p'); b.textContent = x.body; a.appendChild(b); }
        var go = document.createElement('p');
        if (x.link && /^https:\/\//.test(x.link)) {
          var l = document.createElement('a'); l.href = x.link; l.target = '_blank'; l.rel = 'noopener noreferrer'; l.textContent = 'Open'; go.appendChild(l);
        } else if (x.file) {
          var btn = document.createElement('button'); btn.type = 'button'; btn.className = 'btn btn-line'; btn.textContent = 'Download';
          btn.addEventListener('click', function () {
            btn.disabled = true;
            api('GET', 'file?id=' + x.id).then(function (blob) {
              var d = document.createElement('a'); d.href = URL.createObjectURL(blob); d.download = x.file; d.click();
              setTimeout(function () { URL.revokeObjectURL(d.href); }, 4000);
            }, function (e) { alert(e.message); }).then(function () { btn.disabled = false; });
          });
          go.appendChild(btn);
        }
        a.appendChild(go); list.appendChild(a);
      });
    }, function (e) { pendingNote(list, e); });
  }

  var dirData = null;
  function loadDirectory() {
    if (dirData) return;
    api('GET', 'directory').then(function (r) { dirData = r.people; drawDirectory(); }, function (e) { pendingNote($('[data-directory]'), e); });
  }
  function drawDirectory() {
    if (!dirData) return;
    var list = $('[data-directory]'), q = ($('[data-dir-search]').value || '').toLowerCase();
    var STATUS = { undergraduate: 'Undergraduate', msc: 'MSc student', pgr: 'PhD student', postdoc: 'Postdoc', staff: 'Staff', industry: 'Industry', other: '' };
    var MENTOR = { want: 'Would like a mentor', offer: 'Happy to mentor', both: 'Would like a mentor and happy to mentor' };
    list.textContent = '';
    var shown = dirData.filter(function (m) { return !q || JSON.stringify(m).toLowerCase().indexOf(q) >= 0; });
    if (!shown.length) { list.innerHTML = '<p class="empty">No one to show yet. Members appear here once they choose to be listed in their profile.</p>'; return; }
    shown.forEach(function (m) {
      var li = document.createElement('li');
      var h = document.createElement('h3'); h.textContent = m.full_name + (m.pronouns ? ' (' + m.pronouns + ')' : ''); li.appendChild(h);
      var role = document.createElement('p'); role.className = 'role';
      role.textContent = [STATUS[m.status], m.department || m.organisation].filter(Boolean).join(', '); li.appendChild(role);
      if (m.research_area) { var ra = document.createElement('p'); ra.textContent = m.research_area; li.appendChild(ra); }
      if (m.skills && m.skills.length) { var sk = document.createElement('p'); sk.className = 'small muted'; sk.textContent = 'Skills: ' + m.skills.join(', '); li.appendChild(sk); }
      if (MENTOR[m.mentoring]) { var me = document.createElement('p'); me.className = 'small'; me.textContent = MENTOR[m.mentoring]; li.appendChild(me); }
      var links = document.createElement('p'); links.className = 'small';
      if (m.linkedin && /^https:\/\/([a-z]+\.)?linkedin\.com\//.test(m.linkedin)) { var a = document.createElement('a'); a.href = m.linkedin; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.textContent = 'LinkedIn'; links.appendChild(a); }
      if (m.orcid) { var o = document.createElement('a'); o.href = 'https://orcid.org/' + m.orcid; o.target = '_blank'; o.rel = 'noopener noreferrer'; o.textContent = ' ORCID'; links.appendChild(o); }
      li.appendChild(links); list.appendChild(li);
    });
  }
  $('[data-dir-search]').addEventListener('input', drawDirectory);

  // account: download my data, change email or password, sign out, delete
  $('[data-download]').addEventListener('click', function () {
    var blob = new Blob([JSON.stringify({ account: account, profile: profile }, null, 2)], { type: 'application/json' });
    var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'my-ciynn-data.json'; a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
  });
  $('[data-email-change]').addEventListener('submit', function (ev) {
    ev.preventDefault();
    var f = ev.target, msg = $('[data-msg]', f), email = f.email.value.trim();
    api('POST', 'email', { email: email, password: f.password.value }).then(function () {
      f.reset(); account.email = email; $('[data-email-now]').textContent = email; say(msg, 'Email changed. Sign in with the new one from now on.');
    }, sayErr(msg));
  });
  $('[data-pass-change]').addEventListener('submit', function (ev) {
    ev.preventDefault();
    var f = ev.target, msg = $('[data-msg]', f);
    if (f.password.value.length < 10) { say(msg, 'Choose a password of at least 10 characters.', true); return; }
    api('POST', 'password', { current: f.current.value, password: f.password.value }).then(function (r) {
      setSession(r); f.reset(); say(msg, 'Password changed. Any other devices have been signed out.');
    }, sayErr(msg));
  });
  $$('[data-signout]').forEach(function (b) {
    b.addEventListener('click', function () {
      saveForYou().then(function () { return api('POST', 'logout', {}).catch(function () {}); })
        .then(function () { setSession(null); profile = null; setMe(null); show('out'); });
    });
  });
  $('[data-delete]').addEventListener('submit', function (ev) {
    ev.preventDefault();
    var f = ev.target, msg = $('[data-msg]', f);
    api('POST', 'delete', { password: f.password.value }).then(function () {
      try { localStorage.removeItem(KEY); } catch (e) {}
      setSession(null); profile = null; setMe(null); show('out');
      say($('[data-out-msg]'), 'Your account and everything in it have been deleted.');
    }, sayErr(msg));
  });

  // ---------------------------------------------------------------- start
  function start() {
    if (resetToken) { show('recover'); return; }
    if (!session()) { profile = null; setMe(null); show('out'); return; }
    api('GET', 'me').then(function (r) {
      profile = r.profile; account = r.account; fill(profile); setMe(profile);
      var merged = syncForYou(profile);
      $('[name="learn_toggle"]', PF).checked = !!merged.learn;
      $('[data-email-now]').textContent = account.email;
      $$('[data-pending]').forEach(function (el) { el.classList.toggle('hidden', !!account.approved); });
      var st = $('[data-status]'); st.textContent = account.approved ? 'Member' : 'Waiting for approval'; st.classList.toggle('wait', !account.approved);
      dirData = null;
      if (/[?&]next=play\b/.test(location.search)) { location.href = 'play.html'; return; }   // came from the game
      show('in');
      saveForYou();
    }, function (e) {
      if (!session()) { setMe(null); show('out'); return; }
      show('out'); say($('[data-out-msg]'), (e && e.message) || 'Couldn’t load your profile. Please try again shortly.', true);
    });
  }
  window.addEventListener('pagehide', saveForYou);
  start();
})();
