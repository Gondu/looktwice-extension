"""Web addresses only, no visits. Three questions, for use before and after a rule change:

1. Do honest shops' addresses look like brand copies by accident? It scores every
   independent shop found on OpenStreetMap as if its page named no contact at all.
2. How many sites on the scam list have an address that uses a brand's name? Its
   page is taken to show the same name, as copies do, and no contact details.
3. If someone copied each brand on typical fake addresses ("brand-outlet.com"),
   how many copies would be noticed? Once for a crude copy (big discounts, no
   contact details) and once for a careful one (normal prices, a phone number and
   a company name).

    python3 tests/measure/addresses.py
"""
import json
import os
import shutil
import sys
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
from e2e import Run  # noqa: E402
import report  # noqa: E402
import sites  # noqa: E402

with open(os.path.join(report.CACHE, 'osm-shops.json')) as f:
    found = json.load(f)
shops = {}
for shop in found:
    url = shop['site'].split(';')[0].strip()
    try:
        host = (urlsplit(url if '://' in url else 'https://' + url).hostname or '').lower()
    except ValueError:
        continue
    if sites.build_data.host_ok(host) and not any(host == p or host.endswith('.' + p) for p in sites.PLATFORMS):
        shops[host] = shop['name']
with open(os.path.join(report.CACHE, 'skip-fake.txt')) as f:
    fakes = [line.strip() for line in f if line.strip() and line[0] != '#']
report.variants()
run = Run()
run.launch()
try:
    page = run.page('http://unit.test/tests/unit/none')
    for way, module in report.WAYS.items():
        res = page.eval("""(async () => {
            const { scorePage } = await import(%s);
            const bare = { payment: false, cut: false, discounts: 0, deep: 0, closing: false, risky: false, safe: false, deadSocial: 2, phone: false, street: false, company: false, webmail: true };
            return %s.map(([host, name]) => ({ host, name, ...scorePage(host, { ...bare, claims: [name.slice(0, 100)] }) })).filter((r) => r.signs.some((s) => ['address', 'identity'].includes(
              { brandAddress: 'address', commonBrandAddress: 'address', lookalike: 'address', claimsBrand: 'identity' }[s.id])));
        })()""" % (json.dumps(module), json.dumps(list(shops.items()))), timeout=60)
        amber = [r for r in res if r['amber']]
        print('%s: %d of %d shops have a brand sign, %d could get a caution' % (way, len(res), len(shops), len(amber)))
        if way == 'shipped':
            for r in res:
                print('  ', 'AMBER' if r['amber'] else '     ', r['points'], r['host'], '|', r['name'], '|', [(s['id'], s.get('brand'), s.get('site')) for s in r['signs'] if s.get('brand')])
    caught = page.eval("""(async () => {
        const { scorePage } = await import(%s);
        const { splitHost } = await import('/extension/lib/address.js');
        const bare = { payment: false, cut: false, discounts: 0, deep: 0, closing: false, risky: false, safe: false, deadSocial: 0, phone: false, street: false, company: false, webmail: false };
        const out = {};
        for (const host of %s) {
            const own = splitHost(host)?.labels.at(-1);
            if (!own) continue;
            const { amber, signs } = scorePage(host, { ...bare, claims: [own.replaceAll('-', ' ')] });
            if (amber) out[host] = signs.filter((s) => s.brand).map((s) => s.id + ' ' + s.brand).join(', ');
        }
        return out;
    })()""" % (json.dumps(report.WAYS['shipped']), json.dumps(fakes)), timeout=60)
    print('%d of %d listed scam sites would also get the caution from their address and name alone' % (len(caught), len(fakes)))
    with open(os.path.join(report.CACHE, sys.argv[1] if sys.argv[1:] else 'caught.json'), 'w') as f:
        json.dump(caught, f, indent=1, sort_keys=True)
    copies = page.eval("""(async () => {
        const base = %s;
        const { scorePage } = await import(base);
        const { BRANDS } = await import(base.replace('lib/score.js', 'data/brands.js'));
        const crude = { payment: false, cut: false, discounts: 20, deep: 18, closing: false, risky: false, safe: false, deadSocial: 2, phone: false, street: false, company: false, webmail: false };
        const careful = { ...crude, discounts: 0, deep: 0, deadSocial: 0, phone: true, company: true };
        const shapes = { 'brand-outlet.com': (t) => t + '-outlet.com', 'brandsale.shop': (t) => t + 'sale.shop', 'brandonlinestore.com': (t) => t + 'onlinestore.com', 'random address': () => 'qkvortel.com' };
        const out = {};
        for (const line of BRANDS().split('\\n')) {
            const [name, , tokens] = line.split('\\t');
            const token = tokens.split(' ').find((t) => t.length >= 4);
            if (!token) continue;
            for (const [shape, make] of Object.entries(shapes)) {
                const o = out[shape] ||= { copies: 0, crude: 0, careful: 0 };
                o.copies += 1;
                o.crude += scorePage(make(token), { ...crude, claims: [token] }).amber;
                o.careful += scorePage(make(token), { ...careful, claims: [token] }).amber;
            }
        }
        return out;
    })()""" % json.dumps(report.WAYS['shipped']), timeout=60)
    for shape, n in copies.items():
        print('copies on %-22s of %d: crude %.1f%% noticed, careful %.1f%%' % (shape, n['copies'], 100 * n['crude'] / n['copies'], 100 * n['careful'] / n['copies']))
finally:
    run.browser.close()
    run.servers.close()
    shutil.rmtree(run.tmp, ignore_errors=True)
