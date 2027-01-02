/* Daily Nucleus (play.html). Today's puzzle is picked here from the date in London, so it changes at midnight
   without a rebuild. Progress and stats stay in this browser (localStorage); nothing is sent anywhere. */
(function () {
  'use strict';
  var root = document.getElementById('nucleus');
  var dataEl = document.getElementById('nucleus-data');
  if (!root || !dataEl) return;
  var D = JSON.parse(dataEl.textContent);
  var MAX_MISSES = 3, GEM_BONUS = 5, KEY = 'ciynn-nucleus';

  // ---------- dates (London)
  function londonParts(d) {
    var s = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit' }).format(d);
    var p = s.split('-');
    return [+p[0], +p[1], +p[2]];
  }
  function dayNumber(d) {
    var p = londonParts(d), s = D.start.split('-');
    return Math.round((Date.UTC(p[0], p[1] - 1, p[2]) - Date.UTC(+s[0], +s[1] - 1, +s[2])) / 864e5) + 1;
  }
  var today = Math.max(1, dayNumber(new Date()));
  function puzzleFor(day) { return D.puzzles[(day - 1) % D.puzzles.length]; }
  var P = puzzleFor(today);

  // ---------- saved state
  function load() { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) { /* private mode: play on */ } }
  var store = load();
  store.stats = store.stats || { played: 0, streak: 0, best: 0, isomers: 0, last: 0 };
  if (!store.game || store.game.day !== today || store.game.id !== P.id) store.game = { day: today, id: P.id, found: [], misses: 0, done: false };
  var G = store.game, S = store.stats;

  // ---------- matching
  function norm(s) { return s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z]/g, ''); }
  var bySymbol = {}, byName = {};
  D.symbols.forEach(function (sym, i) {
    bySymbol[sym.toLowerCase()] = sym;
    byName[D.names[i]] = sym;
    (D.aliases[sym] || []).forEach(function (a) { byName[a] = sym; });
  });
  function nameOf(sym) { var n = D.names[D.symbols.indexOf(sym)]; return n.charAt(0).toUpperCase() + n.slice(1); }
  function lev(a, b) {
    var m = a.length, n = b.length, row = [], i, j, prev, tmp;
    for (j = 0; j <= n; j++) row[j] = j;
    for (i = 1; i <= m; i++) {
      prev = row[0]; row[0] = i;
      for (j = 1; j <= n; j++) {
        tmp = row[j];
        row[j] = Math.min(row[j] + 1, row[j - 1] + 1, prev + (a[i - 1] === b[j - 1] ? 0 : 1));
        prev = tmp;
      }
    }
    return row[n];
  }
  // a word to an element symbol: symbol, name or alias, then near-miss spellings of names
  function element(word) {
    var w = norm(word);
    if (!w) return null;
    if (w.length <= 2 && bySymbol[w]) return bySymbol[w];
    if (byName[w]) return byName[w];
    if (bySymbol[w]) return bySymbol[w];
    if (w.length < 5) return null;
    var best = null, bestD = w.length >= 8 ? 2 : 1, tie = false;
    Object.keys(byName).forEach(function (n) {
      var d = lev(w, n);
      if (d < bestD) { best = byName[n]; bestD = d; tie = false; }
      else if (d === bestD && best && byName[n] !== best) tie = true;
    });
    return tie ? null : best;
  }
  function answer(k) { for (var i = 0; i < P.answers.length; i++) if (P.answers[i].k === k) return P.answers[i]; return null; }

  // returns {k} for an accepted key, or {miss: text}, or {msg: text} (not counted)
  function judge(raw) {
    if (P.kind === 'element') {
      var sym = element(raw);
      if (!sym) return { msg: 'That isn’t an element we know. Try a name or a symbol.' };
      if (G.found.indexOf(sym) >= 0) return { msg: nameOf(sym) + ' is already in.' };
      return answer(sym) ? { k: sym } : { miss: nameOf(sym) + ' isn’t one.' };
    }
    var num = (raw.match(/\d+/) || [])[0];
    var letters = raw.replace(/\d+/g, ' ').trim();
    if (letters) {
      var el = element(letters);
      if (!el) return { msg: 'Give a mass number, like ' + P.el + '-' + P.answers[0].k + '.' };
      if (el !== P.el) return { msg: 'That’s ' + nameOf(el).toLowerCase() + '. Today is ' + P.name + '.' };
    }
    if (!num) return { msg: 'Give a mass number, like ' + P.el + '-' + P.answers[0].k + '.' };
    num = String(+num);
    if (G.found.indexOf(num) >= 0) return { msg: P.el + '-' + num + ' is already in.' };
    return answer(num) ? { k: num } : { miss: P.el + '-' + num + ' isn’t one.' };
  }

  function score() {
    var s = 0, gem = false;
    G.found.forEach(function (k) { var a = answer(k); if (a) s += a.pts; if (k === P.gem) gem = true; });
    return { pts: s + (gem ? GEM_BONUS : 0), gem: gem };
  }
  function plural(n) { return n + (n === 1 ? ' point' : ' points'); }
  function maxScore() { return P.answers.reduce(function (t, a) { return t + a.pts; }, 0) + GEM_BONUS; }

  // ---------- page
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function longDate(day) {
    var s = D.start.split('-'), d = new Date(Date.UTC(+s[0], +s[1] - 1, +s[2] + day - 1, 12));
    return d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });
  }

  root.textContent = '';
  var head = el('div', 'nk-head');
  head.appendChild(el('p', 'nk-date', 'No. ' + today + ', ' + longDate(today)));
  var prompt = el('h2', 'nk-prompt', P.prompt);
  head.appendChild(prompt);
  var sub = el('p', 'nk-sub');
  head.appendChild(sub);
  root.appendChild(head);

  var bar = el('div', 'nk-bar');
  var lives = el('div', 'nk-lives');
  lives.setAttribute('role', 'img');
  for (var i = 0; i < MAX_MISSES; i++) lives.appendChild(el('i'));
  var tally = el('p', 'nk-tally');
  bar.appendChild(lives); bar.appendChild(tally);
  root.appendChild(bar);

  var form = el('form', 'nk-form');
  form.setAttribute('autocomplete', 'off');
  var label = el('label', 'visually-hidden', 'Your answer');
  label.htmlFor = 'nk-input';
  var input = el('input');
  input.id = 'nk-input'; input.type = 'text'; input.autocapitalize = 'off'; input.spellcheck = false;
  input.placeholder = P.kind === 'element' ? 'e.g. ' + (P.id === 'el-1' ? 'neon' : 'gold') : 'e.g. ' + P.el + '-' + P.answers[0].k;
  input.setAttribute('enterkeyhint', 'go');
  var go = el('button', 'btn btn-navy', 'Guess'); go.type = 'submit';
  form.appendChild(label); form.appendChild(input); form.appendChild(go);
  root.appendChild(form);

  var msg = el('p', 'nk-msg'); msg.setAttribute('aria-live', 'polite');
  root.appendChild(msg);
  var foundList = el('ul', 'nk-found'); foundList.setAttribute('aria-label', 'Your answers');
  root.appendChild(foundList);
  var stop = el('button', 'nk-stop', 'I’m done: show the answers'); stop.type = 'button';
  root.appendChild(stop);
  var end = el('div', 'nk-end'); end.hidden = true;
  root.appendChild(end);

  function chip(a, isGem) {
    var li = el('li', isGem ? 'gem' : '');
    li.appendChild(el('b', '', a.label));
    li.appendChild(el('span', 'pts', '+' + a.pts + (isGem ? ' +' + GEM_BONUS : '')));
    if (isGem) li.appendChild(el('span', 'tag', 'Isomer'));
    return li;
  }
  function drawFound() {
    foundList.textContent = '';
    G.found.forEach(function (k) { var a = answer(k); if (a) foundList.appendChild(chip(a, k === P.gem)); });
  }
  function drawStatus() {
    var sc = score();
    sub.textContent = P.answers.length + ' answers. Rarer ones score more, and one of them is the hidden Isomer.';
    tally.textContent = '';
    tally.appendChild(el('b', '', plural(sc.pts)));
    tally.appendChild(document.createTextNode(', ' + G.found.length + ' of ' + P.answers.length + ' found'));
    var left = MAX_MISSES - G.misses;
    Array.prototype.forEach.call(lives.children, function (d, n) { d.className = n < left ? 'on' : ''; });
    lives.setAttribute('aria-label', left + ' of ' + MAX_MISSES + ' wrong guesses left');
  }

  function shareText() {
    var sc = score();
    return 'Daily Nucleus No. ' + today + '\n' + P.prompt + '\n' +
      'Found ' + G.found.length + ' of ' + P.answers.length + ': ' + plural(sc.pts) + '\n' +
      (sc.gem ? 'Found the Isomer\n' : '') + D.url;
  }

  function finish(first) {
    G.done = true;
    if (first) {
      var sc = score();
      S.played++;
      S.streak = S.last === today - 1 ? S.streak + 1 : 1;
      S.best = Math.max(S.best, sc.pts);
      if (sc.gem) S.isomers++;
      S.last = today;
    }
    save();
    form.hidden = true; stop.hidden = true; foundList.hidden = true; end.hidden = false;
    drawEnd();
  }

  function answerTable(p, found) {
    var ul = el('ul', 'nk-answers');
    p.answers.forEach(function (a) {
      var got = found && found.indexOf(a.k) >= 0, li = el('li', (got ? 'got ' : '') + (a.k === p.gem ? 'gem' : ''));
      li.appendChild(el('b', '', a.label));
      if (a.k === p.gem) li.appendChild(el('span', 'tag', 'Isomer'));
      li.appendChild(el('span', 'pts', plural(a.pts)));
      if (a.note) li.appendChild(el('span', 'note', a.note));
      if (found) li.setAttribute('aria-label', a.label + (got ? ', found' : ', missed') + (a.k === p.gem ? ', the Isomer' : ''));
      ul.appendChild(li);
    });
    return ul;
  }

  function drawEnd() {
    var sc = score();
    end.textContent = '';
    var result = el('div', 'nk-result');
    result.appendChild(el('p', 'nk-big', plural(sc.pts)));
    result.appendChild(el('p', '', 'You found ' + G.found.length + ' of ' + P.answers.length + ' answers (the most possible is ' + maxScore() + ' points). ' +
      (sc.gem ? 'You found the Isomer.' : 'The Isomer was ' + answer(P.gem).label + '.')));
    var acts = el('div', 'nk-actions');
    var share = el('button', 'btn btn-gold', 'Share your result'); share.type = 'button';
    share.addEventListener('click', function () {
      var t = shareText();
      if (navigator.share && /Mobi|Android|iPhone|iPad/.test(navigator.userAgent)) { navigator.share({ text: t }).catch(function () {}); return; }
      (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(function () {
        share.textContent = 'Copied to clipboard';
        setTimeout(function () { share.textContent = 'Share your result'; }, 2500);
      }, function () { window.prompt('Copy your result:', t); });
    });
    acts.appendChild(share);
    result.appendChild(acts);
    end.appendChild(result);

    var stats = el('dl', 'nk-stats');
    [['Played', S.played], ['Streak', S.streak], ['Best score', S.best], ['Isomers found', S.isomers]].forEach(function (s) {
      var d = el('div'); d.appendChild(el('dt', '', s[0])); d.appendChild(el('dd', '', String(s[1]))); stats.appendChild(d);
    });
    end.appendChild(stats);
    end.appendChild(el('h3', '', 'All the answers'));
    end.appendChild(answerTable(P, G.found));
    var next = el('p', 'nk-next muted');
    end.appendChild(next);
    function tick() {
      var now = new Date();
      // minutes to midnight in London (its offset from UTC is whole hours, so the minutes match UTC's)
      var h = +new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/London', hour: 'numeric', hourCycle: 'h23' }).format(now);
      var m = now.getUTCMinutes();
      var left = (23 - h) * 60 + (59 - m);
      next.textContent = 'A new puzzle in ' + Math.floor(left / 60) + ' h ' + (left % 60) + ' min (midnight in London).';
      if (dayNumber(now) !== today) { next.textContent = ''; var a = el('a', '', 'Today’s puzzle is ready: play it'); a.href = location.pathname; next.appendChild(a); }
    }
    tick(); setInterval(tick, 30000);
  }

  function say(text, kind) { msg.textContent = text; msg.className = 'nk-msg ' + (kind || ''); }

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var raw = input.value.trim();
    if (!raw || G.done) return;
    var r = judge(raw);
    if (r.k) {
      var a = answer(r.k);
      G.found.push(r.k);
      say(r.k === P.gem ? a.label + ': you found the Isomer! +' + (a.pts + GEM_BONUS) : a.label + ': +' + a.pts, r.k === P.gem ? 'gem' : 'good');
      input.value = '';
    } else if (r.miss) {
      G.misses++;
      var left = MAX_MISSES - G.misses;
      say(r.miss + (left ? ' ' + left + (left === 1 ? ' wrong guess' : ' wrong guesses') + ' left.' : ''), 'bad');
      input.value = '';
    } else {
      say(r.msg, '');
      input.select();
    }
    save(); drawFound(); drawStatus();
    if (G.misses >= MAX_MISSES || G.found.length === P.answers.length) {
      say(G.found.length === P.answers.length ? 'You found every answer.' : 'Three wrong guesses: that’s the round.', '');
      finish(true);
    }
  });
  stop.addEventListener('click', function () { if (!G.done) finish(true); });

  drawFound(); drawStatus();
  if (G.done) finish(false); else input.focus({ preventScroll: true });

  // ---------- yesterday
  var y = document.getElementById('nucleus-yesterday');
  if (y && today > 1) {
    var yp = puzzleFor(today - 1);
    y.appendChild(el('p', 'nk-date', 'No. ' + (today - 1) + ', ' + longDate(today - 1)));
    y.appendChild(el('p', 'nk-yprompt', yp.prompt));
    y.appendChild(answerTable(yp, null));
    y.closest('details').hidden = false;
  }
})();
