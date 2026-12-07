"""Black population by state, for the map's "where we need more" shading.

Reads the Census Bureau's state population estimates file (sc-estYYYY-alldata5.csv: race alone or in
combination, by age, sex and Hispanic origin) and writes data/map/black-population.json with the number of
people who are Black or African American alone or in combination with another race, for each state and DC.

The GitHub Action census.yml downloads the newest file and runs this; the build reads the JSON.
Usage: python3 scripts/census.py path/to/sc-est2024-alldata5.csv SOURCE_URL
"""
import csv
import datetime
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main(path, source):
    names = {v['name']: k for k, v in json.loads((ROOT / 'data' / 'states.json').read_text(encoding='utf-8')).items()}
    with open(path, newline='', encoding='utf-8-sig') as f:
        rows = csv.DictReader(f)
        cols = [c.strip() for c in rows.fieldnames]
        years = sorted(int(m.group(1)) for c in cols if (m := re.fullmatch(r'POPESTIMATE(\d{4})', c)))
        if not years:
            sys.exit('No POPESTIMATE columns: the file layout changed.')
        col = f'POPESTIMATE{years[-1]}'
        totals, ages = {}, set()
        for r in rows:
            r = {k.strip(): (v or '').strip() for k, v in r.items()}
            # SUMLEV 040 = a state; SEX 0 and ORIGIN 0 = everyone; RACE 2 = Black or African American alone or in combination
            if r['SUMLEV'] != '040' or r['SEX'] != '0' or r['ORIGIN'] != '0' or r['RACE'] != '2':
                continue
            age = int(r['AGE'])
            ages.add(age)
            if not 0 <= age <= 85:  # single years of age, 85 = 85 and over; skip any total row
                continue
            code = names.get(r['NAME'])
            if code:
                totals[code] = totals.get(code, 0) + int(r[col])
    if len(totals) != len(names):
        sys.exit(f'Expected {len(names)} states and DC, got {len(totals)}: missing {sorted(set(names.values()) - set(totals))}')
    if min(ages) != 0 or max(ages) < 85:
        sys.exit(f'Unexpected ages in the file: {min(ages)} to {max(ages)}')
    us = sum(totals.values())
    if not 40_000_000 < us < 60_000_000:
        sys.exit(f'National total {us:,} is out of range; check the RACE code.')
    out = {'measure': 'Black or African American alone or in combination with another race',
           'year': years[-1], 'source': source, 'read': datetime.date.today().isoformat(),
           'states': dict(sorted(totals.items()))}
    (ROOT / 'data' / 'map' / 'black-population.json').write_text(json.dumps(out, indent=1) + '\n', encoding='utf-8')
    print(f'{years[-1]} estimates: {us:,} Black residents in {len(totals)} states and DC. '
          f'Largest: ' + ', '.join(f'{k} {v:,}' for k, v in sorted(totals.items(), key=lambda kv: -kv[1])[:5]))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
