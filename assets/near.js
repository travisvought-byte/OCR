// Afromaps: the Near me map. Loads assets/near/data.json (built by scripts/build.py). A listing whose street address is
// on file gets a pin there; a listing known only by its city gets no pin (owner rule: pins on real street addresses,
// never city centers) but still shows in the list of closest listings, by the distance to that city.
// A typed ZIP code is looked up in assets/near/zip/ (scripts/zips.py, from the Census Bureau gazetteer), on this site.
// Your location or ZIP code stays in this page. Nothing is stored and nothing is sent anywhere.
(function () {
  'use strict';
  var mapEl = document.getElementById('map');
  if (!mapEl || !window.L) return;
  var $ = function (id) { return document.getElementById(id); };
  var list = $('n-list'), status = $('n-status'), wide = $('n-wide'), heading = $('n-h');
  var stateSel = $('n-state'), groupSel = $('n-group'), q = $('n-q'), zipForm = $('n-zipform'), zipIn = $('n-zip');
  var COLORS = { build: '#0b6e3a', help: '#c8102e', roots: '#0d0d0d' };
  var data, pts = [], userLoc = null, userLabel = '', shown = [];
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
    var sr = '<span class="sr"> for ' + esc(p.name) + '</span>';
    var b = '<a class="btn sm" href="' + esc(p.page) + '">More' + sr + '</a>';
    if (p.tel) b += ' <a class="btn sm line" href="tel:' + esc(p.tel) + '">Call' + sr + '</a>';
    if (p.addr) b += ' <a class="btn sm line" href="https://www.google.com/maps/dir/?api=1&amp;destination=' +
      encodeURIComponent(p.name + ', ' + p.addr) + '" rel="noopener">Directions' + sr + '</a>';
    b += ' <a class="btn sm line" href="' + esc(p.url) + '" rel="noopener">Website' + sr + '</a>';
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
    return !s || s.split(/\s+/).every(function (w) { return p.key.indexOf(w) !== -1; });
  }
  function redraw() {
    cluster.clearLayers();
    shown = pts.filter(matches);
    cluster.addLayers(shown.filter(function (p) { return p.marker; }).map(function (p) { return p.marker; }));
    refresh();
  }
  function dist(d) { return d < 10 ? d.toFixed(1) : String(Math.round(d)); }
  function refresh() {
    var from = userLoc || [map.getCenter().lat, map.getCenter().lng];
    var bounds = map.getBounds();
    var pool = userLoc ? shown : shown.filter(function (p) { return bounds.contains([p.lat, p.lon]); });
    var seen = {}, pinned = [], byCity = [];
    pool.map(function (p) { return { p: p, d: miles(from, [p.lat, p.lon]) }; })
      .sort(function (a, b) { return a.d - b.d; })
      .forEach(function (x) { // a group that serves several cities shows once, at its closest city
        var k = x.p.name + '|' + x.p.page;
        if (seen[k]) return;
        seen[k] = 1;
        (x.p.marker ? pinned : byCity).push(x);
      });
    // Listings at a street address come first (up to 15); listings known only by their city fill the rest, so a
    // city full of unpinned listings cannot crowd out the pins near you.
    var take = Math.max(15, 25 - byCity.length);
    var near = pinned.slice(0, take);
    near = near.concat(byCity.slice(0, 25 - near.length));
    heading.textContent = userLoc ? 'Closest to ' + userLabel : 'On the map now';
    list.innerHTML = near.map(function (x) {
      var p = x.p;
      var far = userLoc ? ' · ' + (p.addr ? dist(x.d) + ' mi' : 'about ' + dist(x.d) + ' mi to ' + esc(p.place.split(',')[0])) : '';
      return '<li><' + hl + '><a href="' + esc(p.page) + '">' + esc(p.name) + '</a></' + hl + '><p>' + esc(label(p)) + ' · ' + esc(p.place) + far + '</p>' +
        (p.addr ? '<p>' + esc(p.addr) + '</p>' : '<p class="nopin">No street address on file yet, so no pin on the map.</p>') +
        '<p class="pop-actions">' + links(p) + '</p></li>';
    }).join('');
    var pinned = shown.filter(function (p) { return p.marker; }).length;
    status.textContent = shown.length === pts.length && !userLoc
      ? pinned + ' pins at street addresses, and ' + (pts.length - pinned) + ' more listings by city in the list. Share your location, type a ZIP code or pick a state.'
      : (near.length ? 'Showing the ' + near.length + ' closest of ' + shown.length + ' listings that match.' : 'Nothing here matches. Zoom out, or clear the search.');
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
  function goTo(loc, what) {
    userLoc = loc;
    userLabel = what;
    youLayer.clearLayers();
    L.circleMarker(userLoc, { radius: 9, color: '#fff', weight: 3, fillColor: '#f6b400', fillOpacity: 1 })
      .bindTooltip(what === 'you' ? 'You are here' : 'ZIP ' + what.replace('ZIP ', '')).addTo(youLayer);
    stateSel.value = '';
    redraw();
    map.setView(userLoc, 10);
  }

  function useLocation() {
    if (!navigator.geolocation) { status.textContent = 'This browser cannot share a location. Type a ZIP code or pick a state instead.'; return; }
    status.textContent = 'Finding where you are…';
    navigator.geolocation.getCurrentPosition(function (pos) {
      goTo([pos.coords.latitude, pos.coords.longitude], 'you');
    }, function () {
      status.textContent = 'Location was not shared. That is fine: type a ZIP code, pick a state or zoom the map.';
    }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 600000 });
  }
  function useZip() {
    var z = (zipIn.value || '').replace(/\D/g, '');
    if (z.length !== 5) { status.textContent = 'Type a five-digit ZIP code.'; zipIn.focus(); return; }
    status.textContent = 'Looking up ZIP code ' + z + '…';
    fetch('assets/near/zip/' + z.slice(0, 3) + '.json').then(function (r) {
      if (!r.ok) throw new Error('none');
      return r.json();
    }).then(function (zips) {
      var at = zips[z];
      if (!at) throw new Error('none');
      goTo(at, 'ZIP ' + z);
    }).catch(function () {
      status.textContent = 'ZIP code ' + z + ' is not in our list. Try a nearby ZIP code, share your location or pick a state.';
    });
  }

  $('n-loc').addEventListener('click', useLocation);
  if (zipForm) zipForm.addEventListener('submit', function (e) { e.preventDefault(); if (data) useZip(); });
  stateSel.addEventListener('change', function () { if (!data) return; userLoc = null; youLayer.clearLayers(); redraw(); fitState(); });
  groupSel.addEventListener('change', function () { if (data) redraw(); });
  q.addEventListener('input', function () { if (data) redraw(); });
  map.on('moveend', function () { if (data) refresh(); });

  fetch('assets/near/data.json').then(function (r) { return r.json(); }).then(function (d) {
    data = d;
    pts = d.points.map(function (row) {
      var p = {};
      d.cols.forEach(function (name, i) { p[name] = row[i]; });
      if (p.page.charAt(0) === '#') p.page = d.states[p.st][1] + p.page; // a state listing is stored as its anchor
      p.key = (p.name + ' ' + p.place + ' ' + (p.addr || '') + ' ' + label(p)).toLowerCase();
      var g = (d.needs[p.need] || [])[1];
      // Only a street address gets a pin; a listing known only by its city waits in the list.
      p.marker = p.addr ? L.circleMarker([p.lat, p.lon], { radius: 7, color: '#fff', weight: 1.5, fillColor: COLORS[g] || '#555', fillOpacity: 0.95 })
        .bindPopup(function () { return popup(p); }, { maxWidth: 300 }) : null;
      return p;
    });
    window.AfromapsNear = true;
    // near.html?st=GA (or #GA) opens on Georgia; on the home page, the state map may have picked one before this loaded
    var m = /[?&]st=([A-Za-z]{2})\b/.exec(location.search);
    var hash = (m ? m[1] : (location.hash || '').replace('#', '')).toUpperCase();
    if (hash && d.states[hash]) stateSel.value = hash;
    redraw();
    var ll = /[?&]ll=(-?\d+\.?\d*),(-?\d+\.?\d*)/.exec(location.search); // a city page opens the map on that city
    if (ll) map.setView([parseFloat(ll[1]), parseFloat(ll[2])], 11);
    else if (stateSel.value) fitState();
    var zq = /[?&]zip=(\d{5})\b/.exec(location.search); // the home page's ZIP box sends near.html?zip=43205
    if (zq && zipIn && !window.AfromapsNearPending) { zipIn.value = zq[1]; window.AfromapsNearPending = 'zip'; }
    mapEl.setAttribute('data-ready', '');
    var pending = window.AfromapsNearPending;
    window.AfromapsNearPending = null;
    if (pending === 'loc') useLocation();
    else if (pending === 'zip') useZip();
  }).catch(function () {
    status.textContent = 'The map could not load. Every listing is also on the state pages and Ohio by city.';
  });
})();
