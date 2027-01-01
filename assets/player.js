// Talk player: subtitles (English and machine translations), subtitle size, playback speed, skip buttons, a
// clickable transcript that follows the talk, resume where you left off, and keyboard shortcuts.
// Choices are remembered in this browser only (localStorage), never sent anywhere.
(function () {
  'use strict';
  var box = document.querySelector('[data-player]');
  if (!box) return;
  var video = box.querySelector('video'), id = box.dataset.player;
  var $ = function (s) { return box.querySelector(s); };
  var PREFS = 'ciynn-player', POS = 'ciynn-pos-' + id;
  var prefs = {};
  try { prefs = JSON.parse(localStorage.getItem(PREFS)) || {}; } catch (e) {}
  function save() { try { localStorage.setItem(PREFS, JSON.stringify(prefs)); } catch (e) {} }
  function clock(t) {
    t = Math.max(0, Math.floor(t)); var h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60, s = t % 60;
    return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(s).padStart(2, '0');
  }

  // ---------------------------------------------------------------- speed
  var speed = $('[data-speed]');
  function setSpeed(v) {
    v = Math.min(2, Math.max(0.5, Math.round(v * 100) / 100));
    video.playbackRate = v; video.defaultPlaybackRate = v;
    if (![].some.call(speed.options, function (o) { return +o.value === v; })) speed.add(new Option(v + '×', v));
    speed.value = String(v); prefs.speed = v; save();
  }
  speed.addEventListener('change', function () { setSpeed(+speed.value); });

  // ---------------------------------------------------------------- subtitles and transcript
  var subs = $('[data-subs]'), list = $('[data-transcript]'), search = $('[data-tsearch]'), follow = $('[data-follow]');
  var tracks = [].slice.call(video.textTracks), rows = [], current = -1;
  function trackFor(lang) { return tracks.filter(function (t) { return t.language === lang; })[0]; }
  function setSubs(lang) {
    tracks.forEach(function (t) { t.mode = t.language === lang ? 'showing' : (t.language === transcriptLang() ? 'hidden' : 'disabled'); });
    subs.value = lang || ''; prefs.subs = lang || ''; save();
    buildTranscript();
  }
  function transcriptLang() { return subs.value || 'en'; }
  function buildTranscript() {
    var t = trackFor(transcriptLang());
    if (!t) return;
    if (t.mode === 'disabled') t.mode = 'hidden';
    var cues = t.cues;
    if (!cues || !cues.length) { setTimeout(buildTranscript, 200); return; }   // still loading
    list.textContent = ''; rows = []; current = -1;
    list.setAttribute('lang', t.language);
    list.dir = t.language === 'ar' ? 'rtl' : 'ltr';
    for (var i = 0; i < cues.length; i++) {
      var c = cues[i], li = document.createElement('li'), b = document.createElement('button');
      b.type = 'button'; b.dataset.t = c.startTime;
      var tm = document.createElement('span'); tm.className = 'tm'; tm.textContent = clock(c.startTime);
      var tx = document.createElement('span'); tx.textContent = c.text.replace(/\n/g, ' ');
      b.appendChild(tm); b.appendChild(tx); li.appendChild(b); list.appendChild(li);
      rows.push({ li: li, start: c.startTime, end: c.endTime, text: tx.textContent.toLowerCase() });
    }
    filter();
    highlight(true);
  }
  list.addEventListener('click', function (ev) {
    var b = ev.target.closest('button[data-t]');
    if (b) { video.currentTime = +b.dataset.t + 0.01; video.play(); }
  });
  function highlight(force) {
    var t = video.currentTime, k = -1;
    for (var i = 0; i < rows.length; i++) { if (rows[i].start <= t) k = i; else break; }
    if (k === current && !force) return;
    if (rows[current]) rows[current].li.classList.remove('now');
    current = k;
    if (rows[k]) {
      rows[k].li.classList.add('now');
      if (follow.checked && !search.value) {
        var top = rows[k].li.offsetTop - list.offsetTop - list.clientHeight / 3;
        list.scrollTo({ top: top, behavior: force ? 'auto' : 'smooth' });
      }
    }
  }
  function filter() {
    var q = search.value.trim().toLowerCase(), n = 0;
    rows.forEach(function (r) { var hit = !q || r.text.indexOf(q) >= 0; r.li.hidden = !hit; if (hit) n++; });
    $('[data-tcount]').textContent = q ? n + ' found' : '';
  }
  search.addEventListener('input', filter);
  subs.addEventListener('change', function () { setSubs(subs.value); });
  video.addEventListener('timeupdate', function () { highlight(false); });

  // caption size
  var size = $('[data-capsize]');
  function setSize(v) { box.dataset.cap = v; size.value = v; prefs.cap = v; save(); }
  size.addEventListener('change', function () { setSize(size.value); });

  // transcript downloads (plain text, in the chosen language)
  $('[data-tdownload]').addEventListener('click', function () {
    var t = trackFor(transcriptLang()); if (!t || !t.cues) return;
    var out = [].map.call(t.cues, function (c) { return '[' + clock(c.startTime) + '] ' + c.text.replace(/\n/g, ' '); }).join('\n');
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([box.dataset.title + '\n' + box.dataset.speaker + '\n\n' + out + '\n'], { type: 'text/plain;charset=utf-8' }));
    a.download = id + '.' + transcriptLang() + '.txt'; a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 3000);
  });

  // ---------------------------------------------------------------- skip, resume, shortcuts
  function skip(s) { video.currentTime = Math.min(video.duration || 1e9, Math.max(0, video.currentTime + s)); }
  $('[data-back]').addEventListener('click', function () { skip(-10); });
  $('[data-fwd]').addEventListener('click', function () { skip(10); });

  var resume = $('[data-resume]'), saved = 0;
  try { saved = +localStorage.getItem(POS) || 0; } catch (e) {}
  if (saved > 20) {
    resume.querySelector('span').textContent = clock(saved);
    resume.classList.remove('hidden');
    resume.addEventListener('click', function () { video.currentTime = saved; video.play(); resume.classList.add('hidden'); });
  }
  var lastSave = 0;
  video.addEventListener('timeupdate', function () {
    if (Date.now() - lastSave < 5000) return;
    lastSave = Date.now();
    try {
      if (video.duration && video.currentTime > video.duration - 15) localStorage.removeItem(POS);
      else if (video.currentTime > 5) localStorage.setItem(POS, String(Math.floor(video.currentTime)));
    } catch (e) {}
  });
  video.addEventListener('play', function () { resume.classList.add('hidden'); });

  document.addEventListener('keydown', function (ev) {
    if (ev.ctrlKey || ev.metaKey || ev.altKey || /INPUT|SELECT|TEXTAREA|BUTTON/.test(document.activeElement.tagName) && document.activeElement !== video) return;
    var k = ev.key;
    if (k === ' ' || k === 'k') { video.paused ? video.play() : video.pause(); }
    else if (k === 'j' || k === 'ArrowLeft') skip(k === 'j' ? -10 : -5);
    else if (k === 'l' || k === 'ArrowRight') skip(k === 'l' ? 10 : 5);
    else if (k === '>' || k === '.') setSpeed(video.playbackRate + 0.25);
    else if (k === '<' || k === ',') setSpeed(video.playbackRate - 0.25);
    else if (k === 'c') setSubs(subs.value ? '' : (prefs.lastSubs || 'en'));
    else if (k === 'f') { if (document.fullscreenElement) document.exitFullscreen(); else video.requestFullscreen(); }
    else if (k === 'm') video.muted = !video.muted;
    else return;
    ev.preventDefault();
  });
  subs.addEventListener('change', function () { if (subs.value) { prefs.lastSubs = subs.value; save(); } });

  // ---------------------------------------------------------------- start with the visitor's last choices
  setSpeed(prefs.speed || 1);
  setSize(prefs.cap || 'm');
  var want = prefs.subs !== undefined ? prefs.subs : 'en';
  if (want && !trackFor(want)) want = 'en';
  setSubs(want);
})();
