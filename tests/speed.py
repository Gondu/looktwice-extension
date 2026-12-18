"""Speed of ordinary pages with and without LookTwice, at a 4x CPU slowdown.

One Chrome, two profiles: the normal one has LookTwice, the other is a fresh
private one, where extensions don't run. They take turns loading the same
local pages, so anything else the computer does affects both. Run it alone.
"""
import json
import os
import shutil
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cdp import Page, wait_until  # noqa: E402
from e2e import EXT_ID, FILLER, LISTED, Run, make_list  # noqa: E402
import static_checks  # noqa: E402

SLOWDOWN = 4
NORMAL = ('small page, normal speed', 'http://normal-shop.test/')
ROUNDS = 40
PAGES = [('small page', 'http://normal-shop.test/'), ('long article', 'http://article.test/'), ('shop with 400 products', 'http://big-shop.test/')]
# From the first byte to the end of loading, so the test server's own speed doesn't count.
TIMING = "(() => { const n = performance.getEntriesByType('navigation')[0]; return n.loadEventEnd ? n.loadEventEnd - n.responseStart : 0; })()"


def main():
    r = Run()
    print('Speed at a %dx CPU slowdown, %d loads per page' % (SLOWDOWN, ROUNDS), flush=True)
    try:
        b = r.browser = r.launch()
        r.set_list(0, make_list(time.time() - 3600, FILLER + LISTED))
        assert b.send('Extensions.loadUnpacked', {'path': os.path.join(static_checks.REPO, 'extension')})['id'] == EXT_ID
        wait_until(lambda: len((r.storage().get('list') or {}).get('domains', [])) > 9000, timeout=30, what='list')

        def worlds(tab):
            return [e['params']['context']['id'] for e in b.events('Runtime.executionContextCreated')
                    if e.get('sessionId') == tab.session and e['params']['context'].get('name') == 'LookTwice']

        def measure():
            out = {}
            private = b.send('Target.createBrowserContext')['browserContextId']
            tabs = [(False, Page(b, context=private)), (True, Page(b))]
            for _, tab in tabs:
                tab.send('Emulation.setCPUThrottlingRate', {'rate': SLOWDOWN})
            for name, url in PAGES + [NORMAL]:
                if (name, url) == NORMAL:
                    for _, tab in tabs:
                        tab.send('Emulation.setCPUThrottlingRate', {'rate': 1})
                load, check = {False: [], True: []}, []
                for i in range(ROUNDS + 3):
                    for with_ext, tab in (tabs if i % 2 else reversed(tabs)):
                        tab.goto('%s?run=%d' % (url, i))
                        ms = wait_until(lambda: tab.eval(TIMING), interval=0.02, what='load')
                        if i < 3:
                            continue  # warm-up
                        load[with_ext].append(ms)
                        if with_ext:
                            expr = "(l => l.runs ? l.ms / l.runs : 0)(globalThis[Symbol.for('looktwice')])"
                            check.append(wait_until(lambda: tab.send('Runtime.evaluate', {'contextId': worlds(tab)[-1], 'returnByValue': True,
                                                    'expression': expr})['result']['value'], interval=0.02, what='page check'))
                pairs = [w - o for o, w in zip(load[False], load[True])]
                q = statistics.quantiles(pairs, n=4)
                out[name] = {'load ms without': round(statistics.median(load[False]), 1), 'load ms with': round(statistics.median(load[True]), 1),
                             'difference (median of pairs)': round(q[1], 1), 'middle half of differences': [round(q[0], 1), round(q[2], 1)],
                             'page check ms (after load, when idle)': round(statistics.median(check), 1), 'slowest check': round(max(check), 1)}
            assert worlds(tabs[1][1]) and not worlds(tabs[0][1]), 'LookTwice must run in exactly one of the two profiles'
            for _, tab in tabs:
                tab.close()
            # Generous limits, so a busy CI machine doesn't fail at random; the numbers are printed.
            for name, m in out.items():
                assert m['difference (median of pairs)'] < 50, (name, m)
                assert m['page check ms (after load, when idle)'] < 100, (name, m)
            return out
        r.check('speed: page loads and the page check at a %dx CPU slowdown' % SLOWDOWN, measure)
    finally:
        if r.browser:
            r.browser.close()
        r.servers.close()
        shutil.rmtree(r.tmp, ignore_errors=True)
    return r


if __name__ == '__main__':
    run = main()
    sys.exit(0 if all(x['ok'] for x in run.results) else 1)
