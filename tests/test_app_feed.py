#!/usr/bin/env python3
"""Checks the app feed (app/v1/) against the data: every listing is in it once, every file matches the manifest.

    python3 scripts/build.py && python3 tests/test_app_feed.py
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build as B  # noqa: E402

problems = []
feed = ROOT / 'app' / 'v1'
m = json.loads((feed / 'manifest.json').read_text(encoding='utf-8'))
if m.get('format') != 'guide-feed' or m.get('version') != 1:
    problems.append('manifest is not guide-feed version 1')
expected = {'OH': len(B.RES['OH']), 'US': len(B.RES['US']), 'WORLD': len(B.WORLD)}
expected.update({c: len(B.RES[c]) for c in B.STATE_CODES})
seen = {}
for reg in m['regions']:
    body = (feed / reg['file']).read_bytes()
    if hashlib.sha1(body).hexdigest() != reg['sha1'] or len(body) != reg['bytes']:
        problems.append(f"{reg['file']} does not match the manifest")
    rows = json.loads(body)['listings']
    if len(rows) != reg['count'] or reg['count'] != expected.get(reg['code']):
        problems.append(f"{reg['code']}: {len(rows)} listings in the feed, {expected.get(reg['code'])} in the data")
    for r in rows:
        if not r['name'] or not r['source']['checked']:
            problems.append(f"{r['id']}: no name or no check date")
        for p in r['points']:
            if p['precision'] not in ('address', 'city') or not (-90 <= p['lat'] <= 90 and -180 <= p['lon'] <= 180):
                problems.append(f"{r['id']}: bad point {p}")
        if any(p['precision'] == 'address' for p in r['points']) and not r['address']:
            problems.append(f"{r['id']}: street point with no address")
        key = (reg['code'], r['id'])
        if key in seen:
            problems.append(f'{key}: listed twice')
        seen[key] = 1
missing = set(expected) - {r['code'] for r in m['regions']}
if missing:
    problems.append(f'regions missing from the feed: {sorted(missing)}')
if problems:
    print('\n'.join(problems[:50]))
    sys.exit(f'{len(problems)} problems in the app feed')
print(f"App feed OK: {sum(r['count'] for r in m['regions'])} listings in {len(m['regions'])} regions.")
