#!/usr/bin/env python3
"""Checks the built pages against the data they were built from.

    python3 scripts/build.py && python3 tests/test_site.py

Needs only Python 3. Exits with an error and a list of problems if anything is off.
"""
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build  # noqa: E402  (the builder's own data and helpers)

problems = []


def fail(message):
    problems.append(message)


class Page(HTMLParser):
    def __init__(self, name):
        super().__init__(convert_charrefs=True)
        self.name = name
        self.ids, self.hrefs, self.svgs, self.uses, self.imgs = set(), [], [], [], []
        self.h1 = 0
        self.title = ''
        self.lang = None
        self.description = None
        self._in_title = False
        self._title_done = False
        self.counter = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'):
            if a['id'] in self.ids:
                fail(f'{self.name}: id used twice: {a["id"]}')
            self.ids.add(a['id'])
        if tag == 'html':
            self.lang = a.get('lang')
        if tag in ('a', 'link') and a.get('href') and a.get('rel') != 'canonical':
            self.hrefs.append(a['href'])
        if tag == 'meta' and a.get('name') == 'description':
            self.description = a.get('content')
        if tag == 'h1':
            self.h1 += 1
        if tag == 'title' and not self._title_done:
            self._in_title = True
        if tag == 'svg':
            self.svgs.append(a)
        if tag == 'use':
            self.uses.append(a.get('href') or '')
        if tag == 'img':
            self.imgs.append(a)
        if tag == 'script' and a.get('data-goatcounter'):
            self.counter = True

    def handle_endtag(self, tag):
        if tag == 'title' and self._in_title:
            self._in_title = False
            self._title_done = True

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def parse(path):
    page = Page(path)
    page.text = (ROOT / path).read_text(encoding='utf-8')
    page.feed(page.text)
    return page


sitemap = (ROOT / 'sitemap.xml').read_text(encoding='utf-8')
base = build.SITE['base_url']
paths = [u[len(base):] or 'index.html' for u in re.findall(r'<loc>([^<]+)</loc>', sitemap)]
pages = {p: parse(p) for p in paths + ['404.html']}
symbols = set(re.findall(r'<symbol id="([^"]+)"', (ROOT / 'assets/icons.svg').read_text(encoding='utf-8')))

# 1. Every page has the basics, for search engines and screen readers.
expected = ({'index.html', 'build.html', 'help.html', 'roots.html', 'ohio.html', 'start-a-nonprofit.html', 'about.html', 'world.html', 'add.html', 'grow.html', 'give.html', 'events.html', 'flyer.html', 'near.html', 'learn.html'}
            | {f'world/{build.slug(r["country"])}.html' for r in build.WORLD}
            | ({'stories.html'} if build.STORIES else set())
            | {f'city/{key}.html' for key, *_ in build.CITIES}
            | {f'c/{c["slug"]}.html' for c in build.COMMUNITIES}
            | {f'b/{pg["slug"]}.html' for pg in build.BIZ_PAGES}
            | {'states.html'} | {f'states/{build.STATES[c]["slug"]}.html' for c in build.STATE_CODES}
            | {build.section_href(c, need) for c in build.STATE_CODES for need in build.split_needs(c)})
if set(paths) != expected:
    fail(f'sitemap lists {sorted(paths)}, expected {sorted(expected)}')
# No leftover pages: every page in the generated folders is one the build makes.
for d in build.GENERATED_DIRS:
    for f in sorted((ROOT / d).glob('*.html')) + (sorted((ROOT / d).glob('*/*.html')) if d == 'states' else []):
        rel = f.relative_to(ROOT).as_posix()
        if rel not in expected:
            fail(f'{rel}: the build no longer makes this page; delete it')
for name, p in pages.items():
    if p.lang != 'en':
        fail(f'{name}: <html> needs lang="en"')
    if not p.title.strip():
        fail(f'{name}: no <title>')
    if not p.description:
        fail(f'{name}: no meta description')
    if p.h1 != 1:
        fail(f'{name}: has {p.h1} h1 headings, needs exactly one')
    if 'class="skip" href="#main"' not in p.text or 'id="main"' not in p.text:
        fail(f'{name}: skip link or main landmark missing')
    if not p.counter:
        fail(f'{name}: visit counter missing')
    if build.SITE['counter'] not in p.text:
        fail(f'{name}: visit counter points somewhere else')

# 2. Pictures: every icon is hidden from screen readers or has a title; every icon exists.
for name, p in pages.items():
    for svg in p.svgs:
        # a labelled group is the state map: a set of links, each with its own label
        if svg.get('aria-hidden') != 'true' and not (svg.get('role') in ('img', 'group') and svg.get('aria-labelledby')):
            fail(f'{name}: an <svg> is neither aria-hidden nor a titled image or group')
    for href in p.uses:
        sym = href.split('#')[-1]
        if sym not in symbols:
            fail(f'{name}: icon #{sym} is not in assets/icons.svg')
    for img in p.imgs:
        if 'alt' not in img:
            fail(f'{name}: <img> without alt text')

# 3. Links inside the site point at pages and anchors that exist.
for name, p in pages.items():
    here = Path(name).parent
    for href in p.hrefs:
        u = urlparse(href)
        if u.scheme in ('http', 'https', 'mailto', 'tel'):
            continue
        if u.scheme:
            fail(f'{name}: odd link {href}')
            continue
        path = u.path
        if name == '404.html':
            if path and not path.startswith('/'):
                fail(f'404.html: link must be absolute: {href}')
            target = path.lstrip('/') or 'index.html'
        else:
            target = (here / path).as_posix() if path else name
        if not (ROOT / target).exists():
            fail(f'{name}: link to missing file {href}')
            continue
        if u.fragment and target in pages and u.fragment not in pages[target].ids:
            fail(f'{name}: link to missing anchor {href}')

# 4. The data is complete and every outside link is https.
ids = set()
for area, rows in build.RES.items():
    for r in rows:
        for field in ('id', 'name', 'place', 'need', 'what', 'who', 'start', 'url', 'source', 'checked'):
            if not r.get(field):
                fail(f'{area} listing {r.get("id")}: missing {field}')
        if r['id'] in ids:
            fail(f'listing id used twice: {r["id"]}')
        ids.add(r['id'])
        if r['need'] not in build.NEED:
            fail(f'{r["id"]}: unknown section {r["need"]}')
        for extra in r.get('also', []):
            if extra not in build.NEED:
                fail(f'{r["id"]}: unknown extra section {extra}')
        for key in r.get('serves', []):
            if key not in build.CITY_NAME:
                fail(f'{r["id"]}: serves an unknown city page {key}')
        for field in ('url', 'source'):
            if not r[field].startswith('https://'):
                fail(f'{r["id"]}: {field} is not https: {r[field]}')
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', r['checked']):
            fail(f'{r["id"]}: checked date should be YYYY-MM-DD')
        if r.get('phone') and len(re.sub(r'\D', '', r['phone'])) not in (3, 10, 11):
            fail(f'{r["id"]}: phone number looks wrong: {r["phone"]}')

# Global directory cards are accessible without scripts and match their sources.
world_urls = set()
country_paths = {}
for r in build.WORLD:
    for field in ('name', 'country', 'region', 'category', 'description', 'language', 'checked', 'url'):
        if not r.get(field):
            fail(f'World listing missing {field}: {r}')
    url = r['url']
    key = (r['country'], url.rstrip('/'))
    if key in world_urls or urlparse(url).scheme != 'https' or not urlparse(url).netloc:
        fail(f'Invalid or duplicate official source: {url}')
    world_urls.add(key)
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', r['checked']):
        fail(f'Invalid checked date: {r["name"]}')
    path = f'world/{build.slug(r["country"])}.html'
    if country_paths.setdefault(path, r['country']) != r['country']:
        fail(f'Country URL collision: {path}')
    for target in ('world.html', path):
        if url not in pages[target].hrefs:
            fail(f'{target} is missing {url}')

# 5. Every listing is on its section page (Ohio and national) or its state page, and every Ohio listing is on the Ohio page.
for area, rows in build.RES.items():
    for r in rows:
        if area in ('OH', 'US'):
            page_name = f'{build.NEED[r["need"]]["group"]}.html'
        else:
            page_name = f'states/{build.STATES[area]["slug"]}.html'
        if f'r-{r["id"]}' not in pages[page_name].ids:
            fail(f'{r["id"]} is not on {page_name}')
        if r.get('from'):
            if r['from'] not in build.GUIDES:
                fail(f'{r["id"]}: shared from an unknown guide {r["from"]}')
            if r.get('from_url') and not r['from_url'].startswith('https://'):
                fail(f'{r["id"]}: from_url is not https')
        if area == 'OH' and not any(i.endswith('-' + r['id']) for i in pages['ohio.html'].ids):
            fail(f'{r["id"]} is not on ohio.html')

# Heavy state pages (over build.STATE_SPLIT_AT bytes of cards) show most listings as short lines: each one still keeps
# its #r- anchor on the state page, links to its full card on its section page, and is found by the page's search
# through find.json.
for c in build.STATE_CODES:
    slug = build.STATES[c]['slug']
    split = build.split_needs(c)
    words = json.loads((ROOT / 'states' / slug / 'find.json').read_text(encoding='utf-8')) if split else {}
    for need, lines in split.items():
        sec = build.section_href(c, need)
        for r in build.RES[c]:
            if r['need'] != need:
                continue
            if f'r-{r["id"]}' not in pages[sec].ids:
                fail(f'{r["id"]} has no full card on {sec}')
            if r['id'] in lines:
                if f'{slug}/{need}.html#r-{r["id"]}' not in pages[f'states/{slug}.html'].hrefs:
                    fail(f'{r["id"]}: its short line on states/{slug}.html does not link its full card')
                if not words.get(r['id']):
                    fail(f'{r["id"]}: no search words in states/{slug}/find.json')
    if not split and (ROOT / 'states' / slug / 'find.json').exists():
        fail(f'states/{slug}/find.json is left over from an earlier build')

# Page weight on phones (December 19, 2026: New York, Florida, Texas and Georgia were over 1 MB, Ohio by city 1.3 MB).
for name, p in pages.items():
    limit = 600_000 if name.count('/') > 1 else 450_000
    if (name.startswith('states/') or name == 'ohio.html') and len(p.text.encode('utf-8')) > limit:
        fail(f'{name}: {len(p.text.encode("utf-8")):,} bytes, over {limit:,}; lower build.STATE_SPLIT_AT or show fewer full cards')

# Every state with listings has a page, linked from the states index and the home page.
for c in build.STATE_CODES:
    if c not in build.STATES:
        fail(f'data/resources/{c.lower()}.json has no entry in data/states.json')
        continue
    href = f'states/{build.STATES[c]["slug"]}.html'
    for target in ('states.html', 'index.html'):
        if href not in pages[target].hrefs:
            fail(f'{target} does not link {href}')

# 6. Every section has listings, and the community-building sections come first.
for n in build.NEEDS:
    if not build.records(n['key']):
        fail(f'section {n["key"]} has no listings')
order = [n['group'] for n in build.NEEDS]
if order != sorted(order, key=lambda g: {'build': 0, 'help': 1, 'roots': 2}[g]):
    fail('community-building sections must come before the help sections')

# 7. The nonprofit how-to cites a source for every step and the total adds up.
for i, s in enumerate(build.NONPROFIT['steps'], 1):
    if not s.get('sources') and not s.get('advice'):
        fail(f'nonprofit step {i} has no source')
total = sum(c['amount'] for c in build.NONPROFIT['cost'])
if f'${total}' not in pages['start-a-nonprofit.html'].text:
    fail('nonprofit page does not show the total cost')

# 8. The founders and the other guides are linked on every page.
for name, p in pages.items():
    for f in build.SITE['founders']:
        if f['name'] not in p.text:
            fail(f'{name}: footer does not name {f["name"]}')
    for gname, url, _ in build.GUIDES.values():
        if url not in p.text:
            fail(f'{name}: footer does not link {gname}')

# Earth Rules' support group finder: every state page and ohio.html link their own state's page, help.html the hub.
for c in ['OH'] + list(build.STATE_CODES):
    target = build.state_href(c)
    if build.support_groups_url(c) not in pages[target].hrefs:
        fail(f'{target} does not link {build.support_groups_url(c)}')
if f'{build.EARTH_GROUPS}.html#mental' not in pages['help.html'].hrefs:
    fail('help.html does not link the support group finder')

# 9. No crisis banner at the top of any page (owner direction).
for name, p in pages.items():
    top = p.text.split('<main', 1)[0]
    if re.search(r'988|crisis', top, re.I):
        fail(f'{name}: crisis text above the main content')

# 10. Near me map: the home page loads its lazy loader (it showed "Loading the map" forever without it), and a pin goes
# only on a street address (owner rule): a row without one is listed by its city, never pinned at the city center.
if 'assets/nearlazy.js' not in pages['index.html'].text or not (ROOT / 'assets' / 'nearlazy.js').exists():
    fail('index.html does not load assets/nearlazy.js, so its map never loads')
near = json.loads((ROOT / 'assets' / 'near' / 'data.json').read_text(encoding='utf-8'))
if 'p.addr ? L.circleMarker' not in (ROOT / 'assets' / 'near.js').read_text(encoding='utf-8'):
    fail('assets/near.js must pin only listings with a street address')
for row in near['points']:
    if row[9] and not re.search(r'\d', row[9]):
        fail(f'near map: {row[2]} has an address with no street number: {row[9]}')
zipdir = ROOT / 'assets' / 'near' / 'zip'
if len(list(zipdir.glob('[0-9][0-9][0-9].json'))) < 800 or '43205' not in json.loads((zipdir / '432.json').read_text()):
    fail('assets/near/zip/ is missing its ZIP code files (run the ZIP code points Action)')
for name in ('index.html', 'near.html', 'about.html'):
    if re.search(r'center of the city', pages[name].text):
        fail(f'{name}: still says listings sit at a city center')

if (ROOT / 'CNAME').read_text().strip() != urlparse(base).hostname:
    fail('CNAME does not match base_url')

if problems:
    print(f'{len(problems)} problem(s):')
    for m in problems:
        print(' -', m)
    sys.exit(1)
print(f'All checks passed: {len(pages)} pages, {len(ids) + len(build.WORLD)} listings.')
