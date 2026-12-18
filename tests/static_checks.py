"""Checks that need no browser: permissions, security rules in the code,
text keys, sizes and secrets. Standard library only.

Each check returns a list of problems; an empty list means it passed.
"""
import base64
import gzip
import hashlib
import json
import os
import re
import sys
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
EXT = os.path.join(REPO, 'extension')

EXPECTED_PERMISSIONS = ['declarativeNetRequestWithHostAccess', 'storage', 'alarms', 'scripting']
EXPECTED_HOSTS = ['http://*/*', 'https://*/*']
ALLOWED_FILE_TYPES = {'.js', '.html', '.css', '.json', '.png', '.svg'}

# Code patterns that must never appear in the extension.
FORBIDDEN = [
    (r'\.innerHTML\b', 'innerHTML'),
    (r'\.outerHTML\b', 'outerHTML'),
    (r'insertAdjacentHTML', 'insertAdjacentHTML'),
    (r'document\.write', 'document.write'),
    (r'\beval\s*\(', 'eval'),
    (r'\bnew\s+Function\b|\bFunction\s*\(', 'Function constructor'),
    (r'set(?:Timeout|Interval)\s*\(\s*[\'"`]', 'timer with a code string'),
    (r'\bimport\s*\(', 'dynamic import'),
    (r'importScripts', 'importScripts'),
    (r'XMLHttpRequest', 'XMLHttpRequest'),
    (r'\bWebSocket\b', 'WebSocket'),
    (r'EventSource', 'EventSource'),
    (r'sendBeacon', 'sendBeacon'),
    (r'createContextualFragment|DOMParser|srcdoc', 'HTML parsing'),
    (r'onMessageExternal|onConnectExternal|connectExternal', 'external messaging'),
    (r'postMessage|addEventListener\(\s*[\'"]message[\'"]', 'window messaging'),
    (r'document\.cookie|localStorage', 'page storage'),
    (r'\bchrome\.(?:history|cookies|webRequest|tabs\.executeScript|debugger|management)\b', 'unneeded Chrome API'),
]

# The only places a URL may appear in the extension's code.
URL_ALLOWED = [
    re.compile(r'^https://(raw\.githubusercontent\.com|cdn\.jsdelivr\.net|codeberg\.org|gitlab\.com)/'),
    re.compile(r'^https://github\.com/(hagezi/dns-blocklists|Gondu/looktwice-extension)$'),
    re.compile(r'^https://transparencyreport\.google\.com/safe-browsing/search\?url=$'),
    re.compile(r'^https://www\.virustotal\.com/gui/domain/$'),
    re.compile(r'^https://www\.scamadviser\.com/check-website/$'),
    re.compile(r'^https://www\.bbb\.org/scamtracker/lookupscam$'),
    re.compile(r'^http://\*/\*$|^https://\*/\*$'),
    re.compile(r'^https?://$'),  # a bare scheme, used to check a URL's prefix
]


def files(ext=None):
    out = []
    for root, _, names in os.walk(EXT):
        for n in names:
            if ext is None or n.endswith(ext):
                out.append(os.path.join(root, n))
    return sorted(out)


def rel(path):
    return os.path.relpath(path, REPO)


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def strip_comments(js):
    js = re.sub(r'/\*.*?\*/', '', js, flags=re.S)
    return re.sub(r'(^|[^:\\])//[^\n]*', r'\1', js)


def manifest():
    return json.loads(read(os.path.join(EXT, 'manifest.json')))


def config_sources():
    text = read(os.path.join(EXT, 'lib', 'config.js'))
    block = re.search(r'LIST_SOURCES = Object\.freeze\(\[(.*?)\]\)', text, re.S).group(1)
    return re.findall(r"'(https://[^']+)'", block)


DATA = os.path.join(EXT, 'data') + os.sep
DATA_LINE = re.compile(r'export const ([A-Z_]+) = \(\) => ("(?:[^"\\]|\\.)*");')


def data_text(name):
    """{export: text} of a data file, which may hold only comments and text."""
    out = {}
    for line in read(os.path.join(DATA, name)).splitlines():
        if line.startswith('//') or not line:
            continue
        m = DATA_LINE.fullmatch(line)
        if not m:
            raise ValueError('%s holds something other than text' % name)
        out[m.group(1)] = json.loads(m.group(2))
    return out


def registry_hosts():
    servers = [line.split(' ')[0] for line in data_text('rdap.js')['RDAP_SERVERS'].split('\n')]
    bad = [u for u in servers if not re.fullmatch(r'https://[a-z0-9.-]+/[A-Za-z0-9._/-]*', u) and not re.fullmatch(r'https://[a-z0-9.-]+/', u)]
    if bad:
        raise ValueError('odd registry addresses: %r' % bad[:3])
    return {urlsplit(u).hostname for u in servers}


def check_manifest():
    m = manifest()
    problems = []
    if m.get('manifest_version') != 3:
        problems.append('manifest_version must be 3')
    if m.get('permissions') != EXPECTED_PERMISSIONS:
        problems.append('permissions changed: %r' % m.get('permissions'))
    if m.get('host_permissions') != EXPECTED_HOSTS:
        problems.append('host_permissions changed: %r' % m.get('host_permissions'))
    if m.get('incognito') != 'split':
        problems.append('incognito must be "split": otherwise the warning page cannot open in Incognito')
    if 'optional_permissions' in m or 'optional_host_permissions' in m:
        problems.append('optional permissions are not expected')
    own_id = ''.join(chr(97 + int(c, 16)) for c in hashlib.sha256(base64.b64decode(m['key'])).hexdigest()[:32])
    if m.get('externally_connectable') != {'ids': [own_id]}:  # empty lists would do the same, but Chrome warns about them
        problems.append("externally_connectable must name only LookTwice's own ID, so no web page or other extension can connect")
    if m.get('content_scripts') != [{'matches': EXPECTED_HOSTS, 'js': ['content/check.js'], 'run_at': 'document_start', 'all_frames': False}]:
        problems.append('only content/check.js may run on every site, in the top frame')
    war = m.get('web_accessible_resources')
    if war != [{'resources': ['pages/blocked.html'], 'matches': ['<all_urls>'], 'use_dynamic_url': True}]:
        problems.append('web_accessible_resources must be only the warning page, with use_dynamic_url')
    if set(m.get('content_security_policy', {})) != {'extension_pages'}:
        problems.append('only an extension_pages CSP is expected')
    csp = m.get('content_security_policy', {}).get('extension_pages', '')
    directives = {}
    for part in csp.split(';'):
        bits = part.split()
        if bits:
            directives[bits[0]] = bits[1:]
    expected = {
        'default-src': ["'none'"], 'script-src': ["'self'"], 'style-src': ["'self'"], 'img-src': ["'self'"],
        'base-uri': ["'none'"], 'form-action': ["'none'"], 'frame-ancestors': ["'none'"],
        'require-trusted-types-for': ["'script'"], 'trusted-types': ["'none'"],
    }
    for k, v in expected.items():
        if directives.get(k) != v:
            problems.append('CSP %s must be %s' % (k, ' '.join(v)))
    hosts = {'https://' + urlsplit(u).hostname for u in config_sources()} | {'https://' + h for h in registry_hosts()}
    if sorted(directives.get('connect-src', [])) != sorted(hosts):
        problems.append('CSP connect-src must equal the list hosts plus the domain registries in data/rdap.js')
    if 'unsafe' in csp or 'http:' in csp.replace('https:', ''):
        problems.append('CSP must not allow unsafe sources or plain http')
    if not re.fullmatch(r'[A-Za-z0-9+/=]{300,}', m.get('key', '')):
        problems.append('manifest key (public key for a fixed extension ID) is missing')
    return problems


def check_code_rules():
    problems = []
    for path in files('.js'):
        if path.startswith(DATA):
            try:
                data_text(os.path.basename(path))
            except ValueError as err:
                problems.append(str(err))
            continue
        code = strip_comments(read(path))
        for pattern, name in FORBIDDEN:
            if re.search(pattern, code):
                problems.append('%s uses %s' % (rel(path), name))
        if re.search(r'\bfetch\s*\(', code) and not path.endswith(os.sep + 'background.js'):
            problems.append('%s calls fetch; only background.js may download' % rel(path))
        for url in re.findall(r'https?://[^\s\'"`)<>]*', code):
            url = re.sub(r'\$\{.*$', '', url)
            if not any(p.search(url) for p in URL_ALLOWED):
                problems.append('%s contains an unexpected address: %s' % (rel(path), url))
    if len(re.findall(r'\bfetch\s*\(', strip_comments(read(os.path.join(EXT, 'background.js'))))) != 1:
        problems.append('background.js must have exactly one fetch, shared by every download')
    for path in files('.js'):
        if os.sep + 'content' + os.sep in path and re.search(
                r'\bfetch\b|\.src\s*=|\.href\s*=|(?:createElement|make|el)\(\s*[\'"](?:script|iframe|img|link|form|object|embed)',
                strip_comments(read(path))):
            problems.append('%s must not load anything' % rel(path))
    for path in files('.js'):
        if 'indexedDB' in read(path) and rel(path) != os.path.join('extension', 'lib', 'session.js'):
            problems.append('%s uses indexedDB; only lib/session.js may, for Incognito' % rel(path))
    for path in files('.html'):
        html = read(path)
        words = re.sub(r'<title>LookTwice</title>|<[^>]*>', '', html).strip()
        if words:
            problems.append('%s has text outside the locale file: %r' % (rel(path), words[:40]))
        if re.search(r'<script(?![^>]*\bsrc=)[^>]*>', html, re.I):
            problems.append('%s has an inline script' % rel(path))
        if re.search(r'\son[a-z]+\s*=', html, re.I):
            problems.append('%s has an inline event handler' % rel(path))
        if re.search(r'\sstyle\s*=', html, re.I) or '<style' in html.lower():
            problems.append('%s has inline styles' % rel(path))
        if re.search(r'https?://', html):
            problems.append('%s links to the web' % rel(path))
        for src in re.findall(r'(?:src|href)="([^"]+)"', html):
            if not os.path.isfile(os.path.normpath(os.path.join(os.path.dirname(path), src))):
                problems.append('%s refers to a missing file %s' % (rel(path), src))
    return problems


def check_files():
    problems = []
    for root, dirs, names in os.walk(EXT):
        for n in dirs + names:
            p = os.path.join(root, n)
            if os.path.islink(p):
                problems.append('link in the extension folder: %s' % rel(p))
        for n in names:
            if os.path.splitext(n)[1] not in ALLOWED_FILE_TYPES:
                problems.append('unexpected file type: %s' % rel(os.path.join(root, n)))
    for root, dirs, names in os.walk(REPO):
        dirs[:] = [d for d in dirs if d not in ('.git', '.cache', '__pycache__')]
        for n in names:
            p = os.path.join(root, n)
            if n.endswith(('.pem', '.key', '.crx', '.p12')):
                problems.append('key or package file in the repository: %s' % rel(p))
                continue
            try:
                with open(p, 'rb') as f:
                    data = f.read(2_000_000)
            except OSError:
                continue
            if re.search(rb'-----BEGIN [A-Z ]*PRIVATE KEY-----', data) and not p.endswith('static_checks.py'):
                problems.append('private key material in %s' % rel(p))
    return problems


def message_keys():
    return set(json.loads(read(os.path.join(EXT, '_locales', 'en', 'messages.json'))))


def check_text_copy():
    sys.path.insert(0, os.path.join(REPO, 'tools'))
    import make_texts
    return [] if read(make_texts.TARGET) == make_texts.build() else ['extension/data/texts.js is out of date: run python3 tools/make_texts.py']


def check_text_keys():
    keys = message_keys()
    used = set()
    quoted = set()
    for path in files():
        if not path.endswith(('.js', '.html', '.json')) or path.endswith('messages.json') or path.startswith(DATA):
            continue
        text = strip_comments(read(path)) if path.endswith('.js') else read(path)
        used |= set(re.findall(r'__MSG_(\w+)__', text))
        used |= set(re.findall(r'data-i18n(?:-title)?="([\w-]+)"', text))
        used |= set(re.findall(r'data-title-key="([\w-]+)"', text))
        used |= set(re.findall(r"\bt\('([\w-]+)'", text))
        used |= set(re.findall(r"getMessage\('([\w-]+)'", text))
        quoted |= set(re.findall(r"'(\w+)'", text))  # keys picked from a table
    for status in ('updated', 'unchanged', 'failed', 'rejected', 'held'):
        used.add('check_' + status)
    for reason in ('list_old', 'list_unreachable', 'access_lost'):
        used |= {'notice_%s_heading' % reason, 'notice_%s_text' % reason}
    missing = sorted(used - keys)
    unused = sorted(keys - used - quoted)
    problems = ['text key %r has characters Chrome refuses' % k for k in sorted(keys) if not re.fullmatch(r'[A-Za-z0-9_]+', k)]
    problems += ['missing text key: %s' % k for k in missing]
    problems += ['unused text key: %s' % k for k in unused]
    return problems


def check_wording():
    """LookTwice never says that a site is safe, and never calls an unlisted shop a scam."""
    texts = {k: v['message'] for k, v in json.loads(read(os.path.join(EXT, '_locales', 'en', 'messages.json'))).items()}
    problems = ['%s promises too much: %s' % (k, v) for k, v in texts.items()
                if re.search(r'\b(?:safe|secure|verified|legit\w*|trustworthy|guarantee\w*|unhackable)\b', v, re.I) and k != 'checkSafeBrowsing']
    problems += ['%s calls an unlisted shop a scam: %s' % (k, v) for k, v in texts.items()
                 if re.match(r'caution|sign|reminderCaution', k) and re.search(r'\b(?:scam|fraud)', v, re.I) and k != 'signCheapEnding']
    return problems


def check_evidence():
    """Every test that docs/EVIDENCE.md names must exist."""
    tests = ''
    for root, _, names in os.walk(os.path.join(REPO, 'tests')):
        tests += ''.join(read(os.path.join(root, n)) for n in sorted(names) if n.endswith(('.py', '.test.js')))
    named = [n for n in re.findall(r'`([^`\n]+)`', read(os.path.join(REPO, 'docs', 'EVIDENCE.md')))
             if ' ' in n and not n.startswith(('python3 ', 'in this style'))]
    problems = [] if len(named) > 40 else ['only %d test names found in docs/EVIDENCE.md' % len(named)]
    return problems + ['docs/EVIDENCE.md names a test that does not exist: %s' % n for n in named if "'%s'" % n not in tests]


def sizes():
    total = 0
    gz_total = 0
    for path in files():
        with open(path, 'rb') as f:
            data = f.read()
        total += len(data)
        gz_total += len(gzip.compress(data, 9))
    scripts = {n: open(os.path.join(EXT, 'content', n), 'rb').read() for n in sorted(os.listdir(os.path.join(EXT, 'content')))}
    gz = {n: len(gzip.compress(d, 9)) for n, d in scripts.items()}
    return {'extension_bytes': total, 'extension_gzip_bytes': gz_total,
            'injected_every_page_gzip_bytes': gz['check.js'], 'injected_flagged_site_gzip_bytes': sum(gz.values())}


def check_sizes():
    s = sizes()
    problems = []
    if s['injected_flagged_site_gzip_bytes'] > 15 * 1024:
        problems.append('injected code is %d bytes compressed (limit 15 KB)' % s['injected_flagged_site_gzip_bytes'])
    if s['extension_bytes'] > 3 * 1024 * 1024:
        problems.append('extension is %d bytes (limit 3 MB with the list)' % s['extension_bytes'])
    return problems


CHECKS = [
    ('manifest: permissions, CSP, messaging', check_manifest),
    ('code: no unsafe patterns or unexpected addresses', check_code_rules),
    ('files: no links, keys or unexpected files', check_files),
    ('text: every text key exists and is used', check_text_keys),
    ('text: the backup copy has the same texts', check_text_copy),
    ('wording: never "safe", and amber never says "scam"', check_wording),
    ('evidence: every test that docs/EVIDENCE.md names exists', check_evidence),
    ('size: injected code and extension size', check_sizes),
]
