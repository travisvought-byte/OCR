"""Voices Afromaps pages with ElevenLabs, so "Listen to this page" plays a natural voice instead of the browser's own.

The ElevenLabs key lives in travisvought-byte/vhg-veteran-resident-guide, so its Narrate Afromaps workflow runs this
script on a fresh copy of this repo and keeps the clips on that repo's voices/afromaps branch; this repo's Copy voice
clips workflow (.github/workflows/voices-copy.yml) brings them into assets/audio here.

For each page with a Listen button it takes the words the button reads (assets/read.js: the headings, paragraphs, list
items and listing details inside <main>, skipping menus, forms, buttons, tags, "checked" lines and maps) and cuts them into
pieces: each listing card is a piece of its own, and the text between cards is a piece, cut again at each h2. Each piece
becomes one MP3 in assets/audio/, named by a hash of the voice, model, settings and text, so a piece that hasn't changed
is never voiced again, an edit only re-voices the piece it touched, and a card shown on many pages is voiced once.
assets/audio/manifest.json lists each page's clips in order; read.js plays them when a page has every clip, and the
browser's voice otherwise.

Before voicing anything it reads how many credits the ElevenLabs plan has left and stops before it would go past them,
keeping a reserve. Pages are filled in PRIORITY order (the front doors, then Ohio's big cities, then the rest); a page
that doesn't fit in one run is started and finished on the next. Without ELEVENLABS_API_KEY it does nothing.

    python3 scripts/narrate.py            # voice what's missing
    python3 scripts/narrate.py --plan     # show what it would voice; no API calls

Settings from the environment: ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID (the voice to use; otherwise the one in the
manifest, else FALLBACK_VOICE), ELEVENLABS_VOICE_NAME (its name, for the manifest), ELEVENLABS_VOICE_OWNER (the public
owner id of a Voice Library voice, so it can be added to the account the first time), ELEVENLABS_MODEL (default
eleven_turbo_v2_5, half a credit a character), NARRATE_RESERVE (credits to leave unused; default 2000), NARRATE_MAX (most
characters to voice in one run), NARRATE_ONLY (comma-separated pages to voice, such as start-a-nonprofit.html, for a
test run), NARRATE_MAX_MB (stop adding clips once assets/audio holds this many megabytes; default 750, so the site stays
under GitHub Pages' 1 GB limit), NARRATE_MINUTES (voice nothing new after this many minutes) and NARRATE_AUDIO_DIR (where the clips and
manifest go; default assets/audio).
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIO = Path(os.environ.get('NARRATE_AUDIO_DIR') or ROOT / 'assets/audio')
MANIFEST = AUDIO / 'manifest.json'
API = 'https://api.elevenlabs.io/v1'
FORMAT = 'mp3_22050_32'  # speech stays clear at 32 kbps, and the whole site's clips fit under GitHub Pages' 1 GB
FALLBACK_VOICE = 'nPczCjzI2devNBz1zQrb'  # Brian, an ElevenLabs premade voice, only if no voice is chosen
SETTINGS = {'stability': 0.5, 'similarity_boost': 0.75, 'style': 0.0, 'speed': 0.97}
CHUNK = 4500
# The front doors first, then Ohio's big cities, then the long Build, Find help and Roots pages (their Ohio cards are
# voiced by then), then the other city pages, the states, the neighborhood pages and the world pages.
PRIORITY = ['index.html', 'learn.html', 'start-a-nonprofit.html', 'about.html', 'grow.html', 'give.html', 'events.html',
            'stories.html', 'states.html', 'city/columbus.html', 'city/cleveland.html', 'city/cincinnati.html', 'city/dayton.html',
            'city/toledo.html', 'city/akron.html', 'city/youngstown.html', 'city/canton.html', 'city/springfield.html',
            'help.html', 'build.html', 'roots.html', 'ohio.html']

# A heading is followed by a short silence, so it doesn't run straight into the text under it (read.js leaves the same
# pause in the browser voice). ElevenLabs' break tag works on Multilingual v2, Turbo and Flash.
BREAK = {'h1': ' <break time="1.0s" />', 'h2': ' <break time="1.0s" />', 'h3': ' <break time="0.8s" />', 'h4': ' <break time="0.5s" />'}

# The same rules as assets/read.js.
READ = {'h1', 'h2', 'h3', 'h4', 'p', 'li', 'dt', 'dd', 'caption', 'th', 'td', 'figcaption'}
NEST = READ
SKIP_TAGS = {'footer', 'nav', 'form', 'button', 'select', 'svg'}
SKIP_CLASSES = {'finder', 'chips', 'tags', 'checked', 'actions', 'listen', 'cta', 'hero-map', 'noread'}
WORD_SKIP_TAGS = {'svg', 'script', 'style', 'button'}
WORD_SKIP_CLASSES = {'sr', 'tags', 'checked', 'actions'}
BLOCK_TAGS = {'h1', 'h2', 'h3', 'h4', 'p', 'li', 'dt', 'dd'}
BLOCK_CLASSES = {'t', 'num'}
END = re.compile(r'[.!?:;…]["\'”’)]*$')
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}


class Node:
    __slots__ = ('tag', 'attrs', 'cls', 'kids', 'parent')

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.kids = tag, attrs, parent, []
        self.cls = set((attrs.get('class') or '').split())


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node('#root', {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs), self.cur)
        self.cur.kids.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.kids.append(Node(tag, dict(attrs), self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.kids.append(data)


def skipped(n):
    """Like el.closest(SKIP) in read.js: this element or one around it is not read."""
    while n is not None and n.tag != '#root':
        if n.tag in SKIP_TAGS or n.cls & SKIP_CLASSES or n.attrs.get('id') == 'map' or 'hidden' in n.attrs:
            return True
        n = n.parent
    return False


def nested(n):
    p = n.parent
    while p is not None and p.tag != '#root':
        if p.tag in NEST:
            return True
        p = p.parent
    return False


def words(el):
    out = []

    def walk(n):
        for c in n.kids:
            if isinstance(c, str):
                out.append(c)
                continue
            if c.tag in WORD_SKIP_TAGS or c.cls & WORD_SKIP_CLASSES:
                continue
            start = len(out)
            walk(c)
            if c.tag in BLOCK_TAGS or c.cls & BLOCK_CLASSES:
                t = re.sub(r'\s+', ' ', ' '.join(out[start:])).strip()
                del out[start:]
                if t:
                    out.append(t if END.search(t) else t + '.')
    walk(el)
    return re.sub(r' ([.,;:!?])', r'\1', re.sub(r'\s+', ' ', ' '.join(out))).strip()


def find(n, test):
    for c in n.kids:
        if isinstance(c, Node):
            if test(c):
                return c
            hit = find(c, test)
            if hit:
                return hit
    return None


def in_order(n):
    for c in n.kids:
        if isinstance(c, Node):
            yield c
            yield from in_order(c)


def card_of(n):
    while n is not None and n.tag != '#root':
        if n.tag == 'article' and 'card' in n.cls:
            return n
        n = n.parent
    return None


def units(html):
    """The page's words as read aloud, cut into the pieces read.js plays one clip at a time: each listing card is a piece
    of its own (so a listing shown on several pages is voiced once), and the text between cards is a piece, cut again at
    each h2. Each piece is a list of lines."""
    t = Tree()
    t.feed(html)
    main = find(t.root, lambda n: n.attrs.get('id') == 'main')
    if main is None:
        return []
    out, last = [], False
    for el in in_order(main):
        if el.tag not in READ or skipped(el) or nested(el):
            continue
        text = words(el)
        if not text:
            continue
        card = card_of(el)
        if not out or el.tag == 'h2' or card is not last:
            out.append([])
        last = card
        out[-1].append((text if END.search(text) else text + '.') + BREAK.get(el.tag, ''))
    return out


def call(path, key, body=None, raw=False):
    req = urllib.request.Request(API + path, headers={'xi-api-key': key, 'Accept': 'audio/mpeg' if raw else 'application/json'})
    if body is not None:
        req.data = json.dumps(body).encode()
        req.add_header('Content-Type', 'application/json')
    for wait in (5, 20, 60, None):  # a few tries for a dropped connection, a timeout or a busy server
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = resp.read()
            return data if raw else json.loads(data)
        except urllib.error.HTTPError as err:
            if wait is None or err.code not in (429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if wait is None:
                raise
        time.sleep(wait)


def pick_voice(manifest):
    if os.environ.get('ELEVENLABS_VOICE_ID', '').strip():
        return os.environ['ELEVENLABS_VOICE_ID'].strip(), os.environ.get('ELEVENLABS_VOICE_NAME', '').strip() or 'the chosen voice'
    if manifest.get('voice_id'):
        return manifest['voice_id'], manifest.get('voice') or 'the earlier voice'
    return FALLBACK_VOICE, 'Brian'


def make_usable(key, voice, name):
    """A Voice Library voice must be in the account before it can speak: add it once, by its public owner id."""
    owner = os.environ.get('ELEVENLABS_VOICE_OWNER', '').strip()
    try:
        listed = call('/voices', key).get('voices', [])
    except (urllib.error.URLError, TimeoutError, ConnectionError, KeyError, TypeError):
        return voice
    if voice in {v.get('voice_id') for v in listed} or not owner:
        return voice
    added_before = [v.get('voice_id') for v in listed if v.get('name') == f'Afromaps: {name}' and v.get('voice_id')]
    if added_before:
        return added_before[0]
    try:
        added = call(f'/voices/add/{owner}/{voice}', key, {'new_name': f'Afromaps: {name}'})
        print(f'Added the voice {name} to the account.')
        return added.get('voice_id') or voice
    except urllib.error.HTTPError as err:
        print(f"Couldn't add the voice ({err.code}): {err.read().decode(errors='ignore')[:200]}")
        return voice


def model_for_voice(key, voice, model):
    """A Voice Library narrator is trained for some models only: keep the chosen model when the voice has it, else move to
    one it has (Flash v2.5 costs the same as Turbo; Multilingual v2 twice as much)."""
    try:
        state = (call(f'/voices/{voice}', key).get('fine_tuning') or {}).get('state') or {}
    except (urllib.error.URLError, TimeoutError, ConnectionError, KeyError, TypeError, AttributeError):
        return model
    if not state or state.get(model) in (None, 'fine_tuned'):
        return model
    for other in ('eleven_flash_v2_5', 'eleven_multilingual_v2', 'eleven_turbo_v2'):
        if state.get(other) == 'fine_tuned':
            print(f'::notice title=ElevenLabs model::This voice is not trained for {model}; using {other}')
            return other
    return model


def left_this_period(key):
    try:
        sub = call('/user/subscription', key)
        return sub['character_limit'] - sub['character_count']
    except (urllib.error.HTTPError, KeyError, TypeError) as err:
        print(f"Couldn't read the plan's credits ({getattr(err, 'code', err)}).")
        return None


def credits_per_char(model):
    """ElevenLabs bills Flash and Turbo models at half a credit a character, the others at one."""
    return 0.5 if ('turbo' in model or 'flash' in model) else 1.0


def usable_model(key, model):
    try:
        models = {m['model_id']: m for m in call('/models', key) if m.get('can_do_text_to_speech')}
    except (urllib.error.URLError, TimeoutError, ConnectionError, KeyError, TypeError):
        return model, credits_per_char(model)
    if models and model not in models and 'eleven_multilingual_v2' in models:
        print(f'::notice title=ElevenLabs model::{model} is not available, using eleven_multilingual_v2')
        model = 'eleven_multilingual_v2'
    rate = (models.get(model, {}).get('model_rates') or {}).get('character_cost_multiplier')
    return model, float(rate) if isinstance(rate, (int, float)) and rate > 0 else credits_per_char(model)


def chunks(text):
    parts, cur = [], ''
    for para in text.split('\n\n'):
        while len(para) > CHUNK:  # one very long line: cut at a sentence end
            cut = para.rfind('. ', 0, CHUNK) + 1 or CHUNK
            if cur:
                parts.append(cur)
                cur = ''
            parts.append(para[:cut].strip())
            para = para[cut:].strip()
        if cur and len(cur) + 2 + len(para) > CHUNK:
            parts.append(cur)
            cur = para
        else:
            cur = f'{cur}\n\n{para}' if cur else para
    if cur:
        parts.append(cur)
    return parts


def voice_text(text, key, voice, model):
    audio, parts = b'', chunks(text)
    for i, part in enumerate(parts):
        body = {'text': part, 'model_id': model, 'voice_settings': SETTINGS}
        if i:
            body['previous_text'] = parts[i - 1][-500:]
        if i + 1 < len(parts):
            body['next_text'] = parts[i + 1][:500]
        audio += call(f'/text-to-speech/{voice}?output_format={FORMAT}', key, body, raw=True)
    return audio


def pages():
    found = sorted(p for p in ROOT.rglob('*.html')
                   if '.git' not in p.parts and 'class="readaloud"' in p.read_text(errors='ignore'))
    rel = {p.relative_to(ROOT).as_posix(): p for p in found}
    first = [r for r in PRIORITY if r in rel]
    order = {'city': 0, 'states': 1, 'c': 2, 'b': 3, 'world': 4}
    rest = sorted((r for r in rel if r not in first), key=lambda r: (order.get(r.split('/')[0], 5) if '/' in r else -1, r))
    return [(r, rel[r]) for r in first + rest]


def main():
    plan_only = '--plan' in sys.argv
    key = os.environ.get('ELEVENLABS_API_KEY', '').strip()
    if not key and not plan_only:
        print('::notice title=ElevenLabs::No ELEVENLABS_API_KEY secret is set, so nothing was voiced.')
        return
    model = os.environ.get('ELEVENLABS_MODEL') or 'eleven_turbo_v2_5'
    reserve = int(os.environ.get('NARRATE_RESERVE') or 2000)
    cap = int(os.environ.get('NARRATE_MAX') or 0) or None
    only = {x.strip() for x in (os.environ.get('NARRATE_ONLY') or '').split(',') if x.strip()}
    max_bytes = int(float(os.environ.get('NARRATE_MAX_MB') or 750) * 1024 * 1024)
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    voice, voice_name = pick_voice(manifest)
    rate = credits_per_char(model)
    if not plan_only:
        voice = make_usable(key, voice, voice_name)
        model, rate = usable_model(key, model_for_voice(key, voice, model))
    if manifest.get('voice_id') not in (None, voice) or manifest.get('model') not in (None, model):
        manifest = {}  # a new voice or model: every clip is made again
    files = manifest.get('files', {})
    old_pages = manifest.get('pages', {})

    plan = []  # (page, [(hash, text)])
    for rel, path in pages():
        secs = []
        for lines in units(path.read_text(encoding='utf-8')):
            text = '\n\n'.join(lines)
            h = hashlib.sha256(f"{voice}|{model}|{json.dumps(SETTINGS, sort_keys=True)}|{text}".encode()).hexdigest()[:20]
            secs.append((h, text))
        plan.append((rel, secs))

    def missing(secs):
        return [(h, t) for h, t in secs if not (h in files and (AUDIO / f'{h}.mp3').exists())]

    todo_chars = sum(len(t) for h, t in {h: t for _, secs in plan for h, t in missing(secs)}.items())  # a piece on many pages counts once
    done_pages = sum(1 for _, secs in plan if secs and not missing(secs))
    print(f'{len(plan)} pages; {done_pages} fully voiced; {todo_chars:,} characters still to voice '
          f'(about {int(todo_chars * rate):,} credits on {model}).')
    if plan_only:
        for rel, secs in plan:
            print(f'  {rel}: {sum(len(t) for _, t in secs):,} characters in {len(secs)} pieces, '
                  f'{sum(len(t) for _, t in missing(secs)):,} to voice')
        return

    left = left_this_period(key)
    budget = None if left is None else int((left - reserve) / rate)
    if cap is not None:
        budget = cap if budget is None else min(budget, cap)
    if budget is not None:
        plan_left = 'unknown' if left is None else f'{left:,}'
        print(f'Budget for this run: {max(budget, 0):,} characters on {model} at {rate:g} credit each '
              f'({plan_left} credits left on the plan, {reserve:,} kept back).')
    AUDIO.mkdir(parents=True, exist_ok=True)
    spent, made, stopped = 0, 0, None
    size = sum(p.stat().st_size for p in AUDIO.glob('*.mp3'))
    minutes = float(os.environ.get('NARRATE_MINUTES') or 0)
    deadline = time.monotonic() + 60 * minutes if minutes > 0 else None
    full = False
    for rel, secs in plan:
        if only and rel not in only:
            continue
        need = list({h: t for h, t in missing(secs)}.items())
        if not need:
            continue
        failed = False
        for h, t in need:
            if h in files and (AUDIO / f'{h}.mp3').exists():
                continue  # voiced earlier in this run for another page
            if deadline and time.monotonic() > deadline:
                print('Time is up for this run; the rest waits for the next one.')
                failed = True
                break
            if budget is not None and spent + len(t) > budget:
                full = True  # in priority order: this page is finished first on the next run
                break
            if size >= max_bytes:
                print(f'The clips fill {size / 1048576:,.0f} MB, the most the site keeps; the rest use the browser voice.')
                failed = True
                break
            try:
                audio = voice_text(t, key, voice, model)
            except urllib.error.HTTPError as err:
                print(f'{rel}: ElevenLabs said {err.code}: {err.read().decode(errors="ignore")[:200]}')
                failed = True
                break
            except (urllib.error.URLError, TimeoutError, ConnectionError) as err:
                print(f'{rel}: could not reach ElevenLabs ({err}); the rest waits for the next run')
                failed = True
                break
            (AUDIO / f'{h}.mp3').write_bytes(audio)
            size += len(audio)
            files[h] = len(t)
            spent += len(t)
            made += 1
        if failed or full:
            stopped = rel
            break

    # Keep only clips some page still uses.
    used = {h for _, secs in plan for h, _ in secs}
    for h in [h for h in files if h not in used]:
        files.pop(h)
        (AUDIO / f'{h}.mp3').unlink(missing_ok=True)
    pages_out = {rel: [h for h, _ in secs] for rel, secs in plan if secs and not missing(secs)}
    MANIFEST.write_text(json.dumps({'voice': voice_name, 'voice_id': voice, 'model': model, 'format': FORMAT,
                                    'pages': pages_out, 'files': dict(sorted(files.items()))},
                                   indent=1, ensure_ascii=False) + '\n')
    print(f'::notice title=Afromaps voice::Voiced {made} pieces, {spent:,} characters; '
          f'{len(pages_out)} of {len(plan)} pages now play {voice_name}.')
    if stopped:
        print(f'Some pages wait for more credits (first: {stopped}).')
    if spent:
        after = left_this_period(key)
        if after is not None:
            print(f'::notice title=ElevenLabs credits::used about {int(spent * rate):,} this run ({spent:,} characters); '
                  f'{after:,} left this period')
    if old_pages and set(old_pages) - set(pages_out):
        print(f'{len(set(old_pages) - set(pages_out))} pages changed and wait to be voiced again.')


if __name__ == '__main__':
    main()
