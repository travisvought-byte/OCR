"""Merge research-agent results from work/*.json into data/resources/oh.json.

Checks every listing against the Afromaps rules and prints what it drops and why.
Usage: python3 scripts/merge_work.py [--drop id1,id2] [--write]
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NEEDS = {n['key'] for n in json.loads((ROOT / 'data/needs.json').read_text())['needs']}
REQUIRED = ['id', 'name', 'place', 'need', 'what', 'who', 'start', 'url', 'source', 'checked']


def norm(u):
    return re.sub(r'^https?://(www\.)?', '', u or '').rstrip('/').lower()


def main():
    drop = set()
    for a in sys.argv[1:]:
        if a.startswith('--drop='):
            drop |= set(a.split('=', 1)[1].split(','))
    write = '--write' in sys.argv
    oh_path = ROOT / 'data/resources/oh.json'
    oh = json.loads(oh_path.read_text())
    ids = {r['id'] for r in oh}
    names = {r['name'].lower() for r in oh}
    urls = {norm(r['url']) for r in oh}
    added, problems = [], []
    for f in sorted((ROOT / 'work').glob('*.json')):
        for r in json.loads(f.read_text()).get('listings', []):
            why = []
            if r.get('id') in drop:
                why.append('dropped by review')
            for k in REQUIRED:
                if not r.get(k):
                    why.append(f'missing {k}')
            if r.get('need') not in NEEDS:
                why.append(f'bad need {r.get("need")}')
            r['also'] = [a for a in r.get('also', []) if a in NEEDS and a != r.get('need')]
            for k in ('url', 'source'):
                if r.get(k) and not r[k].startswith('https://'):
                    why.append(f'{k} not https')
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', r.get('checked', '')):
                why.append('bad checked date')
            if r.get('id') in ids:
                why.append('duplicate id')
            if r.get('name', '').lower() in names:
                why.append('duplicate name')
            if norm(r.get('url')) in urls and norm(r.get('url')).count('/') == 0:
                why.append('duplicate homepage url')
            text = ' '.join(str(r.get(k, '')) for k in ('name', 'what', 'who', 'start'))
            if '—' in text:
                r = {k: (v.replace(' — ', ', ').replace('—', ', ') if isinstance(v, str) else v) for k, v in r.items()}
            if why:
                problems.append((f.name, r.get('id'), why))
                continue
            clean = {k: r[k] for k in ['id', 'name', 'place', 'need', 'also', 'communities', 'what', 'who', 'start', 'phone', 'url', 'source', 'checked'] if k in r}
            added.append(clean)
            ids.add(r['id'])
            names.add(r['name'].lower())
            urls.add(norm(r['url']))
    # tags: {"existing-id": ["community-slug", ...]} puts an existing listing on a community page
    for f in sorted((ROOT / 'work').glob('*.json')):
        for i, slugs in json.loads(f.read_text()).get('tags', {}).items():
            for r in oh:
                if r['id'] == i:
                    r['communities'] = sorted(set(r.get('communities', [])) | set(slugs))
    for f, i, why in problems:
        print(f'SKIP {f} {i}: {", ".join(why)}')
    print(f'adding {len(added)} listings')
    if write:
        oh_path.write_text(json.dumps(oh + added, indent=1, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
