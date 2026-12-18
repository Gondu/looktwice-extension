"""Would the red warning hit popular, honest sites? No visits: it compares a
million popular addresses (CrUX) with today's scam list, without LookTwice's own
never-block set. Whether a match is a real scam has to be judged by hand.

    python3 tests/measure/red.py
"""
import csv
import gzip
import os
from urllib.parse import urlsplit

import sites

sites.download()
with open(os.path.join(sites.CACHE, 'measure', 'skip-fake.txt')) as f:
    listed = {line.strip(): 'fake' for line in f if line.strip() and line[0] != '#'}
rank = {}
with gzip.open(os.path.join(sites.CACHE, 'crux-current.csv.gz'), 'rt') as f:
    for origin, r in csv.reader(f):
        if r != 'rank':
            host = urlsplit(origin).hostname
            rank[host] = min(int(r), rank.get(host, 10 ** 9))
print('%d popular addresses, %d listed sites' % (len(rank), len(listed)))
for top in sorted(set(rank.values())):
    layer = [h for h, r in rank.items() if r == top]
    hits = sorted(h for h in layer if sites.on_list(h, listed))
    print('rank up to %7d: %d of %6d  %s' % (top, len(hits), len(layer), ' '.join(hits)))
