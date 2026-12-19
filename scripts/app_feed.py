"""Writes the app feed: app/v1/manifest.json plus one file per region (each state, DC, U.S.-wide and international).

The Afromaps phone app (the shared guide-app template) downloads these files so every listing works without a signal.
The format is "guide-feed" version 1, the same for every guide in the family; see app/v1/README.md.

Every field a listing has in data/resources/*.json is kept, and so is everything data/sources/records.json holds for
it (street address, IRS record, geocoder match); the app chooses what to show. Points follow the map's rule: a street
address when its own website or its IRS record gives one, otherwise the center of the city it names, and none for
groups that serve a whole state or the country.

scripts/build.py runs this at the end of every build, so the feed always matches the pages. It can also run alone:
    python3 scripts/app_feed.py
"""
import hashlib
import json
import sys
from pathlib import Path

FORMAT = 'guide-feed'
VERSION = 1
# Fields every guide maps into; anything else a source gives stays in "more".
COMMON = ('id', 'name', 'need', 'also', 'place', 'what', 'who', 'start', 'phone', 'email', 'url', 'source', 'checked')


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), sort_keys=True) + '\n'


def _listing(B, r, area, pts):
    rec = B.RECORDS.get(r.get('id'), {})
    need = B.NEED.get(r.get('need'), {})
    points = [{'lat': lat, 'lon': lon, 'precision': 'address' if addr else 'city', 'label': addr or label}
              for lat, lon, label, addr in B.placed(r, pts)]
    out = {
        'id': r.get('id') or B.slug(f"{area}-{r['name']}"),
        'name': r['name'],
        'category': r.get('need', ''),
        'categories': [r.get('need', '')] + [k for k in r.get('also', []) if k != r.get('need')],
        'group': need.get('group', ''),
        'region': area,
        'place': r.get('place', ''),
        'summary': r.get('what', ''),
        'who': r.get('who', ''),
        'how_to_start': r.get('start', ''),
        'phone': r.get('phone', ''),
        'email': r.get('email', ''),
        'web': r.get('url', ''),
        'address': rec.get('address') if 'point' in rec else None,
        'points': points,
        'source': {'url': r.get('source', '') or r.get('url', ''), 'checked': r.get('checked', '')},
        'more': {k: v for k, v in r.items() if k not in COMMON and k != 'area'},
    }
    irs = B.irs_of(dict(r, area=area))
    if irs:
        out['irs'] = irs
    if rec:
        out['source_records'] = rec
    return out


def _ohio_points(B, r):
    r = dict(r, area='OH')
    keys = B.cities_for(r)
    found = [c for c in (next((c for c in B.CITIES if c[0] == key), None) for key in keys) if c and c[2] is not None]
    return [(c[2], c[3], c[1]) for c in found], keys


def regions(B):
    """(code, name, kind, page, listings) for every region, Ohio first, then the states by name, then U.S.-wide, then
    international."""
    out = []
    oh = []
    for r in B.RES['OH']:
        pts, keys = _ohio_points(B, r)
        row = _listing(B, r, 'OH', pts)
        city = next((k for k in keys if k not in ('statewide', 'elsewhere')), None)
        row['page'] = f'{B.SITE["base_url"]}city/{city}.html#r-{r["id"]}' if city else f'{B.SITE["base_url"]}ohio.html'
        oh.append(row)
    out.append(('OH', 'Ohio', 'state', f'{B.SITE["base_url"]}ohio.html', oh))
    for code in B.STATE_CODES:
        page = f'{B.SITE["base_url"]}states/{B.STATES[code]["slug"]}.html'
        rows = []
        for r in B.RES[code]:
            row = _listing(B, r, code, B.PLACES.get(f'{code}|{r["place"]}', []))
            if r.get('id'):
                row['page'] = B.SITE['base_url'] + B.listing_page(code, dict(r, area=code))
            rows.append(row)
        out.append((code, B.STATES[code]['name'], 'state', page, rows))
    us = [_listing(B, r, 'US', []) for r in B.RES['US']]
    out.append(('US', 'Across the U.S.', 'national', B.SITE['base_url'], us))
    world = []
    for i, w in enumerate(B.WORLD):
        world.append({
            'id': B.slug(f"world-{w.get('country', '')}-{w['name']}") or f'world-{i}',
            'name': w['name'], 'category': w.get('category', ''), 'categories': [w.get('category', '')], 'group': 'world',
            'region': 'WORLD', 'place': ', '.join(x for x in (w.get('country'), w.get('region')) if x),
            'summary': w.get('description', ''), 'who': '', 'how_to_start': '', 'phone': w.get('phone', ''), 'email': '',
            'web': w.get('url', ''), 'address': None, 'points': [],
            'source': {'url': w.get('source', '') or w.get('url', ''), 'checked': w.get('checked', '')},
            'more': {k: v for k, v in w.items() if k not in ('name', 'category', 'description', 'url', 'checked', 'phone', 'source')},
        })
    out.append(('WORLD', 'Around the world', 'world', f'{B.SITE["base_url"]}world.html', world))
    return out


def write(B=None):
    if B is None:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import build as B  # noqa: E402  (data loading only)
    root = B.ROOT / 'app' / 'v1'
    (root / 'regions').mkdir(parents=True, exist_ok=True)
    listed = []
    newest = ''
    keep = set()
    for code, name, kind, page, rows in regions(B):
        rows.sort(key=lambda x: (x['name'].lower(), x['id']))
        body = _dump({'format': FORMAT, 'version': VERSION, 'region': code, 'listings': rows})
        fname = f'regions/{code.lower()}.json'
        keep.add(fname)
        (root / fname).write_text(body, encoding='utf-8')
        dates = [x['source']['checked'] for x in rows if x['source']['checked']]
        newest = max([newest] + dates)
        # A box around the region's points lets the app pick the region a phone is in, offline.
        lats = [p['lat'] for x in rows for p in x['points']]
        lons = [p['lon'] for x in rows for p in x['points']]
        listed.append({
            'code': code, 'name': name, 'kind': kind, 'page': page, 'file': fname,
            'count': len(rows), 'with_points': sum(1 for x in rows if x['points']),
            'at_street_address': sum(1 for x in rows if any(p['precision'] == 'address' for p in x['points'])),
            'bytes': len(body.encode('utf-8')), 'sha1': hashlib.sha1(body.encode('utf-8')).hexdigest(),
            'box': [min(lats), min(lons), max(lats), max(lons)] if lats else None,
            'updated': max(dates) if dates else '',
        })
    for f in (root / 'regions').glob('*.json'):  # a region taken out of the data stops being served
        if f'regions/{f.name}' not in keep:
            f.unlink()
    categories = [{'key': n['key'], 'label': n['label'], 'group': n.get('group', '')} for n in B.NEEDS]
    manifest = {
        'format': FORMAT, 'version': VERSION,
        # Changes whenever any region file changes, so the app knows to offer an update; no clock time, so a build
        # with nothing new writes the same files.
        'edition': hashlib.sha1(''.join(x['sha1'] for x in listed).encode()).hexdigest()[:12],
        'updated': newest,
        'guide': {
            'id': 'afromaps', 'name': B.SITE['name'], 'tagline': B.SITE['tagline'], 'description': B.SITE['description'],
            'site': B.SITE['base_url'], 'corrections': B.SITE['email'],
            'founders': [f['name'] for f in B.SITE.get('founders', [])],
        },
        'groups': [{'key': g['key'], 'label': g['label'], 'intro': g.get('intro', '')} for g in B.GROUPS],
        'categories': categories,
        'regions': listed,
        'points_note': ('A listing sits at its street address when its own website or its IRS nonprofit record gives one; '
                        'otherwise at the center of the city it names. Groups that serve a whole state or the country have no point.'),
        'credits': [
            {'name': 'U.S. Census Bureau geocoder', 'url': 'https://geocoding.geo.census.gov/geocoder/', 'for': 'street points'},
            {'name': 'GeoNames (CC BY 4.0)', 'url': 'https://www.geonames.org/', 'for': 'city points'},
            {'name': 'IRS exempt organizations file', 'url': 'https://www.irs.gov/charities-non-profits/exempt-organizations-business-master-file-extract-eo-bmf', 'for': 'nonprofit records'},
        ],
    }
    (root / 'manifest.json').write_text(_dump(manifest), encoding='utf-8')
    total = sum(x['count'] for x in listed)
    print(f'App feed: {total} listings in {len(listed)} regions, edition {manifest["edition"]}.')
    return manifest


if __name__ == '__main__':
    write()
