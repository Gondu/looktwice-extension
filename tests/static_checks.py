"""Checks that need no browser: permissions, security rules in the code,
text keys, sizes and secrets. Standard library only.

Each check returns a list of problems; an empty list means it passed.
"""
import gzip
import json
import os
import re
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
    (r'document\.cookie|localStorage|indexedDB', 'page storage'),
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


def check_manifest():
    m = manifest()
    problems = []
    if m.get('manifest_version') != 3:
        problems.append('manifest_version must be 3')
    if m.get('permissions') != EXPECTED_PERMISSIONS:
        problems.append('permissions changed: %r' % m.get('permissions'))
    if m.get('host_permissions') != EXPECTED_HOSTS:
        problems.append('host_permissions changed: %r' % m.get('host_permissions'))
    if 'optional_permissions' in m or 'optional_host_permissions' in m:
        problems.append('optional permissions are not expected')
    if m.get('externally_connectable') != {'ids': [], 'matches': []}:
        problems.append('externally_connectable must block every web page and extension')
    if m.get('content_scripts'):
        problems.append('no content script may run on every site in milestone 1')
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
    hosts = sorted('https://' + urlsplit(u).hostname for u in config_sources())
    if sorted(directives.get('connect-src', [])) != hosts:
        problems.append('CSP connect-src %r must equal the list hosts %r' % (directives.get('connect-src'), hosts))
    if 'unsafe' in csp or 'http:' in csp.replace('https:', ''):
        problems.append('CSP must not allow unsafe sources or plain http')
    if not re.fullmatch(r'[A-Za-z0-9+/=]{300,}', m.get('key', '')):
        problems.append('manifest key (public key for a fixed extension ID) is missing')
    return problems


def check_code_rules():
    problems = []
    for path in files('.js'):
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
    content = read(os.path.join(EXT, 'content', 'reminder.js'))
    if re.search(r'\bfetch\b|\.src\s*=|createElement\([\'"](?:script|iframe|img|link)', content):
        problems.append('the reminder script must not load anything')
    for path in files('.html'):
        html = read(path)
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
        dirs[:] = [d for d in dirs if d != '.git']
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


def check_text_keys():
    keys = message_keys()
    used = set()
    for path in files():
        if not path.endswith(('.js', '.html', '.json')) or path.endswith('messages.json'):
            continue
        text = strip_comments(read(path)) if path.endswith('.js') else read(path)
        used |= set(re.findall(r'__MSG_(\w+)__', text))
        used |= set(re.findall(r'data-i18n(?:-title)?="([\w-]+)"', text))
        used |= set(re.findall(r'data-title-key="([\w-]+)"', text))
        used |= set(re.findall(r"\bt\('([\w-]+)'", text))
        used |= set(re.findall(r"getMessage\('([\w-]+)'", text))
        used |= set(re.findall(r"'(popup[A-Z]\w*)'", text))
    for status in ('updated', 'unchanged', 'failed', 'rejected', 'held'):
        used.add('check_' + status)
    for reason in ('list_old', 'list_unreachable', 'access_lost'):
        used |= {'notice_%s_heading' % reason, 'notice_%s_text' % reason}
    missing = sorted(used - keys)
    unused = sorted(keys - used)
    problems = ['text key %r has characters Chrome refuses' % k for k in sorted(keys) if not re.fullmatch(r'[A-Za-z0-9_]+', k)]
    problems += ['missing text key: %s' % k for k in missing]
    problems += ['unused text key: %s' % k for k in unused]
    return problems


def sizes():
    total = 0
    gz_total = 0
    for path in files():
        with open(path, 'rb') as f:
            data = f.read()
        total += len(data)
        gz_total += len(gzip.compress(data, 9))
    with open(os.path.join(EXT, 'content', 'reminder.js'), 'rb') as f:
        injected = f.read()
    return {'extension_bytes': total, 'extension_gzip_bytes': gz_total,
            'injected_bytes': len(injected), 'injected_gzip_bytes': len(gzip.compress(injected, 9))}


def check_sizes():
    s = sizes()
    problems = []
    if s['injected_gzip_bytes'] > 15 * 1024:
        problems.append('injected code is %d bytes compressed (limit 15 KB)' % s['injected_gzip_bytes'])
    if s['extension_bytes'] > 3 * 1024 * 1024:
        problems.append('extension is %d bytes (limit 3 MB with the list)' % s['extension_bytes'])
    return problems


CHECKS = [
    ('manifest: permissions, CSP, messaging', check_manifest),
    ('code: no unsafe patterns or unexpected addresses', check_code_rules),
    ('files: no links, keys or unexpected files', check_files),
    ('text: every text key exists and is used', check_text_keys),
    ('size: injected code and extension size', check_sizes),
]
