// Afromaps home page: loads the street map of groups near you (Leaflet and assets/near.js) once the map section is close
// to the screen, or as soon as someone uses one of its controls, so the top of the page stays fast on phones.
// Nothing is stored and nothing is sent anywhere.
(function () {
  'use strict';
  var lazy = document.querySelector('[data-nearlazy]');
  if (!lazy) return;
  var loading = false;
  function fail() {
    var st = document.getElementById('n-status');
    if (st) st.textContent = 'The map could not load. Every listing is also on the state pages and Ohio by city.';
  }
  function load() {
    if (loading) return;
    loading = true;
    ['vendor/leaflet.css', 'vendor/markercluster.css'].forEach(function (h) {
      var l = document.createElement('link');
      l.rel = 'stylesheet';
      l.href = 'assets/' + h;
      document.head.appendChild(l);
    });
    var files = ['vendor/leaflet.js', 'vendor/leaflet.markercluster.js', 'near.js?v=20261219c'];
    (function next(i) {
      if (i >= files.length) return;
      var s = document.createElement('script');
      s.src = 'assets/' + files[i];
      s.onload = function () { next(i + 1); };
      s.onerror = fail;
      document.head.appendChild(s);
    })(0);
  }
  var st = document.getElementById('n-status');
  if (st) st.textContent = 'The map loads when you scroll to it.';
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      if (entries.some(function (x) { return x.isIntersecting; })) { io.disconnect(); load(); }
    }, { rootMargin: '300px 0px' });
    io.observe(lazy);
  } else load();
  // A press before the map is ready is remembered, and near.js acts on it once it loads.
  var loc = document.getElementById('n-loc'), zf = document.getElementById('n-zipform');
  if (loc) loc.addEventListener('click', function () { if (!window.AfromapsNear) { window.AfromapsNearPending = 'loc'; load(); } });
  if (zf) zf.addEventListener('submit', function (e) { if (!window.AfromapsNear) { e.preventDefault(); window.AfromapsNearPending = 'zip'; load(); } });
  // A keyboard user tabbing in, or anyone pressing a control, loads it right away.
  lazy.addEventListener('focusin', load);
  lazy.addEventListener('pointerdown', load);
})();
