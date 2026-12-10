// Afromaps: the state map. Every state is a link without this file; it adds the details card (point at a
// state, or tap it once), the "What do you need?" filter, and on the home page it loads the street map of
// groups near you once you scroll to it. Nothing is stored and nothing is sent anywhere.
(function () {
  'use strict';
  var box = document.querySelector('[data-usmap]');
  var dataEl = document.getElementById('usm-data');
  if (!box || !dataEl) return;
  var D = JSON.parse(dataEl.textContent);
  var up = D.up || '';
  var svg = box.querySelector('svg');
  var card = document.getElementById('usm-card');
  var status = document.getElementById('usm-status');
  var needSel = document.getElementById('usm-need');
  var key = box.querySelector('.usm-key');
  var links = Array.prototype.slice.call(svg.querySelectorAll('a[data-st]'));
  var summary = card.innerHTML, keyHtml = key.innerHTML;
  var current = null, armed = null, lastPointer = '', lastDown = 0;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function people(n) {
    if (n >= 1e6) return (n / 1e6).toFixed(2).replace(/\.?0+$/, '') + ' million';
    return (n >= 1e4 ? Math.round(n / 1e3) * 1e3 : Math.round(n / 100) * 100).toLocaleString('en-US');
  }
  function rate(r) { return r < 10 ? r.toFixed(1) : String(Math.round(r)); }
  function needBand(n) {
    for (var i = 0; i < D.needBands.length; i++) {
      var top = D.needBands[i][0];
      if (top === null || n <= top) return i + 1;
    }
    return D.needBands.length;
  }
  function count(code) { return D.states[code].needs[needSel.value] || 0; }
  function plural(n, word) { return n + ' ' + word + (n === 1 ? '' : 's'); }

  function render(code) {
    var s = D.states[code], need = needSel.value, html = '<h3>' + esc(s.name) + '</h3>';
    if (need) {
      var n = count(code);
      html += '<p class="usm-big"><span class="sw b' + needBand(n) + '" aria-hidden="true"></span><span><strong>' + n + '</strong> ' +
        (n === 1 ? 'listing' : 'listings') + ' for ' + esc(D.needs[need]) + '</span></p>';
    } else {
      html += '<p class="usm-big"><span class="sw b' + s.band + '" aria-hidden="true"></span><span>' + esc(D.depth[s.band - 1][0]) +
        ': <strong>' + rate(s.rate) + '</strong> listings for every 100,000 Black residents</span></p>';
    }
    html += '<ul class="usm-facts"><li><strong>' + s.n.toLocaleString('en-US') + '</strong> Afromaps listings</li>' +
      '<li><strong>' + people(s.pop) + '</strong> Black residents</li>' +
      (s.more ? '<li>About <strong>' + s.more.toLocaleString('en-US') + '</strong> more to be as deep as Ohio</li>' : '<li>As deep as Ohio, or deeper</li>') + '</ul>';
    html += '<p class="usm-go"><a class="btn" href="' + esc(up + s.href) + '">Open ' + esc(s.name) + '</a>' +
      (s.near ? ' <a class="btn line" data-near="' + code + '" href="' + esc(up) + 'near.html#' + code + '">See ' + esc(s.name) + ' on the street map</a>' : '') + '</p>';
    card.innerHTML = html;
  }
  function select(a) {
    if (current === a.getAttribute('data-st')) return;
    links.forEach(function (l) { l.classList.remove('on'); });
    a.classList.add('on');
    current = a.getAttribute('data-st');
    render(current);
  }
  function needSummary() {
    var need = needSel.value, none = [];
    Object.keys(D.states).forEach(function (c) { if (!count(c)) none.push(D.states[c].name); });
    none.sort();
    var label = esc(D.needs[need]);
    var text = none.length
      ? '<p><strong>' + label + '</strong>: nothing listed yet in ' + plural(none.length, 'state') +
        (none.length <= 12 ? ' (' + none.map(esc).join(', ') + ')' : '') + '. Red is where we need it most.</p>'
      : '<p><strong>' + label + '</strong>: every state has at least one listing.</p>';
    return text + '<p class="tip">Point at a state, or tap it once, to see its numbers. Tap again to open its page.</p>';
  }

  function recolor() {
    var need = needSel.value;
    links.forEach(function (a) {
      var code = a.getAttribute('data-st'), s = D.states[code];
      if (!a.hasAttribute('data-label')) a.setAttribute('data-label', a.getAttribute('aria-label'));
      var n = need ? count(code) : s.n, band = need ? needBand(n) : s.band;
      a.setAttribute('class', 'b' + band + (current === code ? ' on' : ''));
      var t = a.querySelector('text.n');
      // The name starts with the text shown on the hex (WCAG 2.5.3, label in name).
      a.setAttribute('aria-label', need ? (t ? code + ' ' + plural(n, 'listing') + ': ' + s.name : code + ': ' + s.name + ', ' + plural(n, 'listing')) +
        ' for ' + D.needs[need] : a.getAttribute('data-label'));
      if (t) t.textContent = n;
    });
    key.innerHTML = need
      ? D.needBands.map(function (b, i) { return '<li><span class="sw b' + (i + 1) + '" aria-hidden="true"></span>' + esc(b[1]) + '</li>'; }).join('')
      : keyHtml;
    key.setAttribute('aria-label', need ? 'Map key: ' + D.needs[need] + ' listings in each state' : 'Map key: listings for every 100,000 Black residents');
    if (current) render(current); else card.innerHTML = need ? needSummary() : summary;
    if (status) {
      var none = Object.keys(D.states).filter(function (c) { return need && !count(c); }).length;
      status.textContent = need ? 'The map now shows ' + D.needs[need] + '. Nothing listed yet in ' + plural(none, 'state') + '.' : 'The map now shows all listings.';
    }
  }

  function stateLink(e) { return e.target.closest ? e.target.closest('a[data-st]') : null; }
  // A finger's first tap on a state shows its card; a second tap on the same state opens its page.
  function justTouched() { return lastPointer === 'touch' && Date.now() - lastDown < 1500; }
  svg.addEventListener('pointerdown', function (e) { lastPointer = e.pointerType; lastDown = Date.now(); });
  svg.addEventListener('mouseover', function (e) { var a = stateLink(e); if (a && !justTouched()) select(a); });
  svg.addEventListener('focusin', function (e) { var a = stateLink(e); if (a && !justTouched()) select(a); });
  svg.addEventListener('click', function (e) {
    var a = stateLink(e);
    if (!a || !justTouched()) return;
    var code = a.getAttribute('data-st');
    if (armed !== code) { e.preventDefault(); select(a); armed = code; }
  });
  needSel.addEventListener('change', recolor);
  if (needSel.value) recolor();

  // The street map of groups near you (home page): load Leaflet and assets/near.js once it is close to the screen.
  var lazy = document.querySelector('[data-nearlazy]');
  var loading = false;
  function loadNear() {
    if (!lazy || loading) return;
    loading = true;
    ['vendor/leaflet.css', 'vendor/markercluster.css'].forEach(function (h) {
      var l = document.createElement('link');
      l.rel = 'stylesheet';
      l.href = up + 'assets/' + h;
      document.head.appendChild(l);
    });
    var files = ['vendor/leaflet.js', 'vendor/leaflet.markercluster.js', 'near.js?v=20261207'];
    (function next(i) {
      if (i >= files.length) return;
      var s = document.createElement('script');
      s.src = up + 'assets/' + files[i];
      s.onload = function () { next(i + 1); };
      s.onerror = function () {
        var st = document.getElementById('n-status');
        if (st) st.textContent = 'The map could not load. Every listing is also on the state pages and Ohio by city.';
      };
      document.head.appendChild(s);
    })(0);
  }
  if (lazy) {
    if ('IntersectionObserver' in window) {
      var io = new IntersectionObserver(function (entries) {
        if (entries.some(function (x) { return x.isIntersecting; })) { io.disconnect(); loadNear(); }
      }, { rootMargin: '400px 0px' });
      io.observe(lazy);
    } else loadNear();
    lazy.addEventListener('focusin', loadNear);
  }

  // "See it on the street map": on the home page, show that state on the map below instead of opening near.html.
  card.addEventListener('click', function (e) {
    var a = e.target.closest ? e.target.closest('a[data-near]') : null;
    var sel = document.getElementById('n-state');
    if (!a || !sel || !lazy) return;
    var code = a.getAttribute('data-near');
    if (!sel.querySelector('option[value="' + code + '"]')) return;
    e.preventDefault();
    sel.value = code;
    loadNear();
    var mapEl = document.getElementById('map');
    if (mapEl && mapEl.hasAttribute('data-ready')) sel.dispatchEvent(new Event('change'));
    lazy.scrollIntoView({ behavior: 'smooth', block: 'start' });
    sel.focus({ preventScroll: true });
  });
})();
