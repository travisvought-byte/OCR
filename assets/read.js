// "Listen to this page": reads the page out loud. Pages voiced ahead of time with ElevenLabs (assets/audio/, made by
// scripts/narrate.py and listed in assets/audio/manifest.json) play that recording, one clip per piece; any other page,
// or a clip that won't play, uses the browser's own voice (speechSynthesis). The button stays hidden when neither works.
// What is read: the page's headings, paragraphs, list items and listing details, in order, in pieces: each listing card
// on its own, and the text between cards cut at each h2. Menus, search boxes, buttons, tags, "checked" lines, maps and the footer are skipped. scripts/narrate.py reads
// the same way, so the recording and the browser voice say the same words.
(function () {
  var btn = document.querySelector('.readaloud');
  if (!btn) return;
  var hasSpeech = 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined';
  var canAudio = typeof window.Audio === 'function' && !!window.fetch;
  if (!hasSpeech && !canAudio) return;
  var synth = hasSpeech ? window.speechSynthesis : null, label = btn.querySelector('span');
  var me = document.currentScript || document.querySelector('script[src*="assets/read.js"]');
  var base = me ? me.src.replace(/assets\/read\.js(\?.*)?$/, '') : '';
  var here = location.href.split('#')[0].split('?')[0];
  var rel = base && here.indexOf(base) === 0 ? here.slice(base.length) : '';
  if (rel === '' || /\/$/.test(rel)) rel += 'index.html';
  else if (!/\.html$/.test(rel)) rel += '.html';
  var manifest = null, audio = null, run = 0, lit = null;

  var READ = 'h1, h2, h3, h4, p, li, dt, dd, caption, th, td, figcaption';
  var NEST = 'h1, h2, h3, h4, p, li, dt, dd, caption, th, td, figcaption';
  var SKIP = 'footer, nav, form, button, select, svg, .finder, .chips, .tags, .checked, .actions, .listen, .cta, .hero-map, .noread, #map, [hidden]';
  var END = /[.!?:;\u2026]["'\u201d\u2019)]*$/;
  var BLOCK = '.t, .num, h1, h2, h3, h4, p, li, dt, dd'; // pieces that end a sentence inside a read element

  // The words of one element: its text pieces joined with spaces, so "<strong>Title</strong><span>text</span>"
  // reads as two words, not one; a tile's title (class "t"), a step number or a nested heading or paragraph ends its sentence.
  function words(el) {
    var out = [];
    (function walk(n) {
      for (var c = n.firstChild; c; c = c.nextSibling) {
        if (c.nodeType === 3) out.push(c.nodeValue);
        else if (c.nodeType === 1) {
          if (c.matches('.sr, svg, script, style, button, .tags, .checked, .actions')) continue;
          var start = out.length;
          walk(c);
          if (c.matches(BLOCK)) {
            var t = out.slice(start).join(' ').replace(/\s+/g, ' ').trim();
            out.length = start;
            if (t) out.push(END.test(t) ? t : t + '.');
          }
        }
      }
    })(el);
    return out.join(' ').replace(/\s+/g, ' ').replace(/ ([.,;:!?])/g, '$1').trim();
  }
  // The page's text in pieces, the way scripts/narrate.py cuts it: each listing card is a piece of its own, and the
  // text between cards is a piece, cut again at each h2. Each piece is a list of {t: text, head: pause after it in ms,
  // el: element}; piece.mark is what to outline while it plays (the card, or the h2 it starts with).
  var HEAD_PAUSE = { H1: 1000, H2: 1000, H3: 800, H4: 500 }, SECTION_PAUSE = 500;
  function collect() {
    var out = [], last = false, main = document.getElementById('main');
    main.querySelectorAll(READ).forEach(function (el) {
      if (el.closest(SKIP)) return;
      if (el.parentElement && el.parentElement.closest(NEST)) return; // read nested text once
      var t = words(el);
      if (!t) return;
      var card = el.closest('article.card');
      if (!out.length || el.tagName === 'H2' || card !== last) {
        out.push([]);
        out[out.length - 1].mark = card || (el.tagName === 'H2' ? el : null);
      }
      last = card;
      out[out.length - 1].push({ t: END.test(t) ? t : t + '.', head: HEAD_PAUSE[el.tagName] || 0, el: el });
    });
    return out;
  }
  function light(sec) {
    if (lit) lit.classList.remove('reading');
    lit = sec && sec.mark ? sec.mark : null;
    if (lit) lit.classList.add('reading');
  }
  // Sentences to speak one at a time, each with the pause to leave after it.
  function chunks(secs) {
    var parts = [];
    secs.forEach(function (sec) {
      sec.forEach(function (item, j) {
        var bits = [];
        (item.t.match(/[^.!?]+[.!?]*["'”’)]*/g) || [item.t]).forEach(function (s) { s = s.trim(); if (s) bits.push(s); });
        bits.forEach(function (b, i) { parts.push({ t: b, gap: i === bits.length - 1 ? item.head : 0, sec: j === 0 && i === 0 ? sec : null }); });
      });
      if (parts.length) parts[parts.length - 1].gap = Math.max(parts[parts.length - 1].gap, SECTION_PAUSE);
    });
    return parts;
  }
  function set(on) {
    btn.classList.toggle('on', on);
    label.textContent = on ? 'Stop listening' : 'Listen to this page';
    if (!on) light(null);
  }
  var stopWaits = [];
  function stop() {
    run += 1;
    stopWaits.splice(0).forEach(function (f) { f(); });
    if (synth) synth.cancel();
    if (audio) { audio.pause(); audio.removeAttribute('src'); audio.load(); }
    set(false);
  }
  function pickVoice() {
    var vs = synth.getVoices ? synth.getVoices() : [];
    var en = vs.filter(function (v) { return /^en(-|_|$)/i.test(v.lang); });
    return en.filter(function (v) { return /natural|neural|premium|enhanced|google/i.test(v.name); })[0] || en.filter(function (v) { return /en[-_]US/i.test(v.lang); })[0] || null;
  }
  function speakSections(secs, id) {
    if (!synth) { set(false); return; }
    var parts = chunks(secs), i = 0, wait = null, voice = pickVoice();
    if (!parts.length) { set(false); return; }
    // One sentence at a time, so a heading can be followed by a short silence before the text under it.
    var say = function () {
      if (id !== run) return;
      if (i >= parts.length) { set(false); return; }
      var part = parts[i];
      if (part.sec) light(part.sec);
      var u = new SpeechSynthesisUtterance(part.t);
      u.lang = 'en-US';
      if (voice) u.voice = voice;
      u.rate = 0.95;
      u.onend = function () {
        if (id !== run) return;
        i += 1;
        if (part.gap) { wait = setTimeout(say, part.gap); } else { say(); }
      };
      u.onerror = function () { if (id === run) set(false); };
      speakSections.current = u; // keeps the utterance alive so its end event fires in every browser
      synth.speak(u);
    };
    stopWaits.push(function () { clearTimeout(wait); });
    say();
  }
  function playClips(clips, secs, id) {
    audio = audio || new Audio();
    var i = 0;
    var fallback = function () {
      if (id !== run) return;
      audio.onended = audio.onerror = null;
      // Read the rest with the browser's voice, when the page's sections still line up with the recording.
      speakSections(secs.length === clips.length ? secs.slice(i) : (i ? [] : secs), id);
    };
    var next = function () {
      if (id !== run) return;
      if (i >= clips.length) { set(false); return; }
      if (secs.length === clips.length) light(secs[i]);
      audio.src = base + 'assets/audio/' + clips[i] + '.mp3';
      var p = audio.play();
      if (p && p.catch) p.catch(fallback);
    };
    audio.onended = function () {
      i += 1;
      var t = setTimeout(next, SECTION_PAUSE); // a beat between sections, as the browser voice leaves
      stopWaits.push(function () { clearTimeout(t); });
    };
    audio.onerror = fallback;
    next();
  }
  function loadManifest() {
    if (manifest) return Promise.resolve(manifest);
    if (!canAudio) return Promise.resolve({});
    return fetch(base + 'assets/audio/manifest.json', { cache: 'no-cache' }).then(function (r) { return r.ok ? r.json() : {}; })
      .catch(function () { return {}; }).then(function (m) { manifest = m || {}; return manifest; });
  }

  // Phones only let a page play sound or speak from inside a tap. The recording list loads after the tap, so the tap
  // itself starts a moment of silence and an empty sentence; the clips and the browser voice then follow without a tap.
  function unlock() {
    if (canAudio) {
      audio = audio || new Audio();
      audio.onended = audio.onerror = null;
      audio.src = base + 'assets/silence.wav';
      var p = audio.play();
      if (p && p.catch) p.catch(function () {});
    }
    if (synth) { var u = new SpeechSynthesisUtterance(' '); u.volume = 0; synth.speak(u); }
  }

  btn.hidden = !hasSpeech;
  if (!hasSpeech) loadManifest().then(function (m) { if (m.pages && m.pages[rel]) btn.hidden = false; });
  btn.addEventListener('click', function () {
    if (btn.classList.contains('on')) { stop(); return; }
    stop();
    var id = run, secs = collect();
    unlock();
    set(true);
    loadManifest().then(function (m) {
      if (id !== run) return;
      var clips = m.pages && m.pages[rel];
      // While a search filter hides some listings, read what is shown with the browser voice instead of the whole page.
      var filtered = !!document.querySelector('#main .card[hidden], #main section[hidden], #main .cards[hidden]');
      if (clips && clips.length && !filtered) playClips(clips, secs, id);
      else speakSections(secs, id);
    });
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && btn.classList.contains('on')) stop(); });
  window.addEventListener('pagehide', stop);
})();
