// Chadwick Institute Young Nuclear Network website: menu, list filters, search and copy buttons.
// No tracking, no cookies, and nothing is sent anywhere. Local storage holds only the For you choices and, for
// members, the sign-in token members.js saves; this file only reads it to show the profile button.
(function () {
  'use strict';

  // Header button: "Join or sign in" when signed out, the member's profile when signed in
  var join = document.querySelector('.nav .join[data-auth]');
  function paintAccount() {
    if (!join) return;
    var s = null, me = {};
    try { s = JSON.parse(localStorage.getItem(join.dataset.auth)); } catch (e) {}
    try { me = JSON.parse(localStorage.getItem('ciynn-me')) || {}; } catch (e) {}
    var signedIn = !!(s && s.token && s.expires * 1000 > Date.now());
    join.textContent = '';
    join.classList.toggle('me', signedIn);
    if (join.dataset.href) join.setAttribute('href', signedIn ? join.dataset.href.replace(/join(\.html)?$/, 'members') : join.dataset.href);
    if (!signedIn) { join.textContent = join.dataset.label; join.removeAttribute('aria-label'); return; }
    var name = me.name || '';
    var first = name.split(' ')[0] || 'My profile';
    var initials = name.split(/\s+/).filter(Boolean).map(function (w) { return w.charAt(0); }).join('').slice(0, 2).toUpperCase() || '?';
    var av = document.createElement('span'); av.className = 'avatar'; av.setAttribute('aria-hidden', 'true'); av.textContent = initials;
    var lab = document.createElement('span'); lab.textContent = first;
    join.appendChild(av); join.appendChild(lab);
    join.setAttribute('aria-label', 'Your profile' + (name ? ' (' + name + ')' : ''));
  }
  paintAccount();
  document.addEventListener('ciynn-auth', paintAccount);           // sign in or out on the members page
  window.addEventListener('storage', paintAccount);                // or in another tab

  // Mobile menu
  var btn = document.querySelector('.menu-btn'), nav = document.getElementById('nav');
  if (btn && nav) {
    btn.addEventListener('click', function () {
      var open = nav.classList.toggle('open');
      btn.setAttribute('aria-expanded', String(open));
      btn.textContent = open ? 'Close' : 'Menu';
    });
  }

  // The lists are rebuilt once a week, so drop anything that has finished since, and any month left empty
  var d0 = new Date(), today = d0.getFullYear() + '-' + ('0' + (d0.getMonth() + 1)).slice(-2) + '-' + ('0' + d0.getDate()).slice(-2);
  document.querySelectorAll('[data-end]').forEach(function (r) { if (r.dataset.end < today) r.parentNode.removeChild(r); });
  document.querySelectorAll('[data-month-head]').forEach(function (h) {
    if (!document.querySelector('[data-month="' + h.dataset.monthHead + '"]')) h.parentNode.removeChild(h);
  });

  // Long lists: <div data-more="3"> shows the first three rows and a button for the rest
  document.querySelectorAll('[data-more]').forEach(function (list) {
    var keep = parseInt(list.dataset.more, 10) || 3;
    var rows = Array.prototype.filter.call(list.children, function (r) { return r.classList.contains('row'); });
    if (rows.length <= keep) return;
    var rest = rows.slice(keep), btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn btn-line see-more';
    function fold(on) {
      rest.forEach(function (r) { r.classList.toggle('folded', on); });
      btn.textContent = on ? 'See ' + rest.length + ' more' : 'Show fewer';
      btn.setAttribute('aria-expanded', on ? 'false' : 'true');
    }
    btn.addEventListener('click', function () {
      var open = btn.getAttribute('aria-expanded') === 'true';
      fold(open);
      if (open) list.scrollIntoView({ block: 'nearest' });
      else rest[0].querySelector('a') && rest[0].querySelector('a').focus({ preventScroll: true });
    });
    list.parentNode.insertBefore(btn, list.nextSibling);
    fold(true);
  });

  // Filterable lists: <div data-filter-list> with a drop-down (select[data-filter]) and rows (data-tags),
  // an optional search box (data-search) and month headings (data-month) that hide when empty
  document.querySelectorAll('[data-filter-list]').forEach(function (box) {
    var pick = box.querySelector('select[data-filter]'), rows = box.querySelectorAll('[data-tags]');
    var months = box.querySelectorAll('[data-month-head]'), search = box.querySelector('[data-search]');
    var shown = box.querySelector('[data-shown]'), none = box.querySelector('[data-none]');
    var value = 'all', place = '';
    // data-fold="3": show the first three matching rows, with a button for the rest
    var fold = parseInt(box.dataset.fold, 10) || 0, expanded = false, foldBtn = null;
    if (fold) {
      foldBtn = document.createElement('button');
      foldBtn.type = 'button';
      foldBtn.className = 'btn btn-line see-more';
      foldBtn.addEventListener('click', function () {
        expanded = !expanded;
        apply();
        if (!expanded) box.scrollIntoView({ block: 'nearest' });
      });
      var anchor = box.querySelector('[data-none]');
      if (anchor) anchor.parentNode.insertBefore(foldBtn, anchor); else box.appendChild(foldBtn);
    }
    var dots = box.querySelectorAll('[data-place-btn]'), note = box.querySelector('[data-place-note]');
    function apply() {
      var q = search ? search.value.trim().toLowerCase() : '', n = 0, live = {};
      rows.forEach(function (r) {
        var byField = (value === 'all' || r.dataset.tags.split(' ').indexOf(value) >= 0) &&
                      (!q || r.textContent.toLowerCase().indexOf(q) >= 0);
        var on = byField && (!place || r.dataset.place === place);
        if (byField && r.dataset.place) live[r.dataset.place] = true;
        r.classList.toggle('hidden', !on);
        if (on) n++;
      });
      // map: dim places with nothing under the current field and search; mark the chosen one
      dots.forEach(function (d) {
        d.classList.toggle('dim', !live[d.dataset.placeBtn]);
        d.classList.toggle('on', d.dataset.placeBtn === place);
      });
      if (note) note.classList.toggle('hidden', !place);
      if (fold) {
        var vis = Array.prototype.filter.call(rows, function (r) { return !r.classList.contains('hidden'); });
        vis.forEach(function (r, i) { r.classList.toggle('folded', !expanded && i >= fold); });
        foldBtn.hidden = vis.length <= fold;
        foldBtn.textContent = expanded ? 'Show fewer' : 'See ' + (vis.length - fold) + ' more';
        foldBtn.setAttribute('aria-expanded', expanded ? 'true' : 'false');
      }
      var narrowed = value !== 'all' || !!q;
      months.forEach(function (m) {
        var has = !!box.querySelector('[data-month="' + m.dataset.monthHead + '"]:not(.hidden):not(.folded)');
        m.classList.toggle('hidden', !has);
        if (m.tagName === 'DETAILS' && narrowed) m.open = has;     // drop-downs open to show what matched
      });
      if (shown) shown.textContent = n;
      if (none) none.classList.toggle('hidden', n > 0);
    }
    if (pick) pick.addEventListener('change', function () { value = pick.value; apply(); });
    if (search) search.addEventListener('input', apply);
    dots.forEach(function (d) {
      d.addEventListener('click', function (ev) {
        ev.preventDefault();
        place = place === d.dataset.placeBtn ? '' : d.dataset.placeBtn;     // a second click shows every place again
        if (note) note.querySelector('[data-place-name]').textContent = d.dataset.label;
        apply();
        var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        if (place && note) note.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'nearest' });
      });
    });
    var clear = box.querySelector('[data-place-clear]');
    if (clear) clear.addEventListener('click', function () { place = ''; apply(); });
    apply();                                               // counts and month headings after the clear-out above
  });

  // Email forms: on Send, check the boxes, then open the visitor's email app with the message written out.
  // The page itself sends and stores nothing: the visitor sees the email and sends it themselves.
  function copyText(text, button) {
    var done = function () {
      var t = button.dataset.label || button.textContent; button.dataset.label = t;
      button.textContent = 'Copied'; button.classList.add('done');
      setTimeout(function () { button.textContent = t; button.classList.remove('done'); }, 1800);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { window.prompt('Copy this message:', text); });
    } else { window.prompt('Copy this message:', text); }
  }
  // Site forms. With data-api the answers are posted to the network's form server; if that fails (or there is
  // no data-api) the visitor's email app opens with the message filled in instead.
  document.querySelectorAll('[data-mailform]').forEach(function (form) {
    var message = '';
    var inputs = function () {
      return Array.prototype.filter.call(form.querySelectorAll('input, select, textarea'), function (el) { return !el.closest('.hp'); });
    };
    var answers = function () {
      var out = [], seen = {};
      inputs().forEach(function (el) {
        var name = el.name;
        if (!name || seen[name]) return;
        if (el.type === 'checkbox' && el.closest('.boxes')) {
          seen[name] = true;
          var ticked = Array.prototype.map.call(form.querySelectorAll('.boxes input[name="' + CSS.escape(name) + '"]:checked'), function (c) { return c.value; });
          out.push([name, ticked.join(', '), 'list']);
        } else if (el.type === 'radio') {
          seen[name] = true;
          var on = form.querySelector('input[type=radio][name="' + CSS.escape(name) + '"]:checked');
          out.push([name, on ? on.value : '', 'text']);
        } else if (el.type === 'checkbox') {
          out.push([name, el.checked ? 'Yes' : 'No', 'agree']);
        } else {
          out.push([name, el.value.trim(), 'text']);
        }
      });
      return out;
    };
    var byEmail = function (list, fallback) {
      var lines = list.map(function (a) {
        return a[2] === 'agree' ? (a[1] === 'Yes' ? '[x] ' : '[ ] ') + a[0] : a[0] + ': ' + (a[1] || '-');
      });
      var who = form.querySelector('[name="' + CSS.escape(form.dataset.subjectField) + '"]');
      var subject = form.dataset.subject + (who && who.value.trim() ? ': ' + who.value.trim() : '');
      message = lines.join('\n') + '\n\n(Sent from the network website.)';
      var box = form.querySelector('[data-sent]');
      box.querySelector('[data-sent-fallback]').classList.toggle('hidden', !fallback);
      box.classList.remove('hidden');
      window.location.href = 'mailto:' + form.dataset.to + '?subject=' + encodeURIComponent(subject) +
        '&body=' + encodeURIComponent(message);
      form.dataset.lastSubject = subject;
    };
    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      var bad = [];
      inputs().forEach(function (el) {
        var field = el.closest('.field, .agree');
        var ok = el.checkValidity();
        if (field) field.classList.toggle('invalid', !ok);
        if (!ok) bad.push(el);
      });
      form.querySelectorAll('[data-need-one]').forEach(function (set) {   // a required tick-list: at least one box
        var ok = !!set.querySelector('input:checked');
        set.classList.toggle('invalid', !ok);
        if (!ok) bad.push(set.querySelector('input'));
      });
      var err = form.querySelector('[data-error]');
      err.textContent = 'Please fill in the boxes marked in gold.';
      err.classList.toggle('hidden', bad.length === 0);
      if (bad.length) { bad[0].focus(); return; }
      var list = answers();
      if (!form.dataset.api) { byEmail(list, false); return; }

      var button = form.querySelector('button[type="submit"]'), label = button.textContent;
      button.disabled = true; button.textContent = 'Sending...';
      var fields = {};
      list.forEach(function (a) { fields[a[0]] = a[1]; });
      var trap = form.querySelector('.hp input');
      fetch(form.dataset.api, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, mode: 'cors', credentials: 'omit',
        body: JSON.stringify({ form: form.dataset.form, fields: fields, website: trap ? trap.value : '', ms: Math.round(performance.now()) })
      }).then(function (r) { return r.json().catch(function () { return { ok: false }; }); })
        .then(function (res) {
          button.disabled = false; button.textContent = label;
          if (res.ok) {
            form.querySelectorAll('.grid, .actions, .muted, [data-error], [data-sent]').forEach(function (x) { x.classList.add('hidden'); });
            var done = form.querySelector('[data-sent-api]');
            done.classList.remove('hidden'); done.focus();
            form.scrollIntoView({ block: 'nearest' });
          } else if (res.error === 'email') {
            err.textContent = 'Please check your email address.'; err.classList.remove('hidden');
          } else if (res.error === 'fast') {
            err.textContent = 'That was very quick! Please check your answers and press the button again.'; err.classList.remove('hidden');
          } else {
            byEmail(list, true);
          }
        }, function () { button.disabled = false; button.textContent = label; byEmail(list, true); });
    });
    var copy = form.querySelector('[data-copy-form]');
    if (copy) copy.addEventListener('click', function () {
      copyText('To: ' + form.dataset.to + '\nSubject: ' + (form.dataset.lastSubject || form.dataset.subject) + '\n\n' + message, copy);
    });
    form.addEventListener('input', function (ev) {
      var field = ev.target.closest('.invalid');
      if (field && (ev.target.checkValidity() && (!field.hasAttribute('data-need-one') || field.querySelector('input:checked')))) field.classList.remove('invalid');
    });
  });

  // News preview: clicking a headline from another site opens a card with its source and a link to the full story.
  // Ctrl/Cmd/Shift-click and middle-click still go straight to the story; without this script the link just works.
  var sd = document.querySelector('[data-story-dialog]');
  if (sd && typeof sd.showModal === 'function') {
    var q = function (k) { return sd.querySelector('[data-sd-' + k + ']'); };
    document.addEventListener('click', function (ev) {
      var a = ev.target.closest && ev.target.closest('a[data-preview]');
      if (!a || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey || ev.button !== 0) return;
      ev.preventDefault();
      var src = a.dataset.source || 'the publisher';
      q('title').textContent = a.textContent;
      q('source').textContent = src;
      q('topics').textContent = a.dataset.topics || '';
      q('date').textContent = a.dataset.date || '';
      q('place').textContent = a.dataset.place || '';
      ['topics', 'date', 'place'].forEach(function (k) { q(k).classList.toggle('hidden', !q(k).textContent); });
      var link = q('link'); link.href = a.href; link.textContent = 'Read the full story on ' + src + '\u2019s website';
      var img = a.dataset.img || '';
      q('fig').classList.toggle('hidden', !img);
      if (img) q('img').src = /^https?:/.test(img) ? img : new URL(img, document.baseURI).href;
      q('credit').textContent = a.dataset.credit || '';
      q('credit').classList.toggle('hidden', !a.dataset.credit);
      sd.showModal();
      link.focus();
    });
    q('close').addEventListener('click', function () { sd.close(); });
    sd.addEventListener('click', function (ev) { if (ev.target === sd) sd.close(); });   // click outside the card
    q('img').addEventListener('error', function () { q('fig').classList.add('hidden'); });
  }

  // News pictures are shown from the publishers' sites: if one fails, use our own photo instead
  document.querySelectorAll('img[data-fallback]').forEach(function (img) {
    var swap = function () { if (img.dataset.fallback) { img.src = img.dataset.fallback; img.removeAttribute('data-fallback'); } };
    img.addEventListener('error', swap);
    if (img.complete && img.naturalWidth === 0) swap();
  });

  // Zoomable map: wheel or pinch to zoom, drag to move, buttons for keyboard and phones. Markers keep their
  // size on screen as you zoom, so close-together places separate.
  document.querySelectorAll('svg[data-zoomable]').forEach(function (svg) {
    var frame = svg.parentNode, box = svg.getAttribute('viewBox').split(/[\s,]+/).map(Number);
    var W = box[2], H = box[3], vb = { x: 0, y: 0, w: W, h: H }, MAX = +svg.dataset.maxZoom || 8;
    var sized = svg.querySelectorAll('[data-r], [data-fs]'), pending = false, dragged = false;
    function draw() {
      pending = false;
      svg.setAttribute('viewBox', vb.x + ' ' + vb.y + ' ' + vb.w + ' ' + vb.h);
      var k = W / vb.w, s = 1 / Math.pow(k, +svg.dataset.markerExp || 0.75);   // markers shrink a little less than the map grows
      sized.forEach(function (el) {
        if (el.dataset.r) el.setAttribute('r', (el.dataset.r * s).toFixed(2));
        if (el.dataset.fs) el.style.fontSize = (el.dataset.fs * s).toFixed(2) + 'px';
      });
      svg.querySelectorAll('text[data-dy]').forEach(function (t) {
        t.setAttribute('transform', 'translate(0 ' + (-(t.dataset.dy) * (1 - s)).toFixed(2) + ')');
      });
      svg.style.touchAction = k > 1.01 ? 'none' : 'pan-y';   // at full size, let the page scroll over the map
      frame.classList.toggle('zoomed', k > 1.01);
    }
    function redraw() { if (!pending) { pending = true; requestAnimationFrame(draw); } }
    function clamp() {
      vb.w = Math.min(W, Math.max(W / MAX, vb.w)); vb.h = vb.w * H / W;
      vb.x = Math.min(W - vb.w, Math.max(0, vb.x)); vb.y = Math.min(H - vb.h, Math.max(0, vb.y));
    }
    function point(cx, cy) {                               // screen point -> map coordinates
      var r = svg.getBoundingClientRect();
      return { x: vb.x + (cx - r.left) / r.width * vb.w, y: vb.y + (cy - r.top) / r.height * vb.h, fx: (cx - r.left) / r.width, fy: (cy - r.top) / r.height };
    }
    function zoomAt(factor, cx, cy) {
      var r = svg.getBoundingClientRect();
      var p = cx === undefined ? { x: vb.x + vb.w / 2, y: vb.y + vb.h / 2, fx: .5, fy: .5 } : point(cx, cy);
      vb.w /= factor; vb.h = vb.w * H / W;
      vb.x = p.x - p.fx * vb.w; vb.y = p.y - p.fy * vb.h;
      clamp(); redraw();
    }
    svg.addEventListener('wheel', function (ev) {
      if (!ev.ctrlKey && W / vb.w <= 1.01 && ev.deltaY > 0) return;   // zooming out at full size: scroll the page
      ev.preventDefault();
      zoomAt(Math.exp(-ev.deltaY * (ev.deltaMode ? 0.05 : 0.0018)), ev.clientX, ev.clientY);
    }, { passive: false });
    var pointers = {}, last = null, pinch = null, startXY = null;
    svg.addEventListener('pointerdown', function (ev) {
      pointers[ev.pointerId] = ev; dragged = false; startXY = [ev.clientX, ev.clientY];
      var ids = Object.keys(pointers);
      if (ids.length === 2) {
        var a = pointers[ids[0]], b = pointers[ids[1]];
        pinch = { d: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) };
      } else { last = [ev.clientX, ev.clientY]; }
    });
    svg.addEventListener('pointermove', function (ev) {
      if (!pointers[ev.pointerId]) return;
      pointers[ev.pointerId] = ev;
      var ids = Object.keys(pointers);
      if (ids.length === 2 && pinch) {
        var a = pointers[ids[0]], b = pointers[ids[1]], d = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
        if (d > 0) zoomAt(d / pinch.d, (a.clientX + b.clientX) / 2, (a.clientY + b.clientY) / 2);
        pinch.d = d; dragged = true; return;
      }
      if (!last || W / vb.w <= 1.01) return;
      if (Math.hypot(ev.clientX - startXY[0], ev.clientY - startXY[1]) > 4) {
        if (!dragged) svg.setPointerCapture(ev.pointerId);
        dragged = true;
      }
      if (!dragged) return;
      var r = svg.getBoundingClientRect();
      vb.x -= (ev.clientX - last[0]) / r.width * vb.w; vb.y -= (ev.clientY - last[1]) / r.height * vb.h;
      last = [ev.clientX, ev.clientY]; clamp(); redraw();
    });
    function up(ev) { delete pointers[ev.pointerId]; if (Object.keys(pointers).length < 2) pinch = null; last = null; }
    svg.addEventListener('pointerup', up); svg.addEventListener('pointercancel', up);
    svg.addEventListener('click', function (ev) { if (dragged) { ev.preventDefault(); ev.stopPropagation(); dragged = false; } }, true);
    frame.querySelectorAll('[data-zoom]').forEach(function (b) {
      b.addEventListener('click', function () {
        if (b.dataset.zoom === 'in') zoomAt(1.8);
        else if (b.dataset.zoom === 'out') zoomAt(1 / 1.8);
        else if (b.dataset.view) {                         // a preset area, e.g. the UK: "x y w h" in map units
          var v = b.dataset.view.split(' ').map(Number), w = Math.max(v[2], v[3] * W / H);
          vb = { x: v[0] + v[2] / 2 - w / 2, y: v[1] + v[3] / 2 - w * H / W / 2, w: w, h: w * H / W }; clamp(); redraw();
        }
        else { vb = { x: 0, y: 0, w: W, h: H }; redraw(); }
      });
    });
    // On a phone the whole world is too small to tap, so start framed on the conference dots
    if (svg.getBoundingClientRect().width < 640) {
      try {
        var xs = [], ys = [];                                 // dot centres; the outer tenth either side is left out
        svg.querySelectorAll('.dot').forEach(function (d) { var b = d.getBBox(); xs.push(b.x + b.width / 2); ys.push(b.y + b.height / 2); });
        xs.sort(function (a, b) { return a - b; }); ys.sort(function (a, b) { return a - b; });
        var q = function (v, f) { return v[Math.min(v.length - 1, Math.max(0, Math.round(f * (v.length - 1))))]; };
        var x0 = q(xs, .1), x1 = q(xs, .9), y0 = q(ys, .1), y1 = q(ys, .9);
        if (xs.length > 2 && x1 > x0) {
          var k = Math.min(3, W / ((x1 - x0) * 1.3), H / ((y1 - y0) * 1.6 + 1));
          if (k > 1.2) { vb.w = W / k; vb.h = H / k; vb.x = (x0 + x1) / 2 - vb.w / 2; vb.y = (y0 + y1) / 2 - vb.h / 2; clamp(); draw(); }
        }
      } catch (e) {}
    }
    // facility layers on and off
    var fig = frame.closest('figure') || document;
    fig.querySelectorAll('[data-fac-toggle]').forEach(function (cb) {
      cb.addEventListener('change', function () {
        var g = svg.querySelector('[data-fac="' + cb.dataset.facToggle + '"]');
        if (g) g.classList.toggle('hidden', !cb.checked);
      });
    });
    draw();
  });

  // "For you": suggestions from what the visitor told us, or (if they opted in) what they open. Everything is kept
  // in this browser's local storage under one key; nothing is sent anywhere. "Forget me" removes it.
  var KEY = 'ciynn-for-you', css = document.querySelector('link[href$="assets/style.css"]');
  var root = css ? css.getAttribute('href').replace('assets/style.css', '') : '';     // '' or '../' on sub-pages
  function loadPrefs() { try { return JSON.parse(localStorage.getItem(KEY)) || null; } catch (e) { return null; } }
  function savePrefs(p) { try { localStorage.setItem(KEY, JSON.stringify(p)); return true; } catch (e) { return false; } }
  function forget() { try { localStorage.removeItem(KEY); } catch (e) {} }
  var prefs = loadPrefs();
  var NEAR = { uk: ['uk', 'online'], europe: ['uk', 'europe', 'online'], online: ['online'] };
  var ROLE_WORDS = { undergrad: /student|undergraduate|summer school|school on|graduate|careers?|ygn/i,
                     pgr: /phd|school|workshop|symposium|conference|student|early.career/i,
                     postdoc: /conference|symposium|workshop|fellowship|congress/i,
                     industry: /industry|supply chain|ygn|networking|nuclear institute|nia|professional/i,
                     staff: /conference|symposium|congress|workshop/i };

  // The learning model: online logistic regression, trained in this browser on what the visitor opens.
  // Features: the item's fields, kind, organiser, region and title words. An item they open is a positive example;
  // items they passed over just above it in the same list are (weaker) negative ones. Predictions are the
  // probability that they would open an item, and feed into the suggestion score.
  var STOP = /^(with|from|into|your|their|this|that|what|about|annual|international|conference|meeting|event|events|session|2026|2027|2028|part|online|webinar|series|introduction|intro)$/;
  function tokens(t) {
    return ((t || '').toLowerCase().match(/[a-z][a-z-]{3,}/g) || []).filter(function (w, i, all) {
      return !STOP.test(w) && all.indexOf(w) === i;
    }).slice(0, 12);
  }
  function feats(o) {
    var x = ['b'];
    (o.fields || []).forEach(function (f) { if (f) x.push('f:' + f); });
    if (o.kind) x.push('k:' + o.kind);
    if (o.org) x.push('o:' + o.org.split(' / ')[0]);
    if (o.region) x.push('r:' + o.region);
    tokens(o.title).forEach(function (w) { x.push('w:' + w); });
    return x.filter(function (f, i, all) { return all.indexOf(f) === i; });
  }
  function model() {
    prefs.model = prefs.model || { w: { b: -1 }, pos: 0, neg: 0 };    // starts believing most things won't interest them
    return prefs.model;
  }
  function predict(m, x) {
    var z = 0;
    x.forEach(function (f) { z += m.w[f] || 0; });
    return 1 / (1 + Math.exp(-z));
  }
  function learn(m, x, y, rate) {
    var g = (y - predict(m, x)) * rate / Math.sqrt(x.length);
    x.forEach(function (f) { m.w[f] = (m.w[f] || 0) * 0.999 + g; });   // small decay keeps old habits from dominating
    if (y) m.pos++; else m.neg++;
    var keys = Object.keys(m.w);
    if (keys.length > 600) {                                         // keep the model small
      keys.sort(function (a, b) { return Math.abs(m.w[b]) - Math.abs(m.w[a]); });
      keys.slice(600).forEach(function (k) { if (k !== 'b') delete m.w[k]; });
    }
  }
  function trained() { return prefs && prefs.learn && prefs.model && prefs.model.pos >= 2; }

  function score(item, p, fieldNames, now) {
    var why = [], s = 0, interests = p.interests || [], liked = false;
    item.fields.filter(function (f, i, all) { return all.indexOf(f) === i; }).forEach(function (f) {
      if (interests.indexOf(f) >= 0) { s += 3; why.push(fieldNames[f] || f); }
    });
    if (trained()) {
      var q = predict(p.model, feats(item));
      s += 6 * (q - 0.3);
      liked = q > 0.55;
      if (liked) why.push('like things you’ve opened');
    }
    if (s <= 0 && !liked && item.kind !== 'ours') return null;  // nothing in common: don't suggest it
    var near = NEAR[p.travel];
    if (near && near.indexOf(item.region) < 0) return null;     // somewhere they said they wouldn't go
    if (item.kind === 'ours') { s += 2; why.unshift('our own event'); }
    if (p.role && ROLE_WORDS[p.role] && ROLE_WORDS[p.role].test(item.title)) s += 1;
    if (item.start) {
      var days = (new Date(item.start) - now) / 864e5, left = (new Date(item.end || item.start) - now) / 864e5;
      if (left < -1 && item.kind !== 'news') return null;          // over (a conference that is still running stays)
      if (item.kind === 'news') s += days > -21 ? 0.5 : -1;
      else if (days < 45) { s += 1; why.push('coming up soon'); }
    }
    return { s: s, why: why };
  }

  // In plain words: what the model has learned so far (shown on the For you page)
  function describeModel(fieldNames) {
    if (!trained()) return '';
    var KINDS = { conference: 'conferences', event: 'events', opportunity: 'opportunities', news: 'news', ours: 'our own events' };
    var REG = { uk: 'the UK', europe: 'Europe', namerica: 'North America', world: 'further afield', online: 'online events' };
    var top = Object.keys(prefs.model.w).filter(function (k) { return k !== 'b' && prefs.model.w[k] > 0.15; })
      .sort(function (a, b) { return prefs.model.w[b] - prefs.model.w[a]; }).slice(0, 6).map(function (k) {
        var v = k.slice(2);
        return { f: fieldNames[v] ? fieldNames[v].toLowerCase() : v, k: KINDS[v] || v, o: v, r: REG[v] || v, w: '“' + v + '”' }[k[0]];
      });
    return top.length ? 'Learned so far from ' + prefs.model.pos + ' things you’ve opened: you lean towards ' + top.join(', ') + '.' : '';
  }

  function renderSuggestions(data) {
    var lists = document.querySelectorAll('[data-suggestions]');
    if (!lists.length) return;
    var ready = prefs && ((prefs.interests && prefs.interests.length) || trained());
    document.querySelectorAll('[data-foryou-invite]').forEach(function (el) { el.classList.toggle('hidden', !!ready); });
    document.querySelectorAll('[data-foryou-home]').forEach(function (el) { el.classList.toggle('hidden', !ready); });
    lists.forEach(function (list) {
      list.textContent = '';
      if (!ready) {
        if (list.closest('[data-foryou-page]')) list.innerHTML = '<p class="note">Choose a few interests above and we’ll suggest things here.</p>';
        return;
      }
      var learned = document.querySelector('[data-learned]');
      if (learned) learned.textContent = describeModel(data.fields);
      var now = new Date(), picks = [];
      var kinds = list.dataset.kinds ? list.dataset.kinds.split(' ') : null;   // e.g. only news on the News page
      data.items.forEach(function (it) {
        if (kinds && kinds.indexOf(it.kind) < 0) return;
        var r = score(it, prefs, data.fields, now); if (r) picks.push({ it: it, r: r });
      });
      picks.sort(function (a, b) { return b.r.s - a.r.s || (a.it.start || '9').localeCompare(b.it.start || '9'); });
      picks = picks.slice(0, +list.dataset.limit || 10);
      if (!picks.length) {
        list.innerHTML = '<p class="empty">Nothing matches right now. Try adding an interest, or travelling a bit further.</p>';
        return;
      }
      var KIND = { ours: 'Our event', event: 'Event', conference: 'Conference', opportunity: 'Opportunity', news: 'Our news' };
      picks.forEach(function (p) {
        var it = p.it, a = document.createElement('article'), url = /^https?:/.test(it.url) ? it.url : root + it.url;
        a.className = 'row suggestion';
        var d = it.start ? new Date(it.start + 'T12:00:00') : null;
        var box = document.createElement('div'); box.className = 'date'; box.setAttribute('aria-hidden', 'true');
        box.innerHTML = d ? '<b></b><span></span>' : '<b>&middot;</b><span></span>';
        if (d) { box.querySelector('b').textContent = d.getDate(); box.querySelector('span').textContent = d.toLocaleString('en-GB', { month: 'short' }); }
        var body = document.createElement('div'), h = document.createElement('h3'), link = document.createElement('a');
        link.href = url; link.textContent = it.title; link.dataset.fields = it.fields.join(' ');
        link.dataset.kind = it.kind; link.dataset.org = it.org || ''; link.dataset.region = it.region || '';
        if (/^https?:/.test(it.url)) { link.target = '_blank'; link.rel = 'noopener noreferrer'; }
        h.appendChild(link);
        var meta = document.createElement('div'); meta.className = 'meta';
        var kind = document.createElement('span'); kind.className = 'org';
        kind.textContent = it.kind === 'news' && /^https?:/.test(it.url) ? 'News' : (KIND[it.kind] || it.kind); meta.appendChild(kind);
        if (it.kind === 'news' && /^https?:/.test(it.url)) {        // other sites' news: the source shows in the preview
          link.dataset.preview = ''; link.dataset.source = it.org || '';
          if (d) link.dataset.date = d.toLocaleString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
        }
        if (it.place) { var pl = document.createElement('span'); pl.textContent = it.place; meta.appendChild(pl); }
        if (p.r.why.length) { var w = document.createElement('span'); w.className = 'why'; w.textContent = 'Because: ' + p.r.why.slice(0, 2).join(', '); meta.appendChild(w); }
        body.appendChild(h); body.appendChild(meta);
        a.appendChild(box); a.appendChild(body); list.appendChild(a);
      });
    });
  }

  function markRows() {                          // "Suits you" on rows elsewhere on the site
    if (!prefs || !prefs.interests || !prefs.interests.length) return;
    document.querySelectorAll('.row[data-fields]').forEach(function (r) {
      var hit = r.dataset.fields.split(' ').some(function (f) { return prefs.interests.indexOf(f) >= 0; });
      if (hit && !r.querySelector('.suits')) {
        var m = document.createElement('span'); m.className = 'suits'; m.textContent = 'Suits you';
        var meta = r.querySelector('.meta'); if (meta) meta.insertBefore(m, meta.firstChild);
      }
    });
  }

  // learning (opt-in): what the visitor opens trains the model; what they passed over just above it counts against
  var PAGE_KIND = /conferences/.test(location.pathname) ? 'conference' : /opportunities/.test(location.pathname) ? 'opportunity'
    : /news/.test(location.pathname) ? 'news' : 'event';
  function rowItem(row, link) {
    link = link || row.querySelector('h3 a');
    var src = link && link.dataset.fields !== undefined ? link : row;
    var orgEl = row.querySelector('.org');
    return { title: link ? link.textContent : '', fields: (src.dataset.fields || '').split(' '),
             kind: (link && link.dataset.kind) || PAGE_KIND,
             org: (link && link.dataset.org) || (orgEl && !row.classList.contains('suggestion') ? orgEl.textContent : ''),
             region: (link && link.dataset.region) || row.dataset.region || '' };
  }
  document.addEventListener('click', function (ev) {
    if (!prefs || !prefs.learn) return;
    var a = ev.target.closest && ev.target.closest('a');
    var row = a && a.closest('.row');
    if (!row || !(a.dataset.fields !== undefined || row.dataset.fields !== undefined)) return;
    var m = model();
    learn(m, feats(rowItem(row, a)), 1, 0.8);
    var rows = Array.prototype.slice.call(row.parentNode.querySelectorAll(':scope > .row:not(.hidden)'));
    rows.slice(Math.max(0, rows.indexOf(row) - 3), rows.indexOf(row)).forEach(function (r) {   // passed over
      learn(m, feats(rowItem(r)), 0, 0.25);
    });
    savePrefs(prefs);
  }, true);

  // the For you page: the settings form
  var form = document.querySelector('[data-prefs]');
  if (form) {
    var fld = function (n) { return form.querySelector('[name="' + n + '"]'); };
    if (prefs) {
      (prefs.interests || []).forEach(function (v) { var c = form.querySelector('input[name="interest"][value="' + v + '"]'); if (c) c.checked = true; });
      if (prefs.role) fld('role').value = prefs.role;
      if (prefs.travel) fld('travel').value = prefs.travel;
      fld('learn').checked = !!prefs.learn;
    }
    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      var p = { v: 1, interests: Array.prototype.map.call(form.querySelectorAll('input[name="interest"]:checked'), function (c) { return c.value; }),
                role: fld('role').value, travel: fld('travel').value, learn: fld('learn').checked,
                model: fld('learn').checked && prefs && prefs.model ? prefs.model : undefined };
      var ok = savePrefs(p); prefs = p;
      var msg = form.querySelector('[data-saved]');
      msg.textContent = ok ? 'Saved in this browser.' : 'This browser won’t let the site save anything (private mode?), so your choices last only until you leave the page.';
      msg.classList.remove('hidden');
      if (window.__forYouData) renderSuggestions(window.__forYouData);
    });
    form.querySelector('[data-forget]').addEventListener('click', function () {
      forget(); prefs = null; form.reset();
      var msg = form.querySelector('[data-saved]'); msg.textContent = 'Forgotten: nothing about you is stored in this browser now.'; msg.classList.remove('hidden');
      if (window.__forYouData) renderSuggestions(window.__forYouData);
    });
  }

  if (document.querySelector('[data-suggestions]')) {
    fetch(root + 'items.json').then(function (r) { return r.json(); }).then(function (data) {
      window.__forYouData = data; renderSuggestions(data);
    }).catch(function () {});
  }
  markRows();

  // Copy buttons next to an address shown as text
  document.querySelectorAll('[data-copy]').forEach(function (b) {
    b.addEventListener('click', function () {
      var text = b.dataset.copy, label = b.querySelector('span') || b, was = label.textContent;
      var done = function () { label.textContent = 'Copied'; b.classList.add('done'); setTimeout(function () { label.textContent = was; b.classList.remove('done'); }, 1800); };
      var fallback = function () {                         // no clipboard: select the address so it can be copied by hand
        var a = b.parentNode.querySelector('.mail-addr'); if (!a) return;
        var r = document.createRange(); r.selectNodeContents(a); var sel = getSelection(); sel.removeAllRanges(); sel.addRange(r);
      };
      if (navigator.clipboard) navigator.clipboard.writeText(text).then(done, fallback); else fallback();
    });
  });
})();

// Calendar: one month at a time (this month first), previous and next buttons, and ticks for what to show
(function () {
  'use strict';
  var cal = document.querySelector('[data-cal]');
  if (!cal) return;
  var months = [].slice.call(cal.querySelectorAll('.cal-month'));
  var i = 0;
  cal.classList.add('paged');
  function show(n) {
    i = Math.max(0, Math.min(months.length - 1, n));
    months.forEach(function (m, k) { m.classList.toggle('on', k === i); });
  }
  cal.addEventListener('click', function (ev) {
    var b = ev.target.closest('[data-cal-step]');
    if (!b) return;
    show(i + Number(b.getAttribute('data-cal-step')));
    var again = months[i].querySelector('[data-cal-step="' + b.getAttribute('data-cal-step') + '"]:not(:disabled)') ||
                months[i].querySelector('[data-cal-step]:not(:disabled)');
    if (again) again.focus();
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.target.closest('input, textarea, select')) return;
    if (ev.key === 'ArrowLeft') show(i - 1); else if (ev.key === 'ArrowRight') show(i + 1);
  });
  cal.querySelectorAll('[data-cal-kind]').forEach(function (box) {
    box.addEventListener('change', function () { cal.classList.toggle('no-' + box.getAttribute('data-cal-kind'), !box.checked); });
  });
  show(0);
})();

// A link to a closed drop-down (<details id>) opens it
(function () {
  function openHash() {
    var t = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (t && t.tagName === 'DETAILS') t.open = true;
  }
  window.addEventListener('hashchange', openHash);
  openHash();
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    if (!a) return;
    var t = document.getElementById(decodeURIComponent(a.getAttribute('href').slice(1)));
    if (t && t.tagName === 'DETAILS') t.open = true;
  });
})();
