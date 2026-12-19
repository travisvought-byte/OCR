"""ZIP code points for the Near me map's "or ZIP code" box.

Reads the Census Bureau's ZIP Code Tabulation Area gazetteer file (YYYY_Gaz_zcta_national.txt, tab-separated: GEOID,
ALAND, AWATER, ALAND_SQMI, AWATER_SQMI, INTPTLAT, INTPTLONG; the 2026 file is pipe-separated and adds GEOIDFQ) and writes one small file per three-digit ZIP prefix,
assets/near/zip/NNN.json, mapping each five-digit ZIP to its internal point [lat, lon], so a phone downloads only the
few kilobytes for the ZIP someone types. The lookup runs in the visitor's browser against this site's own copy;
nothing is sent anywhere. assets/near/zip/source.json records the file and the date it was read.

The GitHub Action zips.yml downloads the newest file and runs this.
Usage: python3 scripts/zips.py path/to/YYYY_Gaz_zcta_national.(txt|zip) SOURCE_URL
"""
import csv
import datetime
import io
import json
import pathlib
import re
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'assets' / 'near' / 'zip'
HEAD = []


def rows(path):
    if str(path).endswith('.zip'):
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if n.endswith('.txt'))
            text = z.read(name).decode('utf-8-sig')
    else:
        text = pathlib.Path(path).read_text(encoding='utf-8-sig')
    first = text.split('\n', 1)[0]
    # Tab-separated through the 2025 files; the 2026 file is pipe-separated and adds GEOIDFQ.
    reader = csv.reader(io.StringIO(text), delimiter='|' if first.count('|') > first.count('\t') else '\t')
    head = [c.strip() for c in next(reader)]
    HEAD[:] = head
    for r in reader:
        yield dict(zip(head, (c.strip() for c in r)))


def main(path, source):
    by_prefix = {}
    for r in rows(path):
        z = r.get('GEOID', '')
        if not re.fullmatch(r'\d{5}', z):
            continue
        lat, lon = float(r['INTPTLAT']), float(r['INTPTLONG'])
        by_prefix.setdefault(z[:3], {})[z] = [round(lat, 4), round(lon, 4)]
    if sum(len(v) for v in by_prefix.values()) < 30000:
        sys.exit(f'Only {sum(len(v) for v in by_prefix.values())} ZIP codes read: the file layout changed. First columns: {HEAD}')
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob('[0-9][0-9][0-9].json'):
        if f.stem not in by_prefix:
            f.unlink()
    for prefix, zips in by_prefix.items():
        (OUT / f'{prefix}.json').write_text(json.dumps(dict(sorted(zips.items())), separators=(',', ':')) + '\n', encoding='utf-8')
    (OUT / 'source.json').write_text(json.dumps({
        'source': source,
        'what': 'U.S. Census Bureau gazetteer, ZIP Code Tabulation Areas: each ZIP code\'s internal point (INTPTLAT, INTPTLONG).',
        'read': datetime.date.today().isoformat(),
        'zips': sum(len(v) for v in by_prefix.values()),
        'files': len(by_prefix)}, indent=1) + '\n', encoding='utf-8')
    print(f'Wrote {sum(len(v) for v in by_prefix.values())} ZIP codes in {len(by_prefix)} files.')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
