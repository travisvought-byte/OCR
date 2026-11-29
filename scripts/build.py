#!/usr/bin/env python3
"""Builds every page of Afromaps from the files in data/. Needs only Python 3.

    python3 scripts/build.py

Edit data/, never the built pages: .github/workflows/validate.yml fails if a built page is out of date.
"""
import html
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'


def load(name):
    return json.loads((DATA / name).read_text(encoding='utf-8'))


SITE = load('site.json')
NEEDS_FILE = load('needs.json')
GROUPS = NEEDS_FILE['groups']
NEEDS = NEEDS_FILE['needs']
NEED = {n['key']: n for n in NEEDS}
RES = {'OH': load('resources/oh.json'), 'US': load('resources/us.json')}
NONPROFIT = load('howto/nonprofit.json')
OHIO_MAP = load('map/ohio.json')
E = html.escape
PAGES = []

# Ohio cities shown on the map and on the Ohio page, with their coordinates (degrees).
CITY_ALIASES = {'lorain': ['elyria'], 'hamilton': ['middletown'], 'warren': ['niles'], 'youngstown': ['boardman']}

CITIES = [
    ('columbus', 'Columbus', 39.9612, -82.9988),
    ('cleveland', 'Cleveland', 41.4993, -81.6944),
    ('cincinnati', 'Cincinnati', 39.1031, -84.5120),
    ('dayton', 'Dayton', 39.7589, -84.1916),
    ('toledo', 'Toledo', 41.6528, -83.5379),
    ('akron', 'Akron', 41.0814, -81.5190),
    ('youngstown', 'Youngstown', 41.0998, -80.6495),
    ('canton', 'Canton', 40.7989, -81.3784),
    ('springfield', 'Springfield', 39.9242, -83.8088),
    ('lorain', 'Lorain', 41.4529, -82.1824),
    ('lima', 'Lima', 40.7426, -84.1052),
    ('mansfield', 'Mansfield', 40.7584, -82.5154),
    ('warren', 'Warren', 41.2376, -80.8184),
    ('hamilton', 'Hamilton', 39.3995, -84.5613),
    ('wilberforce', 'Wilberforce', 39.7162, -83.8780),
]

# Owner direction, November 28, 2026: his guides link to each other and send people on by how they identify.
GUIDES = {
    'vets': ('Veteran Resource Guide', 'https://guide.vethomeguard.org/', 'veterans and their families'),
    'nina': ("Nina's Map", 'https://ninas-map.com/', 'Native American and Indigenous people'),
    'mob': ('Mobility Talk', 'https://mobilitytalk.org/', 'disability and mobility help'),
    'ymt': ('Yoga Mom Talk', 'https://www.yogamomtalk.com/', 'moms and families'),
    'aoo': ('Abuse of Office', 'https://abuseofoffice.org/', 'rights with police, jails and courts in Ohio'),
    'reefer': ('The Reefer', 'https://the-reefer.com/', 'cannabis laws and help in every state'),
    'ohioweed': ('OhioWeed', 'https://ohioweed.org/', "Ohio's cannabis directory"),
    'earth': ('Earth Rules', 'https://earthrules.org/', 'everyday adult know-how'),
    'bingo': ('Find Bingo', 'https://www.findbingo.org/', 'bingo games and senior centers'),
    'grants': ('Grant writing guide', 'https://travisvought.com/grants/', 'nonprofits writing grants'),
}
AOO_RIGHTS = 'https://abuseofoffice.org/rights.html'
OCR = 'https://ohioweed.org/ocr'


def guide_link(key, text=None):
    name, url, _ = GUIDES[key]
    return f'<a href="{url}">{E(text or name)}</a>'


# The home page's "I'm..." chooser: how a visitor sees themselves, and where to go first.
WHO = [
    ('organize', 'Starting or running a community group', 'build.html#organize', None),
    ('coins', 'Raising money for a group or a project', 'build.html#fund', None),
    ('heart', 'Looking for help for me or my family', 'help.html', None),
    ('veterans', 'A veteran, or family of one', GUIDES['vets'][1], 'Veteran Resource Guide'),
    ('pin', 'Native American or Indigenous too', GUIDES['nina'][1], "Nina's Map"),
    ('health', 'Living with a disability', GUIDES['mob'][1], 'Mobility Talk'),
    ('community', 'A mom, or raising children', GUIDES['ymt'][1], 'Yoga Mom Talk'),
    ('legal', 'Dealing with police, jail or a court in Ohio', AOO_RIGHTS, 'Abuse of Office'),
    ('leaf', 'Looking into cannabis laws, records or business', GUIDES['reefer'][1], 'The Reefer'),
    ('notes', 'Figuring out adult life, from leases to taxes', GUIDES['earth'][1], 'Earth Rules'),
]

# A line under a section that sends people to the other free guide made for them.
GUIDE_NOTES = {
    'fund': f'Writing a grant? The free {guide_link("grants", "grant writing guide")} covers finding funders, the budget and the narrative.',
    'gather': f'Looking for bingo nights and senior centers near you? See {guide_link("bingo")}.',
    'legal': f'If you or someone in your family has been arrested or jailed in Ohio, read <a href="{AOO_RIGHTS}">your rights when arrested or jailed (Abuse of Office)</a>.',
    'health': f'Living with a disability, or caring for someone who is? {guide_link("mob")} lists help in every state.',
    'cannabis': (f'For Ohio cannabis news and policy, watch <a href="{OCR}">Ohio Cannabis Report with Gerald Moore Jr.</a> '
                 f'For dispensaries and lawmakers in Ohio, see {guide_link("ohioweed")}; for every state, {guide_link("reefer")}.'),
    'veterans': f'Much more for veterans and their families, from VA claims to discharge upgrades, in the {guide_link("vets")}.',
    'school': f'For moms and families looking for school and child care help, see {guide_link("ymt")}.',
}


def albers_usa(lon, lat):
    """d3 geoAlbersUsa (lower 48) with scale 1300 and translate (487.5, 305), the projection of the Ohio outline."""
    p0, p1 = math.radians(29.5), math.radians(45.5)
    n = (math.sin(p0) + math.sin(p1)) / 2
    c = 1 + math.sin(p0) * (2 * n - math.sin(p0))
    r0 = math.sqrt(c) / n

    def raw(lam, phi):
        r = math.sqrt(c - 2 * n * math.sin(phi)) / n
        return r * math.sin(lam * n), r0 - r * math.cos(lam * n)

    px, py = raw(math.radians(lon + 96), math.radians(lat))
    cx, cy = raw(math.radians(-0.6), math.radians(38.7))
    return 487.5 + 1300 * (px - cx), 305 - 1300 * (py - cy)


def icon(name, up='', cls='ico'):
    return f'<svg class="{cls}" aria-hidden="true" focusable="false"><use href="{up}assets/icons.svg#i-{name}"></use></svg>'


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


def tel(phone):
    digits = re.sub(r'\D', '', phone)
    if len(digits) == 3:  # short numbers such as 988 and 211
        return digits
    if len(digits) == 10:
        digits = '1' + digits
    return '+' + digits


def records(need, area=None, primary_only=True):
    out = []
    for a in (('OH', 'US') if area is None else (area,)):
        for r in RES[a]:
            if r['need'] == need or (not primary_only and need in r.get('also', [])):
                out.append(dict(r, area=a))
    return out


def cities_for(r):
    place = r['place'].lower()
    if r['area'] != 'OH':
        return []
    if 'statewide' in place or 'all of ohio' in place or place == 'statewide':
        return ['statewide']
    # match a city name as a word, but not a county of the same name ("Hamilton County" is Cincinnati)
    found = [key for key, name, _, _ in CITIES
             if any(re.search(r'\b' + re.escape(n) + r'\b(?! county)', place) for n in [name.lower()] + CITY_ALIASES.get(key, []))]
    return found or ['elsewhere']


def card(r, up='', level=3):
    h = f'h{level}'
    area = 'Ohio' if r['area'] == 'OH' else 'National'
    tags = (f'<span class="tag {"oh" if r["area"] == "OH" else "us"}">{area}</span>'
            f'<span class="tag place">{icon("pin", up, "ico tico")}{E(r["place"])}</span>')
    actions = []
    if r.get('phone'):
        actions.append(f'<a class="btn" href="tel:{tel(r["phone"])}">{icon("phone", up)}Call {E(r["phone"])}</a>')
    actions.append(f'<a class="btn line" href="{E(r["url"])}" rel="noopener">{icon("arrow", up)}Website<span class="sr"> for {E(r["name"])}</span></a>')
    text = ' '.join([r['name'], r['place'], r['what'], r['who'], area]).lower()
    return (f'<article class="card" id="r-{E(r["id"])}" data-area="{r["area"]}" data-text="{E(text)}">'
            f'<{h}>{E(r["name"])}</{h}><p class="tags">{tags}</p>'
            f'<p>{E(r["what"])}</p>'
            f'<dl><dt>Who it serves</dt><dd>{E(r["who"])}</dd><dt>How to start</dt><dd>{E(r["start"])}</dd></dl>'
            f'<div class="actions">{"".join(actions)}</div>'
            f'<p class="checked">Checked {E(r["checked"])} · <a href="{E(r["source"])}" rel="noopener">source</a></p>'
            '</article>')


def finder(label_id):
    return (f'<form class="finder" role="search" data-finder aria-labelledby="{label_id}" onsubmit="return false">'
            f'<h2 id="{label_id}" class="sr">Filter this page</h2>'
            '<div class="ctl grow"><label for="q">Search this page</label>'
            '<input id="q" type="search" autocomplete="off" placeholder="Try: land bank, Toledo, scholarship"></div>'
            '<fieldset class="ctl"><legend>Show</legend>'
            '<label><input type="radio" name="area" value="all" checked> All</label>'
            '<label><input type="radio" name="area" value="OH"> Ohio</label>'
            '<label><input type="radio" name="area" value="US"> National</label></fieldset>'
            '<p class="count" role="status" aria-live="polite" data-count></p></form>')


def need_section(n, up=''):
    cards = records(n['key'])
    also = [r for r in records(n['key'], primary_only=False) if r['need'] != n['key']]
    oh = [r for r in cards if r['area'] == 'OH']
    us = [r for r in cards if r['area'] == 'US']
    out = (f'<section class="need" id="{n["key"]}" aria-labelledby="h-{n["key"]}">'
           f'<h2 id="h-{n["key"]}">{icon(n["icon"], up, "ico hico")}{E(n["label"])}</h2><p class="lede">{E(n["blurb"])}</p>')
    if n.get('steps'):
        out += ('<div class="howto"><h3>Where to start</h3><ol class="steps">'
                + ''.join(f'<li>{s}</li>' for s in n['steps']) + '</ol></div>')
    if n['key'] in GUIDE_NOTES:
        out += f'<p class="guide-note">{icon("share", up)}{GUIDE_NOTES[n["key"]]}</p>'
    for label, rows in (('In Ohio', oh), ('National', us)):
        if rows:
            out += (f'<h3 class="sub">{E(label)} <span class="count">({len(rows)})</span></h3>'
                    '<div class="cards">' + ''.join(card(r, up, 4) for r in rows) + '</div>')
    if also:
        out += '<p class="also">Also useful here: ' + ' · '.join(
            f'<a href="{"build" if NEED[r["need"]]["group"] == "build" else "help"}.html#r-{r["id"]}">{E(r["name"])}</a>' for r in also) + '</p>'
    return out + '</section>'


def section_grid(group, up=''):
    items = ''.join(
        f'<li><a href="{up}{"build" if group == "build" else "help"}.html#{n["key"]}">'
        f'{icon(n["icon"], up, "ico gico")}<strong>{E(n["label"])}</strong><span>{E(n["short"])}</span>'
        f'<span class="n">{len(records(n["key"]))} listings</span></a></li>'
        for n in NEEDS if n['group'] == group)
    return f'<ul class="grid {group}">{items}</ul>'


def ohio_map(up='', link=True, cls='ohmap'):
    pts = [(key, name, *albers_usa(lon, lat)) for key, name, lat, lon in CITIES]
    counts = {key: 0 for key, *_ in CITIES}
    for r in RES['OH']:
        for c in cities_for(dict(r, area='OH')):
            if c in counts:
                counts[c] += 1
    # viewBox around Ohio (outline spans about x 686-761, y 209-295 in the 975 x 610 box)
    vb = '680 204 90 96'
    dots = []
    for key, name, x, y in pts:
        label_dx = -2.2 if key in ('cincinnati', 'dayton', 'toledo') else 2.2
        anchor = 'end' if label_dx < 0 else 'start'
        if key == 'canton':
            label_dx, anchor = 2.2, 'start'
        dy = 1.2 if key not in ('akron',) else -1.2
        if key == 'canton':
            dy = 2.6
        if key == 'warren':
            label_dx, anchor, dy = 2.2, 'start', -1.0
        if key == 'youngstown':
            label_dx, anchor, dy = 0, 'middle', 4.6
        g = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.6"/>'
             f'<text x="{x + label_dx:.1f}" y="{y + dy:.1f}" text-anchor="{anchor}">{E(name)}</text>')
        if link:
            dots.append(f'<a href="{up}ohio.html#{key}" aria-label="{E(name)}: {counts[key]} listings">{g}</a>')
        else:
            dots.append(f'<g>{g}</g>')
    title = 'Map of Ohio with the cities this guide covers: ' + ', '.join(f'{n}' for _, n, *_ in pts)
    return (f'<svg class="{cls}" viewBox="{vb}" role="img" aria-labelledby="ohmap-t">'
            f'<title id="ohmap-t">{E(title)}</title>'
            f'<path class="state" d="{OHIO_MAP["d"]}"/>' + ''.join(dots) + '</svg>')


def structured_data(path, title, description, canonical):
    site_id = SITE['base_url'] + '#website'
    if path == 'index.html':
        data = {'@context': 'https://schema.org', '@type': 'WebSite', '@id': site_id, 'name': SITE['name'],
                'url': SITE['base_url'], 'description': SITE['description'], 'inLanguage': 'en',
                'founder': [{'@type': 'Person', 'name': f['name'], 'url': f['url']} for f in SITE['founders']]}
    else:
        data = {'@context': 'https://schema.org', '@type': 'WebPage', 'name': title, 'url': canonical,
                'description': description, 'inLanguage': 'en',
                'isPartOf': {'@type': 'WebSite', '@id': site_id, 'name': SITE['name'], 'url': SITE['base_url']}}
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    return f'<script type="application/ld+json">{text}</script>'


NAV = [('build.html', 'Build community'), ('help.html', 'Find help'), ('ohio.html', 'Ohio by city'),
       ('start-a-nonprofit.html', 'Start a nonprofit'), ('about.html', 'About')]
RELATED = ' · '.join(f'<a href="{url}">{E(name)}</a> ({E(who)})' for name, url, who in GUIDES.values())


def page(path, title, description, body, noindex=False):
    up = '../' * path.count('/')
    canonical = SITE['base_url'] + ('' if path == 'index.html' else path)
    nav = ''.join(f'<li><a href="{up}{href}"{" aria-current=\"page\"" if href == path else ""}>{E(label)}</a></li>'
                  for href, label in NAV)
    founders = ' and '.join(f'<a href="{E(f["url"])}">{E(f["name"])}</a> ({E(f["role"].lower())})' for f in SITE['founders'])
    doc = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(description)}">
<link rel="canonical" href="{E(canonical)}">{'<meta name="robots" content="noindex">' if noindex else ''}
<meta property="og:type" content="website"><meta property="og:site_name" content="{E(SITE['name'])}"><meta property="og:title" content="{E(title)}"><meta property="og:description" content="{E(description)}"><meta property="og:url" content="{E(canonical)}">
<meta property="og:image" content="{E(SITE['base_url'])}assets/share.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="Afromaps: Build community. Find help. A free guide for Black communities.">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="{E(SITE['base_url'])}assets/share.png">
<meta name="theme-color" content="#123f2e">
{structured_data(path, title, description, canonical)}
<link rel="icon" href="{up}assets/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="{up}assets/site.css?v=20261129">
<script>window.goatcounter={{path:function(p){{return "/"+location.hostname.replace(/^www\\./,"")+p.replace(/[?#].*$/,"")}},referrer:function(){{try{{var u=new URL(document.referrer);return u.origin+u.pathname}}catch(e){{return ""}}}}}};</script><script data-goatcounter="{E(SITE['counter'])}" async src="https://gc.zgo.at/count.js"></script>
<script src="{up}assets/site.js" defer></script></head>
<body><a class="skip" href="#main">Skip to main content</a>
<header class="top"><a class="brand" href="{up}index.html">{icon("map", up, "ico bico")}{E(SITE['name'])}</a><nav aria-label="Main"><ul>{nav}</ul></nav></header>
<main id="main">
{body}
</main>
<footer><p><strong>{E(SITE['name'])}</strong>: {E(SITE['tagline'])} Founded by {founders}. <a href="mailto:{E(SITE['email'])}">Send a correction or a new listing</a> · <a href="{up}about.html">About and sources</a></p>
<p class="related">More free guides: {RELATED}</p>
<p>Every listing comes from the organization's own site or a government page, with the date it was checked. Afromaps is not legal, tax or medical advice and does not decide who qualifies for anything. Organizations can ask to have a listing corrected or removed.</p></footer>
</body></html>
'''
    target = ROOT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(doc, encoding='utf-8')
    if not noindex:
        PAGES.append(path)


def count_all():
    return len(RES['OH']) + len(RES['US'])


# ---------- pages ----------

def roots(level=2, full=True):
    r = SITE['roots']
    h = f'h{level}'
    pts = ''.join(f'<li>{E(x)}</li>' for x in r['points'])
    links = ''.join(f'<a class="btn{" line" if i else ""}" href="{E(u)}">{icon("arrow")}{E(t)}</a> ' for i, (t, u) in enumerate(r['links']))
    extra = (f'<p>{E(r["ocr"])}</p><p class="checked">Sources: '
             + ' · '.join(f'<a href="{E(u)}" rel="noopener">{i + 1}</a>' for i, u in enumerate(r['sources'])) + '</p>') if full else ''
    return (f'<section class="roots" aria-labelledby="roots-h"><{h} id="roots-h">{icon("pin", "", "ico hico")}{E(r["heading"])}</{h}>'
            f'<p>{E(r["intro"])} GEO&#x27;s work includes:</p><ul>{pts}</ul><p>{E(r["why"])}</p>{extra}'
            f'<p class="cta">{links}</p></section>')


def build_home():
    who = ''.join(
        f'<li><a href="{E(url)}">{icon(ic)}<span><strong>{E(label)}</strong>'
        + (f'<span class="via">Go to {E(name)}</span>' if name else '') + '</span></a></li>'
        for ic, label, url, name in WHO)
    cities = ''.join(f'<li><a href="ohio.html#{key}">{E(name)}</a></li>' for key, name, *_ in CITIES)
    np_total = sum(c['amount'] for c in NONPROFIT['cost'])
    body = f'''<section class="hero" aria-labelledby="hero-h">
<div class="hero-text"><p class="kicker">{icon("pin")}Ohio first, then the whole country</p>
<h1 id="hero-h">Build community. Find help.</h1>
<p class="lede">A free guide for Black communities: how neighbors organize, own land, fund the work and gather, and where to find legal, health, housing, business and school help.</p>
<p class="stats"><span><strong>{count_all()}</strong> checked listings</span><span><strong>{len(RES['OH'])}</strong> in Ohio</span><span><strong>{len(CITIES)}</strong> Ohio cities</span></p>
<p class="cta"><a class="btn big" href="build.html">{icon("organize")}Build community</a> <a class="btn big line" href="help.html">{icon("heart")}Find help</a></p></div>
<div class="hero-map">{ohio_map()}</div>
</section>

<section aria-labelledby="build-h" class="block">
<h2 id="build-h">{icon("organize", "", "ico hico")}Build community</h2>
<p>{E(GROUPS[0]['intro'])}</p>
{section_grid("build")}
</section>

<section class="feature" aria-labelledby="np-h">
<div><h2 id="np-h">{icon("papers", "", "ico hico")}Start a nonprofit in Ohio</h2>
<p>Eight steps, from the state filing to the yearly reports, with every fee and its source. A small group that qualifies for the short IRS form can start for <strong>${np_total}</strong>: ${NONPROFIT['cost'][0]['amount']} to the state and ${NONPROFIT['cost'][1]['amount']} to the IRS.</p>
<p><a class="btn" href="start-a-nonprofit.html">{icon("arrow")}See the steps</a></p></div>
</section>

<section aria-labelledby="help-h" class="block">
<h2 id="help-h">{icon("heart", "", "ico hico")}Find help</h2>
<p>{E(GROUPS[1]['intro'])}</p>
{section_grid("help")}
</section>

{roots(2, full=False)}

<section class="panel" aria-labelledby="who-h">
<h2 id="who-h">I'm…</h2>
<p>Pick what fits. Some choices open another free guide built for you.</p>
<ul class="who">{who}</ul>
</section>

<section aria-labelledby="cities-h" class="block">
<h2 id="cities-h">{icon("city", "", "ico hico")}Ohio by city</h2>
<ul class="chips">{cities}<li><a href="ohio.html#statewide">Statewide</a></li></ul>
</section>

<section class="panel" aria-labelledby="add-h">
<h2 id="add-h">{icon("mail", "", "ico hico")}Know a group that belongs here?</h2>
<p>Send it to <a href="mailto:{E(SITE['email'])}">{E(SITE['email'])}</a>. Registered 501(c)(3) nonprofits doing community work can also <a href="{E(SITE['featured_request'])}">ask to be highlighted</a>; we check the IRS record and confirm with the group first. Listings are free.</p>
</section>'''
    page('index.html', f"{SITE['name']}: build community, find help", SITE['description'], body)


def group_page(group):
    g = next(x for x in GROUPS if x['key'] == group)
    needs = [n for n in NEEDS if n['group'] == group]
    jump = ''.join(f'<li><a href="#{n["key"]}">{icon(n["icon"])}{E(n["label"])}</a></li>' for n in needs)
    other = 'help' if group == 'build' else 'build'
    other_label = next(x['label'] for x in GROUPS if x['key'] == other)
    total = sum(len(records(n['key'])) for n in needs)
    body = (f'<h1>{icon("organize" if group == "build" else "heart", "", "ico h1ico")}{E(g["label"])}</h1>'
            f'<p class="lede">{E(g["intro"])}</p>'
            f'<p class="meta">{total} listings, Ohio first, then national. Also see <a href="{other}.html">{E(other_label)}</a>.</p>'
            f'<nav class="jump" aria-label="Sections on this page"><ul>{jump}</ul></nav>'
            + finder('finder-h') + '<div data-list>' + ''.join(need_section(n) for n in needs) + '</div>')
    if group == 'build':
        title, desc = ('Build community: organize, own land, fund the work | Afromaps',
                       'How Black communities in Ohio and across the U.S. start groups, own land, find money, gather, lead and join: checked listings and first steps.')
    else:
        title, desc = ('Find help: legal aid, health, housing, business, school | Afromaps',
                       'Checked help for Black communities in Ohio and nationwide: legal aid and record sealing, health care, housing, Black-owned business, HBCUs and scholarships, jobs and cannabis law.')
    page(f'{group}.html', title, desc, body)


def build_ohio():
    by_city = {}
    for r in RES['OH']:
        rr = dict(r, area='OH')
        for c in cities_for(rr):
            by_city.setdefault(c, []).append(rr)
    groups = [('statewide', 'Statewide', 'Programs and organizations that serve all of Ohio.')] + [
        (key, name, None) for key, name, *_ in CITIES] + [('elsewhere', 'Elsewhere in Ohio', None)]
    jump = ''.join(f'<li><a href="#{k}">{E(n)} <span class="count">({len(by_city.get(k, []))})</span></a></li>'
                   for k, n, _ in groups if by_city.get(k))
    sections = []
    for key, name, note in groups:
        rows = by_city.get(key, [])
        if not rows:
            continue
        order = [n['key'] for n in NEEDS]
        rows.sort(key=lambda r: (order.index(r['need']), r['name'].lower()))
        inner = ''
        for nk in order:
            part = [r for r in rows if r['need'] == nk]
            if part:
                n = NEED[nk]
                inner += (f'<h3 class="sub">{icon(n["icon"], "", "ico")}{E(n["label"])}</h3><div class="cards">'
                          + ''.join(card(r, '', 4).replace(f'id="r-{r["id"]}"', f'id="{key}-{r["id"]}"') for r in part) + '</div>')
        sections.append(f'<section class="need city" id="{key}" aria-labelledby="h-{key}"><h2 id="h-{key}">{icon("city", "", "ico hico")}{E(name)}</h2>'
                        + (f'<p>{E(note)}</p>' if note else '') + inner + '</section>')
    body = (f'<div class="split"><div><h1>{icon("city", "", "ico h1ico")}Ohio by city</h1>'
            f'<p class="lede">Every Ohio listing, grouped by the city it serves, with community-building first. Groups that serve several cities show up under each one.</p>'
            f'<nav class="jump" aria-label="Cities"><ul>{jump}</ul></nav></div><div class="hero-map small">{ohio_map()}</div></div>'
            + finder('finder-h').replace('<label><input type="radio" name="area" value="US"> National</label>', '')
            + '<div data-list>' + ''.join(sections) + '</div>'
            f'<p>For national organizations, see <a href="build.html">Build community</a> and <a href="help.html">Find help</a>.</p>')
    page('ohio.html', 'Black community resources in Ohio, by city | Afromaps',
         'Community-building and help for Black communities in Columbus, Cleveland, Cincinnati, Dayton, Toledo, Akron, Youngstown, Canton, Springfield, Lorain, Lima, Mansfield, Warren, Hamilton and Wilberforce, Ohio.', body)


def build_nonprofit():
    steps = ''
    srcs = []
    for i, s in enumerate(NONPROFIT['steps'], 1):
        refs = ''
        for u in s['sources']:
            if u not in srcs:
                srcs.append(u)
            refs += f' <a class="ref" href="#src-{srcs.index(u) + 1}" aria-label="Source {srcs.index(u) + 1}">[{srcs.index(u) + 1}]</a>'
        steps += (f'<li class="step"><span class="num" aria-hidden="true">{i}</span>{icon(s["icon"], "", "ico sico")}'
                  f'<div><h2>{E(s["title"])}</h2><p>{s["text"]}{refs}</p></div></li>')
    total = sum(c['amount'] for c in NONPROFIT['cost'])
    bar = ''.join(f'<div class="seg s{i}" style="flex:{c["amount"]}"><span>{E(c["label"])}: ${c["amount"]}</span></div>'
                  for i, c in enumerate(NONPROFIT['cost']))
    src_list = ''.join(f'<li id="src-{i}"><a href="{E(u)}" rel="noopener">{E(u)}</a></li>' for i, u in enumerate(srcs, 1))
    body = f'''<h1>{icon("papers", "", "ico h1ico")}{E(NONPROFIT['title'])}</h1>
<p class="lede">The filings, in order, with every fee and where it comes from. Checked {E(NONPROFIT['checked'])}.</p>
<figure class="cost" aria-labelledby="cost-cap"><figcaption id="cost-cap"><strong>Cost to start with the short IRS form: ${total}</strong></figcaption>
<div class="bar" aria-hidden="true">{bar}</div>
<p class="meta">${NONPROFIT['cost'][0]['amount']} to the State of Ohio plus ${NONPROFIT['cost'][1]['amount']} to the IRS for Form 1023-EZ. Groups that can't use the short form pay $600 to the IRS instead.</p></figure>
<ol class="steplist" role="list">{steps}</ol>
<section class="panel" aria-labelledby="next-h"><h2 id="next-h">Get help with it</h2>
<p>The Ohio Association of Nonprofit Organizations and the national groups on our <a href="build.html#organize">Start and run a group</a> list train new nonprofits. For money once you are set up, see <a href="build.html#fund">Fund the work</a> and the free {guide_link("grants", "grant writing guide")}.</p></section>
<h2>Sources</h2><ol class="sources">{src_list}</ol>
<p class="meta">This page explains the steps; it is not legal or tax advice. Fees can change, so check each source before you file.</p>'''
    page('start-a-nonprofit.html', 'How to start a nonprofit in Ohio: steps, forms and fees | Afromaps',
         'Start a nonprofit in Ohio: file with the Secretary of State ($99), seat a board of three, get a free EIN, apply for 501(c)(3) ($275 or $600), register with the Attorney General, and file each year.', body)


def build_about():
    founders = ''.join(
        f'<li><strong><a href="{E(f["url"])}">{E(f["name"])}</a></strong>, {E(f["role"].lower())}, {E(f["about"])}</li>'
        for f in SITE['founders'])
    counts = ''.join(f'<li>{icon(n["icon"])}{E(n["label"])}: {len(records(n["key"], "OH"))} Ohio, {len(records(n["key"], "US"))} national</li>' for n in NEEDS)
    guides = ''.join(f'<li><a href="{url}">{E(name)}</a>: {E(who)}</li>' for name, url, who in GUIDES.values())
    body = f'''<h1>{icon("map", "", "ico h1ico")}About Afromaps</h1>
<p class="lede">Afromaps is a free guide for Black communities, built around the tools neighbors use to build community together, with the help people need along the way. It starts in Ohio and grows from there.</p>
<h2>Who made it</h2>
<ul class="founders">{founders}</ul>
{roots(2)}
<h2>How listings are checked</h2>
<ol>
<li>Every listing is read from the organization's own website or a government page, and that page is linked as its source.</li>
<li>Each one says when it was last checked. Phone numbers appear only when the organization publishes them.</li>
<li>Descriptions are written in plain words and leave out anything the source doesn't say. No names of individual staff.</li>
<li>Organizations can ask for a correction or removal at <a href="mailto:{E(SITE['email'])}">{E(SITE['email'])}</a>, and we make it.</li>
</ol>
<h2>What's here now</h2>
<ul class="plain">{counts}</ul>
<h2>Get listed or highlighted</h2>
<p>Listings are free. Send a group's name and website to <a href="mailto:{E(SITE['email'])}">{E(SITE['email'])}</a>. Registered 501(c)(3) nonprofits doing community work can <a href="{E(SITE['featured_request'])}">ask to be highlighted</a>; we check the IRS record and confirm with the group before anything goes up.</p>
<h2>Other free guides from the same team</h2>
<ul class="plain">{guides}</ul>
<h2>Privacy</h2>
<p>Afromaps has no accounts and no ads. A privacy-friendly visit counter (GoatCounter) counts page views without cookies or personal data.</p>
<p class="meta">Code and data: <a href="{E(SITE['repo'])}">{E(SITE['repo'])}</a>.</p>'''
    page('about.html', 'About Afromaps: who made it and how listings are checked', 'Who built Afromaps, how every listing is checked, and how to add or correct one.', body)


def build_404():
    body = f'''<h1>{icon("search", "", "ico h1ico")}That page isn't here</h1>
<p class="lede">It may have moved. These will get you where you're going:</p>
<ul class="grid help">
<li><a href="/build.html">{icon("organize", "/", "ico gico")}<strong>Build community</strong><span>Organize, own land, fund the work</span></a></li>
<li><a href="/help.html">{icon("heart", "/", "ico gico")}<strong>Find help</strong><span>Legal, health, housing, school</span></a></li>
<li><a href="/ohio.html">{icon("city", "/", "ico gico")}<strong>Ohio by city</strong><span>Every Ohio listing</span></a></li>
<li><a href="/">{icon("map", "/", "ico gico")}<strong>Home</strong><span>Start over</span></a></li>
</ul>'''
    page('404.html', 'Page not found | Afromaps', 'This page is not on Afromaps.', body, noindex=True)
    # 404 is served from any depth, so its own links must be absolute.
    p = ROOT / '404.html'
    t = p.read_text(encoding='utf-8')
    t = t.replace('href="assets/', 'href="/assets/').replace('src="assets/', 'src="/assets/').replace('href="index.html"', 'href="/"')
    for href, _ in NAV:
        t = t.replace(f'href="{href}"', f'href="/{href}"')
    t = t.replace('href="about.html"', 'href="/about.html"').replace('"assets/icons.svg', '"/assets/icons.svg')
    p.write_text(t, encoding='utf-8')


def build_sitemap():
    urls = ''.join(f'<url><loc>{SITE["base_url"]}{"" if p == "index.html" else p}</loc></url>' for p in PAGES)
    (ROOT / 'sitemap.xml').write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', encoding='utf-8')
    (ROOT / 'robots.txt').write_text(f'User-agent: *\nAllow: /\nSitemap: {SITE["base_url"]}sitemap.xml\n', encoding='utf-8')


def main():
    build_home()
    group_page('build')
    group_page('help')
    build_ohio()
    build_nonprofit()
    build_about()
    build_404()
    build_sitemap()
    print(f'Built {len(PAGES) + 1} pages from {count_all()} listings.')


if __name__ == '__main__':
    main()
