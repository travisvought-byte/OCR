// Afromaps. Every page works without this file; it only adds the search and the
// Ohio/National filter on the listing pages, the field comments switch, and closes the More menu. The only thing
// stored is the field comments switch (on or off), in this browser; nothing is sent anywhere.
(function () {
  'use strict';
  // The More menu in the top bar is a <details>: close it on Escape or a click outside it.
  var more = document.querySelector('.top .more details');
  if (!more) return;
  document.addEventListener('click', function (e) { if (more.open && !more.contains(e.target)) more.open = false; });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && more.open) { more.open = false; more.querySelector('summary').focus(); }
  });
})();

(function () {
  'use strict';
  var form = document.querySelector('[data-finder]');
  var list = document.querySelector('[data-list]');
  if (!form || !list) return;
  var input = form.querySelector('input[type=search]');
  var count = form.querySelector('[data-count]');
  var sections = Array.prototype.slice.call(list.querySelectorAll('section'));
  // What a card is searched by: its own words (the World page gives a keyword list instead), read once, before the
  // Save and Share buttons go in. An EIN shows as 12-3456789 and is found without its dash too.
  Array.prototype.forEach.call(list.querySelectorAll('.card'), function (card) {
    if (card.hasAttribute('data-text')) return;
    var t = card.textContent.replace(/\s+/g, ' ').toLowerCase();
    card.setAttribute('data-text', t + ' ' + (t.match(/\b\d{2}-\d{7}\b/g) || []).map(function (e) { return e.replace('-', ''); }).join(' '));
  });

  function area() {
    var checked = form.querySelector('input[name=area]:checked');
    return checked ? checked.value : 'all';
  }

  // Closest to you (state pages): a ZIP code (this site's assets/near/zip/ files) or the browser's location gives a
  // point; each card's data-ll holds its street address or the city it names (scripts/build.py with_ll). Cards are put
  // closest first inside each section and can be limited to a distance. Nothing is sent anywhere.
  var dist = form.querySelector('[data-dist]');
  var center = null, centerLabel = '';
  var miSel = dist ? dist.querySelector('#d-mi') : null;
  var css = document.querySelector('link[href*="assets/site.css"]');
  var up = css ? css.getAttribute('href').split('assets/')[0] : '';
  function miles(a, b) {
    var t = Math.PI / 180, x = Math.pow(Math.sin((b[0] - a[0]) * t / 2), 2) +
      Math.cos(a[0] * t) * Math.cos(b[0] * t) * Math.pow(Math.sin((b[1] - a[1]) * t / 2), 2);
    return 3958.8 * 2 * Math.asin(Math.sqrt(x));
  }
  function measure() {
    list.querySelectorAll('.cards').forEach(function (grid) {
      var cards = Array.prototype.slice.call(grid.children);
      cards.forEach(function (card, i) {
        if (!card.hasAttribute('data-i')) card.setAttribute('data-i', i);
        var ll = card.getAttribute('data-ll'), tag = card.querySelector('.dist-tag');
        var d = Infinity;
        if (center && ll) ll.split(';').forEach(function (p) { var q = p.split(','); d = Math.min(d, miles(center, [+q[0], +q[1]])); });
        card.setAttribute('data-mi', d === Infinity ? '' : d.toFixed(1));
        if (d === Infinity) { if (tag) tag.remove(); return; }
        if (!tag) { tag = document.createElement('p'); tag.className = 'dist-tag'; card.insertBefore(tag, card.children[1] || null); }
        var n = d < 1 ? 'Under 1 mile' : 'About ' + Math.round(d) + (Math.round(d) === 1 ? ' mile' : ' miles');
        tag.textContent = n + (card.getAttribute('data-at') === 'street' ? ' away' : ' away (measured to its town; no street address on file yet)');
      });
      cards.sort(function (a, b) {
        if (!center) return a.getAttribute('data-i') - b.getAttribute('data-i');
        var x = parseFloat(a.getAttribute('data-mi')), y = parseFloat(b.getAttribute('data-mi'));
        x = isNaN(x) ? Infinity : x; y = isNaN(y) ? Infinity : y;
        return x - y || a.getAttribute('data-i') - b.getAttribute('data-i');
      }).forEach(function (c) { grid.appendChild(c); });
    });
  }
  function setCenter(at, label) { center = at; centerLabel = label; measure(); run(); }
  if (dist) {
    var zipIn = dist.querySelector('#d-zip');
    var useZip = function () {
      var z = (zipIn.value || '').replace(/\D/g, '');
      if (z.length !== 5) { count.textContent = 'Type a five-digit ZIP code.'; zipIn.focus(); return; }
      count.textContent = 'Looking up ' + z + '…';
      fetch(up + 'assets/near/zip/' + z.slice(0, 3) + '.json').then(function (r) { if (!r.ok) throw r; return r.json(); })
        .then(function (zips) { if (zips[z]) setCenter(zips[z], 'ZIP ' + z); else count.textContent = 'We could not find ZIP code ' + z + '. Check it and try again.'; })
        .catch(function () { count.textContent = 'We could not find ZIP code ' + z + '. Check it and try again.'; });
    };
    dist.querySelector('[data-dist-zip]').addEventListener('click', useZip);
    form.addEventListener('submit', function () { if (document.activeElement === zipIn) useZip(); });
    dist.querySelector('[data-dist-loc]').addEventListener('click', function () {
      if (!navigator.geolocation) { count.textContent = 'This browser cannot share its location. Type a ZIP code instead.'; return; }
      count.textContent = 'Finding your location…';
      navigator.geolocation.getCurrentPosition(function (p) { setCenter([p.coords.latitude, p.coords.longitude], 'your location'); },
        function () { count.textContent = 'Your location was not shared. Type a ZIP code instead.'; }, { timeout: 15000, maximumAge: 600000 });
    });
  }

  function run() {
    var words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    var where = area();
    var limit = miSel && miSel.value ? parseFloat(miSel.value) : 0;
    var filtering = words.length > 0 || where !== 'all' || (limit > 0 && !!center);
    var shown = 0;
    sections.forEach(function (section) {
      var visible = 0;
      section.querySelectorAll('.card').forEach(function (card) {
        var text = card.getAttribute('data-text') || '';
        var mi = parseFloat(card.getAttribute('data-mi'));
        var ok = (where === 'all' || card.getAttribute('data-area') === where) &&
          (!limit || !center || mi <= limit) &&
          words.every(function (w) { return text.indexOf(w) !== -1; });
        card.hidden = !ok;
        if (ok) visible++;
      });
      // Hide card grids with nothing showing, the line above each, and sub-headings with nothing showing under them
      section.querySelectorAll('.cards').forEach(function (grid) {
        var any = grid.querySelector('.card:not([hidden])');
        grid.hidden = !any;
        var head = grid.previousElementSibling;
        if (head && head.matches('.fedhead')) head.hidden = !any;
      });
      section.querySelectorAll('h3.sub').forEach(function (h) {
        var any = false;
        for (var el = h.nextElementSibling; el && !el.matches('h3.sub'); el = el.nextElementSibling) {
          if (el.matches('.cards') && !el.hidden) any = true;
        }
        h.hidden = !any;
      });
      section.querySelectorAll('.howto, .guide-note, .also, .lede').forEach(function (el) { el.hidden = filtering; });
      section.hidden = filtering && visible === 0;
      shown += visible;
    });
    var near = center ? ' Closest to ' + centerLabel + ' first.' : '';
    if (limit && !center) near = ' Type a ZIP code or use your location to limit by distance.';
    if (!filtering) count.textContent = near.trim();
    else if (shown === 0) count.textContent = 'Nothing matches.' + (limit && center ? ' Try a wider distance.' : ' Try one word, a city, or clear the search.');
    else count.textContent = shown + (shown === 1 ? ' listing shown' : ' listings shown') + (limit && center ? ' within ' + limit + ' miles of ' + centerLabel + '.' : '.') + near;
  }

  // A heavy state page shows most listings as short lines (name, where, Call); the other words on their full cards
  // (what they do, who they serve, EIN) come from the page's find.json, fetched once, the first time someone searches.
  var more = list.getAttribute('data-more'), moreAsked = false;
  function loadMore() {
    if (!more || moreAsked) return;
    moreAsked = true;
    fetch(more).then(function (r) { if (!r.ok) throw r; return r.json(); }).then(function (words) {
      Array.prototype.forEach.call(list.querySelectorAll('.card.row[id]'), function (row) {
        var w = words[row.id.slice(2)];
        if (w) row.setAttribute('data-text', (row.getAttribute('data-text') || '') + ' ' + w);
      });
      run();
    }).catch(function () { moreAsked = false; });
  }
  input.addEventListener('input', function () { if (input.value.trim()) loadMore(); run(); });
  form.addEventListener('change', run);
  if (input.value) { loadMore(); run(); }
})();

(function () {
  var f = document.querySelector('[data-addform]');
  if (!f) return;
  var k = f.querySelector('[name=kind]'), h = location.hash.slice(1);
  if (h && k.querySelector('option[value="' + h + '"]')) k.value = h;
  f.addEventListener('submit', function (e) {
    e.preventDefault();
    if (!f.reportValidity()) return;
    var v = function (n) { return f.querySelector('[name=' + n + ']').value.trim(); };
    var label = k.options[k.selectedIndex].text;
    var body = 'Type: ' + label + '\nName: ' + v('name') + '\nPlace: ' + v('place') + '\nWebsite: ' + v('url') +
      '\nContact: ' + v('contact') + '\n\n' + v('details');
    var byEmail = function () {
      location.href = 'mailto:' + f.dataset.to + '?subject=' + encodeURIComponent('Afromaps: ' + label + ': ' + v('name')) +
        '&body=' + encodeURIComponent(body);
    };
    if (!window.SiteForms) { byEmail(); return; }
    var say = window.SiteForms.status(f), btn = f.querySelector('[type=submit]');
    var reach = v('contact');
    btn.disabled = true;
    say('Sending...');
    window.SiteForms.send({
      type: 'Afromaps: ' + label,
      fields: [['Type', label], ['Name', v('name')], ['Place', v('place')], ['Website', v('url')],
        ['How to reach them', reach], ['Details', v('details')]],
      name: v('name'), place: v('place'), website: v('url'), details: v('details'),
      email: /@/.test(reach) ? reach : '', phone: /@/.test(reach) ? '' : reach
    }).then(function () {
      f.reset();
      if (h && k.querySelector('option[value="' + h + '"]')) k.value = h;
      say('Thank you. We got it, and we will follow up using the contact you gave.');
    }, function () {
      say('That did not go through, so your email app is opening with everything filled in.');
      byEmail();
    }).then(function () { btn.disabled = false; });
  });
})();

// Behaviors kept out of the HTML so the Content Security Policy can forbid inline
// scripts: search boxes don't reload the page, the Ohio picker jumps to the place
// chosen, and the flyer's button prints.
(function () {
  'use strict';
  Array.prototype.forEach.call(document.querySelectorAll('form[data-finder]'), function (f) {
    f.addEventListener('submit', function (e) { e.preventDefault(); });
  });
  Array.prototype.forEach.call(document.querySelectorAll('form[data-picker]'), function (f) {
    var sel = f.querySelector('select');
    if (!sel) return;
    f.addEventListener('submit', function (e) {
      if (sel.value) { e.preventDefault(); location.href = sel.value; }
    });
    sel.addEventListener('change', function () { if (sel.value) location.href = sel.value; });
  });
  Array.prototype.forEach.call(document.querySelectorAll('[data-print]'), function (b) {
    b.addEventListener('click', function () { window.print(); });
  });
})();

// Field comments (analyst notes): hidden until the reader turns them on. The button is a toggle (aria-pressed) and the choice is
// remembered in this browser, so notes stay on from page to page once turned on.
(function () {
  'use strict';
  var btn = document.querySelector('.tnote-toggle');
  if (!btn) return;
  var notes = Array.prototype.slice.call(document.querySelectorAll('.tnote'));
  var state = btn.querySelector('.tn-state'), live = document.querySelector('.tn-live'), KEY = 'afromaps-notes';
  var label = btn.querySelector('span').textContent;
  function saved() { try { return localStorage.getItem(KEY) === 'on'; } catch (e) { return false; } }
  function show(on, say) {
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    btn.classList.toggle('on', on);
    state.textContent = on ? 'On' : 'Off';
    notes.forEach(function (n) { n.hidden = !on; });
    if (say && live) live.textContent = on ? label + ' on: ' + notes.length + ' on this page.' : label + ' off.';
  }
  btn.hidden = false;
  show(saved(), false);
  btn.addEventListener('click', function () {
    var on = btn.getAttribute('aria-pressed') !== 'true';
    try { localStorage.setItem(KEY, on ? 'on' : 'off'); } catch (e) { /* private mode: works for this page only */ }
    show(on, true);
  });
})();

// Save and Share on every listing, and the My saved list page. A saved listing (its name, where it is, its page and its
// call, directions and website links, all copied from the card) is kept only in this browser's localStorage; nothing is
// sent anywhere. Share uses the phone's own share sheet, or copies the listing's link.
(function () {
  'use strict';
  var KEY = 'afromaps-saved';
  var css = document.querySelector('link[href*="assets/site.css"]');
  var up = css ? css.getAttribute('href').split('assets/')[0] : '';
  var live = document.createElement('p');
  live.className = 'sr';
  live.setAttribute('role', 'status');
  document.body.appendChild(live);
  function say(t) { live.textContent = ''; setTimeout(function () { live.textContent = t; }, 50); }
  function read() { try { return JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (e) { return []; } }
  function write(list) { try { localStorage.setItem(KEY, JSON.stringify(list)); return true; } catch (e) { return false; } }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function ico(name) { return '<svg class="ico" aria-hidden="true" focusable="false"><use href="' + up + 'assets/icons.svg#i-' + name + '"></use></svg>'; }
  function link(card, re) {
    var a = Array.prototype.filter.call(card.querySelectorAll('a[href]'), function (x) { return re.test(x.textContent); })[0];
    return a ? a.href : '';
  }
  function info(card) {
    var h = card.querySelector('h3, h4');
    var name = h ? h.textContent.trim() : '';
    var place = card.querySelector('.tag.place') || card.querySelector('p');
    var tel = card.querySelector('a[href^="tel:"]');
    var hl = h && h.querySelector('a');
    return {
      id: card.id, name: name, where: place ? place.textContent.trim() : '',
      page: location.pathname + '#' + card.id, tel: tel ? tel.getAttribute('href') : '',
      dir: link(card, /^\s*Directions/), web: link(card, /^\s*Website/) || (hl && /^https?:/.test(hl.getAttribute('href')) ? hl.href : '')
    };
  }
  function shareLink(title, url) {
    if (navigator.share) { navigator.share({ title: title, url: url }).catch(function () {}); return; }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(function () { say('Link copied.'); }, function () { window.prompt('Copy this link:', url); });
    } else window.prompt('Copy this link:', url);
  }

  var cards = document.querySelectorAll('article.card[id]');
  if (cards.length) {
    var saved = {};
    read().forEach(function (x) { saved[x.page] = 1; });
    Array.prototype.forEach.call(cards, function (card) {
      var h = card.querySelector('h3, h4');
      if (!h) return;
      var on = !!saved[location.pathname + '#' + card.id];
      var p = document.createElement('p');
      p.className = 'cardtools';
      p.innerHTML = '<button type="button" class="tool" data-save aria-pressed="' + on + '">' + ico('heart') + '<span class="tl">' + (on ? 'Saved' : 'Save') + '</span>' +
        '<span class="sr"> ' + esc(h.textContent.trim()) + '</span></button>' +
        '<button type="button" class="tool" data-share>' + ico('share') + 'Share<span class="sr"> ' + esc(h.textContent.trim()) + '</span></button>';
      card.appendChild(p);
    });
    document.addEventListener('click', function (e) {
      var b = e.target.closest ? e.target.closest('[data-save], [data-share]') : null;
      if (!b) return;
      var card = b.closest('article.card');
      if (!card) return;
      var it = info(card);
      if (b.hasAttribute('data-share')) { shareLink(it.name + ' | Afromaps', location.origin + it.page); return; }
      var list = read().filter(function (x) { return x.page !== it.page; });
      var on = b.getAttribute('aria-pressed') !== 'true';
      if (on) list.unshift(it);
      if (!write(list)) { say('This browser is not letting the page save anything, so the list cannot be kept.'); return; }
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.querySelector('.tl').textContent = on ? 'Saved' : 'Save';
      say(on ? it.name + ' saved to My saved list. ' + list.length + ' saved.' : it.name + ' taken off My saved list.');
    });
  }

  var box = document.querySelector('[data-saved]');
  if (!box) return;
  var ol = box.querySelector('[data-saved-list]'), empty = box.querySelector('[data-saved-empty]'), tools = box.querySelector('[data-saved-tools]');
  function draw() {
    var list = read();
    empty.hidden = list.length > 0;
    tools.hidden = list.length === 0;
    ol.innerHTML = list.map(function (x, i) {
      var b = '<a class="btn sm" href="' + esc(x.page) + '">More<span class="sr"> about ' + esc(x.name) + '</span></a>';
      if (x.tel) b += ' <a class="btn sm line" href="' + esc(x.tel) + '">Call<span class="sr"> ' + esc(x.name) + '</span></a>';
      if (x.dir) b += ' <a class="btn sm line" href="' + esc(x.dir) + '" rel="noopener">Directions<span class="sr"> to ' + esc(x.name) + '</span></a>';
      if (x.web) b += ' <a class="btn sm line" href="' + esc(x.web) + '" rel="noopener">Website<span class="sr"> for ' + esc(x.name) + '</span></a>';
      b += ' <button type="button" class="btn sm line" data-remove="' + i + '">Remove<span class="sr"> ' + esc(x.name) + '</span></button>';
      return '<li><h2><a href="' + esc(x.page) + '">' + esc(x.name) + '</a></h2>' + (x.where ? '<p>' + esc(x.where) + '</p>' : '') +
        '<p class="pop-actions">' + b + '</p></li>';
    }).join('');
  }
  box.addEventListener('click', function (e) {
    var r = e.target.closest ? e.target.closest('[data-remove]') : null;
    if (r) {
      var list = read(), gone = list.splice(parseInt(r.getAttribute('data-remove'), 10), 1)[0];
      write(list);
      draw();
      say((gone ? gone.name : 'Listing') + ' taken off your list. ' + list.length + ' left.');
      var next = ol.querySelector('[data-remove]');
      (next || box.querySelector('a')).focus();
      return;
    }
    if (e.target.closest && e.target.closest('[data-saved-share]')) {
      var text = read().map(function (x) { return x.name + ': ' + location.origin + x.page; }).join('\n');
      if (navigator.share) navigator.share({ title: 'My Afromaps list', text: text }).catch(function () {});
      else if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function () { say('List copied.'); });
      else window.prompt('Copy your list:', text);
    }
  });
  draw();
})();
