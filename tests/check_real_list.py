"""Optional: downloads today's real list once and runs LookTwice's own list
checks on it in Chrome. Contacts raw.githubusercontent.com, so it is not part
of the normal test run.

    python3 tests/check_real_list.py
"""
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e2e  # noqa: E402
from cdp import wait_until  # noqa: E402

req = urllib.request.Request(e2e.SOURCES[0], headers={'User-Agent': 'list-check/1.0 (python-urllib)'})
with urllib.request.urlopen(req, timeout=30) as res:
    body = res.read(6 * 1024 * 1024)
print('downloaded %d bytes from %s' % (len(body), e2e.SOURCES[0]))

r = e2e.Run()
r.browser = r.launch()
try:
    page = r.page('http://unit.test/tests/unit/runner.html')
    wait_until(lambda: page.eval('window.__results || null'), timeout=60)
    script = """
      (async () => {
        const { parseList } = await import('/extension/lib/listparse.js');
        const { LIMITS, LIST_INFO } = await import('/extension/lib/config.js');
        const text = %s;
        const t0 = performance.now();
        const r = parseList(text, { ...LIMITS, titlePrefix: LIST_INFO.titlePrefix, now: Date.now() });
        const ms = performance.now() - t0;
        return r.ok ? { ok: true, version: r.version, modified: new Date(r.modified).toISOString(), kept: r.domains.length, stats: r.stats, ms: Math.round(ms) } : r;
      })()""" % json.dumps(body.decode('utf-8'))
    print(json.dumps(page.eval(script), indent=2))
finally:
    r.browser.close()
    r.servers.close()
