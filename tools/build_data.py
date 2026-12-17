"""Builds LookTwice's fixed data files in extension/data/ from public sources.

    python3 tools/build_data.py            # uses tools/.cache, downloads what's missing
    python3 tools/build_data.py --refresh  # downloads everything again

The extension never downloads these files itself: they are snapshots that
ship with the code and change only when someone runs this tool and the
change is reviewed in a pull request.

Sources:
  - Public Suffix List, publicsuffix.org (MPL-2.0)
  - IANA RDAP bootstrap for domains, data.iana.org (public registry data)
  - Chrome UX Report top sites, via github.com/zakird/crux-top-lists
    (CrUX data by Google, CC BY 4.0)
  - Wikidata (CC0), query in tools/wikidata-brands.rq, plus tools/brands-extra.txt
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
CACHE = os.path.join(HERE, '.cache')
OUT = os.path.join(REPO, 'extension', 'data')
sys.path.insert(0, HERE)
import matching as m  # noqa: E402

UA = 'data-snapshot-builder/1.0 (python-urllib)'
SOURCES = {
    'psl': ('public_suffix_list.dat', 'https://publicsuffix.org/list/public_suffix_list.dat'),
    'rdap': ('rdap-dns.json', 'https://data.iana.org/rdap/dns.json'),
    'crux': ('crux-current.csv.gz', 'https://raw.githubusercontent.com/zakird/crux-top-lists/main/data/global/current.csv.gz'),
}
WIKIDATA = ('wikidata-brands.json', 'https://query.wikidata.org/sparql')

# Official "websites" that are really social profiles or big platforms.
NOT_A_BRAND_SITE = {
    'facebook.com', 'instagram.com', 'twitter.com', 'x.com', 'linkedin.com', 'youtube.com', 'tiktok.com',
    'pinterest.com', 'linktr.ee', 'wikipedia.org', 'wikimedia.org', 'google.com', 'amazon.com', 'ebay.com',
    'etsy.com', 'shopify.com', 'myshopify.com', 'wix.com', 'wixsite.com', 'squarespace.com', 'blogspot.com',
    'wordpress.com', 'tumblr.com', 'github.io', 'medium.com', 'vk.com', 'weibo.com', 'tmall.com', 'taobao.com',
    'jd.com', 'apple.com', 'archive.org', 'bit.ly', 'sites.google.com', 'business.site', 'about.me',
}
# Corporate words dropped from brand names ("Gap Inc." -> "Gap").
CORPORATE = re.compile(r"\b(inc|incorporated|corp|corporation|co|company|ltd|limited|llc|plc|group|holdings?|"
                       r"s\.?a|ag|gmbh|se|nv|bv|spa|s\.?p\.?a|ab|asa|oyj|kk|brands?|international|intl|"
                       r"retail|stores?|usa|us|uk)\b\.?", re.I)
MIN_TOKEN = 3


# ---- downloads --------------------------------------------------------------
def fetch(url, path, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={'User-Agent': UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=180) as res:
        body = res.read()
    with open(path, 'wb') as f:
        f.write(body)
    return body


def source(name, refresh):
    filename, url = SOURCES[name]
    path = os.path.join(CACHE, filename)
    if refresh or not os.path.exists(path):
        print('downloading', url)
        fetch(url, path)
    return path


def wikidata(refresh):
    filename, url = WIKIDATA
    path = os.path.join(CACHE, filename)
    if refresh or not os.path.exists(path):
        query = open(os.path.join(HERE, 'wikidata-brands.rq')).read()
        print('querying Wikidata')
        for attempt in range(4):
            try:
                body = fetch(url + '?format=json&query=' + urllib.parse.quote(query), path + '.raw',
                             headers={'Accept': 'application/sparql-results+json'})
                break
            except urllib.error.HTTPError as err:
                if err.code != 429 or attempt == 3:
                    raise
                print('  rate limited, waiting 70 s')
                time.sleep(70)
        rows = [{k: v['value'] for k, v in r.items()} for r in json.loads(body)['results']['bindings']]
        os.remove(path + '.raw')
        with open(path, 'w') as f:
            json.dump(rows, f)
    return path


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


# ---- public suffix list -----------------------------------------------------
class PSL:
    """The standard algorithm from publicsuffix.org, with the "*" default rule."""

    def __init__(self, text):
        self.rules = set()
        self.wild = set()
        self.exc = set()
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith('//'):
                continue
            rule = line.split()[0].encode('idna').decode('ascii') if not line.isascii() else line.split()[0]
            if rule.startswith('!'):
                self.exc.add(rule[1:])
            elif rule.startswith('*.'):
                self.wild.add(rule[2:])
            else:
                self.rules.add(rule)
        self.lines = sorted(['!' + r for r in self.exc] + ['*.' + r for r in self.wild] + list(self.rules))

    def suffix_len(self, labels):
        """Number of labels in the public suffix of a host split into labels."""
        best = 1
        n = len(labels)
        for i in range(n):
            cand = '.'.join(labels[i:])
            k = n - i
            if cand in self.exc:
                return k - 1
            if cand in self.rules and k > best:
                best = k
            if i + 1 < n and '.'.join(labels[i + 1:]) in self.wild and k > best:
                best = k
        return best

    def split(self, host):
        """(labels left of the suffix, suffix) or None if host is itself a suffix."""
        labels = host.split('.')
        k = self.suffix_len(labels)
        if k >= len(labels):
            return None
        return labels[:-k], '.'.join(labels[-k:])

    def registrable(self, host):
        s = self.split(host)
        return None if s is None else s[0][-1] + '.' + s[1]


def host_ok(host):
    return bool(host) and re.fullmatch(r'[a-z0-9.-]+', host) and '.' in host and not host.replace('.', '').isdigit()


# ---- brands -----------------------------------------------------------------
def name_tokens(name):
    text = unicodedata.normalize('NFKD', name)
    text = text.replace('&', ' and ').replace('+', ' plus ')
    text = re.sub(r"['’`´]", '', text)
    text = re.sub(r'\(.*?\)', ' ', text)
    text = CORPORATE.sub(' ', text)
    words = [w for w in re.split(r'[^0-9A-Za-z]+', text) if w]
    out = set()
    if words:
        joined = m.fold(''.join(words))
        out.add(joined)
        if words[0].lower() == 'the' and len(words) > 1:
            out.add(m.fold(''.join(words[1:])))
    return {t for t in out if len(t) >= MIN_TOKEN}


def display_name(name):
    text = CORPORATE.sub(' ', name)
    text = re.sub(r'\s+', ' ', re.sub(r'[,.]\s*$', '', text)).strip(' ,.')
    return text or name


def load_dictionary():
    words = set()
    for path in ('/usr/share/dict/words', '/usr/dict/words'):
        if os.path.exists(path):
            with open(path, encoding='utf-8', errors='ignore') as f:
                words = {w.strip() for w in f if w.strip() and w.strip().islower()}
            break
    if not words:
        sys.exit('A word list (/usr/share/dict/words) is needed to mark common-word brands.')
    return words


def read_extra():
    """tools/brands-extra.txt: "Display name | domain domain | token token" per line."""
    rows = []
    with open(os.path.join(HERE, 'brands-extra.txt'), encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = [p.strip() for p in line.split('|')]
            name, domains = parts[0], parts[1].split()
            tokens = parts[2].split() if len(parts) > 2 and parts[2] else []
            rows.append((name, domains, tokens))
    return rows


def build_brands(psl, rows, extra, rank, dictionary):
    """Brands whose official site is among Chrome's top million sites."""
    by_key = {}
    for r in rows:
        host = (urlsplit(r['site']).hostname or '').lower().rstrip('.')
        if not host_ok(host):
            continue
        reg = psl.registrable(host)
        if not reg or reg in NOT_A_BRAND_SITE or reg not in rank:
            continue
        key = r['item']
        e = by_key.setdefault(key, {'name': display_name(r['label']), 'domains': set(), 'tokens': set()})
        e['domains'].add(reg)
        e['tokens'] |= name_tokens(r['label'])
    for name, domains, tokens in extra:
        key = 'extra:' + name
        e = by_key.setdefault(key, {'name': name, 'domains': set(), 'tokens': set()})
        e['domains'] |= {psl.registrable(d) for d in domains}
        e['tokens'] |= set(tokens) | name_tokens(name)

    brands = []
    for e in by_key.values():
        tokens = set()
        for t in e['tokens']:
            if t in m.BAIT_WORDS or t.isdigit():
                continue
            tokens.add(t)
        # The official domain's own name is a token too ("francescas" from francescas.com).
        for d in e['domains']:
            s = psl.split(d)
            if s:
                lab = m.fold(s[0][-1])
                if len(lab) >= 4 and lab not in m.BAIT_WORDS:
                    tokens.add(lab)
        if not tokens or not e['domains']:
            continue
        brands.append({'name': e['name'], 'domains': sorted(e['domains']), 'tokens': sorted(tokens)})

    # Merge brands that share a display name and a token.
    merged = {}
    for b in brands:
        key = (b['name'].lower(), b['tokens'][0])
        if key in merged:
            merged[key]['domains'] = sorted(set(merged[key]['domains']) | set(b['domains']))
            merged[key]['tokens'] = sorted(set(merged[key]['tokens']) | set(b['tokens']))
        else:
            merged[key] = b
    brands = sorted(merged.values(), key=lambda b: (b['name'].lower(), b['domains'][0]))

    # A token is "common" if it is an everyday word or very short: such a
    # brand in an address counts less and needs the page to claim the brand.
    for b in brands:
        b['common'] = sorted(t for t in b['tokens'] if len(t) <= 4 or t in dictionary)
    return brands


# ---- popular sites ----------------------------------------------------------
def read_crux(path, psl):
    rank = {}
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            host = (urlsplit(row['origin']).hostname or '').lower()
            if not host_ok(host):
                continue
            reg = psl.registrable(host)
            if not reg:
                continue
            r = int(row['rank'])
            if r < rank.get(reg, 10 ** 9):
                rank[reg] = r
    return rank


class LookalikeIndex:
    def __init__(self, officials):
        self.exact = {}
        self.skel = {}
        self.dels = {}
        for off in officials:
            self.exact.setdefault(off, set()).add(off)
            self.skel.setdefault(m.skeleton(off), set()).add(off)
            if len(off) >= 6:
                for k in m.deletion_keys(off) | {off}:
                    self.dels.setdefault(k, set()).add(off)

    def candidates(self, folded):
        c = set(self.exact.get(folded, ())) | self.skel.get(m.skeleton(folded), set())
        for k in m.deletion_keys(folded) | {folded}:
            c |= self.dels.get(k, set())
        return c


def address_flags(host, psl, tokens, index):
    """(brand tokens in the address, look-alike official labels) for a host."""
    s = psl.split(host)
    if not s:
        return [], []
    labels, suffix = s
    tld = suffix.split('.')[-1]
    brands = m.brand_in_address(labels, tld, tokens)
    reg = labels[-1]
    folded = m.fold(m.unicode_label(reg))
    looks = m.lookalike(reg, sorted(index.candidates(folded))) if folded else []
    return brands, looks


# ---- output -----------------------------------------------------------------
HEADER = """// Generated by tools/build_data.py on {date}. Do not edit by hand.
// {about}
// Source: {source}
// License: {license}
// Source SHA-256: {sha}
"""


def write_module(name, about, source_desc, license_, sha, exports):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    lines = [HEADER.format(date=time.strftime('%Y-%m-%d'), about=about, source=source_desc, license=license_, sha=sha)]
    for key, value in exports:
        # JSON inside a JS string: parsed once with JSON.parse, never run as code.
        lines.append('export const %s = JSON.parse(%s);\n' % (key, json.dumps(json.dumps(value, separators=(',', ':'),
                                                                                         ensure_ascii=True))))
    with open(path, 'w') as f:
        f.write(''.join(lines))
    return path


def check_vectors(psl, brands_tokens, index):
    path = os.path.join(REPO, 'tests', 'unit', 'vectors.json')
    with open(path) as f:
        vectors = json.load(f)
    bad = []
    for case in vectors['registrable']:
        got = psl.registrable(case['host'])
        if got != case['want']:
            bad.append(('registrable', case, got))
    toks = set(vectors['tokens'])
    officials = vectors['officials']
    for case in vectors['address']:
        s = psl.split(case['host'])
        labels, suffix = s
        got_b = m.brand_in_address(labels, suffix.split('.')[-1], toks)
        got_l = m.lookalike(labels[-1], officials)
        if sorted(got_b) != sorted(case['brands']) or sorted(got_l) != sorted(case['lookalike']):
            bad.append(('address', case, (got_b, got_l)))
    if bad:
        for b in bad:
            print('VECTOR MISMATCH', b)
        sys.exit(1)
    print('vectors: %d registrable and %d address cases agree' % (len(vectors['registrable']), len(vectors['address'])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--refresh', action='store_true')
    args = ap.parse_args()
    os.makedirs(CACHE, exist_ok=True)

    psl_path = source('psl', args.refresh)
    psl = PSL(open(psl_path, encoding='utf-8').read())
    print('public suffix rules:', len(psl.lines))

    rank = read_crux(source('crux', args.refresh), psl)
    top10k = sorted(d for d, r in rank.items() if r <= 10000)
    print('popular sites: %d registrable domains, %d in the top 10,000 origins' % (len(rank), len(top10k)))

    rows = json.load(open(wikidata(args.refresh)))
    brands = build_brands(psl, rows, read_extra(), rank, load_dictionary())
    tokens = {t for b in brands for t in b['tokens']}
    officials = sorted({psl.split(d)[0][-1] for b in brands for d in b['domains'] if psl.split(d)}
                       - {t for b in brands for t in b['common']})
    official_domains = {d for b in brands for d in b['domains']}
    print('brands: %d, tokens: %d, official labels for look-alikes: %d' % (len(brands), len(tokens), len(officials)))

    index = LookalikeIndex([o for o in officials if len(o) >= 4])
    check_vectors(psl, tokens, index)

    # Popular sites that would otherwise get a brand or look-alike sign.
    t0 = time.time()
    brandlike = []
    for d in sorted(rank):
        if d in official_domains:
            continue
        b, l = address_flags(d, psl, tokens, index)
        if b or l:
            brandlike.append(d)
    print('popular sites exempt from brand signs: %d (%.0f s)' % (len(brandlike), time.time() - t0))

    rdap = json.load(open(source('rdap', args.refresh)))
    servers = {}
    for tlds, urls in rdap['services']:
        url = next((u for u in urls if u.startswith('https://')), None)
        if not url:
            continue
        url = url if url.endswith('/') else url + '/'
        for tld in tlds:
            servers[tld.lower()] = url
    hosts = sorted({urlsplit(u).hostname for u in servers.values()})
    print('RDAP: %d domain endings, %d servers' % (len(servers), len(hosts)))

    date = time.strftime('%Y-%m-%d')
    crux_sha = sha256(os.path.join(CACHE, SOURCES['crux'][0]))
    write_module('psl.js', 'Public Suffix List rules, used to find the registrable part of an address.',
                 SOURCES['psl'][1], 'MPL-2.0 (https://mozilla.org/MPL/2.0/)', sha256(psl_path),
                 [('PSL_RULES', '\n'.join(psl.lines))])
    write_module('popular.js',
                 "Chrome's most visited sites. TOP_SITES skip all caution checks; BRANDLIKE_SITES are "
                 'popular sites whose address looks like a brand name, so they never get a brand sign.',
                 SOURCES['crux'][1] + ' (Chrome UX Report, Google)', 'CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)',
                 crux_sha, [('TOP_SITES', '\n'.join(top10k)), ('BRANDLIKE_SITES', '\n'.join(brandlike))])
    write_module('brands.js',
                 'Brands that copycat shops imitate, with their official domains. "common" tokens are everyday '
                 'words and count only when the page also claims the brand.',
                 'Wikidata (tools/wikidata-brands.rq) and tools/brands-extra.txt; kept only if the official '
                 "site is among Chrome's top million sites", 'Wikidata: CC0. Additions: GPL-3.0, this project.',
                 sha256(os.path.join(CACHE, WIKIDATA[0])),
                 [('BRANDS', [[b['name'], b['domains'], b['tokens'], b['common']] for b in brands])])
    write_module('rdap.js', 'Which registry answers domain-age lookups for each domain ending (RDAP).',
                 SOURCES['rdap'][1] + ' (publication %s)' % rdap.get('publication', '?'),
                 'IANA registry data, public', sha256(os.path.join(CACHE, SOURCES['rdap'][0])),
                 [('RDAP_SERVERS', servers)])
    with open(os.path.join(OUT, 'rdap-hosts.txt'), 'w') as f:
        f.write('\n'.join(hosts) + '\n')
    for name in ('psl.js', 'popular.js', 'brands.js', 'rdap.js'):
        p = os.path.join(OUT, name)
        raw = open(p, 'rb').read()
        print('  %-12s %7d bytes, %6d gzipped' % (name, len(raw), len(gzip.compress(raw))))
    print('done', date)


if __name__ == '__main__':
    main()
