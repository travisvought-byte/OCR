"""Find the street address of each listing on the Near me map, place it, and keep everything the sources give.

Writes data/sources/records.json, keyed by listing id. scripts/build.py puts a listing's map pin at its street
address when the record has a point, and shows the address on the listing; everything else stays at the center of
the city the listing names. Keep every field the source gives; pages choose what to show.

It runs in GitHub Actions (.github/workflows/addresses.yml), because it reads irs.gov, the Census geocoder and the
listings' own websites:  python3 scripts/addresses.py

Where an address comes from, best first:
0. The address the listing's own official source prints, kept on the listing as given_address.
1. The listing's own website (its `url`): a schema.org PostalAddress in the page's JSON-LD, or else the one street
   address the page prints in the listing's state. Pages shared by several listings, PDFs and social media are skipped.
2. The IRS Exempt Organizations Business Master File (https://www.irs.gov/pub/irs-soi/eo_<st>.csv), matched only
   when the legal or sort name, city and state all match one organization exactly. PO boxes are not used, and neither
   is the street of a small group (income and assets both under $50,000), which is often someone's home: its record
   keeps everything but the street. The in-care-of name (ICO) is a person's name and is never kept.
3. Each address is placed with the U.S. Census Bureau batch geocoder (geographies, current benchmark). A point is used
   only when the Census finds a match within 25 miles of the listing's city point. No guessing: a listing with no
   confident address keeps its city point.
"""
import csv
import html
import io
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as B  # noqa: E402  (its data loading only; building runs under __main__)

OUT = B.DATA / 'sources' / 'records.json'
TODAY = date.today().isoformat()
UA = 'Mozilla/5.0 (compatible; AfromapsBot/1.0; +https://afromaps.org/about.html)'
BMF_URL = 'https://www.irs.gov/pub/irs-soi/eo_{}.csv'
CENSUS_URL = 'https://geocoding.geo.census.gov/geocoder/geographies/addressbatch'
NAME_OF = {c: s['name'] for c, s in B.STATES.items()}
NAME_OF['OH'] = 'Ohio'
SOCIAL = ('facebook.com', 'instagram.com', 'linkedin.com', 'twitter.com', 'x.com', 'tiktok.com', 'youtube.com', 'linktr.ee')
# PO boxes, and mail drops that pass for a street address (PMB, or a "unit" or "#" with four or more digits)
POBOX = re.compile(r'\b(p\.?\s*o\.?\s*box|post office box|pob\b|box\s+\d+|pmb\b)|(\bunit|#)\s*#?\s*\d{4,}\b', re.I)
SUFFIX = (r'(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Way|Court|Ct|Place|Pl|Parkway|Pkwy|Highway|Hwy|'
          r'Pike|Circle|Cir|Terrace|Ter|Trail|Trl|Square|Sq|Plaza|Row|Alley|Expressway|Expy|Freeway|Fwy|Broadway)')
DIR = r'(?:N|S|E|W|NE|NW|SE|SW|North|South|East|West|Northeast|Northwest|Southeast|Southwest)'


def miles(a, b):
    t = math.pi / 180
    x = (math.sin((b[0] - a[0]) * t / 2) ** 2 + math.cos(a[0] * t) * math.cos(b[0] * t) * math.sin((b[1] - a[1]) * t / 2) ** 2)
    return 3958.8 * 2 * math.asin(math.sqrt(x))


def norm(s):
    s = (s or '').upper().replace('&', ' AND ').replace("'", '').replace('’', '')
    words = re.sub(r'[^A-Z0-9]+', ' ', s).split()
    return ' '.join(w for w in words if w not in ('INC', 'INCORPORATED', 'THE', 'CORP', 'CORPORATION', 'CO', 'LLC', 'NFP', 'LTD'))


def norm_city(s):
    s = norm(s)
    return re.sub(r'\bSAINT\b', 'ST', re.sub(r'\bFORT\b', 'FT', s))


def candidates():
    """Listings that get a map pin today, with the one city point each sits at (multi-city groups are left alone)."""
    out = {}
    for r in B.RES['OH']:
        if 'id' not in r or r.get('from'):
            continue
        keys = [k for k in B.cities_for(dict(r, area='OH')) if k not in ('statewide', 'elsewhere')]
        pts = [c for c in B.CITIES if c[0] in keys and c[2] is not None]  # a city page with no point (Elyria) places nothing
        if len(pts) == 1:
            city = r['place'].split(',')[0].replace('Downtown ', '').strip()
            out[r['id']] = dict(r=r, st='OH', cities={norm_city(city), norm_city(pts[0][1])}, point=(pts[0][2], pts[0][3]))
    for code in B.STATE_CODES:
        for r in B.RES[code]:
            if 'id' not in r or r.get('from') or r.get('reg'):  # registry rows bring their own (scripts/registry.py)
                continue
            pts = B.PLACES.get(f'{code}|{r["place"]}', [])
            if len(pts) == 1:
                lat, lon, city = pts[0]
                out[r['id']] = dict(r=r, st=code, cities={norm_city(city), norm_city(r['place'].split(',')[0])}, point=(lat, lon))
    return out


def fetch(url, limit=3_000_000, timeout=20):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml', 'Accept-Encoding': 'identity'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if 'html' not in (resp.headers.get('Content-Type') or 'text/html'):
            return None
        return resp.read(limit).decode(resp.headers.get_content_charset() or 'utf-8', 'replace')


def walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def state_ok(region, st):
    return not region or norm(region) in (st, norm(NAME_OF[st]))


def from_jsonld(page, st):
    found = []
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.S | re.I):
        try:
            data = json.loads(html.unescape(block.strip()), strict=False)
        except ValueError:
            continue
        for node in walk(data):
            a = node.get('address')
            if not isinstance(a, dict):
                continue
            street = ' '.join(str(a.get('streetAddress') or '').split())
            if street and not POBOX.search(street) and state_ok(str(a.get('addressRegion') or ''), st):
                found.append({'street': street, 'city': str(a.get('addressLocality') or '').strip(),
                              'state': st, 'zip': str(a.get('postalCode') or '').strip()[:10], 'how': 'schema.org address on the page', 'node': node})
    return found


def from_text(page, st):
    text = re.sub(r'(?is)<(script|style|noscript)[^>]*>.*?</\1>', ' ', page)
    text = re.sub(r'(?i)<br\s*/?>|</(p|div|li|span|td|address)>', ', ', text)
    text = html.unescape(re.sub(r'<[^>]+>', ' ', text))
    text = re.sub(r'\s+', ' ', text)
    states = f'(?:{st}|{re.escape(NAME_OF[st])})'
    pat = re.compile(rf'\b(\d{{1,6}}[A-Z]?(?:\s+{DIR}\.?)?(?:\s+[A-Z0-9][\w.\'-]*){{1,5}}?\s+{SUFFIX}\.?(?:\s+{DIR}\.?)?'
                     rf'(?:\s*,?\s*(?:Suite|Ste|Unit|Floor|Fl|Room|Rm|Building|Bldg|#)\.?\s*[\w-]+)?)\s*,?\s*'
                     rf'([A-Z][A-Za-z.\' -]{{1,30}}?)\s*,\s*{states}\.?,?\s+(\d{{5}})(?:-\d{{4}})?\b')
    return [{'street': ' '.join(m.group(1).split()), 'city': m.group(2).strip(), 'state': st, 'zip': m.group(3),
             'how': 'street address printed on the page'} for m in pat.finditer(text) if not POBOX.search(m.group(1))]


def key(a):
    return (re.sub(r'[^a-z0-9]', '', a['street'].lower())[:24], a['zip'][:5])


def site_address(c):
    """The listing's own page: one address, in its city when the page names several."""
    url = c['r']['url'].split('#')[0]
    host = urllib.parse.urlsplit(url).netloc.lower()
    if url.lower().endswith('.pdf') or any(host == s or host.endswith('.' + s) for s in SOCIAL):
        return None, 'skipped (PDF or social media)'
    try:
        page = fetch(url)
    except Exception as e:  # a page that will not load is not a review: note it and move on
        return None, f'not read ({type(e).__name__})'
    if not page:
        return None, 'not an HTML page'
    for finder in (from_jsonld, from_text):
        found = finder(page, c['st'])
        in_city = [a for a in found if norm_city(a['city']) in c['cities']]
        for pool in (in_city, found if not c['shared_host'] else []):
            distinct = {key(a): a for a in pool}
            if len(distinct) == 1:
                a = next(iter(distinct.values()))
                return dict(a, url=url, read=TODAY), 'found'
            if len(distinct) > 1:
                break
    return None, 'no single address on the page'


def load_bmf(states):
    rows = {}
    for st in sorted(states):
        url = BMF_URL.format(st.lower())
        for attempt in range(3):
            try:
                raw = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=120).read()
                break
            except Exception as e:
                print(f'  IRS file for {st}: {type(e).__name__}, retrying', flush=True)
                time.sleep(5)
        else:
            continue
        for row in csv.DictReader(io.StringIO(raw.decode('latin-1'))):
            row = {k: (v or '').strip() for k, v in row.items() if k}
            row['_file'] = url
            for nm in {norm(row.get('NAME')), norm(row.get('SORT_NAME'))} - {''}:
                rows.setdefault((nm, norm_city(row.get('CITY')), st), {})[row['EIN']] = row
        print(f'  IRS file for {st}: read', flush=True)
    return rows


def bmf_match(c, bmf):
    names = {norm(c['r']['name']), norm(re.sub(r'\([^)]*\)', '', c['r']['name']))} - {''}
    hits = {}
    for nm in names:
        for city in c['cities']:
            hits.update(bmf.get((nm, city, c['st']), {}))
    return next(iter(hits.values())) if len(hits) == 1 else None


def amount(row, k):
    try:
        return int(row.get(k) or 0)
    except ValueError:
        return 0


def geocode(rows):
    """rows: [(tag, street, city, state, zip)] -> {tag: result}. Census batches of up to 10,000."""
    out = {}
    for i in range(0, len(rows), 9000):
        buf = io.StringIO()
        csv.writer(buf).writerows(rows[i:i + 9000])
        boundary = uuid.uuid4().hex
        body = io.BytesIO()
        for name, val in (('benchmark', 'Public_AR_Current'), ('vintage', 'Current_Current')):
            body.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{val}\r\n'.encode())
        body.write(f'--{boundary}\r\nContent-Disposition: form-data; name="addressFile"; filename="a.csv"\r\nContent-Type: text/csv\r\n\r\n'.encode())
        body.write(buf.getvalue().encode('utf-8') + f'\r\n--{boundary}--\r\n'.encode())
        req = urllib.request.Request(CENSUS_URL, data=body.getvalue(), method='POST',
                                     headers={'Content-Type': f'multipart/form-data; boundary={boundary}', 'User-Agent': UA})
        text = urllib.request.urlopen(req, timeout=900).read().decode('utf-8', 'replace')
        for f in csv.reader(io.StringIO(text)):
            if not f:
                continue
            res = {'status': f[2] if len(f) > 2 else '', 'input': f[1] if len(f) > 1 else ''}
            if res['status'] == 'Match' and len(f) >= 8:
                lon, lat = (float(x) for x in f[5].split(','))
                res.update(type=f[3], matched=f[4], lat=round(lat, 6), lon=round(lon, 6), tiger_line_id=f[6], side=f[7])
                if len(f) >= 12:
                    res.update(state_fips=f[8], county_fips=f[9], tract=f[10], block=f[11])
            res.update(benchmark='Public_AR_Current', vintage='Current_Current', read=TODAY)
            out[f[0]] = res
    return out


def main():
    cands = candidates()
    url_count, host_count = {}, {}
    for c in cands.values():
        u = c['r']['url'].split('#')[0]
        url_count[u] = url_count.get(u, 0) + 1
        h = urllib.parse.urlsplit(u).netloc.lower()
        host_count[h] = host_count.get(h, 0) + 1
    for c in cands.values():
        u = c['r']['url'].split('#')[0]
        c['shared_host'] = host_count[urllib.parse.urlsplit(u).netloc.lower()] > 1
    print(f'{len(cands)} listings sit at a single city point.', flush=True)

    # A listing whose official source prints its street address (a state heritage trail page, for example) carries it as
    # given_address: that address is used, and the listing's website is not searched for another.
    for c in cands.values():
        g = c['r'].get('given_address')
        if g and g.get('street'):
            c['site'] = dict(street=g['street'], city=g['city'], state=g['state'], zip=g.get('zip', ''), url=c['r']['source'],
                             read=c['r']['checked'])
            c['site_label'] = 'listing source'
    todo = [(i, c) for i, c in cands.items() if url_count[c['r']['url'].split('#')[0]] == 1 and not c.get('site')]
    with ThreadPoolExecutor(24) as pool:
        for (i, c), (addr, why) in zip(todo, pool.map(lambda ic: site_address(ic[1]), todo)):
            c['site'], c['site_note'] = addr, why
    print(f'Own websites: {sum(1 for c in cands.values() if c.get("site"))} addresses from {len(todo)} pages.', flush=True)

    bmf = load_bmf({c['st'] for c in cands.values()})
    for c in cands.values():
        row = bmf_match(c, bmf)
        if row:
            row = {k: v for k, v in row.items() if k != 'ICO'}
            small = amount(row, 'INCOME_AMT') < 50000 and amount(row, 'ASSET_AMT') < 50000
            if small:
                row.pop('STREET', None)
                row['_street_left_out'] = 'small group; its IRS address may be a home'
            c['bmf'] = row
            if not small and not POBOX.search(row.get('STREET', '')):
                c['bmf_address'] = {'street': row['STREET'], 'city': row['CITY'].title(), 'state': row['STATE'], 'zip': row['ZIP'][:5],
                                    'how': 'IRS Business Master File'}
    print(f'IRS matches: {sum(1 for c in cands.values() if c.get("bmf"))}, usable street addresses: '
          f'{sum(1 for c in cands.values() if c.get("bmf_address"))}', flush=True)

    rows = []
    for i, c in cands.items():
        for tag, a in (('site', c.get('site')), ('bmf', c.get('bmf_address'))):
            if a:
                rows.append((f'{i}|{tag}', a['street'], a['city'], a['state'], a['zip']))
    geo = geocode(rows) if rows else {}
    print(f'Census geocoder: {sum(1 for g in geo.values() if g.get("status") == "Match")} of {len(rows)} addresses matched.', flush=True)

    records = {}
    for i, c in sorted(cands.items()):
        rec = {}
        if c.get('site'):
            rec['site'] = c['site']
        if c.get('bmf'):
            rec['irs_bmf'] = c['bmf']
        if not rec:
            continue
        for tag, src, label in (('site', c.get('site'), c.get('site_label', 'own website')), ('bmf', c.get('bmf_address'), 'IRS record')):
            g = geo.get(f'{i}|{tag}')
            if src and g:
                rec.setdefault('geocode', {})[tag] = g
                if 'point' not in rec and g.get('status') == 'Match' and miles(c['point'], (g['lat'], g['lon'])) <= 25:
                    rec['address'] = {'street': src['street'], 'city': src['city'], 'state': src['state'], 'zip': src['zip'][:5], 'from': label,
                                      'line': ', '.join(x for x in (src['street'], src['city'], f'{src["state"]} {src["zip"][:5]}'.strip()) if x)}
                    rec['point'] = {'lat': g['lat'], 'lon': g['lon'], 'match': g.get('type', '')}
        records[i] = rec
    placed = sum(1 for r in records.values() if 'point' in r)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        'note': 'Written by scripts/addresses.py. Keyed by listing id. Every field each source gives is kept (the IRS in-care-of name is '
                'left out because it names a person, and so is the street of a small group whose IRS address may be a home); pages choose '
                'what to show. "address" and "point" are set only when the Census geocoder matched the address within 25 miles of the '
                'listing\'s city.',
        'read': TODAY, 'listings_with_a_city_point': len(cands), 'placed_at_an_address': placed,
        'sources': {'irs_bmf': 'https://www.irs.gov/charities-non-profits/exempt-organizations-business-master-file-extract-eo-bmf',
                    'census_geocoder': 'https://geocoding.geo.census.gov/geocoder/'},
        'records': records}, indent=1, ensure_ascii=False, sort_keys=False) + '\n', encoding='utf-8')
    print(f'{placed} of {len(cands)} listings placed at a street address. Wrote {OUT.relative_to(B.ROOT)}.')


if __name__ == '__main__':
    main()
