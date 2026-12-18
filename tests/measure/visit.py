"""Optional: opens real websites with LookTwice installed and records what it does.

    python3 tests/measure/visit.py shops          the sites in tests/measure/shops.txt
                                                  (also: shops-check, outlets, platforms)
    python3 tests/measure/visit.py popular 200    the next 200 that aren't done yet

It behaves like a polite visitor: a few pages per site, no clicks, no typing,
no pictures. It doesn't hide that it's an automated browser: a site that
refuses it, or whose robots.txt says no, is counted as "not measured".
Results go to tools/.cache/measure/ and are never committed. A run that was
stopped continues where it left off. tests/measure/report.py scores them.
"""
import json
import os
import queue
import re
import shutil
import signal
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import urllib.robotparser
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from cdp import Browser, CDPError, find_chrome, wait_until  # noqa: E402
import static_checks  # noqa: E402
from e2e import BLOCKED, EXT, EXT_ID  # noqa: E402

CACHE = os.path.join(static_checks.REPO, 'tools', '.cache', 'measure')
TABS = int(os.environ.get('TABS', 14))
REFUSED = re.compile(r'just a moment|attention required|access (?:to this page has been )?denied|are you (?:a )?(?:human|robot)|'
                     r'verif(?:y|ying) (?:you|your)|security check|captcha|pardon our interruption|request blocked|//siteclosed\.|bot detection|403 forbidden', re.I)
# Two more pages of a shop: its sale page and one list of products.
MORE = r"""(() => {
  const site = location.hostname.replace(/^www\./, '');
  const links = [...document.querySelectorAll('a[href]')].slice(0, 3000).filter((a) => /^https?:$/.test(a.protocol)
    && (a.hostname === location.hostname || a.hostname.endsWith('.' + site) || a.hostname === site)
    && a.pathname.length > 1 && a.pathname !== location.pathname
    && !/log-?in|sign-?in|account|cart|basket|checkout|wishlist|\.(?:pdf|jpe?g|png|zip)$/i.test(a.pathname));
  const pick = (re) => links.find((a) => re.test(a.pathname)) || links.find((a) => re.test(a.textContent.slice(0, 60)));
  const sale = pick(/\b(?:sale|clearance|outlet|specials?|soldes?|aktion|angebote|reduziert|aanbieding|uitverkoop)\b/i);
  const list = pick(/\b(?:collections?|categor(?:y|ies)|shop|products?|store|catalogu?e?|produkte?|produits?|boutique|winkel)\b/i);
  return [...new Set([sale, list].filter(Boolean).map((a) => a.href.split('#')[0]))];
})()"""
STATE = """JSON.stringify({status: performance.getEntriesByType('navigation')[0]?.responseStatus ?? 0,
  title: document.title.slice(0, 120), text: (document.body?.innerText || '').length, lang: document.documentElement.lang.slice(0, 10)})"""


def robots_allow(url):
    parts = urlsplit(url)
    req = urllib.request.Request('%s://%s/robots.txt' % (parts.scheme, parts.netloc), headers={'User-Agent': 'site-check/1.0 (python-urllib)'})
    try:
        with urllib.request.urlopen(req, timeout=8) as res:
            lines = res.read(300000).decode('utf-8', 'replace').splitlines()
    except Exception:
        return True  # no readable rules
    rules = urllib.robotparser.RobotFileParser()
    rules.parse(lines)
    return rules.can_fetch('*', url)


class Visitor:
    def __init__(self):
        self.tmp = tempfile.mkdtemp(prefix='looktwice-measure-')
        args = [find_chrome(), '--headless', '--remote-debugging-pipe', '--enable-unsafe-extension-debugging',
                '--user-data-dir=' + os.path.join(self.tmp, 'profile'), '--no-first-run', '--no-default-browser-check',
                '--disable-background-networking', '--disable-component-update', '--disable-sync', '--mute-audio',
                '--disable-default-apps', '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
                '--disable-backgrounding-occluded-windows', '--deny-permission-prompts', '--blink-settings=imagesEnabled=false',
                '--disable-features=Translate,OptimizationHints,MediaRouter', '--window-size=1280,900', 'about:blank']
        b = self.b = Browser(args, os.path.join(self.tmp, 'chrome.log'))
        b.send('Browser.setDownloadBehavior', {'behavior': 'deny'})
        b.on('Page.javascriptDialogOpening', lambda _p, sid: b.post('Page.handleJavaScriptDialog', {'accept': True}, session=sid))
        copy = os.path.join(self.tmp, 'extension')  # so that editing the project doesn't disturb a long run
        shutil.copytree(os.path.join(static_checks.REPO, 'extension'), copy)
        assert b.send('Extensions.loadUnpacked', {'path': copy})['id'] == EXT_ID
        worker = wait_until(lambda: [t for t in b.send('Target.getTargets')['targetInfos']
                                     if t['type'] == 'service_worker' and t['url'].startswith(EXT + '/')], what='worker')[0]
        self.worker = b.send('Target.attachToTarget', {'targetId': worker['targetId'], 'flatten': True})['sessionId']
        wait_until(lambda: self.sw('typeof chrome') == 'object', what='worker ready')
        # Listens along with LookTwice; it changes nothing.
        self.sw("""globalThis.seen = []; chrome.runtime.onMessage.addListener((m, s) => {
            if (m?.type === 'page:features') seen.push({url: s.url, features: m.features}); }); 1""")
        self.listed = wait_until(lambda: self.sw('chrome.storage.local.get("list").then(({list}) => list?.domains.length)'), timeout=60, what='scam list')

    def sw(self, expr):
        res = self.b.send('Runtime.evaluate', {'expression': expr, 'awaitPromise': True, 'returnByValue': True}, session=self.worker)
        if 'exceptionDetails' in res:
            raise CDPError('worker threw: %r' % res['exceptionDetails'])
        return res['result'].get('value')

    def open(self, session, url):
        """Opens a page and waits until LookTwice has checked it twice. Returns what loaded, or an error."""
        mark = self.b.mark()
        try:
            res = self.b.send('Page.navigate', {'url': url}, session=session, timeout=20)
        except CDPError:
            return {'error': 'no answer in 20 seconds'}
        if res.get('errorText'):
            return {'error': res['errorText']}
        try:
            self.b.wait_event('Page.loadEventFired', since=mark, session=session, timeout=18)
        except CDPError:
            pass  # very slow pages are checked as far as they got
        state = json.loads(self.evaluate(session, STATE))
        if state['status'] >= 400:
            return state
        time.sleep(5.2)  # LookTwice looks once when idle and once 3 seconds later
        return {**json.loads(self.evaluate(session, STATE)), 'status': state['status']}

    def evaluate(self, session, expr):
        return self.b.send('Runtime.evaluate', {'expression': expr, 'returnByValue': True}, session=session, timeout=12)['result'].get('value')

    def visit(self, url, deep):
        out = {'site': url, 'pages': [], 'outcome': 'ok'}
        start = url if '://' in url else 'https://%s/' % url
        if not robots_allow(start):
            return {**out, 'outcome': 'robots.txt says no'}
        target = self.b.send('Target.createTarget', {'url': 'about:blank'})['targetId']
        try:
            session = self.b.send('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']
            self.b.send('Page.enable', session=session)
            at = lambda: self.b.send('Target.getTargetInfo', {'targetId': target})['targetInfo']['url']
            todo = [start]
            while todo:
                page = self.open(session, todo.pop(0))
                page['url'] = at()
                out['pages'].append(page)
                if len(out['pages']) == 1:
                    if page.get('error'):
                        return {**out, 'outcome': 'unreachable'}
                    if page['url'].startswith(BLOCKED):
                        return {**out, 'outcome': 'red'}
                    if page['status'] >= 400 or REFUSED.search(page['title'] + ' ' + page['url']):
                        return {**out, 'outcome': 'refused or error page'}
                    if page['text'] < 50:
                        return {**out, 'outcome': 'empty page'}
                    host = urlsplit(page['url']).hostname
                    if deep or self.seen(host):
                        todo = (self.evaluate(session, MORE) or [])[:2 if deep else 1]
            hosts = {urlsplit(p['url']).hostname for p in out['pages'] if p.get('url', '').startswith('http')}
            out['seen'] = [s for h in hosts for s in self.seen(h)]
            out['caution'] = self.sw('''chrome.storage.session.get('cautions').then(({cautions = {}}) =>
                Object.entries(cautions).find(([domain]) => %s.some((h) => h === domain || h.endsWith('.' + domain)))?.[1].signs || null)''' % json.dumps(sorted(hosts)))
            return out
        finally:
            try:
                self.b.send('Target.closeTarget', {'targetId': target}, timeout=5)
            except CDPError:
                pass

    def seen(self, host):
        return self.sw('seen.filter((s) => new URL(s.url).hostname === %s)' % json.dumps(host))

    def close(self):
        self.b.close()
        shutil.rmtree(self.tmp, ignore_errors=True)


def main(group, limit=10 ** 6):
    with open(os.path.join(HERE, group + '.txt')) as f:
        sites = [line.split()[0] for line in f if line.strip() and not line.startswith('#')]
    path = os.path.join(CACHE, 'results-%s.jsonl' % group)
    done = {json.loads(line)['site'] for line in open(path)} if os.path.exists(path) else set()
    jobs = queue.Queue()
    for site in [s for s in sites if s not in done][:limit]:
        jobs.put(site)
    total, lock, began = jobs.qsize(), threading.Lock(), time.time()
    counts = {}
    visitor = Visitor()
    signal.signal(signal.SIGTERM, lambda *_: (visitor.close(), os._exit(1)))
    print('%s: %d sites to do, %d done before. Scam list: %d sites.' % (group, total, len(done), visitor.listed), flush=True)

    def work():
        while True:
            try:
                site = jobs.get_nowait()
            except queue.Empty:
                return
            try:
                result = visitor.visit(site, deep=group != 'popular')
            except Exception as exc:
                if visitor.b.closed:
                    return
                result = {'site': site, 'pages': [], 'outcome': 'failed', 'why': repr(exc)[:200]}
            with lock:
                counts[result['outcome']] = counts.get(result['outcome'], 0) + 1
                with open(path, 'a') as f:
                    f.write(json.dumps(result) + '\n')
                n = sum(counts.values())
                if n % 50 == 0 or n == total:
                    print('%d of %d after %d s: %s' % (n, total, time.time() - began, counts), flush=True)

    threads = [threading.Thread(target=work) for _ in range(min(TABS, total))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    visitor.close()


if __name__ == '__main__':
    main(sys.argv[1], *map(int, sys.argv[2:3]))
