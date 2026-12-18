"""Scores what tests/measure/visit.py recorded, with the extension's own code in Chrome.

    python3 tests/measure/report.py            numbers, and every site that got a caution
    python3 tests/measure/report.py --near     also sites that were one or two points away

Three ways: as shipped, without the popular-site exemption, and without any
exemption (popular sites and brands' own sites). The last two show how the
rules themselves do. Visiting again isn't needed after changing a score.
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import static_checks  # noqa: E402
from e2e import Run  # noqa: E402

CACHE = os.path.join(static_checks.REPO, 'tools', '.cache', 'measure')
GROUPS = ('popular', 'shops', 'shops-check', 'outlets', 'platforms')
WAYS = {'shipped': '/extension/lib/score.js', 'no popular exemption': '/tools/.cache/measure/v1/lib/score.js',
        'no exemption': '/tools/.cache/measure/v2/lib/score.js'}


def variants():
    """Copies of the scoring code with the exemptions switched off."""
    for name in ('v1', 'v2'):
        folder = os.path.join(CACHE, name)
        shutil.rmtree(folder, ignore_errors=True)
        for part in ('lib', 'data'):
            shutil.copytree(os.path.join(static_checks.REPO, 'extension', part), os.path.join(folder, part))
        with open(os.path.join(folder, 'data', 'popular.js'), 'w') as f:
            f.write(''.join("export const %s = () => '';\n" % n for n in ('TOP_SITES', 'BRANDLIKE_SITES', 'HIGHER_BAR_SITES')))
    path = os.path.join(CACHE, 'v2', 'lib', 'score.js')
    with open(path) as f:
        code = f.read()
    off = code.replace('brands().officialSites.has(domain)', 'false')
    assert off != code
    with open(path, 'w') as f:
        f.write(off)


def load(group):
    path = os.path.join(CACHE, 'results-%s.jsonl' % group)
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(line) for line in f]


def score(results):
    """Adds to each result the highest-scoring page for each way."""
    variants()
    run = Run()
    run.launch()
    page = run.page('http://unit.test/tests/unit/none')
    try:
        for way, module in WAYS.items():
            for start in range(0, len(results), 200):
                part = results[start:start + 200]
                jobs = [[[s['url'], s['features']] for s in r.get('seen', [])] for r in part]
                best = page.eval("""(async () => {
                    const { scorePage } = await import(%s);
                    return %s.map((pages) => pages.map(([url, f]) => ({ url, features: f, ...scorePage(new URL(url).hostname, f) }))
                      .sort((a, b) => b.amber - a.amber || b.points - a.points)[0] || null);
                })()""" % (json.dumps(module), json.dumps(jobs)), timeout=60)
                for r, b in zip(part, best):
                    r.setdefault('score', {})[way] = b
    finally:
        run.browser.close()
        run.servers.close()
        shutil.rmtree(run.tmp, ignore_errors=True)


def line(r, way):
    s = r['score'][way]
    extra = {k: v for s1 in s['signs'] for k, v in s1.items() if k != 'id'}
    return '   %2d  %-34s %s  %s  claims %s' % (s['points'], r['site'][:34], [x['id'] for x in s['signs']], extra, s['features']['claims'][:4])


def main():
    everything = {g: load(g) for g in GROUPS}
    score([r for rs in everything.values() for r in rs])
    for group, results in everything.items():
        ok = [r for r in results if r['outcome'] == 'ok']
        shops = [r for r in ok if r.get('seen')]
        outcomes = {}
        for r in results:
            outcomes[r['outcome']] = outcomes.get(r['outcome'], 0) + 1
        print('\n== %s: %d opened, %d measured, %d of them look like a shop  %s' % (group, len(results), len(ok), len(shops), outcomes))
        for way in WAYS:
            amber = [r for r in shops if r['score'][way]['amber']]
            print(' %-22s amber %d = %.2f%% of measured sites, %.2f%% of shops' % (
                way, len(amber), 100 * len(amber) / max(1, len(ok)), 100 * len(amber) / max(1, len(shops))))
            for r in amber:
                print(line(r, way))
        odd = [r['site'] for r in shops if bool(r.get('caution')) != r['score']['shipped']['amber']]
        print(' shown in Chrome but not scored here, or the other way round:', odd)
        if '--near' in sys.argv:
            print(' close:')
            for r in sorted(shops, key=lambda r: -r['score']['no exemption']['points']):
                s = r['score']['no exemption']
                if not s['amber'] and s['points'] >= 3:
                    print(line(r, 'no exemption'))


if __name__ == '__main__':
    main()
