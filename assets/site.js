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

  function area() {
    var checked = form.querySelector('input[name=area]:checked');
    return checked ? checked.value : 'all';
  }

  function run() {
    var words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    var where = area();
    var filtering = words.length > 0 || where !== 'all';
    var shown = 0;
    sections.forEach(function (section) {
      var visible = 0;
      section.querySelectorAll('.card').forEach(function (card) {
        var text = card.getAttribute('data-text') || '';
        var ok = (where === 'all' || card.getAttribute('data-area') === where) &&
          words.every(function (w) { return text.indexOf(w) !== -1; });
        card.hidden = !ok;
        if (ok) visible++;
      });
      // Hide sub-headings whose cards are all hidden
      section.querySelectorAll('.cards').forEach(function (grid) {
        var any = grid.querySelector('.card:not([hidden])');
        grid.hidden = !any;
        var head = grid.previousElementSibling;
        if (head && head.matches('h3.sub')) head.hidden = !any;
      });
      section.querySelectorAll('.howto, .guide-note, .also, .lede').forEach(function (el) { el.hidden = filtering; });
      section.hidden = filtering && visible === 0;
      shown += visible;
    });
    if (!filtering) count.textContent = '';
    else if (shown === 0) count.textContent = 'Nothing matches. Try one word, a city, or clear the search.';
    else count.textContent = shown + (shown === 1 ? ' listing shown' : ' listings shown');
  }

  input.addEventListener('input', run);
  form.addEventListener('change', run);
  if (input.value) run();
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
