/* Daily Nucleus (play.html). One set of five questions a day (set n on day n, counted in London). Each question
   has many right answers and the player gets one guess, scored by how rare it is: 1 to 3 points, 5 for the
   hidden Isomer, 0 if wrong. Progress and stats stay in this browser (localStorage); nothing is sent anywhere. */
(function () {
  'use strict';
  var root = document.getElementById('nucleus');
  var dataEl = document.getElementById('nucleus-data');
  if (!root || !dataEl) return;
  var D = JSON.parse(dataEl.textContent);
  var GEM = 5, KEY = 'ciynn-nucleus-4';
  var TIERS = [[1, 'Common'], [2, 'Uncommon'], [3, 'Rare'], [5, 'Isomer']];
  var WORD = { 0: 'Not an answer', 1: 'Common', 2: 'Uncommon', 3: 'Rare', 5: 'The Isomer' };
  var MARK = { 0: '○', 1: '◔', 2: '◑', 3: '◕', 5: '●' };
  var SVGNS = 'http://www.w3.org/2000/svg';

  // ---------- which set today (London date)
  function londonParts(d) {
    var p = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit' }).format(d).split('-');
    return [+p[0], +p[1], +p[2]];
  }
  function dayNumber(d) {
    var p = londonParts(d), s = D.start.split('-');
    return Math.round((Date.UTC(p[0], p[1] - 1, p[2]) - Date.UTC(+s[0], +s[1] - 1, +s[2])) / 864e5) + 1;
  }
  function setNo(day) { return (day - 1) % D.sets.length + 1; }
  function questionsFor(day) { return D.sets[setNo(day) - 1].map(function (i) { return D.puzzles[i]; }); }
  var today = Math.max(1, dayNumber(new Date()));
  var Qs = questionsFor(today);

  // ---------- saved state
  var store;
  try { store = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { store = {}; }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) { /* private browsing: play on */ } }
  store.stats = store.stats || { played: 0, streak: 0, best: 0, isomers: 0, last: 0 };
  var ids = Qs.map(function (q) { return q.id; }).join(',');
  if (!store.game || store.game.day !== today || store.game.ids !== ids) {
    store.game = { day: today, ids: ids, q: 0, done: false, res: Qs.map(function () { return { k: null, done: false }; }) };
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
  var HYDROGEN = { protium: 1, deuterium: 2, tritium: 3 };
  var STOP = { the: 1, reactor: 1, reactors: 1, nuclear: 1, power: 1, station: 1, stations: 1, plant: 1, generating: 1, npp: 1, ngs: 1, a: 1, an: 1, of: 1 };
  function words(s) {
    return fold(s).replace(/&/g, ' and ').replace(/['’]/g, '').split(/[^a-z0-9αβγδεζηθικλμνξοπρστυφχψω+]+/)
      .filter(function (t) { return t && !STOP[t]; });
  }
  function textKey(s) { return words(s).join(''); }
  function answerOf(q, k) { for (var i = 0; i < q.answers.length; i++) if (q.answers[i].k === k) return q.answers[i]; return null; }
  function ptsOf(q, k) { var a = k && answerOf(q, k); return a ? (k === q.gem ? GEM : a.pts) : 0; }
  function plural(n) { return n + (n === 1 ? ' point' : ' points'); }
  var textMaps = {};
  function textMap(q) {
    if (textMaps[q.id]) return textMaps[q.id];
    var m = {};
    q.answers.forEach(function (a) { [a.k].concat(a.aka || []).forEach(function (n) { var t = textKey(n); if (t) m[t] = a.k; }); });
    return (textMaps[q.id] = m);
  }

  // what a guess means for question q: {k} a right answer, {miss} a wrong one, {msg} not understood (guess again)
  function judge(q, raw) {
    var hw = letters(raw);
    if (q.kind === 'element') {
      var sym = element(raw);
      if (!sym) return { msg: 'That isn’t an element we know. Try a name or a symbol.' };
      return answerOf(q, sym) ? { k: sym } : { miss: nameOf(sym) + ' isn’t one.' };
    }
    if (q.kind === 'isotope') {
      if (q.el === 'H' && HYDROGEN[hw]) raw = String(HYDROGEN[hw]);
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
      if (HYDROGEN[hw]) raw = 'H-' + HYDROGEN[hw];
      var eg2 = 'Give an element and a mass number, like ' + q.answers[0].k + '.';
      var m = raw.match(/(\d+)/), iso = false, el2;
      if (!m) return { msg: eg2 };
      var mass = String(+m[1]), before = raw.slice(0, m.index), after = raw.slice(m.index + m[1].length);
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

  // ---------- drawing helpers
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function svg(tag, attrs) { var e = document.createElementNS(SVGNS, tag); for (var a in attrs) e.setAttribute(a, attrs[a]); return e; }

  // five nucleons, one per question, that light up with the score
  var SPOTS = [[-9, -11], [10, -9], [14, 8], [-2, 14], [-15, 4]];
  function nucleus(big) {
    var s = svg('svg', { viewBox: '-40 -34 80 68', class: 'nk-nucleus' + (big ? ' big' : ''), role: 'img' });
    s.appendChild(svg('ellipse', { cx: 0, cy: 0, rx: 37, ry: 13, class: 'orbit', transform: 'rotate(-24)' }));
    s.appendChild(svg('ellipse', { cx: 0, cy: 0, rx: 37, ry: 13, class: 'orbit', transform: 'rotate(34)' }));
    var said = [];
    [4, 0, 3, 1, 2].forEach(function (i) {               // back to front
      var r = G.res[i], p = ptsOf(Qs[i], r.k), cls = 'n' + (r.done ? ' s' + p : i === G.q && !G.done ? ' now' : '');
      var g = svg('g', { class: cls, transform: 'translate(' + SPOTS[i].join(' ') + ')' });
      g.appendChild(svg('circle', { r: 10.5 }));
      if (!big) { var t = svg('text', { y: 3.6 }); t.textContent = i + 1; g.appendChild(t); }
      s.appendChild(g);
    });
    Qs.forEach(function (q, i) { var r = G.res[i]; said.push('question ' + (i + 1) + (r.done ? ': ' + plural(ptsOf(q, r.k)) : '')); });
    s.setAttribute('aria-label', 'Today’s five questions, ' + said.join('; '));
    return s;
  }

  // the rarity scale: common to Isomer as a shrinking trail of dots (rarer = further down the decay chain)
  function scale(p) {
    var ol = el('ol', 'nk-scale' + (p != null ? ' scored' : ''));
    TIERS.forEach(function (t) {
      var li = el('li', 't' + t[0] + (p === t[0] ? ' hit' : ''));
      li.appendChild(el('i'));
      li.appendChild(el('b', '', t[1]));
      li.appendChild(el('span', '', plural(t[0])));
      ol.appendChild(li);
    });
    return ol;
  }

  function answerList(q, mine) {
    var ul = el('ul', 'nk-answers');
    q.answers.slice().sort(function (a, b) { return (b.k === q.gem) - (a.k === q.gem) || b.pts - a.pts; }).forEach(function (a) {
      var isGem = a.k === q.gem, li = el('li', (mine === a.k ? 'got ' : '') + (isGem ? 'gem' : ''));
      li.appendChild(el('b', '', a.label));
      if (isGem) li.appendChild(el('span', 'tag', 'Isomer'));
      if (mine === a.k) li.appendChild(el('span', 'you', 'your answer'));
      li.appendChild(el('span', 'pts', isGem ? plural(GEM) : WORD[a.pts] + ', ' + plural(a.pts)));
      if (a.note) li.appendChild(el('span', 'note', a.note));
      ul.appendChild(li);
    });
    return ul;
  }

  // ---------- the page
  root.textContent = '';
  var head = el('div', 'nk-top');
  var when = el('div', 'nk-when');
  when.appendChild(el('p', 'nk-set', 'Set ' + setNo(today) + ' of ' + D.sets.length));
  var s0 = D.start.split('-'), dd = new Date(Date.UTC(+s0[0], +s0[1] - 1, +s0[2] + today - 1, 12));
  when.appendChild(el('p', 'nk-date', dd.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })));
  var clock = el('p', 'nk-clock');
  when.appendChild(clock);
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function runClock() {          // time to midnight in London, when the next set opens
    var now = new Date();
    if (dayNumber(now) !== today) { clock.textContent = ''; var a = el('a', '', 'The next set is ready: play it'); a.href = location.pathname; clock.appendChild(a); return; }
    var f = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/London', hour: 'numeric', minute: 'numeric', second: 'numeric', hourCycle: 'h23' }).formatToParts(now);
    var t = {}; f.forEach(function (x) { t[x.type] = +x.value; });
    var left = 86400 - (t.hour * 3600 + t.minute * 60 + t.second);
    clock.textContent = 'Next set in ';
    clock.appendChild(el('b', '', pad(Math.floor(left / 3600)) + ':' + pad(Math.floor(left % 3600 / 60)) + ':' + pad(left % 60)));
  }
  runClock(); setInterval(runClock, 1000);
  head.appendChild(when);
  var nucHolder = el('div', 'nk-nuc');
  head.appendChild(nucHolder);
  root.appendChild(head);
  var card = el('div', 'nk-q');
  root.appendChild(card);
  var end = el('div', 'nk-end'); end.hidden = true;
  root.appendChild(end);
  function drawNucleus() { nucHolder.textContent = ''; nucHolder.appendChild(nucleus(false)); }

  function drawQuestion(note) {
    var i = G.q, q = Qs[i], r = G.res[i], p = ptsOf(q, r.k);
    card.textContent = '';
    card.appendChild(el('p', 'nk-topic', 'Question ' + (i + 1) + (q.topic ? ': ' + q.topic : '')));
    card.appendChild(el('h2', 'nk-prompt', q.prompt));
    card.appendChild(scale(r.done ? p : null));

    if (!r.done) {
      var form = el('form', 'nk-form'); form.setAttribute('autocomplete', 'off');
      var label = el('label', 'visually-hidden', 'Your answer'); label.htmlFor = 'nk-input';
      var input = el('input'); input.id = 'nk-input'; input.type = 'text'; input.autocapitalize = 'off'; input.spellcheck = false;
      input.setAttribute('enterkeyhint', 'go');
      input.placeholder = q.kind === 'isotope' ? 'e.g. ' + q.el + '-' + q.answers[0].k : q.kind === 'nuclide' ? 'e.g. ' + q.answers[0].k : q.kind === 'element' ? 'An element' : 'Your answer';
      var go = el('button', 'btn btn-gold', 'Guess'); go.type = 'submit';
      form.appendChild(label); form.appendChild(input); form.appendChild(go);
      card.appendChild(form);
      var msg = el('p', 'nk-msg', note || ''); msg.setAttribute('aria-live', 'polite');
      card.appendChild(msg);
      card.appendChild(el('p', 'nk-hint', 'One guess. The rarer your answer, the more it scores.'));
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        var raw = input.value.trim();
        if (!raw) return;
        var j = judge(q, raw);
        if (j.msg) { msg.textContent = j.msg; input.select(); return; }
        r.k = j.k || null; r.miss = j.miss || ''; r.done = true;
        save(); drawNucleus(); drawQuestion();
      });
      input.focus({ preventScroll: true });
      return;
    }

    var res = el('div', 'nk-result' + (r.k === q.gem ? ' gem' : p ? '' : ' miss'));
    res.setAttribute('aria-live', 'polite');
    res.appendChild(el('p', 'nk-word', r.k ? WORD[p] + ', ' + plural(p) : '0 points'));
    res.appendChild(el('p', 'nk-answer', r.k ? answerOf(q, r.k).label : (r.miss || 'That isn’t on our list.')));
    var a = r.k && answerOf(q, r.k);
    if (a && a.note) res.appendChild(el('p', 'nk-note', a.note));
    if (r.k !== q.gem) res.appendChild(el('p', 'nk-note', 'The Isomer was ' + answerOf(q, q.gem).label + '.'));
    card.appendChild(res);
    var all = el('details', 'nk-all');
    all.appendChild(el('summary', '', 'See every answer'));
    all.appendChild(answerList(q, r.k));
    card.appendChild(all);
    var next = el('button', 'btn btn-gold nk-next', i + 1 < Qs.length ? 'Next question' : 'See your score'); next.type = 'button';
    next.addEventListener('click', function () {
      if (i + 1 < Qs.length) { G.q = i + 1; save(); drawNucleus(); drawQuestion(); root.scrollIntoView({ block: 'start', behavior: 'smooth' }); }
      else finish(true);
    });
    card.appendChild(next);
    next.focus({ preventScroll: true });
  }

  function total() { return Qs.reduce(function (t, q, i) { return t + ptsOf(q, G.res[i].k); }, 0); }
  function isomers() { return Qs.filter(function (q, i) { return G.res[i].k === q.gem; }).length; }
  function shareText() {
    return 'Daily Nucleus, set ' + setNo(today) + ': ' + total() + '/' + (Qs.length * GEM) + '\n' +
      Qs.map(function (q, i) { return MARK[ptsOf(q, G.res[i].k)]; }).join(' ') + '\n' + D.url;
  }

  function finish(first) {
    if (first && !G.done && S.last !== today) {          // once a day, even if the day's set was changed
      S.played++;
      S.streak = S.last === today - 1 ? S.streak + 1 : 1;
      S.best = Math.max(S.best, total());
      S.isomers += isomers();
      S.last = today;
    }
    G.done = true;
    save();
    card.hidden = true; nucHolder.hidden = true; end.hidden = false;
    drawEnd();
  }

  function summary(qs, res) {
    var ol = el('ol', 'nk-summary');
    qs.forEach(function (q, i) {
      var li = el('li');
      li.appendChild(el('span', 'q', q.prompt));
      if (res) {
        var k = res[i].k, p = ptsOf(q, k);
        li.appendChild(el('span', 'a', k ? answerOf(q, k).label + ': ' + (p === GEM ? 'the Isomer' : WORD[p].toLowerCase()) + ', ' + plural(p) : 'Not an answer: 0 points'));
      } else li.appendChild(el('span', 'a', 'The Isomer: ' + answerOf(q, q.gem).label));
      var d = el('details', 'nk-all');
      d.appendChild(el('summary', '', 'Every answer' + (res && res[i].k !== q.gem ? ' (the Isomer was ' + answerOf(q, q.gem).label + ')' : '')));
      d.appendChild(answerList(q, res ? res[i].k : null));
      li.appendChild(d);
      ol.appendChild(li);
    });
    return ol;
  }

  function drawEnd() {
    end.textContent = '';
    var hero = el('div', 'nk-hero');
    hero.appendChild(nucleus(true));
    var sc = el('div');
    var big = el('p', 'nk-big');
    big.appendChild(el('b', '', String(total())));
    big.appendChild(document.createTextNode(' / ' + Qs.length * GEM));
    sc.appendChild(big);
    var n = isomers();
    sc.appendChild(el('p', 'nk-sub', n ? 'You found ' + n + (n === 1 ? ' Isomer' : ' Isomers') + '.' : 'No Isomers this time: each question hides one.'));
    var share = el('button', 'btn btn-gold', 'Share your result'); share.type = 'button';
    share.addEventListener('click', function () {
      var t = shareText();
      if (navigator.share && /Mobi|Android|iPhone|iPad/.test(navigator.userAgent)) { navigator.share({ text: t }).catch(function () {}); return; }
      (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(function () {
        share.textContent = 'Copied to clipboard';
        setTimeout(function () { share.textContent = 'Share your result'; }, 2500);
      }, function () { window.prompt('Copy your result:', t); });
    });
    sc.appendChild(share);
    hero.appendChild(sc);
    end.appendChild(hero);
    var stats = el('dl', 'nk-stats');
    [['Sets played', S.played], ['Streak', S.streak], ['Best score', S.best], ['Isomers found', S.isomers]].forEach(function (s) {
      var d = el('div'); d.appendChild(el('dd', '', String(s[1]))); d.appendChild(el('dt', '', s[0])); stats.appendChild(d);
    });
    end.appendChild(stats);
    var sheet = el('div', 'nk-sheet');
    sheet.appendChild(el('h3', '', 'Your answers'));
    sheet.appendChild(summary(Qs, G.res));
    end.appendChild(sheet);
  }

  drawNucleus();
  if (G.done) finish(false); else drawQuestion();

  // ---------- yesterday
  var y = document.getElementById('nucleus-yesterday');
  if (y && today > 1) {
    y.appendChild(el('p', 'nk-yset', 'Set ' + setNo(today - 1)));
    y.appendChild(summary(questionsFor(today - 1), null));
    y.closest('details').hidden = false;
  }
})();
