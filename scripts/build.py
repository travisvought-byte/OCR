#!/usr/bin/env python3
"""Builds every page of Afromaps from the files in data/. Needs only Python 3.

    python3 scripts/build.py

Edit data/, never the built pages: .github/workflows/validate.yml fails if a built page is out of date.
"""
import html
import base64
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from family_states import state_section  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'


def load(name):
    return json.loads((DATA / name).read_text(encoding='utf-8'))


SITE = load('site.json')
NEEDS_FILE = load('needs.json')
GROUPS = NEEDS_FILE['groups']
NEEDS = NEEDS_FILE['needs']
NEED = {n['key']: n for n in NEEDS}
# Field comments (owner direction, December 7, 2026; named for the collector comments on intelligence reports): plain notes on what to check and what nobody says, hidden until
# the reader turns them on with the button by Listen (assets/site.js). data/notes.json holds them; "where" is
# "need:<key>" for a section of Build community or Find help, or "page:<path>" for the top of one page.
NOTES_FILE = load('notes.json')
NOTE_AT = {}
for _n in NOTES_FILE['notes']:
    NOTE_AT.setdefault(_n['where'], []).append(_n)
RES = {'OH': load('resources/oh.json'), 'US': load('resources/us.json')}
# States beyond Ohio, one file each, added one at a time (owner direction, November 29, 2026).
STATES = load('states.json')
for _p in sorted((DATA / 'resources').glob('*.json')):
    if _p.stem not in ('oh', 'us', 'world'):
        RES[_p.stem.upper()] = load(f'resources/{_p.name}')
# Listings that apply to everyone, copied from the team's other guides by scripts/import_shared.py.
for _p in sorted((DATA / 'shared').glob('*.json')):
    RES.setdefault(_p.stem.upper(), []).extend(load(f'shared/{_p.name}'))
STATE_CODES = sorted((c for c in RES if c not in ('OH', 'US')), key=lambda c: STATES[c]['name'])
WORLD = load('resources/world.json')
NONPROFIT = load('howto/nonprofit.json')
OHIO_MAP = load('map/ohio.json')
E = html.escape
PAGES = []
WRITTEN = set()  # every page this run writes, indexed or not

# Ohio cities shown on the map and on the Ohio page, with their coordinates (degrees).
CITY_LEDE = {'adams-county': 'A rural county along the Ohio River in southern Ohio. This page is built around land: farming it, owning it, using it to bring people together, and the help that keeps a rural community going.'}

CITY_ALIASES = {'carthagena': ['mercer county', 'celina'], 'longtown': ['darke county', 'greenville'], 'burlington-macedonia': ['lawrence county', 'macedonia'], 'miami-county': ['piqua', 'rossville', 'troy'], 'rendville': ['perry county'], 'lorain': ['elyria'], 'hamilton': ['middletown'], 'warren': ['niles'], 'youngstown': ['boardman'], 'fairfield-county': ['lancaster', 'pickerington'], 'sandusky': ['erie county'], 'wilberforce': ['greene county', 'xenia']}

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
    # December 8, 2026: Elyria's 11 listings meet the smallest city page (Carthagena and Longtown, 11 each), so it gets
    # its own page. The Lorain page keeps Elyria's groups too (CITY_ALIASES), as the Lorain County page. No GeoNames
    # point for Elyria is in the repo yet, so it has no dot on the Ohio map and its listings keep the pins they have.
    ('elyria', 'Elyria', None, None),
    ('lima', 'Lima', 40.7426, -84.1052),
    ('mansfield', 'Mansfield', 40.7584, -82.5154),
    ('warren', 'Warren', 41.2376, -80.8184),
    ('hamilton', 'Hamilton', 39.3995, -84.5613),
    ('fairfield-county', 'Fairfield County', 39.71368, -82.59933),
    ('sandusky', 'Sandusky', 41.44894, -82.70796),
    ('adams-county', 'Adams County', 38.7945, -83.5452),
    ('rendville', 'Rendville', 39.6196106, -82.09023),
    ('carthagena', 'Carthagena', 40.436611, -84.571015),
    ('longtown', 'Longtown', 40.07757, -84.7836),
    ('burlington-macedonia', 'Burlington', 38.439411, -82.52933),
    ('miami-county', 'Miami County', 40.0395, -84.2033),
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
# Earth Rules' support group finder: a hub (its #mental part lists Black mental health groups such as BEAM) and one page
# for each state and DC at help-groups/<state slug>.html. State pages and ohio.html link their own; help.html links the hub.
EARTH_GROUPS = 'https://earthrules.org/help-groups'


def more_guides(code, name, slug, up):
    """The "More for <State> from our other free guides" panel: the same state's page on each sister guide."""
    return (state_section(code, name, slug, leave_out=('afro',), cls='panel', icon=icon('share', up, 'ico hico'))
            .replace('<ul>', '<ul class="plain">', 1))


def support_groups_url(code):
    return f'{EARTH_GROUPS}/{STATES[code]["slug"]}.html'


def area_name(code):
    if code == 'OH':
        return 'Ohio'
    if code == 'US':
        return 'National'
    return STATES[code].get('short', STATES[code]['name'])


def state_href(code, up=''):
    return f'{up}ohio.html' if code == 'OH' else f'{up}states/{STATES[code]["slug"]}.html'


def state_count(code):
    return len(RES[code]) if code != 'OH' else len(RES['OH'])


def all_states():
    return all(k in STATE_CODES for k in STATES if k != 'OH')


def states_label():
    n = 1 + len(STATE_CODES)  # Ohio plus the others
    dc = 'DC' in STATE_CODES
    return f'{n - 1} states and DC' if dc else f'{n} states'


def state_chips(up=''):
    items = [f'<li><a href="{up}ohio.html">Ohio</a></li>'] + [
        f'<li><a href="{state_href(c, up)}">{E(STATES[c]["name"])}</a></li>' for c in STATE_CODES]
    return '<ul class="chips">' + ''.join(items) + '</ul>'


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
    'health': (f'Living with a disability, or caring for someone who is? {guide_link("mob")} lists help in every state. '
               f'Looking for a support group? <a href="{EARTH_GROUPS}.html#mental">Support groups (Earth Rules)</a> lists Black mental health groups such as BEAM, and recovery groups such as AA and NA.'),
    'cannabis': (f'For Ohio cannabis news and policy, watch <a href="{OCR}">Ohio Cannabis Report with Gerald Moore Jr.</a> '
                 f'For dispensaries and lawmakers in Ohio, see {guide_link("ohioweed")}; for every state, {guide_link("reefer")}. '
                 f'Ohio sends part of its cannabis tax to cities, villages and townships with a dispensary: <a href="https://ohioweed.org/tax-money.html">where the cannabis tax money goes (OhioWeed)</a> shows how much each got and what it is doing with it.'),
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


def directions(r):
    """A directions link for a listing whose street address is on file (data/sources/records.json), else ''. The map
    app reads the name and address; nothing about the visitor goes with it."""
    addr = address_of(r)
    return f'https://www.google.com/maps/dir/?api=1&destination={quote(r["name"] + ", " + addr)}' if addr else ''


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
    # A regional office can name the city pages it serves outright, so its place line can stay readable.
    found += [key for key in r.get('serves', []) if key not in found]
    return found or ['elsewhere']


def is_business(r):
    # A single Black-owned business (not a directory): shown compact so long lists stay scannable.
    return r['need'] == 'shop' and 'Listed as Black-owned' in r['what']


def mini_actions(r, up):
    """Call and Directions for a compact business card, when its phone or street address is on file."""
    acts = []
    if r.get('phone'):
        acts.append(f'<a href="tel:{tel(r["phone"])}">{icon("phone", up, "ico tico")}{E(r["phone"])}</a>')
    if directions(r):
        acts.append(f'<a href="{E(directions(r))}" rel="noopener">{icon("map", up, "ico tico")}Directions<span class="sr"> to {E(r["name"])}</span></a>')
    return f'<p class="actions">{" · ".join(acts)}</p>' if acts else ''


def reg_card(r, up, h, irs):
    """A listing from the federal files (scripts/registry.py): compact, so a state's long list stays easy to scan.
    The name links to the group's own website when it has one that loads."""
    where = address_of(r) or irs_mailing(r, irs) or r['place']
    title = (f'<a href="{E(r["site"])}" rel="noopener">{E(r["name"])}</a>' if r.get('site') else E(r['name']))
    acts = []
    if r.get('phone'):
        acts.append(f'<a href="tel:{tel(r["phone"])}">{icon("phone", up, "ico tico")}{E(r["phone"])}</a>')
    if directions(r):
        acts.append(f'<a href="{E(directions(r))}" rel="noopener">{icon("map", up, "ico tico")}Directions<span class="sr"> to {E(r["name"])}</span></a>')
    if r.get('site'):
        acts.append(f'<a href="{E(r["site"])}" rel="noopener">{icon("arrow", up, "ico tico")}Website<span class="sr"> for {E(r["name"])}</span></a>')
    if r.get('parent') and not r.get('site') and not r.get('phone'):
        acts.append(f'<a href="{E(r["parent"]["url"])}" rel="noopener">{icon("arrow", up, "ico tico")}{E(r["parent"]["name"][0].upper() + r["parent"]["name"][1:])} national website<span class="sr">, which lists chapters</span></a>')
    src_name = 'federal college directory' if r.get('reg') == 'college' else 'IRS exempt organizations file'
    return (f'<article class="card mini reg" id="r-{E(r["id"])}" data-area="{r["area"]}">'
            f'<{h}>{title}</{h}><p>{icon("pin", up, "ico tico")}{E(where)}</p><p>{E(r["what"])}</p>'
            + (f'<p class="actions">{" · ".join(acts)}</p>' if acts else '')
            + (irs_line(r, irs) if irs else f'<p class="checked">Checked {E(r["checked"])} · <a href="{E(r["source"])}" rel="noopener">{src_name}</a></p>')
            + '</article>')


def card(r, up='', level=3):
    h = f'h{level}'
    irs = irs_of(r)
    if r.get('reg'):
        return reg_card(r, up, h, irs)
    # Search reads the card's own text (assets/site.js), where the EIN shows with its dash; site.js adds it without.
    if is_business(r):
        kind = r['what'].split('. Listed')[0]
        return (f'<article class="card mini" id="r-{E(r["id"])}" data-area="{r["area"]}">'
                f'<{h}><a href="{E(up + "b/" + PAGE_FOR_LISTING[r["id"]] + ".html") if r["id"] in PAGE_FOR_LISTING else E(r["url"])}" rel="noopener">{E(r["name"])}</a></{h}>'
                f'<p>{E(kind)} · {E(address_of(r) or r["place"].split(",")[0])}</p>'
                + mini_actions(r, up) + (irs_line(r, irs) if irs else '') + '</article>')
    area = area_name(r['area'])
    tcls = {'OH': 'oh', 'US': 'us'}.get(r['area'], 'st')
    tags = (f'<span class="tag {tcls}">{E(area)}</span>'
            f'<span class="tag place">{icon("pin", up, "ico tico")}{E(r["place"])}</span>')
    actions = []
    if r['id'] in PAGE_FOR_LISTING:
        actions.append(f'<a class="btn" href="{up}b/{PAGE_FOR_LISTING[r["id"]]}.html">{icon("pin", up)}Afromaps page</a>')
    if r.get('phone'):
        actions.append(f'<a class="btn" href="tel:{tel(r["phone"])}">{icon("phone", up)}Call {E(r["phone"])}</a>')
    if directions(r):
        actions.append(f'<a class="btn line" href="{E(directions(r))}" rel="noopener">{icon("map", up)}Directions<span class="sr"> to {E(r["name"])}</span></a>')
    actions.append(f'<a class="btn line" href="{E(r["url"])}" rel="noopener">{icon("arrow", up)}Website<span class="sr"> for {E(r["name"])}</span></a>')
    mailing = irs_mailing(r, irs)
    return (f'<article class="card g-{NEED[r["need"]]["group"]}" id="r-{E(r["id"])}" data-area="{r["area"]}">'
            f'<{h}>{E(r["name"])}</{h}><p class="tags">{tags}</p>'
            f'<p>{E(r["what"])}</p>'
            f'<dl>{f"<dt>Address</dt><dd>{E(address_of(r))}</dd>" if address_of(r) else ""}'
            f'{f"<dt>Mailing address</dt><dd>{E(mailing)} (IRS record)</dd>" if mailing else ""}<dt>Who it serves</dt><dd>{E(r["who"])}</dd><dt>How to start</dt><dd>{E(r["start"])}</dd></dl>'
            f'<div class="actions">{"".join(actions)}</div>'
            + (f'<p class="checked">Checked {E(r["checked"])} by <a href="{E(r.get("from_url") or GUIDES[r["from"]][1])}">{E(GUIDES[r["from"]][0])}</a> · <a href="{E(r["source"])}" rel="noopener">source</a></p>'
               if r.get('from') else
               f'<p class="checked">Checked {E(r["checked"])} · <a href="{E(r["source"])}" rel="noopener">source</a></p>')
            + (irs_line(r, irs) if irs else '') + '</article>')


def finder(label_id):
    return (f'<form class="finder" role="search" data-finder aria-labelledby="{label_id}">'
            f'<h2 id="{label_id}" class="sr">Filter this page</h2>'
            '<div class="ctl grow"><label for="q">Search this page</label>'
            '<input id="q" type="search" autocomplete="off" placeholder="Try: land bank, Toledo, scholarship"></div>'
            '<fieldset class="ctl"><legend>Show</legend>'
            '<label><input type="radio" name="area" value="all" checked> All</label>'
            '<label><input type="radio" name="area" value="OH"> Ohio</label>'
            '<label><input type="radio" name="area" value="US"> National</label></fieldset>'
            '<p class="count" role="status" aria-live="polite" data-count></p></form>')


# Pages of Travis's free grant guide (Grants for Real, served at travisvought.com/grants/).
GRANT_PAGES = [
    ('ready.html', 'Get ready', 'what a funder checks before it reads your proposal: legal entity, IRS status, Ohio charity registration'),
    ('sponsor.html', 'No 501(c)(3)?', 'how fiscal sponsorship lets a block club or new group take grants through an established nonprofit'),
    ('find.html', 'Find grants', 'federal, Ohio, foundation and company money, and how to spot grant scams'),
    ('funding.html', 'Every way to fund the work', 'grants, donations, events, earned income and the rules that come with each'),
    ('write.html', 'Write the application', 'what each section is scored on'),
    ('play.html', 'Practice round', 'run a mock application past a screening desk and review panel'),
]


def grant_block(up, where=None):
    base = GUIDES['grants'][1]
    items = ''.join(f'<li><a href="{base}{p}">{E(t)}</a>: {E(d)}</li>' for p, t, d in GRANT_PAGES)
    # The same words on every page, so the read-aloud clip for this panel is made once and shared.
    lead = 'Most small groups lose grants for reasons that have nothing to do with their work: a lapsed registration, a missing form, a misread rule.'
    return (f'<section class="panel" aria-labelledby="grant-h"><h2 id="grant-h">{icon("coins", up, "ico hico")}Before you apply for a grant</h2>'
            f'<p>{lead} A free grant guide walks through it, Ohio first:</p>'
            f'<ul class="plain">{items}</ul></section>')


ACCOMPLISHMENTS = load('accomplishments.json')['accomplishments']


def accomplishment_cards(items, up='', h=4):
    return '<div class="cards">' + ''.join(
        f'<article class="card proud"><h{h}>{E(a["name"])}</h{h}><p class="meta">{E(a["place"])}{" · " + E(a["year"]) if a.get("year") else ""}</p>'
        f'<p>{E(a["text"])}</p><p class="checked"><a href="{E(a["source"])}">Source</a></p></article>' for a in items) + '</div>'


def story_cta(up, where):
    return (f'<p class="cta"><a class="btn line" href="{mail(f"Family story from {where}", "Who is the story about, roughly when, and how can we reach you? We only share it with your OK.")}">'
            f'{icon("notes", up)}Share your family\'s story</a> <a class="btn line" href="{up}roots.html">{icon("tree", up)}Start tracing your family</a></p>')


def history_block(rows, where, up, city_name=None):
    hist = [r for r in rows if r['need'] in ('culture', 'roots') or 'culture' in r.get('also', []) or 'roots' in r.get('also', [])]
    names = {where.lower()} | ({city_name.lower()} if city_name else set())
    proud = [a for a in ACCOMPLISHMENTS if any(n in a['place'].lower() for n in names)]
    body = ''
    if proud:
        body += f'<h3 class="sub">{icon("landmark", up, "ico")}Proud history from {E(city_name or where)}</h3>' + accomplishment_cards(proud, up)
    if hist:
        body += (f'<h3 class="sub">{icon("landmark", up, "ico")}History sites and archives</h3><ul class="plain">'
                 + ''.join(f'<li><a href="{E(r["url"])}">{E(r["name"])}</a>: {E(r["what"])}</li>' for r in hist) + '</ul>')
    if not body:
        body = f'<p>We have not listed a history site here yet. Churches, lodges, schools and families hold most of the history of {E(where)}. Help us record it.</p>'
    return (f'<section class="block" aria-labelledby="hist-h"><h2 id="hist-h">{icon("tree", up, "ico hico")}History here</h2>'
            f'<p>Who built {E(where)}, what they did, and where to find your own family in the records.</p>{body}{story_cta(up, where)}</section>')


BIZ_PAGES = load('pages.json')['pages']
PAGE_FOR_LISTING = {pg['listing_id']: pg['slug'] for pg in BIZ_PAGES if pg.get('listing_id')}
EVENTS = sorted(load('events.json')['events'], key=lambda x: x['month'])
STORIES = sorted(load('stories.json')['stories'], key=lambda x: x['date'], reverse=True)


def story_cards(items, up='', h=3):
    return '<div class="cards">' + ''.join(
        f'<article class="card story"><h{h}>{E(x["title"])}</h{h}><p class="meta">{E(x["place"])} · {E(x["date"][:7])}</p>'
        f'<p>{E(x["summary"])}</p><p><a href="{E(x["url"])}">Read the full story ({E(x["source_name"])})</a></p></article>' for x in items) + '</div>'


def stories_block(items, where, up):
    if not items:
        return ''
    return (f'<section class="block" aria-labelledby="news-h"><h2 id="news-h">{icon("rocket", up, "ico hico")}Good news from {E(where)}</h2>'
            + story_cards(items[:6], up)
            + f'<p class="cta"><a class="btn line" href="{up}stories.html">{icon("rocket", up)}More stories</a> '
            f'<a class="btn line" href="{mail(f"Good news from {where}", "What happened, who, and a link if there is one:")}">{icon("mail", up)}Send us good news</a></p></section>')


def build_stories():
    cities = sorted({x['city'] for x in STORIES})
    sections = ''
    for key in cities:
        name = 'Statewide' if key == 'statewide' else dict((k, n) for k, n, *_ in CITIES).get(key, key)
        part = [x for x in STORIES if x['city'] == key]
        sections += f'<section aria-labelledby="s-{key}"><h2 id="s-{key}">{E(name)} <span class="count">({len(part)})</span></h2>' + story_cards(part) + '</section>'
    body = (f'<h1>{icon("rocket", "", "ico h1ico")}Stories and good news</h1>'
            '<p class="lede">Black Ohioans and their communities building businesses, buying land, raising up neighborhoods and making history. Each story is summarized here and links to the original.</p>'
            f'<p class="cta"><a class="btn" href="{mail("Good news for Afromaps", "What happened, who, and a link if there is one:")}">{icon("mail")}Send us good news</a></p>'
            + sections)
    page('stories.html', 'Stories and good news from Black Ohio communities | Afromaps',
         'Success stories from Black Ohioans and Black neighborhoods: businesses, land, grants, students, artists and community wins, with links to the original reporting.', body)


def note_block(where, up=''):
    """The analyst notes for one place, each hidden until the reader turns notes on."""
    out = ''
    for n in NOTE_AT.get(where, []):
        src = ''
        if n['sources']:
            src = ('<p class="tnote-src">Sources: ' + ' · '.join(f'<a href="{E(s["url"])}" rel="noopener">{E(s["name"])}</a>'
                                                               for s in n['sources']) + f'. Checked {E(NOTES_FILE["checked"])}.</p>')
        out += (f'<div class="tnote" role="note" id="note-{E(n["id"])}" aria-labelledby="tn-{E(n["id"])}" hidden>'
                f'<p class="tnote-k">{icon("notes", up, "ico")}{E(NOTES_FILE["one"])}</p>'
                f'<p class="tnote-t" id="tn-{E(n["id"])}">{E(n["title"])}</p><p>{E(n["text"])}</p>{src}</div>')
    return out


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
    out += note_block('need:' + n['key'], up)
    if n['key'] == 'fund':
        out += grant_block(up)
    if n['key'] in GUIDE_NOTES:
        out += f'<p class="guide-note">{icon("share", up)}{GUIDE_NOTES[n["key"]]}</p>'
    for label, rows in (('In Ohio', oh), ('National', us)):
        if rows:
            out += (f'<h3 class="sub">{E(label)} <span class="count">({len(rows)})</span></h3>'
                    '<div class="cards">' + ''.join(card(r, up, 4) for r in rows) + '</div>')
    if also:
        out += '<p class="also">Also useful here: ' + ' · '.join(
            f'<a href="{NEED[r["need"]]["group"]}.html#r-{r["id"]}">{E(r["name"])}</a>' for r in also) + '</p>'
    return out + '</section>'


def section_grid(group, up=''):
    items = ''.join(
        f'<li><a href="{up}{group}.html#{n["key"]}">'
        f'{icon(n["icon"], up, "ico gico")}<strong class="t">{E(n["label"])}</strong><span>{E(n["short"])}</span>'
        f'<span class="n">{len(records(n["key"]))} listings</span></a></li>'
        for n in NEEDS if n['group'] == group)
    return f'<ul class="grid {group}">{items}</ul>'


def ohio_map(up='', link=True, cls='ohmap'):
    pts = [(key, name, *albers_usa(lon, lat)) for key, name, lat, lon in CITIES if lat is not None]
    counts = {key: 0 for key, *_ in CITIES}
    for r in RES['OH']:
        for c in cities_for(dict(r, area='OH')):
            if c in counts:
                counts[c] += 1
    # viewBox around Ohio (outline spans about x 686-761, y 209-295 in the 975 x 610 box), with room on the left
    # for labels west of the state line
    vb = '670 204 100 96'
    # Where each label sits beside its dot (dx, dy, anchor), so crowded spots don't overlap: right of the dot unless
    # listed here.
    place = {'cincinnati': (-2.2, 1.2, 'end'), 'dayton': (-2.2, 1.2, 'end'), 'toledo': (-2.2, 1.2, 'end'),
             'akron': (2.2, -1.2, 'start'), 'canton': (2.2, 2.6, 'start'), 'warren': (2.2, -1.0, 'start'),
             'youngstown': (0, 4.6, 'middle'), 'miami-county': (0, -2.4, 'middle'), 'longtown': (-2.2, 1.2, 'end'),
             'lorain': (0, -2.4, 'middle'), 'sandusky': (0, 4.4, 'middle'), 'fairfield-county': (0, 5.2, 'middle'),
             'rendville': (2.2, -1.4, 'start'), 'wilberforce': (0, 4.4, 'middle')}
    dots = []
    for key, name, x, y in pts:
        label_dx, dy, anchor = place.get(key, (2.2, 1.2, 'start'))
        g = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.6"/>'
             f'<text x="{x + label_dx:.1f}" y="{y + dy:.1f}" text-anchor="{anchor}">{E(name)}</text>')
        if link:
            dots.append(f'<a href="{up}city/{key}.html" aria-label="{E(listing_count(name, counts[key]))}">{g}</a>')
        else:
            dots.append(f'<g>{g}</g>')
    shape = f'<path class="state" d="{OHIO_MAP["d"]}"/>' + ''.join(dots) + '</svg>'
    if not link:
        title = 'Map of Ohio with the cities this guide covers: ' + ', '.join(f'{n}' for _, n, *_ in pts)
        return (f'<svg class="{cls}" viewBox="{vb}" role="img" aria-labelledby="ohmap-t">'
                f'<title id="ohmap-t">{E(title)}</title>' + shape)
    # With links the map is a group of links, not a picture (role="img" hides its children, so axe flags links inside
    # it as nested interactive controls). Each dot is one link named for its place; a skip link jumps past the map, and
    # the same places follow as a plain list, the map's text version.
    items = ''.join(f'<li><a href="{up}city/{key}.html">{E(name)}</a> <span class="count">({counts[key]}<span class="sr"> listing{"" if counts[key] == 1 else "s"}</span>)</span></li>'
                    for key, name, *_ in pts)
    return (f'<a class="usm-skip" href="#ohmap-list">Skip the map</a>'
            f'<svg class="{cls}" viewBox="{vb}" role="group" aria-labelledby="ohmap-t">'
            f'<title id="ohmap-t">Map of Ohio: {len(pts)} places with a community page. Each dot opens its page.</title>' + shape
            + f'<details class="ohmap-list" id="ohmap-list"><summary>The places on this map, as a list</summary><ul>{items}</ul></details>')


def listing_count(name, n):
    return f'{name}: {n} listing{"" if n == 1 else "s"}'


# The whole-country map: one hexagon per state, laid out like the country rather than to scale, so small
# states are as easy to tap as big ones. Rows run north to south; odd rows sit half a hexagon to the right.
HEX_ROWS = [
    [('AK', 0), ('ME', 11)],
    [('WI', 6), ('VT', 10), ('NH', 11)],
    [('WA', 1), ('ID', 2), ('MT', 3), ('ND', 4), ('MN', 5), ('IL', 6), ('MI', 7), ('NY', 9), ('MA', 10)],
    [('OR', 1), ('NV', 2), ('WY', 3), ('SD', 4), ('IA', 5), ('IN', 6), ('OH', 7), ('PA', 8), ('NJ', 9), ('CT', 10), ('RI', 11)],
    [('CA', 1), ('UT', 2), ('CO', 3), ('NE', 4), ('MO', 5), ('KY', 6), ('WV', 7), ('VA', 8), ('MD', 9), ('DE', 10)],
    [('AZ', 2), ('NM', 3), ('KS', 4), ('AR', 5), ('TN', 6), ('NC', 7), ('SC', 8), ('DC', 9)],
    [('OK', 4), ('LA', 5), ('MS', 6), ('AL', 7), ('GA', 8)],
    [('HI', 0), ('TX', 4), ('FL', 8)],
]
BLACK_POP = load('map/black-population.json')
# Depth: Afromaps' own listings for every 100,000 Black residents. The bands and their words.
DEPTH = [(5, 'Thin', 'under 5'), (15, 'Growing', '5 to 15'), (40, 'Fair', '15 to 40'), (None, 'Deep', '40 or more')]
NEED_BANDS = [(0, 'None yet'), (2, '1 or 2'), (5, '3 to 5'), (None, '6 or more')]


def own_records(code):
    return [r for r in RES[code] if not r.get('from')]


def depth_band(rate):
    return next(i for i, (top, *_) in enumerate(DEPTH) if top is None or rate < top) + 1


def need_band(n):
    return next(i for i, (top, _) in enumerate(NEED_BANDS) if top is None or n <= top) + 1


def people(n):
    if n >= 1_000_000:
        return f'{n / 1_000_000:.2f}'.rstrip('0').rstrip('.') + ' million'
    return f'{round(n, -3) if n >= 10_000 else round(n, -2):,}'


def coverage():
    """Per state and DC: Afromaps' own listings, Black residents (Census estimates), listings for every
    100,000 Black residents, and how many more it would take to match Ohio's depth."""
    pops = BLACK_POP['states']
    oh_rate = len(own_records('OH')) / pops['OH'] * 100_000
    rows = {}
    for code, st in STATES.items():
        own = own_records(code) if code in RES else []
        rate = len(own) / pops[code] * 100_000
        needs = {}
        for r in own:
            needs[r['need']] = needs.get(r['need'], 0) + 1
        rows[code] = {'name': st['name'], 'href': state_href(code), 'n': len(own), 'pop': pops[code], 'rate': rate,
                      'band': depth_band(rate), 'needs': needs, 'more': max(0, math.ceil(pops[code] * oh_rate / 100_000) - len(own))}
    return rows


def us_map(up='', counts=False, title_id='usm-t'):
    """The hexagon map of every state, colored by how deep the listings go. Each state links to its page;
    assets/usmap.js adds the details card and the What do you need? filter. The table on states.html
    holds the same numbers as text."""
    cov = coverage()
    R, gap, pad = 30, 1.6, 6
    w = math.sqrt(3) * R
    near_states = {p[8] for p in near_points()['points']}
    cells = []
    for row, items in enumerate(HEX_ROWS):
        for code, col in items:
            c = cov[code]
            cx = pad + w / 2 + col * w + (w / 2 if row % 2 else 0)
            cy = pad + R + row * 1.5 * R
            pts = ' '.join(f'{cx + (R - gap) * math.cos(math.radians(a)):.1f},{cy + (R - gap) * math.sin(math.radians(a)):.1f}'
                           for a in (30, 90, 150, 210, 270, 330))
            # The name starts with the text shown on the hex (WCAG 2.5.3, label in name).
            label = (f'{code} {c["n"]} listing{"" if c["n"] == 1 else "s"}: {c["name"]}, for {people(c["pop"])} Black residents, '
                     f'{DEPTH[c["band"] - 1][1].lower()}' if counts else
                     f'{code}: {c["name"]}, {c["n"]} listing{"" if c["n"] == 1 else "s"} for {people(c["pop"])} Black residents, '
                     f'{DEPTH[c["band"] - 1][1].lower()}')
            # One text element with a space, so the shown text reads "AK 20", which starts the link's name.
            text = (f'<text x="{cx:.1f}" y="{cy - 2:.1f}">{code} <tspan class="n" x="{cx:.1f}" y="{cy + 14:.1f}">{c["n"]}</tspan></text>'
                    if counts else f'<text x="{cx:.1f}" y="{cy + 6:.1f}">{code}</text>')
            cells.append(f'<a href="{up}{c["href"]}" data-st="{code}" class="b{c["band"]}" aria-label="{E(label)}">'
                         f'<polygon points="{pts}"/><polygon class="h" points="{pts}"/>{text}</a>')
    vw = pad * 2 + 12.5 * w
    vh = pad * 2 + 2 * R + 7 * 1.5 * R
    legend = ''.join(f'<li><span class="sw b{i + 1}" aria-hidden="true"></span>{E(name)}: {E(words)}</li>'
                     for i, (_, name, words) in enumerate(DEPTH))
    opts = ''.join(f'<option value="{n["key"]}">{E(n["label"])}</option>' for n in NEEDS if n['group'] != 'roots')
    big = sorted((c for c in cov.values() if c['pop'] >= 1_000_000), key=lambda c: c['rate'])[:3]
    oh = cov['OH']
    summary = (f'<p>Ohio, where Afromaps started, has the most: {oh["n"]} listings. The thinnest are the states with the most Black residents: '
               f'{E(big[0]["name"])}, {E(big[1]["name"])} and {E(big[2]["name"])} have about {round(big[0]["rate"])} '
               'for every 100,000. That is where we need more.</p>'
               '<p class="tip">Point at a state, or tap it once, to see its numbers. Tap again to open its page.</p>')
    data = {c: {k: v[k] for k in ('name', 'href', 'n', 'pop', 'band', 'needs', 'more')} | {'rate': round(v['rate'], 1), 'near': c in near_states}
            for c, v in cov.items()}
    blob = json.dumps({'states': data, 'depth': [[n, w_] for _, n, w_ in DEPTH], 'needBands': [[t, n] for t, n in NEED_BANDS],
                       'needs': {n['key']: n['label'] for n in NEEDS}, 'up': up}, separators=(',', ':')).replace('</', '<\\/')
    return (f'<div class="usm" data-usmap>'
            f'<div class="usm-top"><h2 id="{title_id}">Every state, and where we need more</h2>'
            f'<p class="usm-pick"><label for="usm-need">What do you need?</label><select id="usm-need">'
            f'<option value="">Everything</option>{opts}</select></p></div>'
            f'<a class="usm-skip" href="#usm-end">Skip the map</a>'
            f'<svg class="usm-svg{" counts" if counts else ""}" viewBox="0 0 {vw:.0f} {vh:.0f}" role="group" aria-labelledby="{title_id}">'
            '<defs><pattern id="usm-hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            '<rect width="3" height="7" fill="#000" fill-opacity=".32"/></pattern></defs>'
            + ''.join(cells) + '</svg>'
            f'<ul class="usm-key noread" aria-label="Map key: listings for every 100,000 Black residents">{legend}</ul>'
            f'<div class="usm-card" id="usm-card">{summary}</div><p class="sr" id="usm-status" role="status"></p>'
            f'<script type="application/json" id="usm-data">{blob}</script>'
            f'<p class="usm-more" id="usm-end"><a href="{up}states.html#gaps">Every state\'s numbers, as a table</a>'
            f' · <a href="{up}near.html">Groups near you, on a street map</a></p></div>')


def gaps_table():
    """The map's numbers as a table, thinnest first: the text version of the map, and the to-do list."""
    cov = coverage()
    rows = ''.join(
        f'<tr><th scope="row"><a href="{c["href"]}">{E(c["name"])}</a></th><td>{c["n"]}</td><td>{E(people(c["pop"]))}</td>'
        f'<td><span class="sw b{c["band"]}" aria-hidden="true"></span>{c["rate"]:.1f} <span class="sr">({DEPTH[c["band"] - 1][1].lower()})</span></td>'
        f'<td>{c["more"] if c["more"] else "Already there"}</td></tr>'
        for c in sorted(cov.values(), key=lambda c: c['rate']))
    year = BLACK_POP['year']
    return (f'<section class="panel" aria-labelledby="gaps">'
            f'<h2 id="gaps">{icon("pin", "", "ico hico")}Where we need more</h2>'
            f'<p>Every state, thinnest first: how many Afromaps listings it has for every 100,000 Black residents. '
            f'Ohio, where Afromaps started, has {cov["OH"]["rate"]:.0f}. The last column is how many more listings a state would need to be as deep as Ohio.</p>'
            '<div class="tablewrap" tabindex="0" role="region" aria-label="Table: Afromaps listings by state"><table class="gaps"><caption class="sr">Afromaps listings by state, with Black residents and listings for every 100,000</caption>'
            '<thead><tr><th scope="col">State</th><th scope="col">Afromaps listings</th><th scope="col">Black residents</th>'
            '<th scope="col">Listings for every 100,000</th><th scope="col">More to match Ohio</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>'
            f'<p class="checked">Black residents: people who are Black or African American, alone or with another race, from the '
            f'<a href="{E(BLACK_POP["source"])}">Census Bureau\'s {year} state population estimates</a> (read {E(BLACK_POP["read"])}). '
            'Listings count the groups and help Afromaps lists itself, not the ones shared from our other guides.</p></section>')


def structured_data(path, title, description, canonical):
    site_id = SITE['base_url'] + '#website'
    if path == 'index.html':
        data = {'@context': 'https://schema.org', '@type': 'WebSite', '@id': site_id, 'name': SITE['name'],
                'url': SITE['base_url'], 'description': SITE['description'], 'inLanguage': 'en',
                'founder': [dict({'@type': 'Person', 'name': f['name']}, **({'url': f['url']} if f.get('url') else {}), **({'sameAs': [f['contact']]} if f.get('contact') else {})) for f in SITE['founders']]}
    else:
        data = {'@context': 'https://schema.org', '@type': 'WebPage', 'name': title, 'url': canonical,
                'description': description, 'inLanguage': 'en',
                'isPartOf': {'@type': 'WebSite', '@id': site_id, 'name': SITE['name'], 'url': SITE['base_url']}}
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    return f'<script type="application/ld+json">{text}</script>'


ER = 'https://earthrules.org/'
# "Learn and build" (owner direction, December 7, 2026): the free tools and lessons on his other sites that help people
# build a business, money and power, linked from here and never copied. Each item: (title, link, what it gives you, where
# it lives). A link without https:// is an Afromaps page.
LEARN = [
    ('business', 'Start and grow a business', 'briefcase',
     'Ownership builds wealth that stays in the family and the neighborhood. Start in the right order, and keep more of what you make.', [
         ('Start a business, step by step', ER + 'business/index.html', 'Value and pricing, a one-page plan, an LLC or other structure, the state filing, EIN, banking, taxes and insurance, in order.', 'Earth Rules'),
         ('Free business plan builder', ER + 'business/builder.html', 'Answer a few questions and get a checklist with your state filing office, a one-page plan, break-even math and starter agreements. Nothing is saved or sent.', 'Earth Rules'),
         ('Pay for it: loans, grants and investors', ER + 'business/funding.html', 'SBA microloans, community lenders (CDFIs), the truth about business grants, and help made for Black owners.', 'Earth Rules'),
         ('Free Compliance School', 'https://travisvought.com/compliance/', 'Plain-language rules and free, fill-in policies for small businesses and nonprofits in regulated work, from food trucks to child care and money services.', 'Free Compliance School'),
         ('Start a nonprofit in Ohio', 'start-a-nonprofit.html', 'Eight steps, from the state filing to the yearly reports, with every fee and its source.', 'Afromaps'),
         ('Write a grant that wins', GUIDES['grants'][1], 'Find funders, build the budget and write the narrative, Ohio first.', 'Grant writing guide'),
         ('Black-owned business help', 'help.html#business', 'Chambers, lenders and programs for Black owners in Ohio and nationwide.', 'Afromaps'),
     ]),
    ('money', 'Money, credit and paperwork', 'coins',
     'Know how the system makes money off you, and make it work for you instead.', [
         ('How money works', ER + 'money.html', 'Interest, credit scores, debt traps and how banks make their money, in plain words.', 'Earth Rules'),
         ('Credit basics', ER + 'credit.html', 'See your credit report free every week, build your credit and freeze it.', 'Earth Rules'),
         ('File your taxes free', ER + 'taxes.html', 'Who has to file, the free ways to file, and what to have ready.', 'Earth Rules'),
         ('Renting vs buying', ER + 'renting-vs-buying.html', 'The real costs of each, and free help if you want to buy a home.', 'Earth Rules'),
         ('Replace your ID and keep your papers', ER + 'papers.html', 'A lost ID, birth certificate or Social Security card, and a printable checklist of papers to keep.', 'Earth Rules'),
         ('Spot a scam', ER + 'scams.html', 'The four signs of a scam, the common ones, and where to report each.', 'Earth Rules'),
     ]),
    ('skills', 'Work, school and skills', 'tools',
     'The practical lessons nobody sat you down for, and the job programs that pay off.', [
         ('Trace your family history', ER + 'genealogy/african-american.html', 'How to find African American ancestors before and after 1870: the census, Freedmen\'s Bureau records and estate papers, with free lessons from first steps to DNA.', 'Earth Rules'),
         ('Put AI to work for you', ER + 'ai/index.html', 'Free AI apps can read a confusing letter, check a bill, fix a resume or teach you nearly anything. How to ask, what to check, and which one is good at what.', 'Earth Rules'),
         ('Job programs that actually work', ER + 'work.html', 'American Job Centers, paid training, apprenticeships, Job Corps and OhioMeansJobs.', 'Earth Rules'),
         ('Phone calls: what to say', ER + 'phone-calls.html', 'Fill-in-the-blank scripts for appointments, questions and voicemail.', 'Earth Rules'),
         ('Learn the why first', ER + 'learn-why-first.html', 'Why knowing what something is for makes it stick, for you, your kids and your crew.', 'Earth Rules'),
         ('Tardy School', ER + 'tardy-school/index.html', 'The practical lessons school skipped. No deadlines, no judgment.', 'Earth Rules'),
         ('Turning 18: the checklist', ER + 'turning-18.html', 'Register to vote, get an ID, open a bank account, and sort out health insurance and job papers.', 'Earth Rules'),
         ('School, scholarships and HBCUs', 'help.html#school', 'HBCUs, scholarships and help paying for school.', 'Afromaps'),
     ]),
    ('men', 'For men', 'community',
     'A plain section for regular guys: stay strong, show up for your people, and back up your neighbors.', [
         ('For men: training, mutual aid and being a good ally', ER + 'men/index.html', 'Keep your body and friendships in working order, learn the skills, and join or start mutual aid in your town.', 'Earth Rules'),
         ('Training: body, friends and skills', ER + 'men/training.html', 'How much exercise, how to make and keep friends as a man, the skills people count on you for, and help for dads.', 'Earth Rules'),
         ('Mutual aid for men', ER + 'men/mutual-aid.html', 'What you can bring, how to find a group near you, and how to start one.', 'Earth Rules'),
         ("When you're not okay", ER + 'men/struggling.html', 'What to do when it gets heavy, and who to call.', 'Earth Rules'),
     ]),
    ('rights', 'Rights and power', 'legal',
     'Know your rights, know how institutions work, and use your vote and your voice.', [
         ('Your rights, in plain words', ER + 'rights/index.html', 'With police, landlords, bosses, doctors, schools and at the polls, each linked to the law.', 'Earth Rules'),
         ('Stopped, arrested or accused', ER + 'rights/police.html', 'Your rights if police stop you, search you, arrest you or charge you, in the US and in Ohio.', 'Earth Rules'),
         ('Arrested or jailed in Ohio', AOO_RIGHTS, 'What to do, what to say and who to call when you or someone in your family is held.', 'Abuse of Office'),
         ('Institutional Literacy 101', ER + 'institutional-literacy/index.html', 'Nine plain lessons on how institutions really use power, and how to hold them to account.', 'Earth Rules'),
         ('Voting', ER + 'voting.html', 'Register, vote early or by mail, and why a few votes decide local races.', 'Earth Rules'),
         ('Contact your representative', ER + 'contact-representative.html', 'Who speaks for you in Congress, the statehouse and city hall, and how to make your call count.', 'Earth Rules'),
     ]),
    ('health', 'Health and support', 'health',
     'Take care of yourself and the people who count on you.', [
         ('Support groups near you', EARTH_GROUPS + '.html', 'AA, NA, Al-Anon, grief and mental health groups in every state, including Black mental health groups such as BEAM.', 'Earth Rules'),
         ('Counseling with no money', ER + 'free-counseling.html', 'Free and low-cost therapy, from community health centers to sliding-scale clinics.', 'Earth Rules'),
         ('First aid', ER + 'first-aid.html', 'What to do in the first few minutes after someone is hurt or gets sick.', 'Earth Rules'),
         ('Cooking cheap', ER + 'cheap-cooking.html', 'Healthy meals for less, and the food safety rules that keep you well.', 'Earth Rules'),
     ]),
]
GUIDE_NOTES.update({
    'business': (f'Starting or growing a business? <a href="{ER}business/index.html">Start a business, step by step (Earth Rules)</a> goes in order, '
                 f'and its <a href="{ER}business/builder.html">free plan builder</a> makes your checklist, one-page plan and starter agreements. '
                 f'For money, see <a href="{ER}business/funding.html">loans, grants and investors</a>.'),
    'work': (f'Free programs that pay off: <a href="{ER}work.html">Job programs that actually work (Earth Rules)</a>. '
             f'Nervous about the call? Use its <a href="{ER}phone-calls.html">phone scripts</a>.'),
    'own': f'Thinking about buying a home? <a href="{ER}renting-vs-buying.html">Renting vs buying (Earth Rules)</a> compares the real costs and points to free help.',
    'lead': (f'Learn how power really works with <a href="{ER}institutional-literacy/index.html">Institutional Literacy 101 (Earth Rules)</a>, '
             f'then <a href="{ER}contact-representative.html">contact your representatives</a> and <a href="{ER}voting.html">vote</a>.'),
})
# The few that show in the "Learn and build" panel on the home, state, city and help pages.
LEARN_PICKS = ['Start a business, step by step', 'Free business plan builder', 'Free Compliance School', 'How money works', 'Credit basics',
               'For men: training, mutual aid and being a good ally', 'Your rights, in plain words',
               'Job programs that actually work', 'Phone calls: what to say']


def learn_href(url, up=''):
    return url if url.startswith('https://') else up + url


def learn_tile(title, url, what, site, up='', h=3):
    ext = url.startswith('https://')
    return (f'<li><a href="{E(learn_href(url, up))}"{" rel=\"noopener\"" if ext else ""}>'
            f'<strong class="t">{E(title)}</strong><span>{E(what)}</span><span class="n">{E(site)}</span></a></li>')


def learn_panel(up='', where=None):
    """A short band of tools for building a business, money and power, with a link to the full Learn and build page."""
    items = {t: (t, u, w, s) for _, _, _, _, rows in LEARN for t, u, w, s in rows}
    tiles = ''.join(learn_tile(*items[t], up=up) for t in LEARN_PICKS)
    # The same words on every page, so the read-aloud clip for this band is made once and shared.
    lead = ('Free lessons and tools for building a business, money and power: '
            'from a step-by-step business plan to your rights with police.')
    return (f'<section class="learnband" aria-labelledby="learn-h"><h2 id="learn-h">{icon("book", up, "ico hico")}Learn and build</h2>'
            f'<p>{lead}</p><ul class="tools">{tiles}</ul>'
            f'<p><a class="btn" href="{up}learn.html">{icon("arrow", up)}See every tool</a></p></section>')


def person(f):
    """A founder's name, linked only when a link is given."""
    return f'<a href="{E(f["url"])}">{E(f["name"])}</a>' if f.get('url') else E(f['name'])


def contact_line(up=''):
    """Ways to reach the team: each founder's own public contact link first (as their own site gives it), then the email."""
    ways = [f'<a href="{E(f["contact"])}">{E(f["name"])} on {E(f["contact_label"])}</a>'
            for f in SITE['founders'] if f.get('contact')]
    ways.append(f'email <a href="mailto:{E(SITE["email"])}">{E(SITE["email"])}</a>')
    return 'Contact: ' + ', or '.join(ways) + '.'


PLEDGE = ('Money raised through Afromaps stays in the community where it was raised. We point it to local causes and highlight them.')

NAV = [('build.html', 'Build community'), ('help.html', 'Find help'), ('roots.html', 'Roots'), ('learn.html', 'Learn and build'),
       ('near.html', 'Near me'), ('states.html', 'States'), ('ohio.html', 'Ohio by city'), ('world.html', 'World'),
       ('start-a-nonprofit.html', 'Start a nonprofit'), ('events.html', 'Events'), ('give.html', 'Give local'), ('grow.html', 'Make it work'),
       ('saved.html', 'My saved list'), ('about.html', 'About')]
NAV_MAIN = 6  # the first six show in the header; the rest sit under "More"
RELATED = ' · '.join(f'<a href="{url}">{E(name)}</a> ({E(who)})' for name, url, who in GUIDES.values())


# The shared counter (vhg-guide) needs each page path prefixed with the site's
# host so the guides' visits stay apart; a counter of Afromaps' own does not.
GC_CONFIG = ('window.goatcounter={path:function(p){return "/"+location.hostname.replace(/^www\\./,"")+p.replace(/[?#].*$/,"")},'
             'referrer:function(){try{var u=new URL(document.referrer);return u.origin+u.pathname}catch(e){return ""}}};')
SHARED_COUNTER = 'vhg-guide.goatcounter.com' in SITE['counter']


TILES = 'https://tile.openstreetmap.org'


def csp(tiles=False):
    """Content Security Policy for the meta tag: only this site's own files, the
    visit counter's script and its endpoint. Styles may be inline (a few bar widths).
    The Near me page also loads OpenStreetMap's map tiles."""
    origin = re.match(r'https://[^/]+', SITE['counter']).group(0)
    script = ["'self'", 'https://gc.zgo.at']
    if SHARED_COUNTER:
        digest = base64.b64encode(hashlib.sha256(GC_CONFIG.encode('utf-8')).digest()).decode()
        script.append(f"'sha256-{digest}'")
    return ("default-src 'self'; " + f"script-src {' '.join(script)}; " + "style-src 'self' 'unsafe-inline'; "
            f"img-src 'self' data: {origin}{' ' + TILES if tiles else ''}; connect-src 'self' {origin} https://www.wixapis.com; font-src 'self'; object-src 'none'; "
            "base-uri 'self'; form-action 'self'; upgrade-insecure-requests")


CRUMBS = {'states/': ('states.html', 'States'), 'city/': ('ohio.html', 'Ohio by city'), 'c/': ('ohio.html', 'Ohio by city'),
          'world/': ('world.html', 'World')}


# A page two folders down names the page above it too (a state's section page: States > New York > Join).
CRUMB_MID = {}


def breadcrumbs(path, title, canonical):
    """BreadcrumbList for pages one folder down, so search results can show Home > States > Tennessee."""
    for prefix, (href, label) in CRUMBS.items():
        if path.startswith(prefix):
            mid = [(CRUMB_MID[path][1], SITE['base_url'] + CRUMB_MID[path][0])] if path in CRUMB_MID else []
            items = [('Afromaps', SITE['base_url']), (label, SITE['base_url'] + href)] + mid + [(title.split(' | ')[0], canonical)]
            data = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
                {'@type': 'ListItem', 'position': i, 'name': n, 'item': u} for i, (n, u) in enumerate(items, 1)]}
            text = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
            return f'<script type="application/ld+json">{text}</script>'
    return ''


NO_LISTEN = {'flyer.html', '404.html'}  # a print piece and the not-found page get no Listen button


def listen_button(up, notes=False):
    """The Listen button (assets/read.js). Hidden until the script finds a voice: the page's ElevenLabs recording,
    else the browser's own text-to-speech. On a page with analyst notes, their on/off button (assets/site.js) sits
    beside it, hidden until the script runs, since the notes stay hidden without it."""
    out = (f'<button type="button" class="readaloud" hidden>{icon("speaker", up, "ico")}'
           '<span>Listen to this page</span></button>')
    if notes:
        out += (f' <button type="button" class="tnote-toggle" aria-pressed="false" hidden>{icon("notes", up, "ico")}'
                f'<span>{E(NOTES_FILE["label"])}</span><span class="tn-state" aria-hidden="true">Off</span></button>'
                '<span class="sr tn-live" role="status"></span>')
    return out


HEAD_RE = re.compile(r'\s*(<h1[ >].*?</h1>)\s*(<p class="lede">.*?</p>)?\s*(<p class="meta">.*?</p>)?', re.S)


def with_page_head(path, body, up):
    """Puts a page's title, its lede and its meta line in a dark banner with the Listen button, and adds a breadcrumb
    to pages one folder down. Pages that open some other way (home, Ohio by city) get the button after their lede."""
    if path in NO_LISTEN:
        return body
    notes = 'class="tnote"' in body or ('page:' + path) in NOTE_AT
    m = HEAD_RE.match(body)
    if m:
        crumb = ''
        for prefix, (href, label) in CRUMBS.items():
            if path.startswith(prefix):
                mid = f'<li><a href="{up}{CRUMB_MID[path][0]}">{E(CRUMB_MID[path][1])}</a></li>' if path in CRUMB_MID else ''
                crumb = (f'<nav class="crumbs" aria-label="Breadcrumb"><ol><li><a href="{up}index.html">Afromaps</a></li>'
                         f'<li><a href="{up}{href}">{E(label)}</a></li>{mid}<li aria-current="page">{re.sub(r"<[^>]+>", "", m.group(1))}</li></ol></nav>')
        head = (f'<header class="phead">{crumb}{m.group(1)}{m.group(2) or ""}{m.group(3) or ""}'
                f'<p class="listen">{listen_button(up, notes)}</p></header>')
        return head + note_block('page:' + path, up) + body[m.end():]
    lede = re.search(r'<p class="lede">.*?</p>', body, re.S)
    at = lede.end() if lede else body.find('</h1>') + 5
    return body[:at] + f'<p class="listen">{listen_button(up, notes)}</p>' + note_block('page:' + path, up) + body[at:]


def page(path, title, description, body, noindex=False, head='', tiles=False):
    up = '../' * path.count('/')
    canonical = SITE['base_url'] + ('' if path == 'index.html' else path)
    def item(href, label):
        return f'<li><a href="{up}{href}"{" aria-current=\"page\"" if href == path else ""}>{E(label)}</a></li>'
    more_here = any(href == path for href, _ in NAV[NAV_MAIN:])
    nav = (''.join(item(h, l) for h, l in NAV[:NAV_MAIN])
           + f'<li class="more"><details><summary{" class=\"here\"" if more_here else ""}>More{icon("chevron", up, "ico chev")}</summary>'
           f'<ul>{"".join(item(h, l) for h, l in NAV[NAV_MAIN:])}</ul></details></li>')
    body = with_page_head(path, body, up)
    founders = ' and '.join(person(f) for f in SITE['founders'])
    doc = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{E(csp(tiles))}"><meta name="referrer" content="strict-origin-when-cross-origin">
<title>{E(title)}</title>
<meta name="description" content="{E(description)}">
<link rel="canonical" href="{E(canonical)}">{'<meta name="robots" content="noindex">' if noindex else ''}
<meta property="og:type" content="website"><meta property="og:site_name" content="{E(SITE['name'])}"><meta property="og:title" content="{E(title)}"><meta property="og:description" content="{E(description)}"><meta property="og:url" content="{E(canonical)}">
<meta property="og:image" content="{E(SITE['base_url'])}assets/share.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="Afromaps: Build community. Find help. Know your roots. Free and built by the community. Every dollar stays local.">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="{E(SITE['base_url'])}assets/share.png">
<meta name="theme-color" content="#0d0d0d">
{structured_data(path, title, description, canonical)}{breadcrumbs(path, title, canonical)}
<link rel="icon" href="{up}assets/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="{up}assets/site.css?v=20261219e">
{('<script>' + GC_CONFIG + '</script>') if SHARED_COUNTER else ''}<script data-goatcounter="{E(SITE['counter'])}" async src="https://gc.zgo.at/count.js"></script>
<script src="{up}assets/site.js?v=20261219d" defer></script><script src="{up}assets/read.js?v=20261207b" defer></script>{head}</head>
<body><a class="skip" href="#main">Skip to main content</a>
<header class="top"><a class="brand" href="{up}index.html">{icon("map", up, "ico bico")}{E(SITE['name'])}</a><nav aria-label="Main"><ul>{nav}</ul></nav></header>
<main id="main">
{body}
</main>
<footer><p><strong>{E(SITE['name'])}</strong>: {E(SITE['tagline'])} Co-founded by {founders}. <a href="{up}add.html">Add a listing or send a fix</a> · <a href="{up}about.html">About and sources</a></p>
<p>{contact_line(up)}</p>
<p class="related">More free guides: {RELATED}</p>
<p>Every listing comes from the organization's own site or a government page, with the date it was checked. Afromaps is not legal, tax or medical advice and does not decide who qualifies for anything. Organizations can ask to have a listing corrected or removed.</p></footer>
</body></html>
'''
    target = ROOT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(doc, encoding='utf-8')
    WRITTEN.add(path)
    if not noindex:
        PAGES.append(path)


def count_all():
    return sum(len(rows) for rows in RES.values()) + len(WORLD)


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
        f'<li><a href="{E(url)}">{icon(ic)}<span><strong class="t">{E(label)}</strong>'
        + (f'<span class="via">Go to {E(name)}</span>' if name else '') + '</span></a></li>'
        for ic, label, url, name in WHO)
    cities = ''.join(f'<li><a href="city/{key}.html">{E(name)}</a></li>' for key, name, *_ in CITIES)
    comms = ''.join(f'<li><a href="c/{E(c["slug"])}.html">{E(c["name"])}</a></li>' for c in COMMUNITIES)
    np_total = sum(c['amount'] for c in NONPROFIT['cost'])
    states = sorted([('ohio.html', 'Ohio')] + [(state_href(c), STATES[c]['name']) for c in STATE_CODES], key=lambda s: s[1])
    options = '<optgroup label="States">' + ''.join(f'<option value="{h}">{E(n)}</option>' for h, n in states) + '</optgroup>'
    options += '<optgroup label="Ohio cities">' + ''.join(f'<option value="city/{key}.html">{E(name)}</option>' for key, name, *_ in CITIES) + '</optgroup>'
    options += ('<optgroup label="Ohio neighborhoods and towns">'
                + ''.join(f'<option value="c/{E(c["slug"])}.html">{E(c["name"])} ({E(dict((k, n) for k, n, *_ in CITIES).get(c["city"], ""))})</option>' for c in sorted(COMMUNITIES, key=lambda c: c['name']))
                + '</optgroup>')
    near = near_points()
    body = f'''<section class="hero wide" aria-labelledby="hero-h">
<div class="hero-text"><p class="kicker">{icon("sankofa", "", "ico sank")}Free and community-built in every state, starting in Ohio, the Heart of America</p>
<h1 id="hero-h"><span>Build community.</span> <span class="hl">Find help.</span> <span>Know your roots.</span></h1>
<p class="lede">Afromaps is a free, shared map for Black communities. Find the groups, help and history in your neighborhood, ask for help or offer it, and build your community's own page with your neighbors.</p>
<form class="picker" action="states.html" data-picker>
<label for="c">Find your community</label>
<div class="pick-row"><select id="c" name="c"><option value="">Pick a state, city or neighborhood</option>{options}</select>
<button class="btn" type="submit">{icon("arrow")}Go</button></div></form>
<form class="picker zipgo" action="near.html" method="get">
<label for="hz">Or find groups near a ZIP code</label>
<div class="pick-row"><input id="hz" name="zip" type="text" inputmode="numeric" autocomplete="postal-code" maxlength="5" pattern="[0-9]{{5}}" placeholder="43205" required>
<button class="btn" type="submit">{icon("pin")}Find near me</button></div></form>
<p class="stats"><span class="t"><strong>{count_all()}</strong> checked listings</span><span class="t"><strong>{len(CITIES) + len(COMMUNITIES)}</strong> community pages</span><span class="t"><strong>{len(STORIES)}</strong> stories</span><span class="t"><a href="states.html"><strong>{E(states_label())}</strong></a></span></p>
<p class="cta"><a class="btn big" href="build.html">{icon("organize")}Build community</a> <a class="btn big line" href="help.html">{icon("heart")}Find help</a> <a class="btn big line" href="roots.html">{icon("tree")}Roots</a> <a class="btn big line" href="near.html">{icon("pin")}Near me</a></p></div>
</section>
<div class="kente" aria-hidden="true"></div>

<section class="block near-home" aria-labelledby="near-home-h" data-nearlazy>
<h2 id="near-home-h">{icon("pin", "", "ico hico")}Groups near you</h2>
<p>{near_count(near):,} groups and help, {near_pins(near):,} pinned at their street address. Share your location, type a ZIP code or pick a state. The list beside the map shows the closest ones first.</p>
{near_block(near, 3)}
</section>

<p class="pledge">{icon("heart", "", "ico")}<strong>Every dollar stays local.</strong> {E(PLEDGE.split(". ",1)[1])} <a href="give.html">Give local</a> · <a href="about.html#money">How it works</a></p>
<section class="how" aria-labelledby="how-h">
<h2 id="how-h">{icon("community", "", "ico hico")}How Afromaps works</h2>
<ol class="how3">
<li><span class="num">1</span><h3>See what is here</h3><p>Every state, city and neighborhood has a page: the groups, help, history and good news already there, and what is still missing.</p><p><a href="states.html">Browse by state</a> · <a href="ohio.html">Ohio by city</a></p></li>
<li><span class="num">2</span><h3>Ask for help or offer it</h3><p>Mutual aid: a ride, food, a room to meet in, a skill, volunteers. We connect neighbors and groups directly, and never post your details without your OK.</p><p><a href="add.html#need">I need help</a> · <a href="add.html#offer">I can help</a></p></li>
<li><span class="num">3</span><h3>Host your community's page</h3><p>A church, block club, nonprofit, business or group of neighbors can host its community's page for free and grow it into a place to organize. We help build the rest.</p><p><a href="{mail("Host a community page on Afromaps", "Which community, and who you are:")}">Host a page</a></p></li>
</ol>
</section>

<section class="panel" aria-labelledby="who-h">
<h2 id="who-h">I'm…</h2>
<p>Pick what fits. Some choices open another free guide built for you.</p>
<ul class="who">{who}</ul>
</section>

'''
    body += f'''<section aria-labelledby="build-h" class="block">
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

{learn_panel()}

{roots(2, full=False)}

<section aria-labelledby="roots-home-h" class="roots">
<h2 id="roots-home-h">{icon("tree", "", "ico hico")}Roots: history and genealogy</h2>
<p>Know where you come from. Trace your family through the records that matter, visit the places, and remember the Black Ohioans who changed this country.</p>
{accomplishment_cards(ACCOMPLISHMENTS[:3], h=3) if ACCOMPLISHMENTS else ''}
<p class="cta"><a class="btn" href="roots.html">{icon("tree")}Start tracing your family</a> {'<a class="btn line" href="roots.html#proud-h">' + icon("landmark") + 'Proud Ohio firsts</a>' if ACCOMPLISHMENTS else ''}</p>
</section>

{stories_block(STORIES, 'across Ohio', '')}

<section aria-labelledby="cities-h" class="block">
<h2 id="cities-h">{icon("city", "", "ico hico")}Find your community</h2>
<p>Every city and neighborhood here has its own page: what is already there, what is missing, and a place for neighbors, nonprofits, churches, businesses and leaders to back each other up. Each one is open for a local host.</p>
<h3 class="sub">Ohio cities</h3><ul class="chips">{cities}<li><a href="ohio.html#statewide">Statewide</a></li></ul>
<h3 class="sub">Neighborhoods and towns</h3><ul class="chips">{comms}</ul>
<h3 class="sub">Beyond Ohio</h3><p>Afromaps {"has a page for every state and DC" if all_states() else "is adding states one at a time"}. Each state page puts community building first, then help.</p>{state_chips()}
</section>

<section class="panel" aria-labelledby="add-h">
<h2 id="add-h">{icon("mail", "", "ico hico")}Know a group that belongs here?</h2>
<p>Send it to <a href="mailto:{E(SITE['email'])}">{E(SITE['email'])}</a>. Registered 501(c)(3) nonprofits doing community work can also <a href="{E(SITE['featured_request'])}">ask to be highlighted</a>; we check the IRS record and confirm with the group first. Listings are free.</p>
</section>'''
    page('index.html', f"{SITE['name']}: build community, find help", SITE['description'], body, tiles=True,
         head='<script src="assets/nearlazy.js?v=20261219a" defer></script>')


def group_page(group):
    g = next(x for x in GROUPS if x['key'] == group)
    needs = [n for n in NEEDS if n['group'] == group]
    jump = ''.join(f'<li><a href="#{n["key"]}">{icon(n["icon"])}{E(n["label"])}</a></li>' for n in needs)
    others = ' and '.join(f'<a href="{x["key"]}.html">{E(x["label"])}</a>' for x in GROUPS if x['key'] != group)
    total = sum(len(records(n['key'])) for n in needs)
    body = (f'<h1>{icon({"build": "organize", "help": "heart", "roots": "tree"}[group], "", "ico h1ico")}{E(g["label"] if group != "roots" else "Roots: history and genealogy")}</h1>'
            f'<p class="lede">{E(g["intro"])}</p>'
            f'<p class="meta">{total} listings, Ohio first, then national. Also see {others}.'
            + (f' Outside Ohio? <a href="states.html">Pick your state</a>.' if group != 'roots' else '') + '</p>'
            f'<nav class="jump" aria-label="Sections on this page"><ul>{jump}</ul></nav>'
            + (f'<section class="roots" aria-labelledby="proud-h"><h2 id="proud-h">{icon("landmark", "", "ico hico")}Proud Ohio firsts and accomplishments</h2>'
               f'<p>Black Ohioans changed the country: in science, the arts, politics, sports, education and the fight for freedom. Remember them, and tell their stories.</p>'
               + accomplishment_cards(ACCOMPLISHMENTS, h=3) + story_cta('', 'Ohio') + '</section>' if group == 'roots' and ACCOMPLISHMENTS else '')
            + finder('finder-h') + '<div data-list>' + ''.join(need_section(n) for n in needs) + '</div>'
            + (learn_panel() if group != 'roots' else ''))
    if group == 'build':
        title, desc = ('Build community: organize, own land, fund the work | Afromaps',
                       'How Black communities in Ohio and across the U.S. start groups, own land, find money, gather, lead and join: checked listings and first steps.')
    elif group == 'roots':
        title, desc = ('Roots: Black history and genealogy in Ohio | Afromaps',
                       'Trace Black family history in Ohio and nationwide: free archives, library genealogy centers, the federal records that matter most, and the history sites to visit.')
    else:
        title, desc = ('Find help: legal aid, health, housing, business, school | Afromaps',
                       'Checked help for Black communities in Ohio and nationwide: legal aid and record sealing, health care, housing, Black-owned business, HBCUs and scholarships, jobs and cannabis law.')
    page(f'{group}.html', title, desc, body)


def ohio_row(r, key):
    """One Ohio listing as a short line on ohio.html: its name (to its full card on the city page), where it is, and a
    call link. The city page holds the full card (address, directions, website, source, Save and Share), so ohio.html
    stays light on phones while every listing is still on it and searchable."""
    where = address_of(r) or r['place']
    # The phone mark and the word "Call" come from site.css (.rcall::before), which keeps each line short.
    call = f' <a class="rcall" href="tel:{tel(r["phone"])}">{E(r["phone"])}</a>' if r.get('phone') else ''
    return (f'<li class="card row" id="{key}-{E(r["id"])}" data-area="OH"><a href="city/{key}.html#r-{E(r["id"])}">{E(r["name"])}</a>'
            f' <span class="rwhere">{E(where)}</span>{call}</li>')


def build_ohio():
    """Ohio by city. Statewide and "Elsewhere in Ohio" listings have no city page, so they show as full cards here. Each
    city's listings show as short lines linking to their full cards on the city page (December 19, 2026: the page had
    every card for every city twice over and weighed 1.3 MB on phones)."""
    by_city = {}
    for r in RES['OH']:
        rr = dict(r, area='OH')
        for c in cities_for(rr):
            by_city.setdefault(c, []).append(rr)
    groups = [('statewide', 'Statewide', 'Programs and organizations that serve all of Ohio.')] + [
        (key, name, None) for key, name, *_ in CITIES] + [('elsewhere', 'Elsewhere in Ohio', None)]
    jump = ''.join(f'<li><a href="#{k}">{E(n)} <span class="count">({len(by_city.get(k, []))})</span></a></li>'
                   for k, n, _ in groups if by_city.get(k))
    # Under the statewide health listings: Ohio's page on Earth Rules' support group finder.
    support_line = (f'<p class="guide-note">{icon("share")}Support groups in Ohio: <a href="{support_groups_url("OH")}">Earth Rules: support groups in Ohio</a> '
                    'lists AA, NA, Al-Anon, NAMI, grief groups and more.</p>')
    sections = []
    for key, name, note in groups:
        rows = by_city.get(key, [])
        if not rows:
            continue
        full = key in ('statewide', 'elsewhere')
        order = [n['key'] for n in NEEDS]
        rows.sort(key=lambda r: (order.index(r['need']), r['name'].lower()))
        inner = ''
        for nk in order:
            part = [r for r in rows if r['need'] == nk]
            if part:
                n = NEED[nk]
                inner += f'<h3 class="sub">{icon(n["icon"], "", "ico")}{E(n["label"])} <span class="count">({len(part)})</span></h3>'
                if full:
                    inner += ('<div class="cards">' + ''.join(card(r, '', 4).replace(f'id="r-{r["id"]}"', f'id="{key}-{r["id"]}"') for r in part) + '</div>')
                else:
                    inner += '<ul class="cards rows">' + ''.join(ohio_row(r, key) for r in part) + '</ul>'
            if key == 'statewide' and nk == 'health':
                inner += support_line
        if key == 'statewide' and support_line not in inner:
            inner += support_line
        head = (f'<p class="lede">{len(rows)} listings. Tap a name for its address, directions, website and source on the {E(name)} page, '
                'where you can also Save or Share it.</p>'
                f'<p><a class="btn line" href="city/{key}.html">{icon("community")}Open the {E(name)} page</a></p>') if not full else ''
        sections.append(f'<section class="need city" id="{key}" aria-labelledby="h-{key}"><h2 id="h-{key}">{icon("city", "", "ico hico")}{E(name)}</h2>'
                        + (f'<p>{E(note)}</p>' if note else '') + head + inner + '</section>')
    body = (f'<div class="split"><div><h1>{icon("city", "", "ico h1ico")}Ohio by city</h1>'
            f'<p class="lede">Ohio is the Heart of America: shaped like a heart, and sitting right where one would be. Every Ohio listing is here, grouped by the city it serves, with community-building first. Groups that serve several cities show up under each one. '
            'Search finds any of them; each city\'s page has the full details.</p>'
            + near_cta('OH', 'Ohio', '') +
            f'<nav class="jump" aria-label="Cities"><ul>{jump}</ul></nav></div><div class="hero-map small">{ohio_map()}</div></div>'
            + finder('finder-h').replace('<label><input type="radio" name="area" value="US"> National</label>', '')
            + '<div data-list>' + ''.join(sections) + '</div>'
            f'<p>For national organizations, see <a href="build.html">Build community</a> and <a href="help.html">Find help</a>.</p>'
            + more_guides('OH', 'Ohio', 'ohio', ''))
    page('ohio.html', 'Black community resources in Ohio, by city | Afromaps',
         'Community-building and help for Black communities in Columbus, Cleveland, Cincinnati, Dayton, Toledo, Akron, Youngstown, Canton, Springfield, Lorain, Lima, Mansfield, Warren, Hamilton and Wilberforce, Ohio.', body)


COMMUNITIES = load('communities.json')['communities']
TAX = load('cannabis-tax.json')


def tax_block(key, name, up):
    """Ohio's cannabis tax money sent to this city, and what the city has said it does with it (OhioWeed's tracker)."""
    t = TAX['cities'].get(key)
    if not t:
        return ''
    m = t['total_usd'] / 1e6
    amount = f'${m:.1f} million' if m >= 1 else f'${t["total_usd"] / 1e3:,.0f},000'
    sp = t['spending']
    said = (f'<p><strong>What {E(name)} has said about it:</strong> {E(sp["text"])} '
            f'<a href="{E(sp["url"])}" rel="noopener">{E(sp["source"])}, {E(sp["date"])}</a>.</p>') if sp else (
            f'<p>We have not found a public record yet of how {E(name)} is using it. Anyone can ask the city for its records, '
            f'and the OhioWeed page below has a request you can copy.</p>')
    return (f'<section class="block" aria-labelledby="tax-h"><h2 id="tax-h">{icon("leaf", up, "ico hico")}Cannabis tax money in {E(name)}</h2>'
            f'<p>{E(name)} has received <strong>{amount}</strong> from Ohio\'s adult-use cannabis tax, through {E(TAX["through"])}. '
            f'Ohio sends 36% of that tax to the cities, villages and townships that have a dispensary, and the <a href="{E(TAX["law"])}">law</a> lets them spend it on any lawful purpose.</p>'
            + said +
            f'<p>See all {TAX["governments_paid"]} Ohio communities, what each is doing with the money and how to ask: '
            f'<a href="{E(TAX["page"])}">where the cannabis tax money goes (OhioWeed)</a>.</p>'
            f'<p class="checked">Checked {E(TAX["checked"])} · {E(TAX["source"])}</p></section>')
CITY_NAME = {key: name for key, name, *_ in CITIES}


def by_id(i):
    return next((dict(r, area='OH') for r in RES['OH'] if r['id'] == i), None)


def mail(subject, body=''):
    from urllib.parse import quote
    return f'mailto:{SITE["email"]}?subject={quote(subject)}' + (f'&body={quote(body)}' if body else '')


def city_rows(key):
    order = [n['key'] for n in NEEDS]
    rows = [dict(r, area='OH') for r in RES['OH'] if key in cities_for(dict(r, area='OH'))]
    return sorted(rows, key=lambda r: (order.index(r['need']), r['name'].lower()))


def cards_by_need(rows, up):
    out = ''
    for n in NEEDS:
        part = [r for r in rows if r['need'] == n['key']]
        if part:
            out += (f'<section><h3 class="sub">{icon(n["icon"], up, "ico")}{E(n["label"])}</h3><div class="cards">'
                    + ''.join(card(r, up, 4) for r in part) + '</div></section>')
    if len(rows) > 12:
        search = (finder('find-h').replace('<label><input type="radio" name="area" value="US"> National</label>', '')
                  .replace('<label><input type="radio" name="area" value="OH"> Ohio</label>', '')
                  .replace('<fieldset class="ctl"><legend>Show</legend><label><input type="radio" name="area" value="all" checked> All</label></fieldset>',
                           '<input type="hidden" name="area" value="all">')
                  .replace('Try: land bank, Toledo, scholarship', 'Try: food pantry, barber, bakery, church'))
        return search + '<div data-list>' + out + '</div>'
    return out


def community_blocks(name, where, up, host, page_label):
    """The parts every community page shares: host, mutual aid, missing, civic."""
    if host:
        status = (f'<p><strong>Community host:</strong> <a href="{E(host["url"])}">{E(host["name"])}</a> keeps this page current, '
                  f'shares what neighbors need and offer, and helps groups here work together.</p>')
    else:
        status = (f'<p><strong>This page is open and looking for a community host.</strong> A church, block club, nonprofit, business or group of neighbors '
                  f'in {E(name)} can host it for free. The host keeps it current, shares what people need and can offer, and brings groups, neighbors and leaders together. '
                  f'We help build the rest: listings, events, and the steps to organize and fund the work.</p>'
                  f'<p class="cta"><a class="btn" href="{mail(f"Host the {page_label} page on Afromaps")}">{icon("community", up)}Host this page</a></p>')
    civic = [c for c in (by_id(i) for i in ('ohio-house-find', 'ohio-senate-find', 'vote411-ohio')) if c]
    civic_html = ''.join(f'<li><a href="{E(c["url"])}">{E(c["name"])}</a>: {E(c["what"])}</li>' for c in civic)
    top = (f'<section class="roots" aria-labelledby="host-h"><h2 id="host-h">{icon("community", up, "ico hico")}Who keeps this page going</h2>{status}</section>'
           f'<section class="panel" aria-labelledby="aid-h"><h2 id="aid-h">{icon("heart", up, "ico hico")}Ask for help or offer it</h2>'
           f'<p>Mutual aid means neighbors, nonprofits, churches, businesses and leaders covering each other. Tell us what you need or what you can give in {E(where)}: '
           f'a ride, food, a room to meet in, a skill, volunteers, money for a project. We connect people and groups directly and never post your name or contact details without your OK.</p>'
           f'<p class="cta"><a class="btn" href="{up}add.html#need">{icon("mail", up)}I need help</a> '
           f'<a class="btn line" href="{up}add.html#offer">{icon("share", up)}I can help</a></p></section>')
    civic_block = (f'<section class="panel" aria-labelledby="civic-h"><h2 id="civic-h">{icon("council", up, "ico hico")}Who represents {E(where)}</h2>'
                   f'<p>Find your state lawmakers and what is on your ballot, then bring them into the work. Leaders of every party are welcome to connect with the groups here.</p>'
                   f'<ul class="plain">{civic_html}</ul>'
                   f'<p><strong>Communities don\'t follow county lines, and district lines can split them on purpose.</strong> '
                   f'When a map cuts one neighborhood into several districts, its voters get outnumbered in each one. '
                   f'<a href="{up}about.html#lines">Why Afromaps maps communities, not just counties</a>.</p></section>')
    return top, civic_block


def missing_block(rows, where, up, page_label):
    have = {n for r in rows for n in [r['need'], *r.get('also', [])]}
    missing = [n for n in NEEDS if n['key'] not in have and n['key'] != 'cannabis']
    miss = ''.join(f'<li>{icon(n["icon"], up)}{E(n["label"])}</li>' for n in missing)
    return (f'<section class="panel" aria-labelledby="miss-h"><h2 id="miss-h">{icon("search", up, "ico hico")}Still missing in {E(where)}</h2>'
            f'<p>We have not found a group we can verify for these yet. If you run one or know one, send it in. If nobody is doing it, that is a place to start something: '
            f'see <a href="{up}start-a-nonprofit.html">how to start a nonprofit in Ohio</a> and <a href="{up}build.html#organize">how to start and run a group</a>.</p>'
            f'<ul class="plain">{miss or "<li>Every area has at least one listing. Help us add more.</li>"}</ul>'
            f'<p class="cta"><a class="btn line" href="{mail(f"New listing for {page_label}")}">{icon("mail", up)}Suggest a group</a></p></section>')


def local_rows(c):
    pats = [re.compile(r'\b' + re.escape(m) + r'\b', re.I) for m in c['match']]
    ex = [x.lower() for x in c.get('exclude', [])]
    def hit(r):
        text = ' '.join([r['place'], r['what'], r.get('start', '')])
        for x in ex:
            text = re.sub(re.escape(x), '', text, flags=re.I)
        return any(p.search(text) for p in pats)
    return [r for r in city_rows(c['city']) if c['slug'] in r.get('communities', []) or hit(r)]


def miles_apart(a, b):
    """Great-circle miles between two (lat, lon) points."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def nearby_cities(key, most=4, within=40):
    """Other city pages close to this one: first a page that holds this city's listings, or whose listings this page
    holds, through CITY_ALIASES (Lorain and Elyria); then the nearest by city point, within 40 miles."""
    name = CITY_NAME[key].lower()
    out = [k for k, n, *_ in CITIES if k != key and (n.lower() in CITY_ALIASES.get(key, []) or name in CITY_ALIASES.get(k, []))]
    here = next(c for c in CITIES if c[0] == key)
    if here[2] is not None:
        dist = sorted((miles_apart(here[2:], c[2:]), c[0]) for c in CITIES if c[0] != key and c[2] is not None and c[0] not in out)
        out += [k for d, k in dist if d <= within]
    return out[:most]


def nearby_block(key, up):
    near = nearby_cities(key)
    if not near:
        return ''
    links = ''.join(f'<li><a href="{up}city/{k}.html">{E(CITY_NAME[k])} <span class="count">({len(city_rows(k))})</span></a></li>' for k in near)
    return (f'<section class="block" aria-labelledby="nearby-h"><h2 id="nearby-h">{icon("city", up, "ico hico")}Nearby city pages</h2>'
            f'<p>Other Afromaps city pages close to {E(CITY_NAME[key])}, with how many listings each has.</p><ul class="chips">{links}</ul></section>')


CITIES_BY_KEY = {c[0]: c for c in CITIES}


def build_communities():
    up = '../'
    for key, name, *_ in CITIES:
        rows = city_rows(key)
        comms = [c for c in COMMUNITIES if c['city'] == key]
        top, civic = community_blocks(name, name, up, None, name)
        comm_list = ''.join(f'<li><a href="{up}c/{E(c["slug"])}.html">{E(c["name"])}</a></li>' for c in comms)
        comm_block = (f'<section class="block" aria-labelledby="comm-h"><h2 id="comm-h">{icon("pin", up, "ico hico")}Communities in and around {E(name)}</h2>'
                      f'<p>Each one has its own page that neighbors can build on.</p><ul class="chips">{comm_list}</ul>'
                      f'<p>Don\'t see yours? <a href="{mail(f"Add a community page in {name}", "Neighborhood or town name:")}">Ask us to add it</a>.</p></section>') if comms else (
                      f'<section class="block" aria-labelledby="comm-h"><h2 id="comm-h">{icon("pin", up, "ico hico")}Your neighborhood</h2>'
                      f'<p>Want a page for your neighborhood in {E(name)}? <a href="{mail(f"Add a community page in {name}", "Neighborhood name:")}">Ask us to add it</a>.</p></section>')
        body = (f'<h1>{icon("city", up, "ico h1ico")}{E(name)}, Ohio</h1>'
                f'<p class="lede">{E(CITY_LEDE.get(key, f"The groups, help and places in {name}, what is still missing, and how neighbors, nonprofits and leaders can back each other up."))}</p>'
                + (near_cta('OH', name, up, (CITIES_BY_KEY[key][2], CITIES_BY_KEY[key][3])) if CITIES_BY_KEY[key][2] is not None else near_cta('OH', 'Ohio', up))
                + comm_block + history_block(rows, name, up) + stories_block([x for x in STORIES if x['city'] == key], name, up) + top
                + f'<section class="block" aria-labelledby="here-h"><h2 id="here-h">{icon("pin", up, "ico hico")}Already here ({len(rows)})</h2>'
                f'<p>Every listing is checked against its own website or a government page.</p>{cards_by_need(rows, up)}</section>'
                + nearby_block(key, up) + missing_block(rows, name, up, name) + grant_block(up, name) + learn_panel(up, name) + tax_block(key, name, up) + civic)
        page(f'city/{key}.html', f'{name}, Ohio: community groups, help and mutual aid | Afromaps',
             f'Community groups, help and mutual aid in {name}, Ohio: {len(rows)} checked listings, neighborhood pages, and what is still missing.', body)
    for c in COMMUNITIES:
        city = CITY_NAME[c['city']]
        label = f'{c["name"]}, {city}' if c['kind'] == 'neighborhood' else c['name']
        if c['kind'] == 'settlement':
            city = c['name']
        here = local_rows(c)
        allc = city_rows(c['city'])
        top, civic = community_blocks(c['name'], c['name'], up, c.get('host'), label)
        near = ''.join(f'<li><a href="{up}city/{c["city"]}.html#r-{E(r["id"])}">{E(r["name"])}</a> <span class="count">({E(NEED[r["need"]]["label"])})</span></li>' for r in allc if r not in here)
        kind = {'neighborhood': f'a neighborhood in {city}', 'city': f'a city in the {city} area', 'village': f'a village in the {city} area',
                'township': f'a township in the {city} area', 'settlement': 'a historic Black settlement'}[c['kind']]
        body = (f'<h1>{icon("pin", up, "ico h1ico")}{E(c["name"])}</h1>'
                f'<p class="lede">The community page for {E(c["name"])}, {E(kind)}, Ohio. It starts with what is already here and grows as neighbors add to it.</p>'
                + (f'<p class="checked">Why this community has a page: {E(c["why"].rstrip("."))}. <a href="{E(c["why_source"])}">Source</a>.</p>' if c.get('why') and c.get('why_source') else '')
                + history_block(here + allc, c['name'], up, city)
                + stories_block([x for x in STORIES if c['slug'] in x.get('communities', [])] or [x for x in STORIES if x['city'] == c['city']][:3], c['name'] if any(c['slug'] in x.get('communities', []) for x in STORIES) else city, up) + top
                + f'<section class="block" aria-labelledby="here-h"><h2 id="here-h">{icon("pin", up, "ico hico")}Right here in {E(c["name"])}</h2>'
                + (cards_by_need(here, up) if here else f'<p>Nothing listed inside {E(c["name"])} yet. Churches, block clubs, community centers, gardens, pantries: if it is here, <a href="{mail(f"New listing for {label}")}">tell us</a>.</p>')
                + '</section>'
                + f'<section class="block" aria-labelledby="near-h"><h2 id="near-h">{icon("city", up, "ico hico")}Help across {E(city)} ({len(allc) - len(here)})</h2>'
                f'<p>These serve all of {E(city)}, {E(c["name"])} included. Open the <a href="{up}city/{c["city"]}.html">{E(city)} page</a> for details.</p><ul class="plain cols">{near}</ul></section>'
                + missing_block(here + allc, c['name'], up, label) + grant_block(up, c['name']) + learn_panel(up, c['name']) + civic)
        page(f'c/{c["slug"]}.html', f'{label}, Ohio: community page | Afromaps',
             f'Community page for {label}, Ohio: local groups, mutual aid, help across {city}, and how to host this page.', body)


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


def build_world():
    countries = sorted({r['country'] for r in WORLD})
    from collections import Counter
    WIDE = {'Europe': 'All of Europe', 'Caribbean': 'All of the Caribbean', 'Pan-African': 'All of Africa',
            'Latin America and the Caribbean': 'All of Latin America'}
    home = {c: Counter(r['region'] for r in WORLD if r['country'] == c).most_common(1)[0][0] for c in countries}
    ORDER = ['Africa', 'Caribbean', 'Central America', 'South America', 'North America', 'Europe', 'Middle East', 'Asia', 'Oceania']
    regions = ORDER + sorted(set(home.values()) - set(ORDER))
    def chip(c):
        cls = ' class="wide"' if c in WIDE else ''
        return f'<li{cls}><a href="world/{slug(c)}.html">{E(WIDE.get(c, c))}</a></li>'
    links = ''
    for reg in regions:
        cs = sorted((c for c in countries if home[c] == reg), key=lambda c: (c not in WIDE, c))
        if cs:
            links += f'<h3 class="reg">{E(reg)} <span class="meta">{sum(1 for r in WORLD if home[r["country"]] == reg)} listings</span></h3><ul class="chips">' + ''.join(chip(c) for c in cs) + '</ul>'
    intro = ('<h1>Black community resources around the world</h1>'
             '<p class="lede">Find organizations, programs and places to connect. '
             'Each listing names the country it covers and the language of its source.</p>'
             '<p>For U.S. resources, browse <a href="build.html">Build community</a>, '
             '<a href="help.html">Find help</a> or <a href="ohio.html">Ohio by city</a>.</p>'
             f'<nav aria-label="Browse by region"><h2>Browse by region</h2>{links}</nav>'
             f'<p>Know a Black-led group, legal aid service or community network in your country? '
             f'<a href="{mail("New world listing for Afromaps", "Country, organization name and its website:")}">Suggest it</a>. '
             'We list it once we can check it against its own website.</p>')
    search = ('<form class="finder" role="search" data-finder>'
              '<div class="ctl grow"><label for="q">Search resources</label>'
              '<input id="q" type="search" placeholder="Country, organization, topic or language"></div>'
              '<p class="count" role="status" data-count></p></form>')
    groups = []
    for country in countries:
        rows = sorted((r for r in WORLD if r['country'] == country), key=lambda r: r['name'].casefold())
        cards = []
        for r in rows:
            keywords = ' '.join(r[k] for k in ('name', 'country', 'region', 'category', 'description', 'language'))
            cards.append(f'<article class="card" data-text="{E(keywords.lower())}"><h3>{E(r["name"])}</h3>'
                         f'<p class="meta">{E(r["region"])} · {E(r["category"])}</p>'
                         f'<p>{E(r["description"])}</p>'
                         f'<p><a href="{E(r["url"])}">Visit {E(r["name"])}</a></p>'
                         f'<p class="checked">Source language: {E(r["language"])} · Checked {E(r["checked"])}</p></article>')
        grid = '<div class="cards">' + ''.join(cards) + '</div>'
        path = f'world/{slug(country)}.html'
        groups.append(f'<section><h2><a href="{path}">{E(country)}</a></h2>{grid}</section>')
        body = (f'<p><a href="../world.html">All countries</a></p><h1>Black community resources in {E(country)}</h1>'
                f'<section><h2>Organizations and programs</h2>{grid}</section>')
        page(path, f'{country} resources for Black communities | Afromaps',
             f'Browse organizations and programs in {country}, with direct links, descriptions and source languages.', body)
    page('world.html', 'Global directory for Black communities | Afromaps',
         'Find community organizations and practical resources by country, topic or source language.',
         intro + search + '<div data-list>' + ''.join(groups) + '</div>')


GOV = re.compile(r'\b(County|Counties|City of|Department|Dept\.|Auditor|USDA|Land Bank|Library|Schools?|State of Ohio|University|College|Bureau|Commission|Township|'
                 r'Recreation|Parks?|Forest|Hospital|Clinic|Public Health|Physician|Marker|Cemetery|Monument|Mound|Plaza|Elementary|Academy|Wexner|Ohio History Connection|Village of|Plan|Grant Program|Foundation|Senior (?:Bus|Programs|Services|Center|Dining Center)|Administration|City Council|Community Center|Civic)\b')


MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']


SOCIAL = [('website', 'Website'), ('facebook', 'Facebook'), ('instagram', 'Instagram'), ('tiktok', 'TikTok'), ('order', 'Order online'), ('book', 'Book an appointment')]


def build_pages():
    names = {k: n for k, n, *_ in CITIES}
    for pg in BIZ_PAGES:
        city = names.get(pg.get('city', ''), '')
        where = ', '.join(x for x in (pg.get('neighborhood'), city or pg.get('town')) if x)
        links = ''.join(f'<a class="btn{"" if i == 0 else " line"}" href="{E(pg["links"][k])}" rel="noopener">{E(label)}</a> '
                        for i, (k, label) in enumerate((k, l) for k, l in SOCIAL if pg.get('links', {}).get(k)))
        contact = ''
        if pg.get('phone'):
            contact += f'<li><strong>Phone:</strong> <a href="tel:{E(re.sub(r"[^0-9+]", "", pg["phone"]))}">{E(pg["phone"])}</a></li>'
        if pg.get('email'):
            contact += f'<li><strong>Email:</strong> <a href="mailto:{E(pg["email"])}">{E(pg["email"])}</a></li>'
        if pg.get('address'):
            q = E(pg['address']).replace(' ', '+')
            contact += f'<li><strong>Address:</strong> <a href="https://maps.google.com/?q={q}" rel="noopener">{E(pg["address"])}</a></li>'
        hours = ''.join(f'<li>{E(h)}</li>' for h in pg.get('hours', []))
        offers = ''.join(f'<li>{E(o)}</li>' for o in pg.get('offers', []))
        photos = ''.join(f'<img src="../assets/pages/{E(pg["slug"])}/{E(f)}" alt="{E(pg["name"])}" loading="lazy">' for f in pg.get('photos', []))
        body = f'''<article class="bizpage">
<p class="kicker">{E(pg.get("kind", "Black-owned business"))}{(" · " + E(where)) if where else ""}</p>
<h1>{E(pg["name"])}</h1>
{f'<p class="lede">{E(pg["tagline"])}</p>' if pg.get("tagline") else ""}
{f'<p class="actions">{links}</p>' if links else ""}
{f'<div class="photos">{photos}</div>' if photos else ""}
<div class="split">
<section><h2>About</h2>{"".join(f"<p>{E(para)}</p>" for para in pg.get("about", "").split("\n\n") if para.strip())}
{f'<h3>What we offer</h3><ul>{offers}</ul>' if offers else ""}</section>
<aside class="panel"><h2>Visit or contact</h2><ul class="plain">{contact}</ul>
{f'<h3>Hours</h3><ul class="plain">{hours}</ul>' if hours else ""}</aside>
</div>
<p class="meta">Details confirmed with the owner on {E(pg["confirmed"])}. {f'<a href="../city/{pg["city"]}.html">More Black-owned businesses and groups in {E(city)}</a>.' if city else ""}</p>
<p class="meta">This free page is part of <a href="../index.html">Afromaps</a>. Own a Black-owned business, church or community group? <a href="../add.html#page">Get your free page</a>.</p>
</article>'''
        desc = (pg.get('tagline') or pg.get('about', ''))[:150]
        page(f'b/{pg["slug"]}.html', f'{pg["name"]}{(" | " + where) if where else ""} | Afromaps', desc or pg['name'], body)


def build_flyer():
    body = f'''<div class="flyer">
<p class="fly-kick">{icon("sankofa", "", "ico sank")}Free · Built by the community · Ohio first</p>
<h1>Afromaps</h1>
<p class="fly-tag">Build community. Find help. Know your roots.</p>
<div class="fly-grid">
<ul class="fly-list">
<li><strong>Find help</strong> food, housing, health, legal aid, jobs, near you</li>
<li><strong>Shop Black-owned</strong> hundreds of local businesses by city</li>
<li><strong>Know your roots</strong> free genealogy tools and Black history sites</li>
<li><strong>Give local</strong> community causes, events and festivals</li>
<li><strong>Host your neighborhood's page</strong> free for churches, block clubs and groups</li>
</ul>
<div class="fly-qr"><img src="assets/qr-afromaps.svg" alt="QR code for afromaps.org" width="200" height="200"><p><strong>afromaps.org</strong></p></div>
</div>
<p class="fly-pledge"><strong>Every dollar stays local.</strong> {E(PLEDGE.split(". ", 1)[1])}</p>
<p class="fly-foot">Add your business, group, event or cause free at afromaps.org/add.html</p>
</div>
<p class="noprint"><button class="btn" type="button" data-print>{icon("papers", "")}Print this flyer</button> Prints on one letter-size page. Post it at churches, barbershops, libraries, rec centers and events.</p>'''
    page('flyer.html', 'Afromaps flyer to print and share | Afromaps',
         'A one-page printable Afromaps flyer with a QR code, for churches, barbershops, libraries and community events.', body)


def build_events():
    names = {k: n for k, n, *_ in CITIES}
    out, last = '', None
    for e in EVENTS:
        if e['month'] != last:
            if last is not None:
                out += '</div></section>'
            out += f'<section><h2>{MONTHS[e["month"] - 1]}</h2><div class="cards">'
            last = e['month']
        city = names.get(e['city'], '')
        out += (f'<article class="card"><h3><a href="{E(e["url"])}" rel="noopener">{E(e["name"])}</a></h3>'
                f'<p class="meta">{E(e["when"])} · {E(e["where"])}</p><p>{E(e["what"])}</p>'
                f'<p class="checked">{f'<a href="city/{e["city"]}.html">More in {E(city)}</a> · ' if city else ""}<a href="{E(e["source"])}" rel="noopener">source</a></p></article>')
    out += '</div></section>' if EVENTS else ''
    body = f'''<h1>{icon("calendar", "", "ico h1ico")}Events: celebrate together</h1>
<p class="lede">Yearly Black community festivals and celebrations across Ohio. Dates move from year to year, so confirm with the organizer before you go.</p>
{out}
<section class="panel"><h2>Hosting an event?</h2><p>Festivals, markets, block parties, reunions, classes, bingo nights. Tell us and we will list it for free, and help you plan it so the money stays local.</p>
<p><a class="btn" href="add.html#group">{icon("share", "")}Add your event</a> <a class="btn line" href="grow.html">Plan it</a></p></section>'''
    page('events.html', 'Events: Black community festivals and celebrations in Ohio | Afromaps',
         'Yearly Black community events in Ohio: Ohio Black Expo, Juneteenth festivals in Columbus, Cincinnati and Cleveland, arts and cultural festivals and more.', body)


def build_give():
    causes = ('aid', 'gather', 'culture', 'health', 'school', 'roots', 'housing', 'veterans', 'organize', 'lead')
    label = {n['key']: n['label'] for n in NEEDS}
    sections, total = '', 0
    for key, name, *_ in CITIES:
        rows = [r for r in city_rows(key) if r['need'] in causes and not GOV.search(r['name'])]
        if not rows:
            continue
        total += len(rows)
        items = ''.join(f'<li id="g-{key}-{E(r["id"])}"><a href="{E(r["url"])}" rel="noopener">{E(r["name"])}</a> '
                        f'<span class="count">{E(label[r["need"]])}</span></li>' for r in rows)
        sections += (f'<section><h2 id="{key}">{E(name)} <span class="meta">{len(rows)}</span></h2>'
                     f'<ul class="plain cols">{items}</ul>'
                     f'<p class="meta"><a href="city/{key}.html">Everything in {E(name)}</a></p></section>')
    jump = ''.join(f'<li><a href="#{key}">{E(name)}</a></li>' for key, name, *_ in CITIES if f'id="{key}"' in sections)
    body = f'''<h1>{icon("heart", "", "ico h1ico")}Give local</h1>
<p class="lede">{total} community groups across Ohio that feed people, teach, heal, keep history and bring neighbors together. Give to the ones near you, or give your time.</p>
<p class="pledge">{icon("heart", "", "ico")}<strong>Our promise:</strong> {E(PLEDGE)}</p>
<nav aria-label="Jump to a city"><ul class="chips">{jump}</ul></nav>
{sections}
<section class="panel"><h2>Run a local cause?</h2><p>Get it listed and highlighted here for free.</p>
<p><a class="btn" href="add.html#group">{icon("share", "")}Add your cause</a> <a class="btn line" href="grow.html">Plan a fundraiser</a></p></section>
<p class="meta">Each group links to its own website. Check how to give there; we never handle the money.</p>'''
    page('give.html', 'Give local: Black community causes in Ohio, by city | Afromaps',
         f'Find {total} Black community groups across Ohio to give to or volunteer with, city by city. Money stays local.', body)


def build_grow():
    steps = [
        ('Name who you serve', 'Pick one group of people, as specific as you can: parents on the East Side, seniors without a car, barbers who want to own their shop. Everything else follows from them.'),
        ('Name the problem you solve', 'What do they struggle with, in their words? Ask ten of them before you build anything. If nobody describes the problem the way you do, keep listening.'),
        ('Say why you, and why now', 'That is your value proposition: <em>For [who], we [do what] so they can [result], unlike [what they do today].</em> If you cannot say it in one breath, it is not ready.'),
        ('Price it so it lasts', 'Add up what one sale or one event really costs, your time included. A price that cannot cover costs is a donation, and you cannot keep giving it.'),
        ('Find the partner who already has your people', 'A church, a barbershop, a school, a hall. Offer them something they need, like volunteers, a share of what you raise, or a free page here, in return for reaching their crowd.'),
        ('Count, then tell people', 'Track a few numbers: people served, dollars raised, dollars kept local. Share them. Results bring the next partner and the next grant.'),
    ]
    sl = ''.join(f'<li><span class="num">{i}</span><h3>{t}</h3><p>{d}</p></li>' for i, (t, d) in enumerate(steps, 1))
    body = f'''<h1>{icon("rocket", "", "ico h1ico")}Make it work: plan, partner, and keep the money local</h1>
<p class="lede">Good ideas fail when nobody can say who they are for or why it matters. This page walks through the basics, from a clear value proposition to events, partnerships and fundraisers that keep money in the neighborhood.</p>
<p class="pledge">{icon("heart", "", "ico")}<strong>Our promise:</strong> {E(PLEDGE)}</p>
<h2>Your value proposition in six steps</h2>
<ol class="how3 six" role="list">{sl}</ol>
<section class="panel"><h2>Events and activities that raise money and build community</h2>
<ul>
<li><strong>Block parties, cookouts and markets.</strong> Bring in Black-owned vendors from the <a href="build.html#shop">Shop Black-owned</a> list and charge a small table fee that goes to a local cause.</li>
<li><strong>Classes and workshops.</strong> Money, credit, starting a business, family history. Our <a href="roots.html">Roots</a> page has free genealogy tools to build a class around.</li>
<li><strong>Bingo.</strong> In Ohio, bingo is a regulated activity. A group must count as a charitable organization and hold a license from the Ohio Attorney General's Charitable Law Section. Licenses are applied for each year before January 1. Start at the <a href="https://charitable.ohioago.gov/Charitable-Bingo">Attorney General's bingo page</a>, and find halls and sessions near you at <a href="https://ohiobingo.org">Ohio Bingo</a>.</li>
<li><strong>Raise it together.</strong> Partner with a group that already holds the license, the venue or the crowd, and agree in writing who does what and where the money goes.</li>
</ul></section>
<section class="panel"><h2>Get help planning it</h2>
<p>Tell us what you are planning and who you want to reach. We help with the plan, connect you with partners, and highlight your cause here for free.</p>
<p><a class="btn" href="add.html#group">{icon("share", "")}Tell us about your plan</a> <a class="btn line" href="start-a-nonprofit.html">Start a nonprofit</a> <a class="btn line" href="build.html#fund">Find funding</a> <a class="btn line" href="flyer.html">Print a flyer</a></p></section>
<h2>Sources</h2><ol class="sources"><li><a href="https://charitable.ohioago.gov/Charitable-Bingo">Ohio Attorney General: Charitable Bingo</a></li><li><a href="https://codes.ohio.gov/ohio-revised-code/section-2915.08">Ohio Revised Code 2915.08: bingo license applications</a></li></ol>
<p class="meta">This page is general guidance, not legal or tax advice.</p>'''
    page('grow.html', 'Make it work: value propositions, partnerships and events that keep money local | Afromaps',
         'How to name who you serve, write a value proposition, price it to last, find partners, and run events and licensed bingo that keep money in Black communities.', body)


def build_add():
    kinds = [('page', 'Get a free web page for my business or group'), ('business', 'Add a Black-owned business'), ('group', 'Add a group, program or church'),
             ('need', 'I need help'), ('offer', 'I can help'), ('community', 'Host my community\'s page'),
             ('story', 'Share a story or accomplishment'), ('fix', 'Fix or remove a listing')]
    opts = ''.join(f'<option value="{k}">{E(v)}</option>' for k, v in kinds)
    body = f'''<h1>{icon("share", "", "ico h1ico")}Add to Afromaps</h1>
<p class="lede">Afromaps is built by the people who use it. Add a business or group, ask for help, offer help, or fix something we got wrong.</p>
{''.join(f'<span id="{k}"></span>' for k, _ in kinds)}
<form class="addform panel" data-addform data-to="{E(SITE['email'])}">
<div class="ctl"><label for="f-kind">What are you doing?</label><select id="f-kind" name="kind">{opts}</select></div>
<div class="ctl"><label for="f-name">Name of the business, group or person</label><input id="f-name" name="name" required autocomplete="organization"></div>
<div class="ctl"><label for="f-place">City or neighborhood</label><input id="f-place" name="place" required placeholder="Example: Near East Side, Columbus"></div>
<div class="ctl"><label for="f-url">Website or social page (if any)</label><input id="f-url" name="url" type="url" placeholder="https://"></div>
<div class="ctl"><label for="f-details">Details</label><textarea id="f-details" name="details" rows="5" required placeholder="What it is, who it serves, hours, or what you need or can offer"></textarea></div>
<div class="ctl"><label for="f-contact">How we can reach you</label><input id="f-contact" name="contact" required placeholder="Email or phone (we never post it without your OK)"></div>
<p><button class="btn" type="submit">{icon("mail", "")}Send</button></p>
<p class="meta">Sending saves it straight to the Afromaps inbox. If that ever fails, your email app opens with everything filled in instead, or email <a href="mailto:{E(SITE['email'])}">{E(SITE['email'])}</a>.</p>
<p class="form-status" data-form-status role="status" aria-live="polite"></p>
</form>
<section class="panel"><h2>What happens next</h2><ol>
<li>We check businesses and groups against their own website or a public record before they go up.</li>
<li>For help requests and offers, we connect people directly. Your contact details stay private.</li>
<li>Listings are always free, and anything posted can be corrected or removed.</li></ol></section>'''
    page('add.html', 'Add to Afromaps: list a business or group, ask for help, or offer it | Afromaps',
         'Add a Black-owned business or community group, ask for help, offer help, or fix a listing on Afromaps. Free.', body,
         head='<script src="assets/site-forms.js?v=20261209" defer></script>')


def build_about():
    founders = ''.join(
        f'<li><strong>{person(f)}</strong>, {E(f["role"].lower())}' + (f', {E(f["about"])}' if f.get('about') else '') + '</li>'
        for f in SITE['founders'])
    counts = ''.join(f'<li>{icon(n["icon"])}{E(n["label"])}: {len(records(n["key"], "OH"))} Ohio, {len(records(n["key"], "US"))} national</li>' for n in NEEDS)
    guides = ''.join(f'<li><a href="{url}">{E(name)}</a>: {E(who)}</li>' for name, url, who in GUIDES.values())
    body = f'''<h1>{icon("map", "", "ico h1ico")}About Afromaps</h1>
<p class="lede">Afromaps is a free guide for Black communities, built around the tools neighbors use to build community together, with the help people need along the way. It starts in Ohio, the Heart of America, and grows from there.</p>
<h2>Who made it</h2>
<ul class="founders">{founders}</ul>
<p><a class="btn line" href="flyer.html">Print an Afromaps flyer</a> to share in your neighborhood.</p>\n<h2 id="money">Where the money goes</h2>
<p><strong>{E(PLEDGE)}</strong> Listings are always free.</p>
{roots(2)}
<h2 id="lines">Communities, not just counties</h2>
<p>Black communities in Ohio don't stop at county lines or city limits. A neighborhood, the suburb next to it and the church people drive back to on Sunday are one community, even when three different governments draw lines through it. That's why Afromaps has pages for neighborhoods and towns, not only counties.</p>
<p>The lines that decide who represents you can split a community on purpose. Drawing a district line through the middle of a neighborhood, so its voters are outnumbered in two or three districts instead of deciding one, is called cracking. It's one of the ways a gerrymander works.</p>
<ul class="plain">
<li>In 2022 the Ohio Supreme Court struck down Ohio's state legislative maps again and again, and its congressional map twice, as unconstitutional partisan gerrymanders. Ohio still held its 2022 elections on maps the court had ruled unconstitutional. (<a href="https://redistricting.lls.edu/?p=4977">Loyola Law School redistricting case file</a>, <a href="https://www.lwv.org/node/941846">League of Women Voters case summary</a>)</li>
<li>The congressional map adopted on October 31, 2025 runs through 2030. It leans 12 districts Republican and 3 Democratic, and it splits Mansfield into two congressional districts. When an earlier version was introduced, the Ohio Organizing Collaborative said the map targets Black and brown communities. (<a href="https://ballotpedia.org/Redistricting_in_Ohio_after_the_2020_census">Ballotpedia</a>, <a href="https://www.yahoo.com/news/articles/ohio-approves-congressional-map-used-074821094.html">Columbus Dispatch</a>)</li>
<li>On April 29, 2026, the U.S. Supreme Court's decision in Louisiana v. Callais narrowed how Section 2 of the Voting Rights Act can be used to challenge maps that dilute Black voting power. (<a href="https://constitutioncenter.org/blog/the-supreme-courts-callais-decision-sets-new-framework-for-racial-gerrymandering">National Constitution Center</a>)</li>
</ul>
<p>Lines on a map can divide votes. They don't have to divide people. Every community page here is a place for neighbors, nonprofits, churches, businesses and leaders on both sides of those lines to find each other and back each other up.</p>
<h2>How listings are checked</h2>
<ol>
<li>Every listing is read from the organization's own website or a government page, and that page is linked as its source.</li>
<li>Each one says when it was last checked. Phone numbers appear only when the organization publishes them.</li>
<li>Descriptions are written in plain words and leave out anything the source doesn't say. No names of individual staff.</li>
<li>Some state listings come from the team's other free guides, such as Medicaid, job and disability help, veterans' claims and how to clear a cannabis record. Each one names the guide it came from and keeps that guide's source and check date.</li>
<li>On the <a href="near.html">Near me</a> map, a listing sits at its street address when its own website or its IRS nonprofit record gives one and the <a href="https://geocoding.geo.census.gov/geocoder/">U.S. Census Bureau geocoder</a> can place it. A listing with no street address on file gets no pin: the list beside the map shows it by the city it names, using that city's point from <a href="https://www.geonames.org/">GeoNames</a> (CC BY 4.0). A typed ZIP code is placed with the U.S. Census Bureau's <a href="https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html">ZIP code gazetteer</a>, read in your browser from this site's own copy. The map itself comes from <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors.</li>
<li>Organizations can ask for a correction or removal at <a href="mailto:{E(SITE['email'])}">{E(SITE['email'])}</a>, and we make it.</li>
</ol>
<h2 id="contact">Contact</h2>
<p>{contact_line()}</p>
<h2>What's here now</h2>
<ul class="plain">{counts}</ul>
<p>Beyond Ohio: {sum(len(RES[c]) for c in STATE_CODES)} listings in {len(STATE_CODES)} more states and DC, on the <a href="states.html">state pages</a>.</p>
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
<li><a href="/states.html">{icon("map", "/", "ico gico")}<strong>States</strong><span>Listings beyond Ohio, state by state</span></a></li>
<li><a href="/">{icon("map", "/", "ico gico")}<strong>Home</strong><span>Start over</span></a></li>
</ul>'''
    page('404.html', 'Page not found | Afromaps', 'This page is not on Afromaps.', body, noindex=True)
    # 404 is served from any depth, so its own links must be absolute.
    p = ROOT / '404.html'
    t = p.read_text(encoding='utf-8')
    t = t.replace('href="assets/', 'href="/assets/').replace('src="assets/', 'src="/assets/').replace('href="index.html"', 'href="/"')
    for href, _ in NAV:
        t = t.replace(f'href="{href}"', f'href="/{href}"')
    t = t.replace('href="about.html"', 'href="/about.html"').replace('href="add.html"', 'href="/add.html"').replace('"assets/icons.svg', '"/assets/icons.svg')
    p.write_text(t, encoding='utf-8')


def plain_finder(label_id, hint):
    """Search box with no Ohio/National switch, for pages that hold one place."""
    return (f'<form class="finder" role="search" data-finder aria-labelledby="{label_id}">'
            f'<h2 id="{label_id}" class="sr">Search this page</h2>'
            '<div class="ctl grow"><label for="q">Search this page</label>'
            f'<input id="q" type="search" autocomplete="off" placeholder="{E(hint)}"></div>'
            '<input type="hidden" name="area" value="all">'
            '<p class="count" role="status" aria-live="polite" data-count></p></form>')


def near_cta(code, short, up, at=None):
    """The way from a state, Ohio or city page to the Near me map, opened on that state (or centered on that city)."""
    href = f'{up}near.html?st={code}' + (f'&amp;ll={at[0]:.4f},{at[1]:.4f}' if at else '')
    return (f'<p class="near-cta"><a class="btn" href="{href}">{icon("pin", up)}{"See " + E(short) + " on the map" if at else "Closest to me in " + E(short)}</a> '
            f'<a class="btn line" href="{up}saved.html">{icon("heart", up)}My saved list</a> '
            '<span>On the map, type a ZIP code or share your location to see the closest groups first, with call and directions buttons. '
            'Tap Save on any listing to keep it on this phone or computer.</span></p>')


def with_ll(html, r, code):
    """Gives a state page's card the points its distance sort measures from (assets/site.js): its street address when
    data/sources/records.json has one (data-at="street"), else the city it names (data/map/places.json). A listing that
    names no city we can place gets none and is left out when someone picks a distance. Nothing is drawn on a map."""
    pts = placed(r, PLACES.get(f'{code}|{r["place"]}', []))
    if not pts:
        return html
    ll = ';'.join(f'{lat:.4f},{lon:.4f}' for lat, lon, *_ in pts)
    at = ' data-at="street"' if pts[0][3] else ''
    return html.replace(f'id="r-{E(r["id"])}"', f'id="r-{E(r["id"])}" data-ll="{ll}"{at}', 1)


def distance_ctl(short):
    """Closest-first and a distance limit for a state page's search box. The ZIP code is looked up in this site's own
    assets/near/zip/ files and the location stays in the browser; nothing is sent anywhere."""
    miles = ''.join(f'<option value="{m}">{m} miles</option>' for m in (10, 25, 50, 100))
    return ('<fieldset class="ctl dist" data-dist><legend>Closest to you</legend>'
            '<span class="zip-row"><label for="d-zip">ZIP code</label>'
            '<input id="d-zip" type="text" inputmode="numeric" autocomplete="postal-code" maxlength="5" pattern="[0-9]{5}" placeholder="ZIP">'
            '<button class="btn line sm" type="button" data-dist-zip>Go</button>'
            '<button class="btn line sm" type="button" data-dist-loc>Use my location</button></span>'
            f'<label for="d-mi">Within</label><select id="d-mi"><option value="">Any distance</option>{miles}</select>'
            f'<span class="dist-note">Puts the closest listings in {E(short)} first in each section. Your ZIP code and location stay in this browser.</span></fieldset>')


# Heavy state pages (December 19, 2026: New York, Florida, Texas and Georgia weighed over 1 MB on phones). When a state's
# listing cards come to more than STATE_SPLIT_AT bytes, each section with more than SPLIT_MIN listings shows its first
# FULL_FIRST hand-checked listings as full cards and the rest as short lines (name, where, Call), and gets a section page
# of its own (states/<state>/<section>.html) with every listing in it as a full card. The short lines keep their #r-
# anchors, distance points and Call links on the state page, and its search reads states/<state>/find.json for the words
# on the full cards, fetched only once someone searches. Nothing a visitor could find before is lost.
STATE_SPLIT_AT = 300_000
SPLIT_MIN = 10
FULL_FIRST = 6
_SPLIT = {}


def state_parts(code):
    """Each section of a state page, in page order: (need, hand-checked rows, federal-file rows)."""
    rows = [dict(r, area=code) for r in RES[code]]
    out = []
    for g in GROUPS:
        for n in NEEDS:
            if n['group'] != g['key']:
                continue
            part = sorted([r for r in rows if r['need'] == n['key']], key=lambda r: (bool(r.get('reg')), bool(r.get('from')), r['name'].lower()))
            if part:
                out.append((n, [r for r in part if not r.get('reg')], [r for r in part if r.get('reg')]))
    return out


def split_needs(code):
    """The sections of a heavy state page that get short lines and a section page of their own ({} for a light page),
    each mapped to the ids of its listings that show only as short lines on the state page."""
    if code not in _SPLIT:
        parts = state_parts(code)
        heavy = sum(len(card(r, '../', 4)) for _, mine, fed in parts for r in mine + fed) > STATE_SPLIT_AT
        # The first FULL_FIRST listings (hand-checked first) stay full cards; the rest become short lines.
        _SPLIT[code] = {n['key']: {r['id'] for r in (mine + fed)[FULL_FIRST:]}
                        for n, mine, fed in parts if heavy and len(mine) + len(fed) > SPLIT_MIN}
    return _SPLIT[code]


def section_href(code, need):
    """A state section page's path from the site root."""
    return f'states/{STATES[code]["slug"]}/{need}.html'


def listing_page(code, r):
    """Where a state listing's full card is, from the site root: its section page when the state page shows it as a
    short line, else the state page."""
    if r.get('id') in split_needs(code).get(r['need'], ()):
        return f'{section_href(code, r["need"])}#r-{r["id"]}'
    return f'states/{STATES[code]["slug"]}.html#r-{r["id"]}'


def state_row(r, code, need):
    """One state listing as a short line: its name (to its full card on the section page), where it is, and a call link."""
    irs = irs_of(r)
    where = address_of(r) or irs_mailing(r, irs) or r['place']
    call = f' <a class="rcall" href="tel:{tel(r["phone"])}">{E(r["phone"])}</a>' if r.get('phone') else ''
    html = (f'<li class="card row" id="r-{E(r["id"])}"><a href="{STATES[code]["slug"]}/{need}.html#r-{E(r["id"])}">{E(r["name"])}</a>'
            f' <span class="rwhere">{E(where)}</span>{call}</li>')
    return with_ll(html, r, code)


def find_words(r):
    """The words of a listing's full card that its short line leaves out, for the state page's search (find.json)."""
    irs = irs_of(r)
    bits = [r['what'], r.get('who', ''), r.get('start', ''), r['place'], area_name(r['area']), irs_mailing(r, irs)]
    if r.get('reg'):
        bits.append('federal college directory' if r.get('reg') == 'college' else 'IRS exempt organizations file')
    if irs:
        ein = irs['EIN']
        bits += [f'{ein[:2]}-{ein[2:]}', ein, irs.get('NAME', ''), f'NTEE code {irs.get("NTEE_CD", "")}']
    return re.sub(r'\s+', ' ', ' '.join(b for b in bits if b)).lower()


def state_cards(rows, code, up, level=4):
    return '<div class="cards">' + ''.join(with_ll(card(r, up, level), r, code) for r in rows) + '</div>'


def build_state_section(code, n, mine, fed):
    """A heavy state's section page: every listing in the section as a full card, with search and Closest to you."""
    up = '../../'
    st = STATES[code]
    name, short = st['name'], st.get('short', st['name'])
    path = section_href(code, n['key'])
    CRUMB_MID[path] = (f'states/{st["slug"]}.html', name)
    others = ''.join(f'<li><a href="{up}{section_href(code, k)}">{E(NEED[k]["label"])}</a></li>' for k in split_needs(code) if k != n['key'])
    body = (f'<h1>{icon(n["icon"], up, "ico h1ico")}{E(n["label"])} in {E(name)}</h1>'
            f'<p class="lede">All {len(mine) + len(fed):,} listings in {E(n["label"])} for Black communities in {E(name)}, with each one\'s address, '
            'phone, website and the source it was checked against. Tap Save on any listing to keep it on this phone or computer.</p>'
            f'<p class="meta">Part of the <a href="{up}states/{st["slug"]}.html">{E(name)} page</a>, which has every section for {E(short)}.</p>'
            + near_cta(code, short, up)
            + plain_finder('find-h', 'Try: a city, a name, scholarship').replace('<p class="count"', distance_ctl(short) + '<p class="count"', 1)
            + f'<div data-list><section id="{n["key"]}" aria-labelledby="h-{n["key"]}"><h2 class="sr" id="h-{n["key"]}">{E(n["label"])}</h2>'
            + (state_cards(mine, code, up, 3) if mine else '')
            + (f'<p class="fedhead">More from the IRS and federal college files ({len(fed):,})</p>' + state_cards(fed, code, up, 3) if fed else '')
            + '</section></div>'
            + f'<section class="panel" aria-labelledby="more-h"><h2 id="more-h">{icon("map", up, "ico hico")}More in {E(short)}</h2>'
            f'<p><a href="{up}states/{st["slug"]}.html">Every section on the {E(name)} page</a>'
            + (f', or another full list:</p><ul>{others}</ul>' if others else '.</p>') + '</section>'
            + f'<section class="panel" aria-labelledby="add-h"><h2 id="add-h">{icon("mail", up, "ico hico")}Know a group in {E(short)} that belongs here?</h2>'
            f'<p><a href="{up}add.html">Send it to us</a> or email <a href="{mail(f"New listing in {name}", "Group name, website, and what it does:")}">{E(SITE["email"])}</a>. Listings are free.</p></section>')
    page(path, f'{n["label"]} in {name}: Black community groups and help | Afromaps',
         f'{n["label"]} for Black communities in {name}: {len(mine) + len(fed)} checked listings with address, phone, website and source.', body)


def build_state(code):
    up = '../'
    st = STATES[code]
    name, short = st['name'], st.get('short', st['name'])
    rows = [dict(r, area=code) for r in RES[code]]
    own = [r for r in rows if not r.get('from')]
    shared = [r for r in rows if r.get('from')]
    jump, sections = '', ''
    split = split_needs(code)
    parts = state_parts(code)
    words = {}
    for g in GROUPS:
        inner = ''
        for n, mine, fed in (p for p in parts if p[0]['group'] == g['key']):
            jump += f'<li><a href="#{n["key"]}">{icon(n["icon"], up)}{E(n["label"])} <span class="count">({len(mine) + len(fed)})</span></a></li>'
            inner += f'<section id="{n["key"]}" aria-labelledby="h-{n["key"]}"><h3 class="sub" id="h-{n["key"]}">{icon(n["icon"], up, "ico")}{E(n["label"])}</h3>'
            if n['key'] in split:
                lines = split[n['key']]
                full_mine = [r for r in mine if r['id'] not in lines]
                full_fed = [r for r in fed if r['id'] not in lines]
                short_rows = [r for r in mine + fed if r['id'] in lines]
                words.update((r['id'], find_words(r)) for r in short_rows)
                build_state_section(code, n, mine, fed)
                inner += ((state_cards(full_mine, up=up, code=code) if full_mine else '')
                          + ('<p class="fedhead">From the IRS and federal college files</p>' + state_cards(full_fed, code, up) if full_fed else '')
                          + f'<p class="fedhead rowhead">{len(short_rows):,} more: tap a name for its address, website and source</p>'
                          + '<ul class="cards rows">' + ''.join(state_row(r, code, n['key']) for r in short_rows) + '</ul>'
                          + f'<p><a class="btn line" href="{st["slug"]}/{n["key"]}.html">{icon("arrow", up)}See all {len(mine) + len(fed):,} in {E(n["label"])} with full details</a></p>')
            else:
                inner += (('<div class="cards">' + ''.join(with_ll(card(r, up, 4), r, code) for r in mine) + '</div>' if mine else '')
                          + (f'<p class="fedhead">More from the IRS and federal college files ({len(fed):,})</p>'
                             '<div class="cards">' + ''.join(with_ll(card(r, up, 4), r, code) for r in fed) + '</div>' if fed else ''))
            inner += '</section>'
        if inner:
            gl = {'build': 'Build community', 'help': 'Find help', 'roots': 'Roots: history and genealogy'}[g['key']]
            gi = {'build': 'organize', 'help': 'heart', 'roots': 'tree'}[g['key']]
            sections += (f'<section class="need" id="g-{g["key"]}" aria-labelledby="gh-{g["key"]}">'
                         f'<h2 id="gh-{g["key"]}">{icon(gi, up, "ico hico")}{E(gl)} in {E(short)}</h2>{inner}</section>')
    body = (f'<h1>{icon("map", up, "ico h1ico")}{E(name)}</h1>'
            f'<p class="lede">Community building first, then help, for Black communities in {E(name)}: groups to join, land and money for the work, and help for families. '
            'Every listing is checked against its own website or a government page.</p>'
            f'<p class="meta">{len(own)} Afromaps listings' + (f' and {len(shared)} from our other free guides' if shared else '')
            + f'. Afromaps started in Ohio and {"now covers every state" if all_states() else "is adding states one at a time"}. See <a href="{up}states.html">all states</a> or <a href="{up}ohio.html">Ohio by city</a>.</p>'
            + (f'<p class="meta">{REGISTRY[code]["n"]:,} of these are Black community groups and colleges from the '
               f'<a href="{E(REGISTRY[code]["sources"].get("irs_bmf", ""))}" rel="noopener">IRS exempt organizations file</a> and the '
               f'<a href="{E(REGISTRY[code]["sources"].get("ipeds", ""))}" rel="noopener">federal college directory</a>, read {E(REGISTRY[code]["built_on"])}: '
               'each has filed with the IRS since 2022 and has a website that loads or a phone number, or is a chapter of a national '
               'Black organization whose national website points people to chapters. They come after the hand-checked listings in each section and are rebuilt every month.</p>'
               if REGISTRY.get(code, {}).get('n') else '')
            + near_cta(code, short, up)
            + f'<nav class="jump" aria-label="Sections on this page"><ul>{jump}</ul></nav>'
            + plain_finder('find-h', 'Try: land trust, legal aid, scholarship').replace('<p class="count"', distance_ctl(short) + '<p class="count"', 1)
            + (f'<div data-list data-more="{st["slug"]}/find.json">' if words else '<div data-list>') + sections + '</div>'
            + learn_panel(up, name)
            # The same state on the family's other free guides, in the same words on every guide (scripts/family_states.py,
            # December 10, 2026; it replaces the list built from data/state-guides.json).
            + more_guides(code, short, st['slug'], up)
            + f'<section class="panel" aria-labelledby="nat-h"><h2 id="nat-h">{icon("community", up, "ico hico")}National groups</h2>'
            f'<p>National organizations serve {E(short)} too: see <a href="{up}build.html">Build community</a> and <a href="{up}help.html">Find help</a>.</p></section>'
            f'<section class="panel" aria-labelledby="add-h"><h2 id="add-h">{icon("mail", up, "ico hico")}Know a group in {E(short)} that belongs here?</h2>'
            f'<p><a href="{up}add.html">Send it to us</a> or email <a href="{mail(f"New listing in {name}", "Group name, website, and what it does:")}">{E(SITE["email"])}</a>. Listings are free.</p></section>')
    if words:
        out = ROOT / 'states' / st['slug'] / 'find.json'
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(words, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
        WRITTEN.add(out.relative_to(ROOT).as_posix())
    page(f'states/{st["slug"]}.html', f'Black community groups and help in {name} | Afromaps',
         f'Community building and help for Black communities in {name}: {len(rows)} checked listings, from groups to join and land trusts to legal aid, health and school.', body)


def build_states():
    items = (f'<li><a href="ohio.html">{icon("city", "", "ico gico")}<strong class="t">Ohio</strong><span>Our home state, city by city, with neighborhood pages</span>'
             f'<span class="n">{len(RES["OH"])} listings</span></a></li>')
    for c in STATE_CODES:
        own = sum(1 for r in RES[c] if not r.get('from'))
        items += (f'<li><a href="{state_href(c)}">{icon("map", "", "ico gico")}<strong class="t">{E(STATES[c]["name"])}</strong>'
                  f'<span>{own} Afromaps listings, plus help from our other guides</span><span class="n">{len(RES[c])} listings</span></a></li>')
    rest = [s['name'] for k, s in STATES.items() if k not in STATE_CODES and k != 'OH']
    body = (f'<h1>{icon("map", "", "ico h1ico")}Afromaps by state</h1>'
            + (f'<p class="lede">Afromaps started in Ohio, the Heart of America, and is adding states one at a time, community building first. {E(states_label())} so far.</p>' if rest else
               f'<p class="lede">Afromaps started in Ohio, the Heart of America, and now has a page for every state and DC, community building first. States with smaller Black communities have fewer listings for now, and every page grows as people send groups in.</p>')
            + us_map(counts=True) + gaps_table()
            + f'<h2 id="all-h">{icon("map", "", "ico hico")}Every state page</h2><ul class="grid build">{items}</ul>'
            + (f'<section class="panel" aria-labelledby="next-h"><h2 id="next-h">{icon("pin", "", "ico hico")}Coming next</h2>'
               f'<p>Not here yet: {E(", ".join(rest))}. ' if rest else
               f'<section class="panel" aria-labelledby="next-h"><h2 id="next-h">{icon("pin", "", "ico hico")}Help your state grow</h2><p>')
            + f'National groups serve every state: see <a href="build.html">Build community</a> and <a href="help.html">Find help</a>. '
            f'For veterans, disability help and moms in every state, see the {guide_link("vets")}, {guide_link("mob")} and {guide_link("ymt")}.</p>'
            + (f'<p>Want your state next? <a href="{mail("Add my state to Afromaps", "Which state, and groups we should list:")}">Tell us</a>.</p></section>' if rest else
               f'<p>Know a group that belongs on your state\'s page? <a href="add.html">Send it to us</a>. Listings are free.</p></section>'))
    page('states.html', 'Afromaps by state: Black community groups and help | Afromaps',
         f'Community building and help for Black communities, state by state: Ohio first, then {", ".join(STATES[c]["name"] for c in STATE_CODES[:6])} and more.', body,
         head='<script src="assets/usmap.js?v=20261210b" defer></script>')


PLACES = load('map/places.json')['places']
# Street addresses and their map points, with every field the sources gave (scripts/addresses.py, run monthly by
# .github/workflows/addresses.yml). A listing with no record stays at its city's center.
RECORDS_FILE = load('sources/records.json') if (DATA / 'sources' / 'records.json').exists() else {}
RECORDS = RECORDS_FILE.get('records', {})

# Black community groups and colleges from the federal files every state shares (scripts/registry.py, run monthly by
# .github/workflows/registry.yml): the IRS exempt organizations file, 990-N and 990 returns, and the federal college
# directory. They fill the states where hand-checked listings are thinnest. A group that already has a hand-checked
# listing (same EIN, same website or same name) is left out, so nothing shows twice. Each one's street address, map
# point and IRS record go into RECORDS, so address_of, irs_of, placed and the app feed treat them like any other.
REGISTRY = {}


def _norm_name(s):
    return re.sub(r'[^a-z0-9]', '', re.sub(r'\b(inc|incorporated|the|of|and|corp|corporation)\b', '', (s or '').lower()))


def _host(u):
    m = re.match(r'https?://(?:www\.)?([^/?#]+)', (u or '').lower())
    return m.group(1) if m else ''


def load_registry():
    for p in sorted((DATA / 'registry').glob('*.json')) if (DATA / 'registry').exists() else []:
        code = p.stem.upper()
        if code not in STATES or code == 'OH':
            continue
        reg = load(f'registry/{p.name}')
        curated = RES.setdefault(code, [])
        eins = {RECORDS.get(r.get('id'), {}).get('irs_bmf', {}).get('EIN') for r in curated} | {r.get('ein') for r in curated}
        names = {_norm_name(r['name']) for r in curated}
        hosts = {_host(r['url']) for r in curated if r.get('url')} - {'', 'apps.irs.gov', 'nces.ed.gov'}
        kept = []
        for r in reg['listings']:
            if (r.get('ein') and r['ein'] in eins) or _norm_name(r['name']) in names or (r.get('site') and _host(r['site']) in hosts):
                continue
            r = dict(r)
            rec = {k: r.pop(k) for k in ('address', 'point', 'geocode') if k in r}
            if 'bmf' in r:
                rec['irs_bmf'] = r.pop('bmf')
            if rec:
                RECORDS[r['id']] = rec
            kept.append(r)
        curated.extend(kept)
        REGISTRY[code] = {'n': len(kept), 'built_on': reg.get('built_on', ''), 'sources': reg.get('sources', {}),
                          'college_year': reg.get('college_year', '')}


load_registry()


def address_of(r):
    rec = RECORDS.get(r.get('id'), {})
    return rec['address']['line'] if 'point' in rec else ''


# The IRS Business Master File fields each card shows (owner rule: keep every field a source gives, and show the useful
# public ones). records.json leaves out what it withholds on purpose (the in-care-of name, and the street of a small
# group, whose IRS address may be a home), so nothing withheld can reach a card.
IRS_SKIP_WORDS = {'THE', 'OF', 'AND', 'FOR', 'IN', 'AT', 'A', 'AN', 'INC', 'INCORPORATED', 'CORP', 'CORPORATION', 'CO',
                  'LLC', 'NFP', 'LTD'}
PO_BOX = re.compile(r'\b(p\.?\s*o\.?\s*box|post office box|box\s+\d+|pmb\b)', re.I)


def name_words(s):
    s = (s or '').upper().replace('&', ' AND ').replace("'", '').replace('\u2019', '')
    return [w for w in re.sub(r'[^A-Z0-9]+', ' ', s).split() if w not in IRS_SKIP_WORDS]


def irs_of(r):
    """The listing's own IRS record, as scripts/addresses.py matched it (legal or sort name, city and state). A record filed
    under a group exemption whose legal name shares no word with the listing is a different group that files under the
    listing's name (a student honor society chapter at a university, for example), so it is left off the card."""
    b = RECORDS.get(r.get('id'), {}).get('irs_bmf')
    if not b or not re.fullmatch(r'\d{9}', b.get('EIN', '')):
        return None
    if (b.get('AFFILIATION') == '9' or b.get('GROUP', '0000') != '0000') and not set(name_words(b.get('NAME'))) & set(name_words(r['name'])):
        return None
    return b


def irs_mailing(r, b):
    """The IRS mailing address, for a listing whose card has no street address of its own. A small group's street is not
    in records.json at all, so it never shows."""
    street = (b or {}).get('STREET', '')
    if not street or address_of(r) or '_street_left_out' in b:
        return ''
    if not (PO_BOX.search(street) or re.match(r'\d+[A-Z]?\s+\S*[A-Z]', street)):
        return ''
    z = b.get('ZIP', '')
    z = z[:5] if z.endswith('-0000') else z
    return f'{street}, {b.get("CITY", "").title()}, {b.get("STATE", "")} {z}'.strip()


def irs_line(r, b):
    """One small line under the card: EIN, legal name when it differs, 501(c) type, ruling year, deductibility and NTEE
    code, with the IRS file and the date it was read."""
    ein = b['EIN']
    bits = [f'EIN {ein[:2]}-{ein[2:]}']
    own = {' '.join(name_words(r['name'])), ' '.join(name_words(re.sub(r'\([^)]*\)', '', r['name'])))}
    if ' '.join(name_words(b.get('NAME'))) not in own:
        bits.append(f'filed as {b["NAME"]}')
    sub = b.get('SUBSECTION', '')
    if sub.isdigit() and 1 <= int(sub) <= 29:
        bits.append(f'501(c)({int(sub)})')
    if re.fullmatch(r'(19|20)\d\d(0[1-9]|1[0-2])', b.get('RULING', '')):
        bits.append(f'tax-exempt since {b["RULING"][:4]}')
    ded = {'1': 'gifts are tax-deductible', '2': 'gifts are not tax-deductible'}.get(b.get('DEDUCTIBILITY'))
    if ded:
        bits.append(ded)
    if b.get('NTEE_CD'):
        bits.append(f'NTEE code {b["NTEE_CD"]}')
    src = RECORDS_FILE.get('sources', {}).get('irs_bmf', '')
    read = RECORDS_FILE.get('read', '')
    if r.get('reg'):
        src, read = r['source'], r['checked']
    return (f'<p class="checked irs">IRS record: {E(" · ".join(bits))} · '
            f'<a href="{E(src)}" rel="noopener">IRS exempt organizations file</a>{", read " + E(read) if read else ""}</p>')


def placed(r, pts):
    """The listing's map points: its street address when it sits in one city and its address is known, else city centers."""
    rec = RECORDS.get(r.get('id'), {})
    if 'point' in rec and (len(pts) == 1 or (not pts and r.get('reg'))):
        return [(rec['point']['lat'], rec['point']['lon'], pts[0][2] if pts else r['place'], rec['address']['line'])]
    return [(lat, lon, extra, '') for lat, lon, extra in pts]


def near_page(code, r):
    """A state listing's page on the Near me map: its #r- anchor on the state page (near.js puts the state page in
    front), or its section page when the state page shows it as a short line."""
    page = listing_page(code, r)
    return page[page.index('#'):] if page.startswith(f'states/{STATES[code]["slug"]}.html') else page


def near_points():
    """Every listing that names a city. A listing whose street address data/sources/records.json has
    (scripts/addresses.py) gets a pin there (addr filled in). Owner rule: pins go on real street addresses, never city
    centers, so a listing known only by its city carries that city's point (Ohio from CITIES, other states from
    data/map/places.json, scripts/geocode_places.py) with an empty addr: near.js lists it by distance but draws no pin.
    Statewide and national listings get no point. A state listing's page is stored as its #r- anchor; near.js puts the
    state page in front of it (states[st][1]), which keeps the file small for phones."""
    cols = ['lat', 'lon', 'name', 'need', 'place', 'tel', 'url', 'page', 'st', 'addr']
    rows = []
    for r in RES['OH']:
        r = dict(r, area='OH')
        keys = cities_for(r)
        # Only cities with a point place a listing (Elyria has none yet; its groups sit where Lorain's page puts them).
        found = [c for c in (next((c for c in CITIES if c[0] == key), None) for key in keys) if c and c[2] is not None]
        for lat, lon, key, addr in placed(r, [(c[2], c[3], c[0]) for c in found]):
            # A pin at a street address opens the page of the city in that address, when the listing is on that page.
            town = RECORDS.get(r['id'], {}).get('address', {}).get('city', '').lower() if addr else ''
            key = next((k for k in keys if CITY_NAME.get(k, '').lower() == town), key)
            rows.append([round(lat, 5), round(lon, 5), r['name'], r['need'], r['place'], tel(r['phone']) if r.get('phone') else '', r['url'], f'city/{key}.html#r-{r["id"]}', 'OH', addr])
    for code in STATE_CODES:
        for r in RES[code]:
            for lat, lon, _, addr in placed(r, PLACES.get(f'{code}|{r["place"]}', [])):
                rows.append([round(lat, 5), round(lon, 5), r['name'], r['need'], r['place'], tel(r['phone']) if r.get('phone') else '', r['url'], near_page(code, r), code, addr])
    rows.sort(key=lambda x: (x[8], x[2].lower()))
    states = {c: [STATES[c]['name'], f'states/{STATES[c]["slug"]}.html'] for c in STATE_CODES}
    states['OH'] = ['Ohio', 'ohio.html']
    needs = {n['key']: [n['label'], n['group']] for n in NEEDS}
    return {'cols': cols, 'points': rows, 'needs': needs, 'states': states}


NEAR_HEAD = ('<link rel="stylesheet" href="assets/vendor/leaflet.css"><link rel="stylesheet" href="assets/vendor/markercluster.css">'
             '<script src="assets/vendor/leaflet.js" defer></script><script src="assets/vendor/leaflet.markercluster.js" defer></script>'
             '<script src="assets/near.js?v=20261219c" defer></script>')


def near_block(data, h=2):
    """The Near me controls, map and list (assets/near.js fills them). Used on near.html and the home page."""
    opts = ''.join(f'<option value="{c}">{E(v[0])}</option>' for c, v in sorted(data['states'].items(), key=lambda kv: kv[1][0])
                   if any(p[8] == c for p in data['points']))
    groups = ''.join(f'<option value="{g}">{E(label)}</option>' for g, label in (('build', 'Build community'), ('help', 'Find help'), ('roots', 'Roots')))
    return ('<div class="near-controls">'
            f'<p class="ctl"><button class="btn" type="button" id="n-loc">{icon("pin")}Use my location</button></p>'
            '<form class="ctl near-zip" id="n-zipform"><label for="n-zip">or ZIP code</label><span class="zip-row">'
            '<input id="n-zip" type="text" inputmode="numeric" autocomplete="postal-code" maxlength="5" pattern="[0-9]{5}" placeholder="43205">'
            '<button class="btn line" type="submit">Go</button></span></form>'
            f'<p class="ctl"><label for="n-state">State</label><select id="n-state"><option value="">All states</option>{opts}</select></p>'
            f'<p class="ctl"><label for="n-group">Show</label><select id="n-group"><option value="">Everything</option>{groups}</select></p>'
            '<p class="ctl grow"><label for="n-q">Search</label><input id="n-q" type="search" placeholder="Try: land trust, legal aid, NAACP"></p></div>'
            '<p class="note noread" id="n-status" role="status">Loading the map…</p>'
            # on the home page the Listen button reads the page, not the 25 closest listings
            f'<a class="near-skip" href="#n-h">Skip the map to the list of closest listings</a>'
            f'<div class="near-body{" noread" if h > 2 else ""}"><div id="map" role="region" aria-label="Map of listings. The same places are listed as text beside the map."></div>'
            f'<div class="near-list"><h{h} id="n-h">Closest listings</h{h}><ol id="n-list" class="near-items"></ol>'
            '<p id="n-wide" class="note" hidden></p></div></div>'
            '<noscript><p>The map needs JavaScript. Every listing is also on the <a href="states.html">state pages</a> and <a href="ohio.html">Ohio by city</a>.</p></noscript>'
            '<p class="note">Your location and ZIP code stay in your browser: nothing is stored or sent anywhere. A pin sits at a listing\'s street address, from its own website or its IRS nonprofit record. '
            'A listing with no street address on file yet gets no pin: it shows in the list by the city it names, with the distance to that city. Groups that serve all of a state are on that <a href="states.html">state\'s page</a>. '
            'Street points: <a href="https://geocoding.geo.census.gov/geocoder/">U.S. Census Bureau geocoder</a>. City and ZIP points: <a href="https://www.geonames.org/">GeoNames</a> and the <a href="https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html">Census Bureau gazetteer</a>. '
            'Map: © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors.</p>')


def near_count(data):
    return len({(p[2], p[7]) for p in data['points']})


def near_pins(data):
    return len({(p[2], p[7]) for p in data['points'] if p[9]})


def build_near():
    data = near_points()
    out = ROOT / 'assets' / 'near'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'data.json').write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    n = near_count(data)
    body = (f'<h1>{icon("pin", "", "ico h1ico")}Near me</h1>'
            f'<p class="lede">Groups and help close to you: {n:,} listings in the cities they name, {near_pins(data):,} of them pinned at their street address. '
            'Share your location, type a ZIP code or pick a state. The list beside the map shows the closest ones first, with buttons to call, get directions or visit.</p>'
            + near_block(data))
    page('near.html', 'Black community groups and help near you, on a map | Afromaps',
         f'A free map of {n} checked Black community groups and help across the U.S.: share your location or pick a state to see the closest ones.',
         body, head=NEAR_HEAD, tiles=True)


def build_saved():
    """My saved list: the listings someone tapped Save on, kept in their own browser (assets/site.js). Nothing is sent
    anywhere, so the page is built empty and filled in the browser."""
    body = (f'<h1>{icon("heart", "", "ico h1ico")}My saved list</h1>'
            '<p class="lede">The listings you saved, on this phone or computer. Tap Save on any listing on a state, city or Ohio page to add it here.</p>'
            '<p class="meta">Your list stays in this browser: nothing is stored on our side or sent anywhere. Clearing your browser data clears it.</p>'
            '<div class="saved" data-saved><p class="note" data-saved-empty>Nothing saved yet. Find a listing on a '
            '<a href="states.html">state page</a>, <a href="ohio.html">Ohio by city</a> or the <a href="near.html">Near me map</a>, then tap Save.</p>'
            '<ol class="saved-list" data-saved-list></ol>'
            f'<p class="cta" data-saved-tools hidden><button type="button" class="btn line" data-print>{icon("papers")}Print my list</button> '
            f'<button type="button" class="btn line" data-saved-share>{icon("share")}Share my list</button> '
            '<span class="sr" role="status" data-saved-say></span></p></div>'
            '<noscript><p>Saving listings needs JavaScript.</p></noscript>')
    page('saved.html', 'My saved list | Afromaps', 'The Afromaps listings you saved in this browser.', body, noindex=True)


def build_sitemap():
    urls = ''.join(f'<url><loc>{SITE["base_url"]}{"" if p == "index.html" else p}</loc></url>' for p in PAGES)
    (ROOT / 'sitemap.xml').write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', encoding='utf-8')
    (ROOT / f"{SITE['indexnow_key']}.txt").write_text(SITE['indexnow_key'], encoding='utf-8')  # IndexNow proves the site is ours
    (ROOT / 'robots.txt').write_text(f'User-agent: *\nAllow: /\nSitemap: {SITE["base_url"]}sitemap.xml\n', encoding='utf-8')


GENERATED_DIRS = ('b', 'c', 'city', 'states', 'world')


def remove_stale():
    """Delete pages in the generated folders that this build no longer makes,
    such as a country or business taken out of the data, so they stop being served."""
    for d in GENERATED_DIRS:
        # states/ also holds heavy states' section pages and search words, one folder down
        found = list((ROOT / d).glob('*.html')) + (list((ROOT / d).glob('*/*.html')) + list((ROOT / d).glob('*/find.json')) if d == 'states' else [])
        for f in sorted(found):
            rel = f.relative_to(ROOT).as_posix()
            if rel not in WRITTEN:
                f.unlink()
                print(f'Removed stale page {rel}')
        for sub in sorted(x for x in (ROOT / d).iterdir() if x.is_dir()) if d == 'states' else []:
            if not any(sub.iterdir()):
                sub.rmdir()


def build_learn():
    jump = ''.join(f'<li><a href="#{k}">{icon(ic)}{E(h)}</a></li>' for k, h, ic, _, _ in LEARN) + f'<li><a href="#guides">{icon("share")}Our other free guides</a></li>'
    secs = ''.join(
        f'<section class="lgroup" id="{k}" aria-labelledby="{k}-h"><h2 id="{k}-h">{icon(ic, "", "ico hico")}{E(h)}</h2><p>{E(intro)}</p>'
        f'<ul class="tools">{"".join(learn_tile(*row) for row in rows)}</ul></section>'
        for k, h, ic, intro, rows in LEARN)
    guides = ''.join(learn_tile(name, url, who[0].upper() + who[1:] + '.', url.split('/')[2].replace('www.', '')) for name, url, who in GUIDES.values())
    body = (f'<h1>{icon("book", "", "ico h1ico")}Learn and build</h1>'
            '<p class="lede">Free lessons and tools for building a business, money and power, for you, your family and your community. '
            'Most live on Earth Rules, our free guide to everyday adult know-how; every one is free to use.</p>'
            f'<nav class="jump" aria-label="Sections on this page"><ul>{jump}</ul></nav>' + secs
            + f'<section class="lgroup" id="guides" aria-labelledby="guides-h"><h2 id="guides-h">{icon("share", "", "ico hico")}Our other free guides</h2>'
            '<p>Each one is made for the people it names, and they link to each other.</p>'
            f'<ul class="tools">{guides}</ul></section>'
            f'<section class="panel" aria-labelledby="tip-h"><h2 id="tip-h">{icon("mail", "", "ico hico")}Know a free tool that belongs here?</h2>'
            f'<p><a href="{mail("A free tool for Learn and build", "The tool, its link, and who it helps:")}">Send it to us</a>. We list free tools only.</p></section>')
    page('learn.html', 'Learn and build: free tools for business, money and power | Afromaps',
         'Free lessons and tools for Black communities: start a business with a free plan builder, money and credit, job programs, a guide for men, your rights, and support groups.', body)


def main():
    build_home()
    group_page('build')
    group_page('help')
    group_page('roots')
    if STORIES:
        build_stories()
    build_ohio()
    build_states()
    for code in STATE_CODES:
        build_state(code)
    build_world()
    build_communities()
    build_nonprofit()
    build_learn()
    build_pages()
    build_flyer()
    build_events()
    build_give()
    build_grow()
    build_add()
    build_about()
    build_404()
    build_near()
    build_saved()
    build_sitemap()
    remove_stale()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import app_feed  # the phone app's offline download (app/v1/), always in step with the pages
    app_feed.write(sys.modules[__name__])
    import sitemap_lastmod  # last: each page's lastmod is the day its file last changed (page-dates.json)
    sitemap_lastmod.stamp(ROOT)
    print(f'Built {len(PAGES) + 1} pages from {count_all()} listings.')


if __name__ == '__main__':
    main()
