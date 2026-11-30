"""Find the city (and its map point) that each listing outside Ohio names in its `place`.

Writes data/map/places.json, which scripts/build.py reads for the Near me map. Run it again after adding
listings:  python3 -m pip install geonamescache && python3 scripts/geocode_places.py

City points come from GeoNames (cities of 15,000 people or more, via the geonamescache package),
licensed CC BY 4.0: https://www.geonames.org/. A listing whose place names no such city gets no point;
it still shows on its state page. Ohio listings use the city points in scripts/build.py instead.
"""
import json
import math
import re
from pathlib import Path

import geonamescache

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
STATES = json.loads((DATA / 'states.json').read_text(encoding='utf-8'))

gc = geonamescache.GeonamesCache()
BY_STATE = {}
for c in gc.get_cities().values():
    if c['countrycode'] != 'US':
        continue
    n0 = c['name'].lower()
    names = {n0, n0.replace('saint ', 'st. '), n0.replace('saint ', 'st '), n0.replace('st. ', 'saint '), n0.replace('st. ', 'st ')}
    for n in names:
        old = BY_STATE.setdefault(c['admin1code'], {}).get(n)
        if not old or old['population'] < c['population']:
            BY_STATE[c['admin1code']][n] = c
# GeoNames files Washington, DC under the state code DC.
SKIP = ('statewide', 'nationwide', 'online', 'all of ', 'every county', 'national')
PREFIX = re.compile(r'^(downtown|north|south|east|west|northeast|northwest|southeast|southwest|greater|central|metro|inner city|historic)\s+')


def match(parts, cities, state):
    found = []
    for p in parts:
        if p in (state, 'dc', 'd.c.', 'usa', 'us') or p.endswith(' county'):
            continue
        for cand in (p, PREFIX.sub('', p), re.sub(r'\s+(metro|region|area)$', '', p)):
            if cand in cities and cities[cand] not in found:
                found.append(cities[cand])
                break
    return found


def points(code, place):
    low = place.lower()
    if any(s in low for s in SKIP):
        return []
    cities = BY_STATE.get(code, {})
    state = STATES[code]['name'].lower()
    main = re.sub(r'\([^)]*\)', ',', low)  # words in brackets count only when the rest names no city
    split = lambda s: [p.strip() for p in re.split(r',|;|/|\(|\)|\band\b|\bor\b|&', s) if p.strip()]
    found = match(split(main), cities, state) or match(split(low), cities, state)
    if not found:  # a city named inside a longer phrase ("serves Omaha and Council Bluffs")
        for name in sorted(cities, key=len, reverse=True):
            if len(name) > 3 and re.search(r'\b' + re.escape(name) + r'\b', low) and cities[name] not in found:
                found.append(cities[name])
                if len(found) == 3:
                    break
    kept = []  # one point per city: a neighborhood named with its city ("Chicago (Englewood)") adds none
    for c in found:
        if all(km(c, k) > 25 for k in kept):
            kept.append(c)
    return [[round(c['latitude'], 4), round(c['longitude'], 4), c['name']] for c in kept[:4]]


def km(a, b):
    t = math.pi / 180
    x = (math.sin((b['latitude'] - a['latitude']) * t / 2) ** 2 + math.cos(a['latitude'] * t) * math.cos(b['latitude'] * t)
         * math.sin((b['longitude'] - a['longitude']) * t / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(x))


def main():
    out, missed = {}, 0
    for p in sorted((DATA / 'resources').glob('*.json')) + sorted((DATA / 'shared').glob('*.json')):
        code = p.stem.upper()
        if code in ('OH', 'US', 'WORLD') or code not in STATES:
            continue
        for r in json.loads(p.read_text(encoding='utf-8')):
            if not isinstance(r, dict) or 'place' not in r:
                continue
            key = f'{code}|{r["place"]}'
            if key in out:
                continue
            pts = points(code, r['place'])
            out[key] = pts
            missed += not pts and not any(s in r['place'].lower() for s in SKIP)
    (DATA / 'map' / 'places.json').write_text(json.dumps(
        {'note': 'Made by scripts/geocode_places.py from GeoNames city points (CC BY 4.0). Do not edit by hand.',
         'places': dict(sorted(out.items()))}, indent=0, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'{sum(1 for v in out.values() if v)} places with a point, {missed} named places without one')


if __name__ == '__main__':
    main()
