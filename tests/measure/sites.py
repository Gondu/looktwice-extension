"""Builds the lists of real sites that tests/measure/visit.py opens.

    python3 tests/measure/sites.py      (the first run downloads its sources to tools/.cache/measure/)

popular.txt  random sites from Chrome's top million (CrUX), in four layers
shops.txt    independent shops with a website from OpenStreetMap, 14 cities
shops-check.txt  more of them, opened only after the rules were changed
outlets.txt  known outlets, factory stores and discounters, chosen by hand

Sites on scam, phishing, adult, gambling or piracy lists are left out before
anything is opened, so this says nothing about red warnings: that is measured
separately, on all addresses (see red.py).
"""
import csv
import gzip
import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
CACHE = os.path.join(REPO, 'tools', '.cache')
sys.path.insert(0, os.path.join(REPO, 'tools'))
import build_data  # noqa: E402

LAYERS = {1000: 500, 10000: 450, 100000: 550, 1000000: 700}  # how many from each part of the ranking
SHOPS = 650
PLATFORMS = {'facebook.com', 'instagram.com', 'etsy.com', 'google.com', 'linktr.ee', 'business.site', 'wixsite.com', 'yelp.com',
             'square.site', 'wordpress.com', 'blogspot.com', 'weebly.com', 'myshopify.com', 'ebay.com', 'amazon.com', 'tumblr.com', 'goo.gl', 'bit.ly'}
NOTE = '# Built by tests/measure/sites.py.%s\n'
UA = {'User-Agent': 'shop-sample/1.0 (python-urllib)'}
HAGEZI = 'https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/%s-onlydomains.txt'
SKIP = {**{name: HAGEZI % name for name in ('fake', 'tif', 'nsfw', 'gambling', 'anti.piracy')},
        'jarelllama': 'https://raw.githubusercontent.com/jarelllama/Scam-Blocklist/main/lists/wildcard_domains/scams.txt'}
SHOP_TYPES = re.compile('^(?:antiques|art|baby_goods|bag|bicycle|books|boutique|candles|chocolate|clothes|coffee|collector|cosmetics|craft|'
                        'electronics|fabric|fishing|furniture|games|garden_centre|gift|herbalist|hobby|houseware|interior_decoration|jewelry|'
                        'kitchen|leather|model|music|musical_instrument|outdoor|perfumery|pet|photo|second_hand|sewing|shoes|spices|sports|'
                        'stationery|surf|tea|tobacco|toys|watches|wine|wool)$')
# South, west, north, east. For the published numbers the free server left out
# about a quarter of Amsterdam and of Lyon.
CITIES = {
    'Portland OR': (45.43, -122.80, 45.62, -122.52), 'Asheville': (35.50, -82.65, 35.66, -82.45), 'Burlington VT': (44.40, -73.28, 44.52, -73.10),
    'Austin': (30.18, -97.85, 30.42, -97.65), 'Madison WI': (43.02, -89.50, 43.14, -89.28), 'Seattle': (47.54, -122.42, 47.70, -122.25),
    'Toronto': (43.62, -79.48, 43.72, -79.30), 'Halifax': (44.60, -63.70, 44.70, -63.52), 'Bristol': (51.42, -2.66, 51.50, -2.53),
    'Edinburgh': (55.92, -3.25, 55.98, -3.13), 'Dublin': (53.32, -6.32, 53.37, -6.20), 'Melbourne': (-37.86, 144.90, -37.76, 145.04),
    'Amsterdam': (52.35, 4.85, 52.39, 4.94), 'Lyon': (45.73, 4.80, 45.79, 4.88)}


def save(path, data):
    """Writes a whole file or nothing, so a stopped run never leaves half a file."""
    with open(path + '.new', 'wb') as f:
        f.write(data)
    os.replace(path + '.new', path)


def download():
    folder = os.path.join(CACHE, 'measure')
    os.makedirs(folder, exist_ok=True)
    for name, url in SKIP.items():
        path = os.path.join(folder, 'skip-%s.txt' % name)
        if not os.path.exists(path):
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=100) as res:
                save(path, res.read())
    path = os.path.join(folder, 'osm-shops.json')
    if os.path.exists(path):
        return
    shops = []
    for city, box in CITIES.items():
        query = '[out:json][timeout:60];nwr["shop"]["website"][!"brand"](%s);out tags;' % ','.join(map(str, box))
        req = urllib.request.Request('https://overpass-api.de/api/interpreter', urllib.parse.urlencode({'data': query}).encode(), UA)
        with urllib.request.urlopen(req, timeout=90) as res:
            tags = [e['tags'] for e in json.load(res)['elements']]
        shops += [{'name': t.get('name', ''), 'shop': t['shop'], 'site': t['website'], 'city': city} for t in tags if SHOP_TYPES.match(t['shop'])]
        time.sleep(10)  # a free public server
    save(path, json.dumps(shops).encode())


def skip_lists():
    skip = {}
    for name in SKIP:
        with open(os.path.join(CACHE, 'measure', 'skip-%s.txt' % name)) as f:
            for line in f:
                if line[0] != '#' and line.strip():
                    skip.setdefault(line.strip(), name)
    return skip


def on_list(host, skip):
    parts = host.split('.')
    return next((skip[d] for d in ('.'.join(parts[i:]) for i in range(len(parts) - 1)) if d in skip), None)


def write(name, note, sites):
    with open(os.path.join(HERE, name), 'w') as f:
        f.write(NOTE % note + ''.join(s + '\n' for s in sites))
    print('%s: %d sites' % (name, len(sites)))


def main():
    download()
    skip = skip_lists()
    with open(os.path.join(CACHE, 'public_suffix_list.dat')) as f:
        psl = build_data.PSL(f.read())
    rank = {}
    with gzip.open(os.path.join(CACHE, 'crux-current.csv.gz'), 'rt') as f:
        for origin, r in csv.reader(f):
            if r != 'rank':
                host = urlsplit(origin).hostname
                rank[host] = min(int(r), rank.get(host, 10 ** 9))
    pick = random.Random(4)
    left_out = {}

    def allowed(host):
        why = on_list(host, skip)
        if why:
            left_out[why] = left_out.get(why, 0) + 1
        return not why

    popular, best = [], {}
    for host, r in rank.items():  # one address per site, at its best rank
        domain = psl.registrable(host)
        if domain and (domain not in best or r < best[domain][0]):
            best[domain] = (r, host)
    floor = 0
    for top, count in LAYERS.items():
        layer = sorted(host for r, host in best.values() if floor < r <= top)
        pick.shuffle(layer)
        chosen = []
        for host in layer:
            if len(chosen) == count:
                break
            if allowed(host):
                chosen.append('%s %d' % (host, top))
        popular += chosen
        floor = top
    random.Random(1).shuffle(popular)  # so that a part of the list is a fair sample too
    write('popular.txt', ' Ranking: Chrome UX Report by Google, CC BY 4.0.', popular)

    with open(os.path.join(CACHE, 'measure', 'osm-shops.json')) as f:
        found = json.load(f)
    seen = {}
    for shop in found:
        site = shop['site'].split(';')[0].strip()
        try:
            host = (urlsplit(site if '://' in site else 'https://' + site).hostname or '').lower()
        except ValueError:
            continue
        domain = psl.registrable(host) if build_data.host_ok(host) else None
        if domain and domain not in PLATFORMS:
            seen.setdefault(domain, []).append((host, shop['shop'], shop['city']))
    small = [places[0] for domain, places in sorted(seen.items())
             if len(places) <= 2 and best.get(domain, (10 ** 9,))[0] > 100000]  # not a chain, not a big site
    red = [(host, on_list(host, skip)) for host, _, _ in small if on_list(host, skip)]
    print('shops on a list, judge these by hand:', red)
    pick.shuffle(small)
    shops = [host for host, _, _ in small if allowed(host)]
    print('independent shops to choose from:', len(shops))
    for name, part in (('shops.txt', shops[:SHOPS]), ('shops-check.txt', shops[SHOPS:2 * SHOPS])):
        write(name, ' Data © OpenStreetMap contributors, ODbL 1.0.', part)

    with open(os.path.join(HERE, 'outlet-candidates.txt')) as f:
        outlets = list(dict.fromkeys(f.read().split()))
    print('outlets on a list, judge these by hand:', [(s, on_list(s.split('/')[0], skip)) for s in outlets if on_list(s.split('/')[0], skip)])
    write('outlets.txt', ' Chosen by hand.', ['https://' + s if '/' in s else s for s in outlets if allowed(s.split('/')[0])])
    print('left out because of a list:', left_out)


if __name__ == '__main__':
    main()
