#!/usr/bin/env python3
"""Copies listings that apply to everyone from the team's other free guides into data/shared/.

    python3 scripts/import_shared.py [--from DIR]

DIR holds local clones of the other guides' repositories (default: the folder this repo sits in):
vhg-veteran-resident-guide, mobility, ohio-cannabis-directory, native and ohiomom.

Only states that already have their own Afromaps listings (data/resources/<st>.json) get shared
listings, so a state page always leads with its own community-building listings. Each shared
listing keeps the other guide's official link, source and check date, and names the guide it came
from ("from" and "from_url"). Nothing here is new research: rerun this script to refresh.

What is copied, per state:
- The Reefer (ohio-cannabis-directory): how to clear a cannabis record, with the official source.
- Veteran Resource Guide: the state veterans office's free claims help.
- Mobility Talk: Medicaid, the housing finance agency, vocational rehabilitation, LIHEAP energy help.
- Find Bingo (in the Veteran Resource Guide repo): who licenses charity bingo, for fundraising.

It also writes data/state-guides.json: each state's page on the other guides, for cross-links.
"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
STATES = json.loads((DATA / 'states.json').read_text(encoding='utf-8'))

# Find Bingo's regulator link for these states is a statute, a court ruling or a county example,
# not a licensing office, so no fundraising card is made for them.
BINGO_SKIP = {'AL', 'CA', 'FL', 'HI', 'MD', 'PA', 'SD', 'TX', 'UT', 'VT'}

# Shared listings that repeat one of the state's own listings under another web address.
# Ohio's own list already has OHFA (myohiohome.org), Medicaid (benefits.ohio.gov) and HEAP (occ.ohio.gov).
SKIP_IDS = {'oh-shared-housing-finance', 'oh-shared-medicaid', 'oh-shared-liheap'}


def host(url):
    h = urlparse(url).hostname or ''
    return h[4:] if h.startswith('www.') else h


def norm(url):
    u = urlparse(url)
    return host(url) + u.path.rstrip('/')


def first_sentences(text, n=2, limit=320):
    parts = re.split(r'(?<=[.!?])\s+', text.strip())
    out = ''
    for p in parts[:n]:
        if out and len(out) + len(p) > limit:
            break
        out = (out + ' ' + p).strip()
    return out


def phone_ok(p):
    if not p:
        return ''
    p = re.split(r'\s*(ext|x)\.?\s*\d', p, flags=re.I)[0].strip()
    return p if len(re.sub(r'\D', '', p)) in (3, 10, 11) else ''


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def items(doc):
    if isinstance(doc, list):
        return doc
    return next(v for v in doc.values() if isinstance(v, list))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--from', dest='src', default=str(ROOT.parent))
    src = Path(ap.parse_args().src)
    vhg, mob, can = src / 'vhg-veteran-resident-guide', src / 'mobility', src / 'ohio-cannabis-directory'
    native, ymt = src / 'native', src / 'ohiomom'

    codes = sorted(p.stem.upper() for p in (DATA / 'resources').glob('*.json') if p.stem not in ('us', 'world'))

    # Each state's page on the other guides (only pages that exist in those repos).
    guides = {}
    for code, s in STATES.items():
        st, slug = code.lower(), s['slug']
        g = {}
        if (vhg / f'{st}.html').exists():
            g['vets'] = f'https://guide.vethomeguard.org/{st}.html'
        if (mob / 'states' / f'{slug}.html').exists():
            g['mob'] = f'https://mobilitytalk.org/states/{slug}.html'
        if (native / 'states' / f'{slug}.html').exists():
            g['nina'] = f'https://ninas-map.com/states/{slug}.html'
        if (ymt / 'states' / f'{st}.html').exists():
            g['ymt'] = f'https://www.yogamomtalk.com/states/{st}.html'
        if (can / 'national' / f'{slug}.html').exists():
            g['reefer'] = f'https://the-reefer.com/{slug}.html'
        if (vhg / 'findbingo-site' / slug).is_dir():
            g['bingo'] = f'https://www.findbingo.org/{slug}/'
        guides[code] = g
    (DATA / 'state-guides.json').write_text(json.dumps(guides, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')

    perm = load(can / 'data' / 'state-permissions.json')
    perm_src = {s['id']: s for s in perm['sources']}
    relief = {a['state']: a for a in perm['answers'] if a['question'] == 'record-relief'}
    mob_rows = items(load(mob / 'data' / 'local-programs.json'))
    mob_by = {(r.get('state'), r['id'].split('-', 1)[-1]): r for r in mob_rows if isinstance(r, dict)}
    bingo = {r['code']: r for r in items(load(vhg / 'data' / 'public' / 'bingo-states.json'))}

    out_dir = DATA / 'shared'
    out_dir.mkdir(exist_ok=True)
    for old in out_dir.glob('*.json'):
        old.unlink()
    total = 0
    for code in codes:
        st = code.lower()
        name = STATES[code]['name']
        g = guides[code]
        own = load(DATA / 'resources' / f'{st}.json')
        # Skip a shared listing when the state's own list already has the same page, or a listing in
        # the same section on the same site (one state site often hosts several different programs).
        taken = {norm(r['url']) for r in own} | {(host(r['url']), r['need']) for r in own}
        rows = []

        def add(r, need, frm):
            if r['id'] in SKIP_IDS or norm(r['url']) in taken or (host(r['url']), need) in taken:
                return
            r = dict(r, need=need, place='Statewide', **{'from': frm, 'from_url': g.get(frm, '')})
            r.setdefault('also', [])
            r['phone'] = phone_ok(r.get('phone'))
            taken.update({norm(r['url']), (host(r['url']), need)})
            rows.append(r)

        a = relief.get(code)
        if a:
            srcs = [perm_src[i] for i in a['source_ids'] if i in perm_src and perm_src[i]['url'].startswith('https://')]
            srcs.sort(key=lambda s: s.get('kind') != 'government')
            if srcs:
                short = a['short'].rstrip('.')
                add({'id': f'{st}-shared-cannabis-record-relief', 'name': f'Clearing a cannabis record in {name}',
                     'also': ['legal'],
                     'what': f'{short}. ' + first_sentences(a['detail'], 1),
                     'who': f'People in {name} with an old cannabis arrest or conviction',
                     'start': f"Read the official source for who qualifies and how to start, then The Reefer's {name} page for the rest of the state's cannabis law.",
                     'url': srcs[0]['url'], 'source': srcs[0]['url'], 'checked': a['reviewed_on']}, 'cannabis', 'reefer')

        prog = vhg / 'data' / 'public' / f'{st}-programs.json'
        if prog.exists():
            for r in items(load(prog)):
                if not r['program_id'].endswith('-claims') or not str(r.get('official_url', '')).startswith('https://'):
                    continue
                ev = [e['url'] for e in r.get('source_evidence', []) if str(e.get('url', '')).startswith('https://')]
                add({'id': f'{st}-shared-veterans-claims', 'name': r['name'],
                     'what': (f"{name}'s state veterans office helps veterans and their families get the benefits they have earned, "
                              'including free help from accredited representatives with VA claims.'),
                     'who': f'Veterans and their families in {name}',
                     'start': r.get('next_step') or 'Call or use the website and ask for help with a VA claim.',
                     'phone': (r.get('public_contact') or {}).get('phone'),
                     'url': r['official_url'], 'source': ev[0] if ev else r['official_url'],
                     'checked': r['verification']['last_reviewed_on']}, 'veterans', 'vets')
                break

        m = mob_by.get((code, 'medicaid-agency'))
        if m and str(m.get('web') or '').startswith('https://'):
            add({'id': f'{st}-shared-medicaid', 'name': f'{name} Medicaid: apply or check your coverage',
                 'what': (f'Medicaid is free or low-cost health coverage that each state runs. This is the contact Medicaid.gov lists '
                          f'for {name} to apply, check an application, replace a card or find a provider.'),
                 'who': f'People and families in {name} with low incomes (the rules differ by state)',
                 'start': 'Call or use the website to apply, or to check on an application you already sent.',
                 'phone': m.get('phone'), 'url': m['web'], 'source': m['url'], 'checked': m['reviewed_on']}, 'health', 'mob')

        m = mob_by.get((code, 'housing-finance-agency'))
        if m and str(m.get('web') or '').startswith('https://'):
            agency = m['name'].split(': housing finance agency')[0]
            add({'id': f'{st}-shared-housing-finance', 'name': agency,
                 'what': (f"{name}'s housing finance agency, the state authority that runs affordable housing programs, "
                          'including financing for first-time homebuyers and affordable rentals.'),
                 'who': f'Homebuyers and renters in {name} with low and middle incomes',
                 'start': "Look on the agency's website for first-time homebuyer help, down payment programs and affordable rental listings.",
                 'url': m['web'], 'source': m['url'], 'checked': m['reviewed_on']}, 'housing', 'mob')

        m = mob_by.get((code, 'vr-agency'))
        if m and str(m.get('web') or '').startswith('https://'):
            add({'id': f'{st}-shared-vocational-rehab', 'name': m['name'],
                 'what': 'The state vocational rehabilitation agency helps people with disabilities prepare for, find and keep work.',
                 'who': f'People in {name} with a disability who want to work',
                 'start': 'Call or use the website to apply. Services have to connect to a job goal.',
                 'phone': m.get('phone'), 'url': m['web'], 'source': m['url'], 'checked': m['reviewed_on']}, 'work', 'mob')

        m = mob_by.get((code, 'liheap-energy-assistance'))
        if m and str(m.get('url') or '').startswith('https://') and m.get('phone'):
            add({'id': f'{st}-shared-liheap', 'name': f'Energy bill help (LIHEAP) in {name}',
                 'what': (f'LIHEAP helps households with low incomes pay heating and cooling bills, and each state runs its own program. '
                          f'This is the public line the federal LIHEAP contact list gives for {name}.'),
                 'who': f'Households in {name} with low incomes',
                 'start': 'Call and ask whether you qualify, when applications open and where to apply near you. Say so if you have a shut-off notice.',
                 'phone': m.get('phone'), 'url': m['url'], 'source': m['url'], 'checked': m['reviewed_on']}, 'aid', 'mob')

        b = bingo.get(code)
        if b and code not in BINGO_SKIP and str(b.get('regulator_url', '')).startswith('https://'):
            note = b.get('regulator_note') or ''
            phone = (re.findall(r'\d{3}-\d{3}-\d{4}', note) or [''])[0]
            note = re.sub(r',?\s*\d{3}-\d{3}-\d{4}', '', note).strip()
            srcs = [s['url'] for s in b.get('sources', []) if str(s.get('url', '')).startswith('https://')]
            add({'id': f'{st}-shared-charity-bingo', 'name': f'Raise money with charity bingo in {name}',
                 'what': 'Nonprofits can raise money by running bingo once they are licensed. ' + note,
                 'who': f'Nonprofits and charities in {name} raising money',
                 'start': f"Read the licensing rules on the official page before you plan a game. Find Bingo's {name} page lists games already running.",
                 'phone': phone, 'url': b['regulator_url'], 'source': srcs[0] if srcs else b['regulator_url'],
                 'checked': b['reviewed_on']}, 'fund', 'bingo')

        for r in rows:
            for k in ('url', 'source', 'from_url'):
                assert not r[k] or r[k].startswith('https://'), (r['id'], k)
        (out_dir / f'{st}.json').write_text(json.dumps(rows, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
        total += len(rows)
        print(f'{code}: {len(rows)} shared')
    print(f'{total} shared listings for {len(codes)} states')


if __name__ == '__main__':
    main()
