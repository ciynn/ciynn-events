/* Daily Nucleus (play.html): five questions a day. Each has many right answers; a player gets three guesses per
   question and scores the rarest answer they name (1 to 3 points, or 5 for the hidden Isomer, which ends the
   question). Today's questions are picked here from the date in London, so they change at midnight without a
   rebuild. Progress and stats stay in this browser (localStorage); nothing is sent anywhere. */
(function () {
  'use strict';
  var root = document.getElementById('nucleus');
  var dataEl = document.getElementById('nucleus-data');
  if (!root || !dataEl) return;
  var D = JSON.parse(dataEl.textContent);
  var GUESSES = 3, GEM = 5, KEY = 'ciynn-nucleus-2';
  var RARITY = { 1: 'Common', 2: 'Uncommon', 3: 'Rare', 5: 'Isomer' };
  var MARK = { 0: '○', 1: '◔', 2: '◑', 3: '◕', 5: '●' };

  // ---------- dates (London)
  function londonParts(d) {
    var p = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit' }).format(d).split('-');
    return [+p[0], +p[1], +p[2]];
  }
  function dayNumber(d) {
    var p = londonParts(d), s = D.start.split('-');
    return Math.round((Date.UTC(p[0], p[1] - 1, p[2]) - Date.UTC(+s[0], +s[1] - 1, +s[2])) / 864e5) + 1;
  }
  function questionsFor(day) { return D.days[(day - 1) % D.days.length].map(function (i) { return D.puzzles[i]; }); }
  function longDate(day) {
    var s = D.start.split('-'), d = new Date(Date.UTC(+s[0], +s[1] - 1, +s[2] + day - 1, 12));
    return d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });
  }
  var today = Math.max(1, dayNumber(new Date()));
  var Qs = questionsFor(today);

  // ---------- saved state
  var store;
  try { store = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { store = {}; }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) { /* private browsing: play on */ } }
  store.stats = store.stats || { played: 0, streak: 0, best: 0, isomers: 0, last: 0 };
  var ids = Qs.map(function (q) { return q.id; }).join(',');
  if (!store.game || store.game.day !== today || store.game.ids !== ids) {
    store.game = { day: today, ids: ids, q: 0, done: false, res: Qs.map(function () { return { found: [], misses: 0, done: false }; }) };
  }
  var G = store.game, S = store.stats;

  // ---------- matching
  function fold(s) { return s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''); }
  function letters(s) { return fold(s).replace(/[^a-z]/g, ''); }
  var bySymbol = {}, byName = {};
  D.symbols.forEach(function (sym, i) {
    bySymbol[sym.toLowerCase()] = sym;
    byName[D.names[i]] = sym;
    (D.aliases[sym] || []).forEach(function (a) { byName[a] = sym; });
  });
  function nameOf(sym) { var n = D.names[D.symbols.indexOf(sym)]; return n.charAt(0).toUpperCase() + n.slice(1); }
  function lev(a, b) {
    var row = [], i, j, prev, tmp;
    for (j = 0; j <= b.length; j++) row[j] = j;
    for (i = 1; i <= a.length; i++) {
      prev = row[0]; row[0] = i;
      for (j = 1; j <= b.length; j++) {
        tmp = row[j];
        row[j] = Math.min(row[j] + 1, row[j - 1] + 1, prev + (a[i - 1] === b[j - 1] ? 0 : 1));
        prev = tmp;
      }
    }
    return row[b.length];
  }
  // the closest key in a {normalised text: value} map, forgiving one slip (two in long words)
  function near(w, map) {
    if (w.length < 5) return null;
    var best = null, bestD = w.length >= 9 ? 3 : 2, tie = false;
    Object.keys(map).forEach(function (n) {
      if (Math.abs(n.length - w.length) >= bestD) return;
      var d = lev(w, n);
      if (d < bestD) { best = map[n]; bestD = d; tie = false; }
      else if (d === bestD && best !== map[n]) tie = true;
    });
    return tie ? null : best;
  }
  function element(word) {
    var w = letters(word);
    if (!w) return null;
    if (w.length <= 2 && bySymbol[w]) return bySymbol[w];
    return byName[w] || bySymbol[w] || near(w, byName);
  }
  var STOP = { the: 1, reactor: 1, reactors: 1, nuclear: 1, power: 1, station: 1, stations: 1, plant: 1, generating: 1, npp: 1, ngs: 1, a: 1, an: 1, of: 1 };
  function words(s) {
    return fold(s).replace(/&/g, ' and ').replace(/['’]/g, '').split(/[^a-z0-9αβγν+]+/)
      .filter(function (t) { return t && !STOP[t]; });
  }
  function textKey(s) { return words(s).join(''); }

  function answerOf(q, k) { for (var i = 0; i < q.answers.length; i++) if (q.answers[i].k === k) return q.answers[i]; return null; }
  function ptsOf(q, k) { var a = answerOf(q, k); return a ? (k === q.gem ? GEM : a.pts) : 0; }
  function best(q, r) { return r.found.reduce(function (m, k) { return Math.max(m, ptsOf(q, k)); }, 0); }
  function plural(n) { return n + (n === 1 ? ' point' : ' points'); }

  var textMaps = {};
  function textMap(q) {
    if (textMaps[q.id]) return textMaps[q.id];
    var m = {};
    q.answers.forEach(function (a) { [a.k].concat(a.aka || []).forEach(function (n) { var t = textKey(n); if (t) m[t] = a.k; }); });
    return (textMaps[q.id] = m);
  }

  // what a guess means for question q: {k} accepted, {miss} a wrong answer (uses a guess), {msg} not understood
  function judge(q, raw) {
    if (q.kind === 'element') {
      var sym = element(raw);
      if (!sym) return { msg: 'That isn’t an element we know. Try a name or a symbol.' };
      return answerOf(q, sym) ? { k: sym } : { miss: nameOf(sym) + ' isn’t one.' };
    }
    if (q.kind === 'isotope') {
      var num = (raw.match(/\d+/) || [])[0], rest = raw.replace(/\d+/g, ' ').trim();
      var eg = 'Give a mass number, like ' + q.el + '-' + q.answers[0].k + '.';
      if (rest) {
        var e2 = element(rest);
        if (!e2) return { msg: eg };
        if (e2 !== q.el) return { msg: 'That’s ' + nameOf(e2).toLowerCase() + '. This question is about ' + q.name + '.' };
      }
      if (!num) return { msg: eg };
      num = String(+num);
      return answerOf(q, num) ? { k: num } : { miss: q.el + '-' + num + ' isn’t one.' };
    }
    if (q.kind === 'nuclide') {
      var eg2 = 'Give an element and a mass number, like ' + q.answers[0].k + '.';
      var m = raw.match(/(\d+)/), mass, iso = false, el2;
      if (!m) return { msg: eg2 };
      mass = String(+m[1]);
      var before = raw.slice(0, m.index), after = raw.slice(m.index + m[1].length);
      el2 = element(before + ' ' + after);
      if (!el2 && /^\s*m/i.test(after)) {            // "Tc-99m" or "99mTc": an m straight after the number
        el2 = element(before + ' ' + after.replace(/^\s*m/i, ''));
        iso = !!el2;
      }
      if (!el2) return { msg: eg2 };
      var key = el2 + '-' + mass + (iso ? 'm' : '');
      if (!answerOf(q, key)) { var alt = el2 + '-' + mass + (iso ? '' : 'm'); if (answerOf(q, alt)) key = alt; }
      return answerOf(q, key) ? { k: key } : { miss: el2 + '-' + mass + (iso ? 'm' : '') + ' isn’t one.' };
    }
    var map = textMap(q), w = words(raw), t = w.join('');
    if (!t) return { msg: 'Type an answer first.' };
    var k = map[t];
    while (!k && w.length > 1 && /^([a-d]|[1-4]|i{1,3})$/.test(w[w.length - 1])) { w = w.slice(0, -1); k = map[w.join('')]; }   // "Hinkley Point B"
    k = k || near(t, map);
    return k ? { k: k } : { miss: 'That isn’t on our list.' };
  }

  // ---------- page
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  root.textContent = '';

  var topbar = el('div', 'nk-top');
  topbar.appendChild(el('p', 'nk-date', 'No. ' + today + ', ' + longDate(today)));
  var steps = el('ol', 'nk-steps'); steps.setAttribute('aria-label', 'Today’s questions');
  topbar.appendChild(steps);
  root.appendChild(topbar);

  var card = el('div', 'nk-q');
  root.appendChild(card);
  var end = el('div', 'nk-end'); end.hidden = true;
  root.appendChild(end);

  function drawSteps() {
    steps.textContent = '';
    Qs.forEach(function (q, i) {
      var r = G.res[i], li = el('li'), b = best(q, r);
      li.className = r.done ? 'done s' + b : (i === G.q && !G.done ? 'now' : '');
      li.appendChild(el('span', '', String(i + 1)));
      if (r.done) li.title = plural(b);
      li.setAttribute('aria-label', 'Question ' + (i + 1) + (r.done ? ': ' + plural(b) : i === G.q ? ', now' : ''));
      steps.appendChild(li);
    });
  }

  function answerList(q, found) {
    var ul = el('ul', 'nk-answers');
    q.answers.slice().sort(function (a, b) { return (b.k === q.gem) - (a.k === q.gem) || b.pts - a.pts; }).forEach(function (a) {
      var got = found && found.indexOf(a.k) >= 0, isGem = a.k === q.gem, li = el('li', (got ? 'got ' : '') + (isGem ? 'gem' : ''));
      li.appendChild(el('b', '', a.label));
      if (isGem) li.appendChild(el('span', 'tag', 'Isomer'));
      li.appendChild(el('span', 'pts', isGem ? plural(GEM) : RARITY[a.pts] + ', ' + plural(a.pts)));
      if (a.note) li.appendChild(el('span', 'note', a.note));
      if (found) li.setAttribute('aria-label', a.label + (got ? ', yours' : '') + (isGem ? ', the Isomer' : ''));
      ul.appendChild(li);
    });
    return ul;
  }

  function drawQuestion(note, noteKind) {
    var i = G.q, q = Qs[i], r = G.res[i];
    card.textContent = '';
    var head = el('div', 'nk-head');
    head.appendChild(el('p', 'nk-topic', 'Question ' + (i + 1) + ' of ' + Qs.length + (q.topic ? ': ' + q.topic : '')));
    head.appendChild(el('h2', 'nk-prompt', q.prompt));
    head.appendChild(el('p', 'nk-sub', q.answers.length + ' right answers. Go for the rarest: you score your rarest one.'));
    card.appendChild(head);

    var bar = el('div', 'nk-bar');
    var lives = el('div', 'nk-lives'); lives.setAttribute('role', 'img');
    var left = GUESSES - r.found.length - r.misses;
    for (var n = 0; n < GUESSES; n++) lives.appendChild(el('i', n < left ? 'on' : ''));
    lives.setAttribute('aria-label', left + ' of ' + GUESSES + ' guesses left');
    bar.appendChild(lives);
    var b = best(q, r), tally = el('p', 'nk-tally');
    tally.appendChild(el('b', '', b ? 'Best: ' + (b === GEM ? 'the Isomer' : RARITY[b].toLowerCase()) + ', ' + plural(b) : 'No answer yet'));
    if (!r.done) tally.appendChild(document.createTextNode(', ' + left + (left === 1 ? ' guess left' : ' guesses left')));
    bar.appendChild(tally);
    card.appendChild(bar);

    var msg = el('p', 'nk-msg' + (noteKind ? ' ' + noteKind : ''), note || ''); msg.setAttribute('aria-live', 'polite');
    var mine = el('ul', 'nk-found'); mine.setAttribute('aria-label', 'Your answers');
    r.found.forEach(function (k) {
      var a = answerOf(q, k), p = ptsOf(q, k), li = el('li', k === q.gem ? 'gem' : '');
      li.appendChild(el('b', '', a.label));
      li.appendChild(el('span', 'pts', p === GEM ? plural(p) : RARITY[p] + ', ' + plural(p)));
      if (k === q.gem) li.appendChild(el('span', 'tag', 'Isomer'));
      mine.appendChild(li);
    });

    if (!r.done) {
      var form = el('form', 'nk-form'); form.setAttribute('autocomplete', 'off');
      var label = el('label', 'visually-hidden', 'Your answer'); label.htmlFor = 'nk-input';
      var input = el('input'); input.id = 'nk-input'; input.type = 'text'; input.autocapitalize = 'off'; input.spellcheck = false;
      input.setAttribute('enterkeyhint', 'go');
      input.placeholder = q.kind === 'isotope' ? 'e.g. ' + q.el + '-' + q.answers[0].k : q.kind === 'nuclide' ? 'e.g. ' + q.answers[0].k : q.kind === 'element' ? 'e.g. gold' : 'Your answer';
      var go = el('button', 'btn btn-navy', 'Guess'); go.type = 'submit';
      form.appendChild(label); form.appendChild(input); form.appendChild(go);
      card.appendChild(form); card.appendChild(msg); card.appendChild(mine);
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        var raw = input.value.trim();
        if (!raw) return;
        var j = judge(q, raw);
        if (j.k && r.found.indexOf(j.k) >= 0) j = { msg: answerOf(q, j.k).label + ' is already in: try another.' };
        if (j.msg) { msg.textContent = j.msg; msg.className = 'nk-msg'; input.select(); return; }
        var say, kind;
        if (j.k) {
          r.found.push(j.k);
          var p = ptsOf(q, j.k);
          say = j.k === q.gem ? answerOf(q, j.k).label + ' is the Isomer! 5 points.' : answerOf(q, j.k).label + ': ' + RARITY[p].toLowerCase() + ', ' + plural(p) + '.';
          kind = j.k === q.gem ? 'gem' : 'good';
        } else { r.misses++; say = j.miss; kind = 'bad'; }
        if (r.found.indexOf(q.gem) >= 0 || r.found.length + r.misses >= GUESSES) r.done = true;
        save(); drawSteps(); drawQuestion(say, kind);
      });
      input.focus({ preventScroll: true });
    } else {
      card.appendChild(msg); card.appendChild(mine);
      var verdict = el('p', 'nk-verdict', b ? 'You scored ' + plural(b) + ' on this one.' : 'No right answer this time: 0 points.');
      if (r.found.indexOf(q.gem) < 0) verdict.appendChild(document.createTextNode(' The Isomer was ' + answerOf(q, q.gem).label + '.'));
      card.appendChild(verdict);
      var all = el('details', 'nk-all');
      all.appendChild(el('summary', '', 'See all ' + q.answers.length + ' answers'));
      all.appendChild(answerList(q, r.found));
      card.appendChild(all);
      var next = el('button', 'btn btn-gold nk-next', i + 1 < Qs.length ? 'Next question' : 'See your score'); next.type = 'button';
      next.addEventListener('click', function () {
        if (i + 1 < Qs.length) { G.q = i + 1; save(); drawSteps(); drawQuestion(); root.scrollIntoView({ block: 'start', behavior: 'smooth' }); }
        else finish(true);
      });
      card.appendChild(next);
      next.focus({ preventScroll: true });
    }
  }

  function total() { return Qs.reduce(function (t, q, i) { return t + best(q, G.res[i]); }, 0); }
  function isomers() { return Qs.filter(function (q, i) { return G.res[i].found.indexOf(q.gem) >= 0; }).length; }
  function shareText() {
    return 'Daily Nucleus No. ' + today + ': ' + total() + '/' + (Qs.length * GEM) + '\n' +
      Qs.map(function (q, i) { return MARK[best(q, G.res[i])]; }).join(' ') + '\n' + D.url;
  }

  function finish(first) {
    if (first && !G.done) {
      S.played++;
      S.streak = S.last === today - 1 ? S.streak + 1 : 1;
      S.best = Math.max(S.best, total());
      S.isomers += isomers();
      S.last = today;
    }
    G.done = true;
    save();
    card.hidden = true; end.hidden = false;
    drawSteps(); drawEnd();
  }

  function summary(qs, res) {
    var ol = el('ol', 'nk-summary');
    qs.forEach(function (q, i) {
      var li = el('li');
      li.appendChild(el('span', 'q', q.prompt));
      if (res) {
        var r = res[i], b = best(q, r), top = r.found.filter(function (k) { return ptsOf(q, k) === b; })[0];
        li.appendChild(el('span', 'a', top ? answerOf(q, top).label + ': ' + plural(b) : 'No right answer: 0 points'));
      } else li.appendChild(el('span', 'a', 'The Isomer: ' + answerOf(q, q.gem).label));
      var d = el('details', 'nk-all');
      d.appendChild(el('summary', '', 'All ' + q.answers.length + ' answers' + (res ? ' (the Isomer was ' + answerOf(q, q.gem).label + ')' : '')));
      d.appendChild(answerList(q, res ? res[i].found : null));
      li.appendChild(d);
      ol.appendChild(li);
    });
    return ol;
  }

  function drawEnd() {
    end.textContent = '';
    end.appendChild(el('p', 'nk-big', total() + ' out of ' + Qs.length * GEM));
    var n = isomers();
    end.appendChild(el('p', 'nk-sub', n ? 'You found ' + n + (n === 1 ? ' Isomer' : ' Isomers') + ' today.' : 'No Isomers today. Each question hides one: its rarest answer.'));
    var share = el('button', 'btn btn-gold', 'Share your result'); share.type = 'button';
    share.addEventListener('click', function () {
      var t = shareText();
      if (navigator.share && /Mobi|Android|iPhone|iPad/.test(navigator.userAgent)) { navigator.share({ text: t }).catch(function () {}); return; }
      (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(function () {
        share.textContent = 'Copied to clipboard';
        setTimeout(function () { share.textContent = 'Share your result'; }, 2500);
      }, function () { window.prompt('Copy your result:', t); });
    });
    var acts = el('div', 'nk-actions'); acts.appendChild(share); end.appendChild(acts);
    var stats = el('dl', 'nk-stats');
    [['Days played', S.played], ['Streak', S.streak], ['Best day', S.best], ['Isomers found', S.isomers]].forEach(function (s) {
      var d = el('div'); d.appendChild(el('dt', '', s[0])); d.appendChild(el('dd', '', String(s[1]))); stats.appendChild(d);
    });
    end.appendChild(stats);
    end.appendChild(summary(Qs, G.res));
    var next = el('p', 'muted'); end.appendChild(next);
    function tick() {
      var now = new Date();
      if (dayNumber(now) !== today) { next.textContent = ''; var a = el('a', '', 'Today’s questions are ready: play them'); a.href = location.pathname; next.appendChild(a); return; }
      var h = +new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/London', hour: 'numeric', hourCycle: 'h23' }).format(now);
      var left = (23 - h) * 60 + (59 - now.getUTCMinutes());   // London's offset from UTC is whole hours
      next.textContent = 'New questions in ' + Math.floor(left / 60) + ' h ' + (left % 60) + ' min (midnight in London).';
    }
    tick(); setInterval(tick, 30000);
  }

  drawSteps();
  if (G.done) finish(false); else drawQuestion();

  // ---------- yesterday
  var y = document.getElementById('nucleus-yesterday');
  if (y && today > 1) {
    y.appendChild(el('p', 'nk-date', 'No. ' + (today - 1) + ', ' + longDate(today - 1)));
    y.appendChild(summary(questionsFor(today - 1), null));
    y.closest('details').hidden = false;
  }
})();
