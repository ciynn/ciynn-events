/* Daily Nucleus (play.html). One set of five questions a day (set n on day n, counted in London). Each question
   has many right answers and the player gets one guess, scored by how rare it is: 1 to 3 points, 5 for the
   hidden Isomer, 0 if wrong. Past sets can be played from the list under the game (?day=n); they don't count
   towards the stats. Progress and stats stay in this browser (localStorage). Signed-in members also save their
   daily scores to the network's server, see friends' scores and can turn on a daily reminder (Web Push, sw.js). */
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

  // ---------- which set (London date)
  function londonParts(d) {
    var p = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit' }).format(d).split('-');
    return [+p[0], +p[1], +p[2]];
  }
  function dayNumber(d) {
    var p = londonParts(d), s = D.start.split('-');
    return Math.round((Date.UTC(p[0], p[1] - 1, p[2]) - Date.UTC(+s[0], +s[1] - 1, +s[2])) / 864e5) + 1;
  }
  function setNo(n) { return (n - 1) % D.sets.length + 1; }
  function questionsFor(n) { return D.sets[setNo(n) - 1].map(function (i) { return D.puzzles[i]; }); }
  function dateLabel(n, short) {
    var s = D.start.split('-'), d = new Date(Date.UTC(+s[0], +s[1] - 1, +s[2] + n - 1, 12));
    return d.toLocaleDateString('en-GB', short ? { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' }
      : { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });
  }
  var today = Math.max(1, dayNumber(new Date()));
  var firstPast = Math.max(1, today - D.sets.length + 1);      // older days repeat a set that is still to come
  var asked = +(new URLSearchParams(location.search).get('day')) || 0;
  var day = asked >= firstPast && asked < today ? asked : today;
  var past = day !== today;
  var Qs = questionsFor(day);
  var ids = Qs.map(function (q) { return q.id; }).join(',');

  // ---------- saved state: one game per day, plus stats and the score of every day played on the day
  var store;
  try { store = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { store = {}; }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) { /* private browsing: play on */ } }
  store.stats = store.stats || { played: 0, streak: 0, best: 0, isomers: 0, last: 0 };
  store.games = store.games || {};
  store.hist = store.hist || {};
  if (store.game) { store.games[store.game.day] = store.game; delete store.game; }   // the old one-game format
  Object.keys(store.games).forEach(function (n) { if (+n < firstPast) delete store.games[n]; });
  var G = store.games[day];
  if (!G || G.ids !== ids) G = store.games[day] = { ids: ids, q: 0, done: false, res: Qs.map(function () { return { k: null, done: false }; }) };
  var S = store.stats;
  if (!Object.keys(store.hist).length && S.played === 1 && S.last) store.hist[S.last] = S.best;   // played before scores were kept by day
  save();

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
  function tierOf(q, a) { return a.k === q.gem ? GEM : a.pts; }
  function tierCounts(q) { var c = { 1: 0, 2: 0, 3: 0, 5: 0 }; q.answers.forEach(function (a) { c[tierOf(q, a)]++; }); return c; }
  function byLabel(a, b) { return a.label.localeCompare(b.label, 'en', { numeric: true, sensitivity: 'base' }); }
  function listWords(xs) { return xs.length < 2 ? xs.join('') : xs.slice(0, -1).join(', ') + ' and ' + xs[xs.length - 1]; }
  function total() { return Qs.reduce(function (t, q, i) { return t + ptsOf(q, G.res[i].k); }, 0); }
  function isomers() { return Qs.filter(function (q, i) { return G.res[i].k === q.gem; }).length; }
  function firstOpen() { for (var i = 0; i < Qs.length; i++) if (!G.res[i].done) return i; return -1; }

  // the nucleus: 55 protons and neutrons close-packed in a ball, drawn back to front as shaded spheres. The five
  // nucleons on the front face are the day's questions and take the colour of their score. [x, y, depth, kind]
  var BALL = [[0.3,0.66,-1.86,"n"],[-0.31,-0.12,-1.7,"n"],[0.68,-0.22,-1.58,"n"],[-0.91,-0.9,-1.54,"n"],[0.07,-1.0,-1.42,"n"],[1.06,-1.1,-1.29,"p"],[-0.23,1.21,-1.22,"n"],[0.75,1.11,-1.1,"n"],[-0.84,0.43,-1.05,"n"],[0.15,0.33,-0.93,"n"],[-1.44,-0.35,-0.89,"p"],[1.14,0.23,-0.81,"p"],[-0.46,-0.45,-0.77,"n"],[0.53,-0.55,-0.65,"p"],[-1.06,-1.23,-0.6,"p"],[-0.76,1.76,-0.57,"n"],[1.52,-0.65,-0.52,"p"],[-0.08,-1.33,-0.48,"n"],[0.22,1.66,-0.45,"p"],[-1.37,0.98,-0.41,"n"],[0.91,-1.43,-0.36,"n"],[1.21,1.56,-0.33,"n"],[-0.38,0.88,-0.29,"p"],[-1.97,0.2,-0.24,"p"],[0.61,0.78,-0.16,"p"],[-0.99,0.1,-0.12,"n"],[1.59,0.68,-0.04,"n"],[0.0,0.0,0.0,"n"],[-1.59,-0.68,0.04,"p"],[0.99,-0.1,0.12,"n"],[-0.61,-0.78,0.16,"p"],[1.97,-0.2,0.24,"p"],[0.38,-0.88,0.29,"p"],[-1.21,-1.56,0.33,1],[-0.91,1.43,0.36,"n"],[1.37,-0.98,0.41,"n"],[-0.22,-1.66,0.45,"n"],[0.08,1.33,0.48,"n"],[-1.52,0.65,0.52,"n"],[0.76,-1.76,0.57,3],[1.06,1.23,0.6,"n"],[-0.53,0.55,0.65,"n"],[0.46,0.45,0.77,"n"],[-1.14,-0.23,0.81,"n"],[1.44,0.35,0.89,"p"],[-0.15,-0.33,0.93,"n"],[0.84,-0.43,1.05,"p"],[-0.75,-1.11,1.1,"n"],[0.23,-1.21,1.22,"n"],[-1.06,1.1,1.29,0],[-0.07,1.0,1.42,"n"],[0.91,0.9,1.54,4],[-0.68,0.22,1.58,"p"],[0.31,0.12,1.7,"p"],[-0.3,-0.66,1.86,2]];
  var SHADE = { p: ['#7D89CC', '#2A377F'], n: ['#F3F4F7', '#A9AEBE'], open: ['#FFFFFF', '#DAD6CC'], now: ['#FFFFFF', '#C9CEE6'],
    s0: ['#F4F2ED', '#CFCAC0'], s1: ['#F8E9BE', '#C29B3C'], s2: ['#F6DD94', '#C9971F'], s3: ['#D9A53A', '#7A5503'], s5: ['#3A4690', '#0B1035'] };
  var nucId = 0;
  function nucleus(small) {
    var id = 'nk' + (nucId++), open = firstOpen(), said = [];
    var s = svg('svg', { viewBox: '-2.75 -2.75 5.5 5.5', class: 'nk-nucleus' + (small ? ' small' : ''), role: 'img' });
    var defs = svg('defs', {});
    Object.keys(SHADE).forEach(function (k) {
      var g = svg('radialGradient', { id: id + k, cx: '.36', cy: '.32', r: '.75' });
      g.appendChild(svg('stop', { offset: '0', 'stop-color': SHADE[k][0] }));
      g.appendChild(svg('stop', { offset: '1', 'stop-color': SHADE[k][1] }));
      defs.appendChild(g);
    });
    s.appendChild(defs);
    BALL.forEach(function (b) {
      var f = 1 + b[2] * 0.07, k = b[3], cls = 'n';
      if (typeof k === 'number') {
        var r = G.res[k];
        k = r.done ? 's' + ptsOf(Qs[k], r.k) : k === open && !G.done ? 'now' : 'open';
        cls += ' q ' + k;
      }
      s.appendChild(svg('circle', { cx: (b[0] * f).toFixed(3), cy: (b[1] * f).toFixed(3), r: (0.58 * f).toFixed(3), fill: 'url(#' + id + k + ')', class: cls }));
    });
    Qs.forEach(function (q, i) { var r = G.res[i]; said.push('question ' + (i + 1) + ': ' + (r.done ? plural(ptsOf(q, r.k)) : 'to play')); });
    s.setAttribute('aria-label', 'A nucleus of protons and neutrons. Its five front nucleons are today’s questions, ' + said.join('; '));
    return s;
  }

  // every right answer, rarest first, with a filter when the list is long
  function answerList(q, mine) {
    var box = el('div', 'nk-list'), groups = [];
    if (q.answers.length > 24) {
      var lab = el('label', 'nk-filter');
      lab.appendChild(el('span', 'visually-hidden', 'Filter the answers'));
      var f = el('input'); f.type = 'search'; f.placeholder = 'Filter ' + q.answers.length + ' answers'; f.autocomplete = 'off';
      lab.appendChild(f); box.appendChild(lab);
      f.addEventListener('input', function () {
        var t = fold(f.value.trim());
        groups.forEach(function (g) {
          var shown = 0;
          g.items.forEach(function (it) { var on = !t || it.text.indexOf(t) >= 0; it.li.hidden = !on; shown += on; });
          g.head.hidden = g.ul.hidden = !shown;
        });
      });
    }
    var counts = tierCounts(q);
    [5, 3, 2, 1].forEach(function (t) {
      if (!counts[t]) return;
      var xs = q.answers.filter(function (a) { return tierOf(q, a) === t; }).sort(byLabel);
      var head = el('p', 'nk-group t' + t);
      head.appendChild(el('i'));
      head.appendChild(document.createTextNode(t === GEM ? 'The Isomer, 5 points' : TIERS[t - 1][1] + ', ' + plural(t) + ' (' + xs.length + ')'));
      var ul = el('ul', 'nk-answers'), g = { head: head, ul: ul, items: [] };
      xs.forEach(function (a) {
        var li = el('li', mine === a.k ? 'got' : '');
        li.appendChild(el('b', '', a.label));
        if (mine === a.k) li.appendChild(el('span', 'you', 'your answer'));
        if (a.note) li.appendChild(el('span', 'nk-anote', a.note));
        ul.appendChild(li);
        g.items.push({ li: li, text: fold([a.label].concat(a.aka || []).join(' ') + ' ' + (a.note || '')) });
      });
      box.appendChild(head); box.appendChild(ul); groups.push(g);
    });
    return box;
  }

  // ---------- the page
  root.textContent = '';
  var head = el('div', 'nk-top');
  var when = el('div', 'nk-when');
  when.appendChild(el('p', 'nk-date', dateLabel(day)));
  var clock = el('p', 'nk-clock');
  when.appendChild(clock);
  head.appendChild(when);
  var side = el('div', 'nk-side');
  var scoreBox = el('p', 'nk-score');
  var nucHolder = el('div', 'nk-nuc');
  side.appendChild(scoreBox); side.appendChild(nucHolder);
  head.appendChild(side);
  root.appendChild(head);
  var chain = el('ol', 'nk-chain');
  root.appendChild(chain);
  var card = el('div', 'nk-q');
  root.appendChild(card);
  var end = el('div', 'nk-end'); end.hidden = true;
  root.appendChild(end);

  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function runClock() {          // time to midnight in London, when the next set opens
    var now = new Date();
    clock.textContent = '';
    if (past) {
      clock.appendChild(document.createTextNode('A past set, not counted in your stats. '));
      var back = el('a', '', 'Play today’s set'); back.href = location.pathname; clock.appendChild(back);
      return;
    }
    if (dayNumber(now) !== today) { var a = el('a', '', 'The next set is ready: play it'); a.href = location.pathname; clock.appendChild(a); return; }
    var f = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/London', hour: 'numeric', minute: 'numeric', second: 'numeric', hourCycle: 'h23' }).formatToParts(now);
    var t = {}; f.forEach(function (x) { t[x.type] = +x.value; });
    var left = 86400 - (t.hour * 3600 + t.minute * 60 + t.second);
    clock.appendChild(document.createTextNode('Next set in '));
    clock.appendChild(el('b', '', pad(Math.floor(left / 3600)) + ':' + pad(Math.floor(left % 3600 / 60)) + ':' + pad(left % 60)));
  }
  runClock(); if (!past) setInterval(runClock, 1000);

  // the five questions as a decay chain: each link fills with the colour of its score, darker for rarer
  function drawChain(view) {
    chain.textContent = '';
    var open = firstOpen();
    Qs.forEach(function (q, i) {
      var r = G.res[i], p = ptsOf(q, r.k), li = el('li', r.done ? 's' + p : i === open ? 'now' : '');
      var b = el(r.done ? 'button' : 'span', 'nk-link');
      b.appendChild(el('span', 'nk-dot', String(i + 1)));
      b.appendChild(el('span', 'nk-pts', r.done ? plural(p) : i === open ? 'Now' : ''));
      if (r.done) {
        b.type = 'button';
        b.setAttribute('aria-label', 'Question ' + (i + 1) + ', ' + plural(p) + ': look again');
        if (i === view && !G.done) b.setAttribute('aria-current', 'step');
        b.addEventListener('click', function () { if (G.done) { showQuestion(i); } else drawQuestion(i); });
      } else b.setAttribute('aria-label', 'Question ' + (i + 1) + (i === open ? ', now' : ', to come'));
      li.appendChild(b);
      chain.appendChild(li);
    });
    nucHolder.textContent = ''; nucHolder.hidden = G.done; if (!G.done) nucHolder.appendChild(nucleus(true));
    scoreBox.textContent = '';
    scoreBox.appendChild(el('span', '', 'Score'));
    scoreBox.appendChild(el('b', '', String(total())));
    scoreBox.appendChild(el('span', 'of', 'of ' + Qs.length * GEM));
  }

  // the rarity scale (no answer counts: Marcus wants the size of the pool kept hidden)
  function pool(q, hit) {
    var c = tierCounts(q), box = el('div', 'nk-pool' + (hit != null ? ' scored' : ''));
    var ol = el('ol', 'nk-scale');
    TIERS.forEach(function (t) {
      var li = el('li', 't' + t[0] + (hit === t[0] ? ' hit' : '') + '');
      li.appendChild(el('i'));
      li.appendChild(el('b', '', t[1] + ', ' + plural(t[0])));
      li.appendChild(el('span', '', t[0] === GEM ? 'the single most obscure answer' : t[0] === 1 ? 'the obvious ones' : t[0] === 2 ? 'less obvious' : 'obscure'));
      ol.appendChild(li);
    });
    box.appendChild(ol);
    return box;
  }

  function drawQuestion(i, note) {
    var q = Qs[i], r = G.res[i], p = ptsOf(q, r.k), open = firstOpen();
    drawChain(i);
    card.textContent = '';
    var top = el('p', 'nk-topic', 'Question ' + (i + 1) + ' of ' + Qs.length);
    if (q.topic) top.appendChild(el('span', '', q.topic));
    card.appendChild(top);
    card.appendChild(el('h2', 'nk-prompt', q.prompt));
    card.appendChild(pool(q, r.done ? (r.k ? p : 0) : null));

    if (!r.done) {
      var form = el('form', 'nk-form'); form.setAttribute('autocomplete', 'off');
      var label = el('label', 'visually-hidden', 'Your answer'); label.htmlFor = 'nk-input';
      var input = el('input'); input.id = 'nk-input'; input.type = 'text'; input.autocapitalize = 'off'; input.spellcheck = false;
      input.setAttribute('enterkeyhint', 'go');
      input.placeholder = q.kind === 'isotope' ? 'e.g. ' + q.el + '-' + q.answers[0].k : q.kind === 'nuclide' ? 'e.g. ' + q.answers[0].k : q.kind === 'element' ? 'An element, by name or symbol' : 'Your answer';
      var go = el('button', 'btn btn-navy', 'Guess'); go.type = 'submit';
      form.appendChild(label); form.appendChild(input); form.appendChild(go);
      card.appendChild(form);
      var msg = el('p', 'nk-msg', note || ''); msg.setAttribute('aria-live', 'polite');
      card.appendChild(msg);
      card.appendChild(el('p', 'nk-hint', 'One guess. Play safe with a common answer, or risk a rare one for more points.'));
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        var raw = input.value.trim();
        if (!raw) return;
        var j = judge(q, raw);
        if (j.msg) { msg.textContent = j.msg; input.select(); return; }
        r.k = j.k || null; r.miss = j.miss || ''; r.g = raw.slice(0, 60); r.done = true;
        G.q = Math.max(firstOpen(), 0);
        save(); drawQuestion(i);
      });
      input.focus({ preventScroll: true });
      return;
    }

    // the verdict
    var tier = r.k ? p : 0, res = el('div', 'nk-result t' + tier);
    res.setAttribute('aria-live', 'polite');
    var w = el('p', 'nk-word');
    w.appendChild(el('i'));
    w.appendChild(document.createTextNode((r.k ? WORD[p] : 'Not on our list') + ', ' + plural(p)));
    res.appendChild(w);
    res.appendChild(el('p', 'nk-answer', r.k ? answerOf(q, r.k).label : (r.miss || 'That isn’t on our list.')));
    var a = r.k && answerOf(q, r.k);
    if (a && a.note) res.appendChild(el('p', 'nk-note', a.note));
    var gem = answerOf(q, q.gem).label;
    if (r.k === q.gem) res.appendChild(el('p', 'nk-more-note', 'You found the Isomer, the rarest of all ' + q.answers.length + ' answers.'));
    else if (r.k) {
      var rarer = q.answers.filter(function (x) { return tierOf(q, x) > p; }).length;
      res.appendChild(el('p', 'nk-more-note', (rarer === 1 ? 'Only the Isomer was rarer: ' : rarer + ' answers were rarer, including the Isomer: ') + gem + '.'));
    } else {
      var rare = q.answers.filter(function (x) { return x.pts === 3 && x.k !== q.gem; }).sort(byLabel).filter(function (x, j, xs) { return xs.length <= 3 || j % Math.floor(xs.length / 3) === Math.floor(xs.length / 6); }).slice(0, 3).map(function (x) { return x.label; });
      res.appendChild(el('p', 'nk-more-note', (rare.length ? 'Rare answers you could have given: ' + listWords(rare) + '. ' : '') + 'The Isomer was ' + gem + '.'));
    }
    card.appendChild(res);
    var all = el('details', 'nk-all');
    all.appendChild(el('summary', '', 'See all ' + q.answers.length + ' answers'));
    all.appendChild(answerList(q, r.k));
    card.appendChild(all);
    var next = el('button', 'btn btn-navy nk-next', open < 0 ? 'See your score' : open === i + 1 ? 'Next question' : 'Back to question ' + (open + 1));
    next.type = 'button';
    next.addEventListener('click', function () {
      if (open < 0) finish(true);
      else { drawQuestion(open); root.scrollIntoView({ block: 'start', behavior: 'smooth' }); }
    });
    card.appendChild(next);
    next.focus({ preventScroll: true });
  }

  // after the set, a question can be looked at again from the chain
  function showQuestion(i) {
    end.hidden = true; card.hidden = false;
    drawQuestion(i);
    var back = card.querySelector('.nk-next');
    back.textContent = 'Back to your score';
    back.replaceWith(back.cloneNode(true));
    card.querySelector('.nk-next').addEventListener('click', function () { card.hidden = true; end.hidden = false; drawChain(-1); drawEnd(); });
  }

  function shareText() {
    return 'Daily Nucleus, ' + dateLabel(day) + ': ' + total() + '/' + (Qs.length * GEM) + '\n' +
      Qs.map(function (q, i) { return MARK[ptsOf(q, G.res[i].k)]; }).join(' ') + '\n' + D.url;
  }

  function finish(first) {
    if (first && !G.done && !past && S.last !== today) {          // once a day, even if the day's set was changed
      S.played++;
      S.streak = S.last === today - 1 ? S.streak + 1 : 1;
      S.best = Math.max(S.best, total());
      S.isomers += isomers();
      S.last = today;
      store.hist[today] = total();
    }
    if (!past && S.last === today && store.hist[today] == null) store.hist[today] = total();   // today's set was changed after playing
    G.done = true;
    save();
    card.hidden = true; end.hidden = false;
    drawChain(-1);
    drawEnd();
    if (first) root.scrollIntoView({ block: 'start', behavior: 'smooth' });
  }

  // where a score sits among players: modelled, not measured (nothing is sent anywhere). A typical player
  // misses 12% of the time and otherwise picks common, uncommon, rare or the Isomer in the shares below; the
  // five questions' score distributions are convolved, and a score beats everything below it and half of ties.
  var PICK = { 0: 0.12, 1: 0.52, 2: 0.24, 3: 0.10, 5: 0.02 };
  function percentile(score) {
    var dist = [1];
    Qs.forEach(function (q) {
      var c = tierCounts(q), p = {}, sum = 0, k, next = [];
      for (k in PICK) if (+k === 0 || c[k]) { p[k] = PICK[k]; sum += PICK[k]; }
      for (var s = 0; s < dist.length; s++) for (k in p) next[s + +k] = (next[s + +k] || 0) + dist[s] * p[k] / sum;
      dist = []; for (var j = 0; j < next.length; j++) dist[j] = next[j] || 0;
    });
    var below = 0;
    for (var s = 0; s < dist.length; s++) { if (s < score) below += dist[s] || 0; else if (s === score) below += (dist[s] || 0) / 2; }
    return Math.max(1, Math.min(99, Math.round(below * 100)));
  }

  function verdict(t) {
    var max = Qs.length * GEM;
    if (t >= max * 0.8) return 'Outstanding. Hardly anyone finds that many rare answers.';
    if (t >= max * 0.6) return 'A strong set: you took risks and they paid off.';
    if (t >= max * 0.4) return 'A solid set.';
    if (t > 0) return '';
    return 'Nothing scored this time. There’s a new set every day.';
  }

  // one row per question: the prompt, your answer with its rarity and points, the Isomer, and every answer.
  // Without res (yesterday's answers) a row shows the Isomer instead of an answer.
  function summary(qs, res) {
    var ol = el('ol', 'nk-summary');
    qs.forEach(function (q, i) {
      var r = res && res[i], k = r && r.k, p = r ? ptsOf(q, k) : GEM, gem = answerOf(q, q.gem).label;
      var li = el('li', 'nk-row t' + (r && !k ? 0 : p));
      var hd = el('p', 'nk-row-q');
      hd.appendChild(el('span', 'n', 'Question ' + (i + 1)));
      hd.appendChild(document.createTextNode(q.prompt));
      li.appendChild(hd);
      var main = el('p', 'nk-row-a');
      if (!r) {
        main.appendChild(el('span', 'ans', 'The Isomer: ' + gem));
      } else if (k) {
        main.appendChild(el('span', 'ans', answerOf(q, k).label));
      } else {
        main.appendChild(el('span', 'ans miss', r.g ? '\u201c' + r.g + '\u201d' : 'Not on our list'));
      }
      if (r) {
        var sc = el('span', 'pts');
        sc.appendChild(el('i'));
        sc.appendChild(document.createTextNode((k ? (p === GEM ? 'Isomer' : WORD[p]) : 'Not on our list') + ', ' + plural(p)));
        main.appendChild(sc);
      }
      li.appendChild(main);
      if (r) li.appendChild(el('p', 'nk-row-gem', k === q.gem ? 'You found the Isomer, the rarest answer.' : 'The Isomer was ' + gem + '.'));
      var d = el('details', 'nk-all');
      d.appendChild(el('summary', '', 'All ' + q.answers.length + ' answers'));
      d.appendChild(answerList(q, k || null));
      li.appendChild(d);
      ol.appendChild(li);
    });
    return ol;
  }

  // the scores of every set played on its day, in five bands
  function history() {
    var days = Object.keys(store.hist);
    if (days.length < 1) return null;
    var bands = [[0, 4], [5, 9], [10, 14], [15, 19], [20, 25]], n = bands.map(function () { return 0; }), mine = -1, t = total();
    days.forEach(function (d) { var v = store.hist[d]; bands.forEach(function (b, j) { if (v >= b[0] && v <= b[1]) n[j]++; }); });
    if (!past) bands.forEach(function (b, j) { if (t >= b[0] && t <= b[1]) mine = j; });
    var top = Math.max.apply(null, n), box = el('figure', 'nk-hist');
    box.appendChild(el('figcaption', '', 'Your scores, ' + days.length + (days.length === 1 ? ' set' : ' sets')));
    var ol = el('ol');
    bands.forEach(function (b, j) {
      var li = el('li', j === mine ? 'mine' : '');
      li.setAttribute('aria-label', b[0] + ' to ' + b[1] + ' points: ' + n[j] + (n[j] === 1 ? ' set' : ' sets') + (j === mine ? ', including today' : ''));
      li.appendChild(el('span', 'v', String(n[j])));
      var bar = el('span', 'bar'); bar.style.height = (n[j] ? Math.max(6, 100 * n[j] / top) : 0) + '%';
      var well = el('span', 'well'); well.appendChild(bar); li.appendChild(well);
      li.appendChild(el('span', 'k', b[0] + '–' + b[1]));
      ol.appendChild(li);
    });
    box.appendChild(ol);
    return box;
  }

  function drawEnd() {
    end.textContent = '';
    var hero = el('div', 'nk-hero');
    var fig = el('figure', 'nk-fig');
    fig.appendChild(nucleus(false));
    fig.appendChild(el('figcaption', '', 'Protons in blue, neutrons in grey. Your five answers glow gold by score.'));
    hero.appendChild(fig);
    var sc = el('div', 'nk-tally');
    var big = el('p', 'nk-big');
    big.appendChild(el('b', '', String(total())));
    big.appendChild(document.createTextNode(' out of ' + Qs.length * GEM));
    sc.appendChild(big);
    var n = isomers();
    var pc = percentile(total()), rank = el('p', 'nk-rank');
    rank.appendChild(document.createTextNode(pc >= 50 ? 'You’re in the top ' + Math.max(1, 100 - pc) + '% of players' : 'Better than ' + pc + '% of players'));
    sc.appendChild(rank);
    sc.appendChild(el('p', 'nk-sub', (verdict(total()) + ' ').trimStart() + (n ? 'You found ' + (n === 1 ? 'an Isomer' : n + ' Isomers') + '.' : 'Each question hid one Isomer.')));
    var acts = el('div', 'nk-acts');
    var share = el('button', 'btn btn-navy', 'Share your result'); share.type = 'button';
    share.addEventListener('click', function () {
      var t = shareText();
      if (navigator.share && /Mobi|Android|iPhone|iPad/.test(navigator.userAgent)) { navigator.share({ text: t }).catch(function () {}); return; }
      (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(function () {
        share.textContent = 'Copied to clipboard';
        setTimeout(function () { share.textContent = 'Share your result'; }, 2500);
      }, function () { window.prompt('Copy your result:', t); });
    });
    acts.appendChild(share);
    if (past) { var back = el('a', 'btn btn-line', 'Play today’s set'); back.href = location.pathname; acts.appendChild(back); }
    sc.appendChild(acts);
    hero.appendChild(sc);
    end.appendChild(hero);

    var sheet = el('div', 'nk-sheet');
    sheet.appendChild(el('h3', '', 'Your answers'));
    sheet.appendChild(summary(Qs, G.res));
    end.appendChild(sheet);
    var row = el('div', 'nk-statrow');
    var stats = el('dl', 'nk-stats'), hs = Object.keys(store.hist).map(function (d) { return store.hist[d]; });
    var avg = hs.length ? (hs.reduce(function (a, b) { return a + b; }, 0) / hs.length).toFixed(1).replace(/\.0$/, '') : '–';
    [['Sets played', S.played], ['Average', avg], ['Best score', S.best], ['Streak', S.streak], ['Isomers found', S.isomers]].forEach(function (s) {
      var d = el('div'); d.appendChild(el('dt', '', s[0])); d.appendChild(el('dd', '', String(s[1]))); stats.appendChild(d);
    });
    row.appendChild(stats);
    var h = history();
    if (h) row.appendChild(h);
    end.appendChild(row);
    if (past) end.appendChild(el('p', 'nk-small', 'Past sets don’t count towards your stats.'));

  }

  if (G.done) finish(false); else drawQuestion(Math.max(firstOpen(), 0));

  // ---------- yesterday's answers, and the past sets to play
  var y = document.getElementById('nucleus-yesterday');
  if (y && today > 1) {
    y.appendChild(el('p', 'nk-yset', dateLabel(today - 1)));
    y.appendChild(summary(questionsFor(today - 1), null));
    y.closest('details').hidden = false;
  }
  var pl = document.getElementById('nucleus-past');
  if (pl && today > firstPast) {
    var ul = el('ul', 'nk-past');
    for (var n = today - 1; n >= firstPast; n--) {
      var g = store.games[n], gq = questionsFor(n);
      if (g && g.ids !== gq.map(function (q) { return q.id; }).join(',')) g = null;
      var done = g && g.done;
      var li = el('li', n === day ? 'on' : '');
      var a = el('a'); a.href = '?day=' + n;
      a.appendChild(el('span', 'd', dateLabel(n, true)));
      var t = done ? gq.reduce(function (s, q, i) { return s + ptsOf(q, g.res[i].k); }, 0) : null;
      a.appendChild(el('span', 's', done ? t + ' out of ' + Qs.length * GEM : g ? 'Carry on' : 'Play'));
      li.appendChild(a); ul.appendChild(li);
    }
    pl.appendChild(ul);
    pl.closest('details').hidden = false;
    if (past) pl.closest('details').open = true;
  }

  // ---------- members: saved scores, friends, daily reminders (only when the page has the members' server address)
  var API = root.dataset.api || '';
  function session() { try { var s = JSON.parse(localStorage.getItem('ciynn-session')); return s && s.expires * 1000 > Date.now() ? s : null; } catch (e) { return null; } }
  function api(method, route, body) {
    var s = session(), headers = { 'Content-Type': 'application/json' };
    if (s) headers.Authorization = 'Bearer ' + s.token;
    return fetch(API + route, { method: method, headers: headers, body: body ? JSON.stringify(body) : undefined, credentials: 'omit' })
      .then(function (r) {
        return r.json().then(function (j) {
          if (r.status === 401) { try { localStorage.removeItem('ciynn-session'); } catch (e) {} }
          return r.ok ? j : Promise.reject(j);
        });
      }, function () { return Promise.reject({ message: 'Couldn’t reach the members’ server. Please try again in a minute.' }); });
  }
  function signedIn() { return !!(API && session()); }
  var SIGNIN = 'members.html?next=play';

  function syncScores() {                                 // send every day played here; the first score saved for a day stands
    if (!signedIn()) return Promise.resolve();
    var out = {};
    Object.keys(store.hist).forEach(function (d) { out[d] = { score: store.hist[d] }; });
    if (store.hist[today] != null && G.done && !past) out[today] = { score: store.hist[today], isomers: isomers() };
    if (!Object.keys(out).length) return Promise.resolve();
    return api('POST', 'game/scores', { scores: out }).catch(function () {});
  }

  // the real spread of today's scores once enough members have played, blended in as more play
  function realRank() {
    if (!API || past) return;
    api('GET', 'game/dist?day=' + today).then(function (r) {
      if (!r.n || !Object.keys(r.counts).length) return;
      var t = total(), below = 0, same = 0;
      Object.keys(r.counts).forEach(function (s) { if (+s < t) below += r.counts[s]; else if (+s === t) same += r.counts[s]; });
      var real = 100 * (below + same / 2) / r.n, w = Math.min(1, r.n / 50);
      var pc = Math.round(w * real + (1 - w) * percentile(t));
      var rank = end.querySelector('.nk-rank');
      if (rank) rank.textContent = pc >= 50 ? 'You’re in the top ' + Math.max(1, 100 - pc) + '% of players' : 'Better than ' + pc + '% of players';
    }, function () {});
  }

  function button(text, cls, fn) { var b = el('button', cls || 'btn btn-line', text); b.type = 'button'; b.addEventListener('click', fn); return b; }
  function msgLine() { var p = el('p', 'nk-msg'); p.setAttribute('role', 'status'); return p; }

  // signed out: a one-off prompt after finishing, and a quiet line in the results
  function invite(first) {
    var box = el('section', 'nk-social nk-invite');
    box.appendChild(el('h3', '', 'Keep your scores and play with friends'));
    box.appendChild(el('p', '', 'With a free account your scores are saved on every device, you can see how your friends did each day, and you can get a daily reminder.'));
    var a = el('div', 'nk-acts'), go = el('a', 'btn btn-navy', 'Sign in or create an account'); go.href = SIGNIN;
    a.appendChild(go); box.appendChild(a);
    end.appendChild(box);
    if (first && !store.noInvite && typeof HTMLDialogElement === 'function') {
      var d = el('dialog', 'nk-dialog');
      d.setAttribute('aria-labelledby', 'nk-dialog-h');
      var h = el('h2', '', 'Save your score?'); h.id = 'nk-dialog-h'; d.appendChild(h);
      d.appendChild(el('p', '', 'Create a free account to keep your scores, add friends and get a daily reminder. It takes a minute.'));
      var acts = el('div', 'nk-acts'), yes = el('a', 'btn btn-navy', 'Create an account'); yes.href = 'members.html?next=play#create';
      acts.appendChild(yes);
      acts.appendChild(button('Not now', 'btn btn-line', function () { store.noInvite = 1; save(); d.close(); }));
      d.appendChild(acts);
      document.body.appendChild(d);
      setTimeout(function () { try { d.showModal(); } catch (e) {} }, 900);
    }
  }

  // signed in: friends and reminders
  function friends(box) {
    var sec = el('section', 'nk-social nk-friends');
    var head = el('div', 'nk-sechead'), you = el('p', 'nk-you');
    head.appendChild(el('h3', '', 'Friends')); head.appendChild(you);
    sec.appendChild(head);
    var body = el('div', 'nk-fbody'), msg = msgLine();
    sec.appendChild(body);
    var form = el('form', 'nk-addfriend nk-field');
    var lab = el('label', '', 'Add a friend by their username'); lab.htmlFor = 'nk-friend';
    var row = el('div', 'nk-inline');
    var inp = el('input'); inp.id = 'nk-friend'; inp.name = 'username'; inp.autocomplete = 'off'; inp.required = true; inp.maxLength = 30;
    inp.placeholder = 'Their username'; inp.spellcheck = false; inp.autocapitalize = 'none';
    var add = el('button', 'btn btn-navy', 'Send request'); add.type = 'submit';
    row.appendChild(inp); row.appendChild(add);
    form.appendChild(lab); form.appendChild(row);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      api('POST', 'friends/add', { username: inp.value.trim() }).then(function (r) {
        msg.textContent = r.state === 'friends' ? 'You’re now friends.' : 'Request sent. They’ll see it next time they play.';
        inp.value = ''; load();
      }, function (er) { msg.textContent = (er && er.message) || 'Couldn’t send that request.'; });
    });
    sec.appendChild(form); sec.appendChild(msg);
    box.appendChild(sec);

    function avg(sc) {
      var v = Object.keys(sc).filter(function (d) { return +d > today - 30; }).map(function (d) { return sc[d]; });
      return v.length ? (v.reduce(function (a, b) { return a + b; }, 0) / v.length).toFixed(1).replace(/\.0$/, '') : '–';
    }
    function showName(name) {                              // your username, with a button to copy it to send to friends
      you.textContent = '';
      you.appendChild(document.createTextNode('Your username '));
      you.appendChild(el('b', '', name));
      if (navigator.clipboard) you.appendChild(button('Copy', 'nk-textbtn', function () {
        var b = this;
        navigator.clipboard.writeText(name).then(function () { b.textContent = 'Copied'; setTimeout(function () { b.textContent = 'Copy'; }, 2000); });
      }));
    }
    function load() {
      api('GET', 'friends').then(function (r) {
        body.textContent = '';
        showName(r.me.username);
        r.incoming.forEach(function (p) {
          var req = el('div', 'nk-req'), who = el('span');
          who.appendChild(el('b', '', p.name)); who.appendChild(document.createTextNode(' (' + p.username + ') wants to be friends.'));
          var acts = el('div');
          acts.appendChild(button('Accept', 'btn btn-navy btn-sm', function () { api('POST', 'friends/answer', { username: p.username, accept: true }).then(load); }));
          acts.appendChild(button('Decline', 'btn btn-line btn-sm', function () { api('POST', 'friends/answer', { username: p.username, accept: false }).then(load); }));
          req.appendChild(who); req.appendChild(acts); body.appendChild(req);
        });
        var t = el('table', 'nk-board');
        t.appendChild(el('caption', 'nk-vh', 'Today’s scores, and the average over the last 30 days'));
        var hr = el('tr');
        [['', 'Player'], ['Today'], ['30-day avg'], ['', 'Actions']].forEach(function (h) {
          var th = el('th', '', h[0]); th.scope = 'col';
          if (h[1]) th.appendChild(el('span', 'nk-vh', h[1]));
          hr.appendChild(th);
        });
        var thead = el('thead'); thead.appendChild(hr); t.appendChild(thead);
        var tb = el('tbody');
        var people = [{ name: 'You', username: r.me.username, scores: r.me.scores, me: true }].concat(r.friends);
        people.sort(function (a, b) { return (b.scores[r.today] == null ? -1 : b.scores[r.today]) - (a.scores[r.today] == null ? -1 : a.scores[r.today]); });
        people.forEach(function (p) {
          var tr = el('tr', p.me ? 'me' : '');
          var th = el('th', '', p.me ? 'You' : p.name); th.scope = 'row'; tr.appendChild(th);
          var s = p.scores[r.today], td = el('td');
          if (s == null) td.appendChild(el('span', 'nk-none', 'Not played yet'));
          else {
            var sc = el('span', 'nk-fscore'); sc.appendChild(el('b', '', String(s))); sc.appendChild(document.createTextNode(' / ' + Qs.length * GEM));
            var bar = el('span', 'nk-bar'), fill = el('i'); fill.style.width = Math.round(100 * s / (Qs.length * GEM)) + '%'; bar.appendChild(fill);
            td.appendChild(sc); td.appendChild(bar);
          }
          tr.appendChild(td);
          tr.appendChild(el('td', 'nk-avg', avg(p.scores)));
          var rm = el('td');
          if (!p.me) {
            var x = button('Remove', 'nk-textbtn', function () {
              if (window.confirm('Remove ' + p.name + ' from your friends?')) api('POST', 'friends/remove', { username: p.username }).then(load);
            });
            x.setAttribute('aria-label', 'Remove ' + p.name);
            rm.appendChild(x);
          }
          tr.appendChild(rm); tb.appendChild(tr);
        });
        t.appendChild(tb);
        body.appendChild(t);
        if (!r.friends.length) body.appendChild(el('p', 'nk-empty', 'Add friends to see how they did each day. Send them your username, or add theirs below.'));
        if (r.outgoing.length) body.appendChild(el('p', 'nk-small', 'Waiting for ' + listWords(r.outgoing.map(function (p) { return p.name; })) + ' to accept.'));
      }, function (er) { body.textContent = (er && er.message) || 'Couldn’t load your friends.'; });
    }
    load();
  }

  function b64ToBytes(s) {
    var b = atob((s + '==='.slice((s.length + 3) % 4)).replace(/-/g, '+').replace(/_/g, '/')), out = new Uint8Array(b.length);
    for (var i = 0; i < b.length; i++) out[i] = b.charCodeAt(i);
    return out;
  }
  function reminders(box) {
    var sec = el('section', 'nk-social nk-remind');
    sec.appendChild(el('h3', '', 'Daily reminder'));
    var body = el('div'), msg = msgLine();
    sec.appendChild(body); sec.appendChild(msg);
    box.appendChild(sec);
    var ics = el('a', '', 'add a daily reminder to your calendar'); ics.href = 'daily-nucleus.ics'; ics.download = 'daily-nucleus.ics';
    function calendarLine(text) { var p = el('p', 'nk-small', text); p.appendChild(ics); p.appendChild(document.createTextNode('.')); return p; }
    if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
      var iOS = /iPhone|iPad/.test(navigator.userAgent);
      body.appendChild(el('p', '', iOS ? 'On iPhone and iPad, reminders work once you add this page to your Home Screen (Share, then Add to Home Screen) and open the game from there.'
        : 'This browser can’t show reminders from websites.'));
      body.appendChild(calendarLine('Or '));
      return;
    }
    var hourSel = el('select'); hourSel.name = 'hour'; hourSel.id = 'nk-hour';
    for (var h = 6; h <= 22; h++) { var o = el('option', '', (h < 10 ? '0' : '') + h + ':00'); o.value = h; hourSel.appendChild(o); }
    hourSel.value = 9;
    var on = button('Turn on', 'btn btn-navy', subscribe), off = button('Turn off', 'btn btn-line', unsubscribe);
    body.appendChild(el('p', 'nk-lede', 'A notification on days you haven’t played yet.'));
    var field = el('div', 'nk-field'), lab = el('label', '', 'Remind me at (UK time)'); lab.htmlFor = 'nk-hour';
    var row = el('div', 'nk-inline'); row.appendChild(hourSel); row.appendChild(on); row.appendChild(off);
    field.appendChild(lab); field.appendChild(row); body.appendChild(field);
    body.appendChild(calendarLine('Prefer your calendar? You can '));
    function state(sub) { on.hidden = !!sub; off.hidden = !sub; hourSel.disabled = !!sub; }
    var reg = navigator.serviceWorker.register('sw.js');
    reg.then(function (r) { return r.pushManager.getSubscription(); }).then(function (sub) {
      state(sub);
      if (sub && store.remindHour) hourSel.value = store.remindHour;
    }, function () { state(null); });
    function subscribe() {
      msg.textContent = '';
      Notification.requestPermission().then(function (p) {
        if (p !== 'granted') { msg.textContent = 'Notifications are blocked for this site. Allow them in your browser’s settings, then try again.'; return; }
        return Promise.all([reg, api('GET', 'push/key')]).then(function (x) {
          return x[0].pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(x[1].key) });
        }).then(function (sub) {
          return api('POST', 'push/subscribe', { subscription: sub.toJSON(), hour: +hourSel.value }).then(function () {
            store.remindHour = +hourSel.value; save(); state(sub);
            msg.textContent = 'Reminders are on, at ' + hourSel.options[hourSel.selectedIndex].text + ' each day you haven’t played.';
          });
        });
      }).catch(function (er) { msg.textContent = (er && er.message) || 'Couldn’t turn on reminders in this browser.'; });
    }
    function unsubscribe() {
      reg.then(function (r) { return r.pushManager.getSubscription(); }).then(function (sub) {
        if (!sub) { state(null); return; }
        var endpoint = sub.endpoint;
        return sub.unsubscribe().then(function () { return api('POST', 'push/unsubscribe', { endpoint: endpoint }); })
          .then(function () { state(null); msg.textContent = 'Reminders are off.'; });
      }).catch(function () { msg.textContent = 'Couldn’t turn reminders off. Try again, or block notifications for this site in your browser.'; });
    }
  }

  function social(first) {
    if (!API) return;
    var old = end.querySelector('.nk-socialwrap'); if (old) old.remove();
    var inv = end.querySelector('.nk-invite'); if (inv) inv.remove();
    realRank();
    if (!signedIn()) { invite(first); return; }
    var wrap = el('div', 'nk-socialwrap');
    end.appendChild(wrap);
    syncScores().then(function () { friends(wrap); reminders(wrap); });
  }

  var baseFinish = finish, baseDrawEnd = drawEnd, firstTime = false;    // the results screen gets the members' part
  drawEnd = function () { baseDrawEnd(); social(firstTime); firstTime = false; };
  finish = function (first) { firstTime = !!first; baseFinish(first); };
  if (G.done) social(false);
  else if (signedIn()) syncScores();
})();
