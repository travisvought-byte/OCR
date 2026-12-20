#!/usr/bin/env python3
"""Give every page in sitemap.xml a <lastmod>: the date its published file last changed.

Search engines (Bing above all, and Google when the dates prove accurate) use lastmod to decide what to crawl again.
A date is only useful if it is true, so it is never the build date: each listed page's file is fingerprinted
(SHA-256) and the fingerprint and date are kept in page-dates.json at the site root. A page's date
moves to today only when its bytes change; a rebuild that changes nothing changes no date. A page seen for the first
time takes the date of the last commit that touched it, when git knows the file and it has no uncommitted changes,
and otherwise today.

Run it last in the build, after every page and sitemap.xml are written. Running it again changes nothing.
Usage: python3 scripts/sitemap_lastmod.py [site root]
"""
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

STORE = 'page-dates.json'
URL = re.compile(r'<loc>\s*([^<\s]+)\s*</loc>(\s*<lastmod>[^<]*</lastmod>)?')


def file_for(root: Path, url: str):
    """The file a sitemap address is served from: /x/ -> x/index.html, /x -> x.html or x/index.html."""
    path = re.sub(r'^https?://[^/]+', '', url).split('#')[0].split('?')[0].lstrip('/')
    for rel in ((path + 'index.html') if (not path or path.endswith('/')) else path, path + '.html', path + '/index.html'):
        if rel and (root / rel).is_file():
            return rel
    return None


def git_date(root: Path, rel: str):
    """The day of the last commit that touched rel, if git knows it and the file has no uncommitted changes."""
    try:
        if subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--', rel], cwd=root, capture_output=True).returncode != 0:
            return None
        out = subprocess.run(['git', 'log', '-1', '--format=%cs', '--', rel], cwd=root, capture_output=True, text=True)
        return out.stdout.strip() or None
    except OSError:
        return None


def stamp(root: Path, today: str = None) -> int:
    """Write lastmod into root/sitemap.xml and keep root/page-dates.json. Returns how many dates changed."""
    today = today or datetime.now(timezone.utc).date().isoformat()
    sitemap = root / 'sitemap.xml'
    store_path = root / STORE
    store = json.loads(store_path.read_text()) if store_path.exists() else {}
    text = sitemap.read_text(encoding='utf-8')
    kept, changed = {}, 0

    def one(m):
        nonlocal changed
        rel = file_for(root, m.group(1))
        if not rel:
            return m.group(0)
        sha = hashlib.sha256((root / rel).read_bytes()).hexdigest()
        old = store.get(rel)
        if old and old['sha256'] == sha:
            day = old['date']
        else:
            day = (None if old else git_date(root, rel)) or today
            changed += 1
        kept[rel] = {'sha256': sha, 'date': day}
        return f'<loc>{m.group(1)}</loc><lastmod>{day}</lastmod>'

    done = URL.sub(one, text)
    if done != text:
        sitemap.write_text(done, encoding='utf-8')
    body = json.dumps(dict(sorted(kept.items())), indent=0, separators=(',', ':')) + '\n'
    if not store_path.exists() or store_path.read_text() != body:
        store_path.write_text(body)
    return changed


if __name__ == '__main__':
    root = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent).resolve()
    print(f'sitemap.xml lastmod: {stamp(root)} page dates set or moved')
