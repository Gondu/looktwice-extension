"""Optional: asks real domain registries for the age of well-known domains, through
LookTwice's own code, permissions and content rules in Chrome. This is what the
"Check domain age" button does. It contacts the registries below, so it is not
part of the normal test run.

    python3 tests/check_registries.py
"""
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cdp import wait_until  # noqa: E402
from e2e import EXT_ID, FILLER, LIST_HOSTS, Run, make_list  # noqa: E402
import static_checks  # noqa: E402

# Endings that shops and scam shops often use, with a long-known domain for each.
DOMAINS = ['google.com', 'example.net', 'wikipedia.org', 'google.shop', 'google.store', 'google.online', 'google.top', 'google.xyz', 'google.site',
           'google.vip', 'google.club', 'google.info', 'google.biz', 'google.co.uk', 'google.fr', 'google.nl', 'google.ca', 'google.com.au',
           'google.app', 'google.us', 'google.de', 'google.eu', 'google.it', 'google.es', 'google.ch', 'google.at', 'google.ie', 'google.be']

with open(os.path.join(static_checks.REPO, 'extension', 'data', 'rdap.js')) as f:
    servers = re.findall(r'https://([a-z0-9.-]+)/?[^ ]* ', f.read())
r = Run()
try:
    # The test browser reaches nothing but the registries.
    rules = ['MAP %s 127.0.0.1:%d' % (h, r.servers.port) for h in LIST_HOSTS] + ['EXCLUDE ' + h for h in sorted(set(servers))] + ['MAP * ~NOTFOUND']
    b = r.launch(extra_args=['--host-resolver-rules=' + ', '.join(rules)])
    r.set_list(0, make_list(time.time() - 3600, FILLER), etag='"v1"')
    assert b.send('Extensions.loadUnpacked', {'path': os.path.join(static_checks.REPO, 'extension')})['id'] == EXT_ID
    wait_until(lambda: r.storage().get('list'), timeout=20, what='list')
    page = r.page('chrome-extension://%s/pages/options.html' % EXT_ID)
    answers = page.eval("""(async () => {
      const { ageLookupUrl, registrationTime } = await import('/lib/rdap.js');
      return Promise.all(%s.map(async (domain) => {
        const url = ageLookupUrl(domain);
        if (!url) return [domain, 'no lookup service', ''];
        try {
          const res = await fetch(url, { credentials: 'omit', referrerPolicy: 'no-referrer', headers: { Accept: 'application/rdap+json' }, signal: AbortSignal.timeout(10000) });
          const time = registrationTime(await res.text(), domain);
          return [domain, time ? new Date(time).toISOString().slice(0, 10) : 'no date (status ' + res.status + ')', new URL(url).hostname];
        } catch (e) { return [domain, 'failed: ' + e.message, new URL(url).hostname]; }
      }));
    })()""" % json.dumps(DOMAINS), timeout=40)
    for row in answers:
        print('%-16s %-28s %s' % tuple(row))
finally:
    r.browser and r.browser.close()
    r.servers.close()
    shutil.rmtree(r.tmp, ignore_errors=True)
