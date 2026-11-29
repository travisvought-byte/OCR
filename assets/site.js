// Afromaps. Every page works without this file; it only adds the search and the
// Ohio/National filter on the listing pages. Nothing is stored and nothing is sent anywhere.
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
