// Afromaps: the Near me map. Loads assets/near/data.json (built by scripts/build.py) and shows every
// listing that names a city, at that city's center, with a list of the closest ones beside the map.
// Your location, if you share it, stays in this page. Nothing is stored and nothing is sent anywhere.
(function () {
  'use strict';
  var mapEl = document.getElementById('map');
  if (!mapEl || !window.L) return;
  var $ = function (id) { return document.getElementById(id); };
  var list = $('n-list'), status = $('n-status'), wide = $('n-wide'), heading = $('n-h');
  var stateSel = $('n-state'), groupSel = $('n-group'), q = $('n-q');
  var COLORS = { build: '#0b6e3a', help: '#c8102e', roots: '#0d0d0d' };
  var data, pts = [], userLoc = null, shown = [];
  var hl = 'h' + (parseInt(heading.tagName.charAt(1), 10) + 1); // each listing's heading sits one level under the list's

  var map = L.map(mapEl, { preferCanvas: true }).setView([38.5, -95.5], 4);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 18, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
  }).addTo(map);
  var cluster = L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 45, chunkedLoading: true });
  map.addLayer(cluster);
  var youLayer = L.layerGroup().addTo(map);

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function miles(a, b) {
    var t = Math.PI / 180, dLat = (b[0] - a[0]) * t, dLon = (b[1] - a[1]) * t;
    var x = Math.sin(dLat / 2) * Math.sin(dLat / 2) + Math.cos(a[0] * t) * Math.cos(b[0] * t) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
    return 3958.8 * 2 * Math.asin(Math.sqrt(x));
  }
  function links(p) {
    var b = '<a class="btn sm" href="' + esc(p.page) + '">More</a>';
    if (p.tel) b += ' <a class="btn sm line" href="tel:' + esc(p.tel) + '">Call</a>';
    b += ' <a class="btn sm line" href="' + esc(p.url) + '" rel="noopener">Website<span class="sr"> for ' + esc(p.name) + '</span></a>';
    return b;
  }
  function label(p) { return (data.needs[p.need] || [p.need])[0]; }
  function popup(p) {
    return '<strong>' + esc(p.name) + '</strong><br>' + esc(label(p)) + ' · ' + esc(p.place) +
      (p.addr ? '<br>' + esc(p.addr) : '') + '<p class="pop-actions">' + links(p) + '</p>';
  }
  function matches(p) {
    if (stateSel.value && p.st !== stateSel.value) return false;
    if (groupSel.value && (data.needs[p.need] || [])[1] !== groupSel.value) return false;
    var s = q.value.trim().toLowerCase();
    return !s || p.key.indexOf(s) !== -1;
  }
  function redraw() {
    cluster.clearLayers();
    shown = pts.filter(matches);
    cluster.addLayers(shown.map(function (p) { return p.marker; }));
    refresh();
  }
  function refresh() {
    var from = userLoc || [map.getCenter().lat, map.getCenter().lng];
    var bounds = map.getBounds();
    var pool = userLoc ? shown : shown.filter(function (p) { return bounds.contains([p.lat, p.lon]); });
    var seen = {}, near = [];
    pool.map(function (p) { return { p: p, d: miles(from, [p.lat, p.lon]) }; })
      .sort(function (a, b) { return a.d - b.d; })
      .forEach(function (x) { // a group that serves several cities shows once, at its closest city
        var k = x.p.name + '|' + x.p.page;
        if (!seen[k] && near.length < 25) { seen[k] = 1; near.push(x); }
      });
    heading.textContent = userLoc ? 'Closest to you' : 'On the map now';
    list.innerHTML = near.map(function (x) {
      var p = x.p;
      return '<li><' + hl + '><a href="' + esc(p.page) + '">' + esc(p.name) + '</a></' + hl + '><p>' + esc(label(p)) + ' · ' + esc(p.place) +
        (userLoc ? ' · ' + (x.d < 10 ? x.d.toFixed(1) : Math.round(x.d)) + ' mi' : '') + '</p>' + (p.addr ? '<p>' + esc(p.addr) + '</p>' : '') +
        '<p class="pop-actions">' + links(p) + '</p></li>';
    }).join('');
    status.textContent = shown.length === pts.length && !userLoc
      ? pts.length + ' places on the map. Share your location, pick a state or zoom in.'
      : (near.length ? 'Showing ' + near.length + ' of ' + shown.length + ' places that match.' : 'Nothing here matches. Zoom out, or clear the search.');
    var st = stateSel.value || (near[0] && near[0].p.st);
    if (st && data.states[st] && (userLoc || stateSel.value)) {
      wide.hidden = false;
      wide.innerHTML = 'Groups and help that cover all of ' + esc(data.states[st][0]) + ' are on the <a href="' + esc(data.states[st][1]) + '">' + esc(data.states[st][0]) + ' page</a>.';
    } else wide.hidden = true;
  }
  function fitState() {
    var inState = pts.filter(function (p) { return p.st === stateSel.value; });
    if (inState.length) map.fitBounds(L.latLngBounds(inState.map(function (p) { return [p.lat, p.lon]; })).pad(0.2), { maxZoom: 10 });
    else map.setView([38.5, -95.5], 4);
  }

  $('n-loc').addEventListener('click', function () {
    if (!navigator.geolocation) { status.textContent = 'This browser cannot share a location. Pick a state instead.'; return; }
    status.textContent = 'Finding where you are…';
    navigator.geolocation.getCurrentPosition(function (pos) {
      userLoc = [pos.coords.latitude, pos.coords.longitude];
      youLayer.clearLayers();
      L.circleMarker(userLoc, { radius: 9, color: '#fff', weight: 3, fillColor: '#f6b400', fillOpacity: 1 }).bindTooltip('You are here').addTo(youLayer);
      stateSel.value = '';
      redraw();
      map.setView(userLoc, 9);
    }, function () {
      status.textContent = 'Location was not shared. That is fine: pick a state or zoom the map.';
    }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 600000 });
  });
  stateSel.addEventListener('change', function () { if (!data) return; userLoc = null; youLayer.clearLayers(); redraw(); fitState(); });
  groupSel.addEventListener('change', function () { if (data) redraw(); });
  q.addEventListener('input', function () { if (data) redraw(); });
  map.on('moveend', function () { if (data) refresh(); });

  fetch('assets/near/data.json').then(function (r) { return r.json(); }).then(function (d) {
    data = d;
    pts = d.points.map(function (row) {
      var p = {};
      d.cols.forEach(function (name, i) { p[name] = row[i]; });
      p.key = (p.name + ' ' + p.place + ' ' + (p.addr || '') + ' ' + label(p)).toLowerCase();
      var g = (d.needs[p.need] || [])[1];
      p.marker = L.circleMarker([p.lat, p.lon], { radius: 7, color: '#fff', weight: 1.5, fillColor: COLORS[g] || '#555', fillOpacity: 0.95 })
        .bindPopup(function () { return popup(p); }, { maxWidth: 300 });
      return p;
    });
    // near.html#GA opens on Georgia; on the home page, the state map may have picked one before this loaded
    var hash = (location.hash || '').replace('#', '').toUpperCase();
    if (hash && d.states[hash]) stateSel.value = hash;
    redraw();
    if (stateSel.value) fitState();
    mapEl.setAttribute('data-ready', '');
  }).catch(function () {
    status.textContent = 'The map could not load. Every listing is also on the state pages and Ohio by city.';
  });
})();
