"""Check every listing URL in data/ and write a markdown report of the ones that fail."""
import json, pathlib, sys, concurrent.futures, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = 'Mozilla/5.0 (compatible; AfromapsLinkCheck/1.0; +https://afromaps.org)'


def urls():
    seen = {}
    for f in sorted((ROOT / 'data').rglob('*.json')):
        def walk(o):
            if isinstance(o, dict):
                for k in ('url', 'source', 'why_source'):
                    v = o.get(k)
                    if isinstance(v, str) and v.startswith('http'):
                        seen.setdefault(v, (f.relative_to(ROOT).as_posix(), o.get('name') or o.get('id') or ''))
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(json.load(open(f, encoding='utf-8')))
    return seen


def check(url):
    for method in ('HEAD', 'GET'):
        try:
            req = urllib.request.Request(url, method=method, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                return url, r.status
        except urllib.error.HTTPError as e:
            if method == 'GET' or e.code not in (403, 405, 400, 429, 501):
                return url, e.code
        except urllib.error.URLError as e:
            if method == 'GET':
                r = str(getattr(e, 'reason', e))
                dead = 'Name or service not known' in r or 'No address associated' in r or 'nodename nor servname' in r
                return url, 'DEAD DOMAIN' if dead else 'URLError: ' + r[:60].replace('|', '/')
        except Exception as e:
            if method == 'GET':
                return url, type(e).__name__
    return url, 'unknown'


def main():
    seen = urls()
    bad = []
    with concurrent.futures.ThreadPoolExecutor(16) as ex:
        for url, status in ex.map(check, seen):
            # 403/429 usually mean a bot wall, not a dead page
            if status not in (200, 403, 429) and not (isinstance(status, int) and status < 400):
                bad.append((seen[url][0], seen[url][1], url, status))
    bad.sort()
    lines = [f'Checked {len(seen)} links. {len(bad)} need a look.', '',
             '| File | Listing | Status | Link |', '|---|---|---|---|']
    lines += [f'| {f} | {n} | {s} | {u} |' for f, n, u, s in bad]
    out = ROOT / 'link-report.md'
    out.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(lines[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
