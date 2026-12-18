"""End-to-end tests in real Google Chrome. Standard library only.

Chrome runs headless with a throwaway profile. Every test site and the four
list hosts resolve to the local test server; every other name fails to
resolve, so no test reaches a real website.
"""
import base64
import hashlib
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cdp import Browser, CDPError, Page, find_chrome, wait_until  # noqa: E402
from server import Servers  # noqa: E402
import static_checks  # noqa: E402

REPO = static_checks.REPO
MANIFEST = static_checks.manifest()
EXT_ID = ''.join(chr(ord('a') + int(c, 16))
                 for c in hashlib.sha256(base64.b64decode(MANIFEST['key'])).hexdigest()[:32])
EXT = 'chrome-extension://%s' % EXT_ID
BLOCKED = EXT + '/pages/blocked.html'
SOURCES = static_checks.config_sources()
LIST_HOSTS = [urlsplit(u).hostname for u in SOURCES]
SCAM = 'francescasonlinesale.com'
TITLE = "HaGeZi's Fake - blocks scams, traps, and fake sites!"


def make_list(ts, domains, title=TITLE):
    t = time.gmtime(ts)
    lines = ['# Title: ' + title, '# Description: local test copy', '# Expires: 8 hours',
             '# Last modified: ' + time.strftime('%d %b %Y %H:%M UTC', t),
             '# Version: ' + time.strftime('%Y.%m%d.%H%M.00', t),
             '# Syntax: Domains (without subdomains)', '# Number of entries: %d' % len(domains), '#']
    return ('\n'.join(lines + list(domains)) + '\n').encode()


FILLER = ['fake-shop-%d.example' % i for i in range(9600)]
LISTED = [SCAM, 'scam-a.test', 'scam-b.test']
NEVER = ['francescas.com', 'myshopify.com']  # must be dropped by the never-flag set


class Run:
    def __init__(self):
        self.results = []
        self.metrics = {}
        self.tmp = tempfile.mkdtemp(prefix='looktwice-test-')
        self.home = os.path.join(self.tmp, 'home')
        os.makedirs(self.home)
        self.servers = Servers(self.tmp)
        self.sessions = {}
        self.browser = None

    # ---- harness ------------------------------------------------------------
    def check(self, name, fn):
        start = time.time()
        try:
            info = fn()
            self.results.append({'name': name, 'ok': True, 'seconds': round(time.time() - start, 2), 'info': info})
            print('PASS %s%s' % (name, ('  ' + json.dumps(info)) if info else ''), flush=True)
        except Exception as exc:
            detail = ''.join(traceback.format_exception_only(type(exc), exc)).strip()
            self.results.append({'name': name, 'ok': False, 'seconds': round(time.time() - start, 2), 'error': detail,
                                 'trace': traceback.format_exc()})
            where = [f for f in traceback.extract_tb(exc.__traceback__) if 'cdp.py' not in f.filename][-1]
            print('FAIL %s\n     %s\n     at line %d: %s' % (name, detail, where.lineno, where.line), flush=True)

    def launch(self, profile='profile', extra_hosts=(), extra_args=(), watch_workers=True):
        self.launch_options = {'profile': profile, 'extra_hosts': extra_hosts, 'watch_workers': watch_workers}
        rules = ['MAP %s 127.0.0.1:%d' % (h, self.servers.port) for h in LIST_HOSTS]
        for h in ('*.test', SCAM, '*.' + SCAM, 'francescas.com', '*.francescas.com', *extra_hosts):
            rules.append('MAP %s 127.0.0.1:%d' % (h, self.servers.port))
        rules += ['MAP *.localhost 127.0.0.1', 'MAP * ~NOTFOUND']
        args = [find_chrome(), '--headless', '--remote-debugging-pipe', '--enable-unsafe-extension-debugging',
                '--user-data-dir=' + os.path.join(self.tmp, profile), '--no-first-run', '--no-default-browser-check',
                '--disable-background-networking', '--disable-component-update', '--disable-sync',
                '--disable-default-apps', '--disable-domain-reliability', '--ignore-certificate-errors',
                '--disable-features=Translate,OptimizationHints,MediaRouter', '--window-size=1280,900',
                '--host-resolver-rules=' + ', '.join(rules)]
        if os.environ.get('LOOKTWICE_NO_SANDBOX'):
            args.append('--no-sandbox')  # CI runners on Ubuntu 24.04 can't use Chrome's sandbox
        b = Browser(args + list(extra_args) + ['about:blank'], os.path.join(self.tmp, profile + '.log'))
        self.browser = b
        b.on('Target.attachedToTarget', self._on_attached)
        # Chrome never puts a worker to sleep while it's being watched, so some tests don't watch.
        workers = {} if watch_workers else {'filter': [{'type': t, 'exclude': True} for t in ('service_worker', 'browser', 'tab')] + [{}]}
        b.send('Target.setAutoAttach', {'autoAttach': True, 'waitForDebuggerOnStart': True, 'flatten': True, **workers})
        return b

    def _on_attached(self, params, _session):
        sid = params['sessionId']
        info = params['targetInfo']
        self.sessions[sid] = info
        try:
            # Records requests from the very first one, then lets the target run.
            if info['type'] in ('service_worker', 'page'):
                self.browser.post('Network.enable', session=sid)
            if params.get('waitingForDebugger'):
                self.browser.post('Runtime.runIfWaitingForDebugger', session=sid)
        except CDPError:
            pass

    def sw(self, expr, timeout=30, incognito=False):
        """Evaluate in LookTwice's service worker, once it's running. Incognito windows have their own."""
        b = self.browser
        deadline = time.time() + 10
        while time.time() < deadline:
            targets = self.workers(incognito)
            if not targets:
                time.sleep(0.2)
                continue
            sid = b.send('Target.attachToTarget', {'targetId': targets[0]['targetId'], 'flatten': True})['sessionId']
            try:
                ready = b.send('Runtime.evaluate', {'expression': 'typeof chrome', 'returnByValue': True}, session=sid, timeout=5)
                if ready['result'].get('value') != 'object':
                    time.sleep(0.1)  # started, but not set up yet
                    continue
                res = b.send('Runtime.evaluate', {'expression': expr, 'awaitPromise': True, 'returnByValue': True},
                             session=sid, timeout=timeout)
            finally:
                try:
                    b.send('Target.detachFromTarget', {'sessionId': sid})
                except CDPError:
                    pass
            if 'exceptionDetails' in res:
                raise CDPError('worker threw: %s' % res['exceptionDetails'].get('exception', {}).get('description'))
            return res['result'].get('value')
        raise CDPError('service worker not found')

    def install_like_a_user(self, path):
        """Chrome forgets extensions loaded through its debugging connection at the next start.
        Reloading it on chrome://extensions, as after an update, makes it a normal install."""
        assert self.browser.send('Extensions.loadUnpacked', {'path': path})['id'] == EXT_ID
        self.extensions_page('chrome.developerPrivate.updateProfileConfiguration({inDeveloperMode: true})')
        self.extensions_page('chrome.developerPrivate.reload(%s, {failQuietly: true})' % json.dumps(EXT_ID))

    def extensions_page(self, expr):
        p = self.page('chrome://extensions/')
        try:
            return p.eval('(async () => (await %s) ?? null)()' % expr)
        finally:
            p.close()

    def developer_mode(self):
        """As on every computer with LookTwice. Chrome collects warnings and errors only then."""
        self.extensions_page('chrome.developerPrivate.updateProfileConfiguration({inDeveloperMode: true}).then(() => 1)')

    def chrome_complaints(self):
        """The warnings and errors Chrome lists for LookTwice on chrome://extensions. Needs developer_mode() first."""
        return self.extensions_page(
            'chrome.developerPrivate.getExtensionInfo(%s).then(i => [...i.manifestErrors, ...i.runtimeErrors].map(e => e.message))' % json.dumps(EXT_ID))

    def restart(self, kill=False, extra_args=()):
        """Quits Chrome, or kills it like a crash or power cut would, and starts it with the same profile."""
        if kill:
            os.killpg(self.browser.pid, signal.SIGKILL)
            os.waitpid(self.browser.pid, 0)
        else:
            self.browser.close()
        return self.launch(extra_args=extra_args, **self.launch_options)

    def stop_worker(self):
        """Ends LookTwice's background worker, as Chrome does whenever it's idle."""
        p = self.page('http://unit.test/tests/unit/none')
        # Let go of it first: a worker that restarts while it's being watched stays paused.
        for sid, info in list(self.sessions.items()):
            if info['type'] == 'service_worker' and not info.get('detached'):
                info['detached'] = True
                try:
                    self.browser.send('Target.detachFromTarget', {'sessionId': sid})
                except CDPError:
                    pass
        p.send('ServiceWorker.enable')
        p.send('ServiceWorker.stopAllWorkers')
        wait_until(lambda: not self.workers(), what='worker stopped')
        p.close()

    def workers(self, incognito=None):
        """LookTwice's running workers: all, only the normal one, or only Incognito's."""
        normal = self.browser.send('Target.getBrowserContexts')['defaultBrowserContextId']
        return [t for t in self.browser.send('Target.getTargets')['targetInfos']
                if t['type'] == 'service_worker' and t['url'].startswith(EXT + '/')
                and incognito in (None, t.get('browserContextId') != normal)]

    def storage(self):
        return self.sw('chrome.storage.local.get(null)')

    def page(self, url='about:blank'):
        return Page(self.browser, url)

    def set_list(self, host_index, body, etag=None, status=200, gate=None):
        st = self.servers.list_host(LIST_HOSTS[host_index])
        st.body, st.etag, st.status, st.gate = body, etag, status, gate

    def all_lists(self, body=None, status=200):
        for i in range(len(LIST_HOSTS)):
            self.set_list(i, body, None, status)

    def site_hits(self, host):
        return self.servers.seen(host=host)

    def check_now(self, opts_page):
        return opts_page.eval("chrome.runtime.sendMessage({type: 'settings:check'})", timeout=60)

    def extension_requests(self):
        """Every network request made by LookTwice's own code."""
        out = []
        for ev in self.browser.events('Network.requestWillBeSent'):
            info = self.sessions.get(ev.get('sessionId'), {})
            p = ev['params']
            url = p['request']['url']
            from_worker = info.get('type') == 'service_worker' and info.get('url', '').startswith(EXT + '/')
            from_ext_page = p.get('documentURL', '').startswith(EXT + '/')
            frames = (p.get('initiator', {}).get('stack') or {}).get('callFrames', [])
            from_script = any(f.get('url', '').startswith(EXT + '/') for f in frames)
            if (from_worker or from_ext_page or from_script) and p.get('type') != 'Document':
                out.append(url)
            elif from_ext_page and p.get('type') == 'Document' and url.startswith(EXT + '/'):
                out.append(url)
        return out


def reminder_box(page):
    """Size and position of the reminder card, read through its closed shadow root."""
    doc = page.send('DOM.getDocument', {'depth': -1, 'pierce': True})['root']
    found = []

    def walk(n):
        a = n.get('attributes') or []
        if n.get('nodeName') == 'DIV' and 'card' in dict(zip(a[::2], a[1::2])).get('class', '').split():
            found.append(n['nodeId'])
        for key in ('children', 'shadowRoots'):
            for c in n.get(key, ()):
                walk(c)

    walk(doc)
    if not found:
        return None
    quad = page.send('DOM.getBoxModel', {'nodeId': found[0]})['model']['border']
    return {'x': round(quad[0]), 'y': round(quad[1]), 'width': round(quad[2] - quad[0]), 'height': round(quad[5] - quad[1])}


REMINDER_TEXT = 'Reminder: this site is on a scam list. You chose to continue.'


def wait_text(page, text, timeout=10):
    """Waits for a text. LookTwice's own pages stay hidden until they're filled in, so wait for that too."""
    shown = lambda: not page.url().startswith(EXT) or page.eval("Boolean(document.querySelector('main:not([hidden])'))")
    return wait_until(lambda: text in page.texts() and shown(), timeout=timeout, what='text %r' % text)


def has_reminder(page):
    texts = page.texts()
    return 'Reminder:' in texts and 'this site is on a scam list. You chose to continue.' in texts


def main():
    r = Run()
    print('LookTwice end-to-end tests. Extension ID %s. Working folder %s' % (EXT_ID, r.tmp), flush=True)
    installed = None
    try:
        # ---- install command -----------------------------------------------------
        def install():
            nonlocal installed
            env = dict(os.environ, HOME=r.home)
            out = subprocess.run(['sh', os.path.join(REPO, 'scripts', 'install.sh')], env=env, capture_output=True, text=True)
            assert out.returncode == 0, out.stderr
            line = [l for l in out.stdout.splitlines() if l.startswith('  /')][0]
            installed = line.strip()
            assert os.path.isfile(os.path.join(installed, 'manifest.json'))
            locked = False
            try:
                with open(os.path.join(installed, 'manifest.json'), 'a'):
                    pass
            except OSError:
                locked = True
            assert locked, 'installed files should be read-only'
            v = subprocess.run(['sh', os.path.join(REPO, 'scripts', 'install.sh'), 'verify'], env=env, capture_output=True, text=True)
            assert v.returncode == 0 and v.stdout.startswith('OK'), v.stdout + v.stderr
            return {'folder_locked': locked}
        r.check('install: copies the extension to its own folder, locks it, verifies checksums', install)
        if not installed:
            raise SystemExit('cannot continue without an installed copy')

        r.browser = r.launch()
        b = r.browser

        # ---- unit tests (in the same Chrome, before LookTwice is loaded) ----------
        def unit_tests():
            p = r.page('http://unit.test/tests/unit/runner.html')
            results = wait_until(lambda: p.eval('window.__results || null'), timeout=60, what='unit tests')
            p.close()
            failed = [x for x in results if not x['ok']]
            for x in results:
                if x.get('info'):
                    r.metrics[x['name']] = x['info']
            assert not failed, '\n'.join('%s: %s' % (x['name'], x['error'][:400]) for x in failed)
            return {'unit_tests_passed': len(results)}
        r.check('unit tests (hostname, list parsing, rules, messages) in Chrome', unit_tests)

        # ---- first install: list download and the sweep of open tabs -------------
        now = time.time()
        v1 = make_list(now - 3600, FILLER + LISTED + NEVER)
        gate = threading.Event()
        r.set_list(0, v1, etag='"v1"', gate=gate)
        early = r.page('http://%s/' % SCAM)
        assert 'STORE CLOSING' in ' '.join(early.texts()), early.texts()

        def first_install():
            res = b.send('Extensions.loadUnpacked', {'path': installed})
            assert res['id'] == EXT_ID, 'extension ID %s is not the fixed ID %s' % (res['id'], EXT_ID)
            wait_until(lambda: r.servers.seen(host=LIST_HOSTS[0]), timeout=20, what='list download')
            gate.set()
            r.servers.list_host(LIST_HOSTS[0]).gate = None
            wait_until(lambda: early.url().startswith(BLOCKED), timeout=20, what='open tab sent to warning')
            req = r.servers.seen(host=LIST_HOSTS[0])[0]
            sent = {k.lower() for k in req['headers']}
            assert req['path'] == urlsplit(SOURCES[0]).path
            for h in ('cookie', 'origin', 'referer', 'authorization'):
                assert h not in sent, 'list request carried a %s header' % h
            return {'list_request_headers': sorted(sent)}
        r.check('first install: downloads the list, and a listed site already open is sent to the warning', first_install)

        def installed_state():
            st = r.storage()
            lst = st['list']
            assert len(lst['domains']) == len(FILLER) + len(LISTED), len(lst['domains'])
            for d in NEVER:
                assert d not in lst['domains'], d
            rules = r.sw('chrome.declarativeNetRequest.getDynamicRules().then(rs => rs.map(x => ({id: x.id, type: x.action.type, n: (x.condition.requestDomains || []).length})))')
            assert [x['id'] for x in rules] == [1, 2], rules
            alarm = r.sw("chrome.alarms.get('list-daily')")
            assert alarm and alarm['periodInMinutes'] == 1440, alarm
            scripts = r.sw('chrome.scripting.getRegisteredContentScripts()')
            assert scripts == [], 'no script should run anywhere yet'
            assert set(st) == {'list', 'meta'}, 'only the list and its status are stored: %r' % sorted(st)
            return {'listed': len(lst['domains']), 'rules': rules, 'daily_alarm_minutes': alarm['periodInMinutes']}
        r.check('after install: list stored, never-flag entries dropped, rules and daily check set, nothing else stored', installed_state)

        # ---- red warning ---------------------------------------------------------------
        tab = r.page()

        def red_typed():
            r.servers.clear()
            start = time.time()
            tab.goto('http://%s/products?x=1' % SCAM)
            ms = round((time.time() - start) * 1000)
            token = r.storage()['meta']['token']
            assert re.fullmatch(re.escape('%s?t=%s#' % (BLOCKED, token)) + r'https?://' + re.escape('%s/products?x=1' % SCAM), tab.url()), tab.url()
            wait_text(tab, 'This site is on a scam list')
            texts = tab.texts()
            assert 'This site is on a scam list' in texts, texts
            assert 'LookTwice stopped %s before the page loaded.' % SCAM in texts
            assert r.site_hits(SCAM) == [], 'the listed site must not be contacted'
            r.metrics['warning page shown (ms, typed address)'] = ms
            return {'ms_to_warning': ms, 'requests_to_site': 0}
        r.check('red: typing a listed address shows the warning, and the site gets no request', red_typed)

        def red_variants():
            urls = ['http://www.%s/' % SCAM, 'http://FRANCESCASONLINESALE.COM/', 'http://%s./' % SCAM, 'https://%s/checkout' % SCAM,
                    'http://deep.sub.%s/x' % SCAM, 'http://scam-a.test/', 'http://my_shop.%s/' % SCAM, 'http://-shop-.%s/' % SCAM,
                    'http://a!b.%s/' % SCAM, 'http://user:pass@%s:8080/' % SCAM, 'http://%s/?q=%s' % (SCAM, 'a' * 10000),
                    'http://%s/#%s' % (SCAM, 'a' * 1000000)]
            for url in urls:
                r.servers.clear()
                tab.goto(url)
                assert tab.url().startswith(BLOCKED), url[:80]
                wait_text(tab, 'This site is on a scam list', timeout=5)
                assert r.servers.seen() == [], url[:80]
            return {'addresses tried': len(urls), 'longest': max(map(len, urls))}
        r.check('red: subdomains, capitals, odd characters, very long addresses and https all show the warning', red_variants)

        def red_links():
            r.servers.clear()
            p = r.page('http://links.test/')
            p.click('A link to a listed site')
            wait_until(lambda: p.url().startswith(BLOCKED), what='link click warning')
            p.goto('http://links.test/')
            mark = b.mark()
            p.click('The same link, in a new tab')
            created = b.wait_event('Target.attachedToTarget', lambda e: e['targetInfo']['type'] == 'page', since=mark)
            tid = created['targetInfo']['targetId']
            wait_until(lambda: b.send('Target.getTargetInfo', {'targetId': tid})['targetInfo']['url'].startswith(BLOCKED),
                       what='new tab warning')
            b.send('Target.closeTarget', {'targetId': tid})
            p.goto('http://links.test/')
            p.eval("document.getElementById('frame').src = 'http://%s/framed'; true" % SCAM)
            time.sleep(1)
            assert r.site_hits(SCAM) == [], 'listed site was contacted: %r' % r.site_hits(SCAM)
            p.close()
            return {'link': 'warning', 'new_tab_link': 'warning', 'iframe': 'blocked'}
        r.check('red: links, links that open a new tab, and frames are caught', red_links)

        def not_listed():
            r.servers.clear()
            for url, host in [('http://francescas.com/', 'francescas.com'), ('http://normal-shop.test/', 'normal-shop.test')]:
                tab.goto(url)
                assert tab.url().split('://', 1)[1] == url.split('://', 1)[1], tab.url()
                assert len(r.site_hits(host)) >= 1
                assert not has_reminder(tab)
            return {'francescas.com': 'no warning', 'normal-shop.test': 'no warning'}
        r.check('no warning: francescas.com (official site, even though the test list names it) and an ordinary shop', not_listed)

        def warning_details():
            tab.goto('http://%s/' % SCAM)
            wait_text(tab, 'This site is on a scam list')
            focused = tab.eval('document.activeElement.textContent')
            assert focused == 'Leave this site', focused
            tab.click('Why, and how to check')
            texts = tab.texts()
            listed = r.storage()['list']['modified']
            day = tab.eval("new Intl.DateTimeFormat(undefined, {dateStyle: 'medium'}).format(%d)" % listed)
            assert 'Matching list entry: %s · List updated %s' % (SCAM, day) in texts, texts
            assert "The web address uses the name Francesca's, but the official site is francescas.com." in texts, texts
            assert 'Opening a link shares this address with that service.' in texts
            hrefs = tab.eval("[...document.querySelectorAll('#checks a')].map(a => a.href + ' ' + a.rel + ' ' + a.target)")
            expected = ['https://transparencyreport.google.com/safe-browsing/search?url=%s noopener noreferrer _blank' % SCAM,
                        'https://www.virustotal.com/gui/domain/%s noopener noreferrer _blank' % SCAM,
                        'https://www.scamadviser.com/check-website/%s noopener noreferrer _blank' % SCAM,
                        'https://www.bbb.org/scamtracker/lookupscam noopener noreferrer _blank']
            assert hrefs == expected, hrefs
            return {'check_links': 4, 'focus_on_load': focused}
        r.check('red page: reasons and check links are behind "Why", links open only on click, focus starts on Leave', warning_details)

        def html_policy():
            res = tab.eval("(() => { try { document.body.innerHTML = '<b>x</b>'; return 'allowed'; } catch (e) { return e.name; } })()")
            assert res == 'TypeError', res
            return {'innerHTML_on_warning_page': 'blocked by Trusted Types'}
        r.check('security: Chrome enforces Trusted Types on the warning page', html_policy)

        # ---- continue anyway, then reminders on every page ----------------------------
        def continue_anyway():
            r.servers.clear()
            tab.goto('http://%s/' % SCAM)
            wait_text(tab, 'This site is on a scam list')
            tab.click('Continue anyway')
            texts = tab.texts()
            assert any(t.startswith('LookTwice will stop blocking %s' % SCAM) for t in texts), texts
            tab.click('Open the site anyway')
            wait_until(lambda: re.fullmatch(r'https?://%s/' % re.escape(SCAM), tab.url()), what='site opened')
            wait_until(lambda: has_reminder(tab), what='reminder shown')
            st = r.storage()
            assert list(st['exceptions']) == [SCAM], st['exceptions']
            rules = r.sw('chrome.declarativeNetRequest.getDynamicRules().then(rs => rs.map(x => x.id))')
            assert rules == [1, 2, 3, 4], rules
            box = reminder_box(tab)
            assert box and box['x'] > 640 and box['y'] < 40 and box['width'] > 200, box
            return {'exception': SCAM, 'reminder_box': box}
        r.check('continue anyway: asks to confirm, opens the site, remembers the choice, shows a reminder', continue_anyway)

        def reminder_everywhere():
            out = {}
            for url in ['http://%s/checkout' % SCAM, 'http://www.%s/' % SCAM, 'http://%s/strict' % SCAM]:
                tab.goto(url)
                wait_until(lambda: has_reminder(tab), what='reminder on ' + url)
                box = reminder_box(tab)
                assert box and box['width'] > 200, (url, box)
                out[url] = 'reminder'
            tab.goto('http://francescas.com/')
            time.sleep(0.5)
            assert not has_reminder(tab), 'no reminder on other sites'
            out['http://francescas.com/'] = 'none'
            return out
        r.check('reminder: on every page of that site, also with a strict page CSP, and on no other site', reminder_everywhere)

        def frames():
            hits = lambda: [x['path'] for x in r.site_hits(SCAM) if 'frame' in x['path']]
            add = "document.body.append(Object.assign(document.createElement('iframe'), {src: '//%s/%s'})); true"
            p = r.page('http://%s/' % SCAM)
            r.servers.clear()
            p.eval(add % (SCAM, 'own-frame'))
            wait_until(hits, what="the site's own frame")
            p.goto('http://links.test/')
            r.servers.clear()
            p.eval(add % (SCAM, 'other-frame'))
            p.eval(add % ('normal-shop.test', 'unlisted-frame'))
            wait_until(lambda: r.servers.seen(path='/unlisted-frame'), what='an ordinary frame on the same page')
            time.sleep(0.5)
            assert hits() == [], 'another site could find out about the choice'
            p.close()
            return {'frame on the site itself': 'loads', 'frame on another site': 'still blocked'}
        r.check('privacy: other sites cannot find out which sites you chose to open', frames)

        def reminder_spa():
            tab.goto('http://%s/spa' % SCAM)
            wait_until(lambda: has_reminder(tab), what='reminder')
            tab.click('Hide reminder on this page')
            wait_until(lambda: not has_reminder(tab), what='reminder hidden')
            tab.click('Next page')
            wait_until(lambda: has_reminder(tab), what='reminder after in-page navigation')
            return {'after_pushState': 'reminder shown again'}
        r.check('reminder: can be hidden, and comes back when the site changes page without reloading', reminder_spa)

        def isolated_storage():
            tab.goto('http://%s/' % SCAM)
            wait_until(lambda: has_reminder(tab), what='reminder')
            ctx = [e['params']['context'] for e in b.events('Runtime.executionContextCreated')
                   if e.get('sessionId') == tab.session and e['params']['context'].get('name') == 'LookTwice']
            assert ctx, 'content script world not found'
            res = tab.send('Runtime.evaluate', {'contextId': ctx[-1]['id'], 'awaitPromise': True, 'returnByValue': True,
                                                'expression': "chrome.storage.local.get(null).then(() => 'readable', e => 'denied: ' + e.message)"})
            value = res['result']['value']
            assert value.startswith('denied'), value
            page_world = tab.eval("typeof chrome === 'undefined' || typeof chrome.runtime === 'undefined' ? 'no access' : 'access'")
            assert page_world == 'no access', page_world
            return {'content_script_storage': value, 'page_to_extension_messaging': page_world}
        r.check('security: scripts in web pages can neither read LookTwice storage nor message LookTwice', isolated_storage)

        def leave_buttons():
            tab.goto('http://%s/' % SCAM)
            wait_until(lambda: has_reminder(tab), what='reminder')
            tab.click('Leave this site')
            wait_until(lambda: tab.url().startswith('chrome://new'), what='left via reminder')
            tab.goto('http://scam-b.test/')
            wait_text(tab, 'This site is on a scam list')
            tab.click('Leave this site')
            wait_until(lambda: tab.url().startswith('chrome://new'), what='left via warning')
            return {'reminder_leave': 'new tab page', 'warning_leave': 'new tab page'}
        r.check('leave: both the reminder and the warning take you to a new tab page', leave_buttons)

        # ---- popup and settings ----------------------------------------------------
        def popup():
            p = r.page(EXT + '/pages/popup.html')
            q = lambda u: p.eval("chrome.runtime.sendMessage({type: 'popup:status', url: %s, tabId: -1}).then(r => r.site.state)" % json.dumps(u))
            states = {u: q(u) for u in ['http://%s/' % SCAM, 'http://scam-a.test/', 'http://normal-shop.test/',
                                        BLOCKED + '?t=x#http://scam-a.test/', 'chrome://settings/']}
            assert list(states.values()) == ['continued', 'listed', 'clear', 'blocked', 'unsupported'], states
            footer = [t for t in p.texts() if t.startswith('Scam list:')]
            assert footer and '9,603 sites' in footer[0], p.texts()
            p.close()
            return {'states': list(states.values()), 'footer': footer[0]}
        r.check('popup: shows the right state for each kind of site, and the list size and age', popup)

        opts = r.page(EXT + '/pages/options.html')

        def settings_undo():
            wait_until(lambda: SCAM in opts.texts(), what='exception listed')
            opts.click('Block again')
            wait_until(lambda: 'None. Every reported site is blocked.' in opts.texts(), what='exception removed')
            assert r.storage()['exceptions'] == {}
            assert r.sw('chrome.scripting.getRegisteredContentScripts()') == []
            rules = r.sw('chrome.declarativeNetRequest.getDynamicRules().then(rs => rs.map(x => x.id))')
            assert rules == [1, 2], rules
            tab.goto('http://%s/' % SCAM)
            assert tab.url().startswith(BLOCKED)
            return {'after_undo': 'blocked again'}
        r.check('settings: "Block again" undoes the choice and the site is blocked again', settings_undo)

        # ---- list updates --------------------------------------------------------------
        def update_and_304():
            v2 = make_list(time.time() - 600, FILLER + LISTED + ['scam-c.test'])
            r.set_list(0, v2, etag='"v2"')
            r.servers.clear()
            opts.goto(EXT + '/pages/options.html')
            result = lambda: opts.eval("document.getElementById('check-result').textContent")
            opts.click('Check now')
            wait_until(lambda: result() not in ('', 'Checking…'), timeout=30, what='check result')
            assert result() == 'Updated to the newest list.', (result(), r.storage()['meta'])
            tab.goto('http://scam-c.test/')
            assert tab.url().startswith(BLOCKED), 'new entry blocks'
            opts.click('Check now')
            wait_until(lambda: result() == 'Already up to date.', timeout=30, what='unchanged')
            reqs = r.servers.seen(host=LIST_HOSTS[0])
            sent = {k.lower(): v for k, v in reqs[-1]['headers'].items()}
            assert sent.get('if-none-match') == '"v2"', sent
            return {'second_check': '304 Not Modified (nothing downloaded)'}
        r.check('update: a newer list is installed, and an unchanged list is not downloaded again', update_and_304)

        def bad_lists():
            out = {}
            before = r.storage()['list']['version']
            cases = [
                ('html page instead of the list', b'<!doctype html><title>Rate limited</title>', 'rejected'),
                ('6 MB download', b'# Title: ' + TITLE.encode() + b'\n' + b'a.example\n' * 600000, 'rejected'),
                ('cut-off download', make_list(time.time(), FILLER + LISTED)[:60000], 'rejected'),
                ('older version', make_list(time.time() - 86400 * 3, FILLER + LISTED), 'unchanged'),
                ('list shrunk by 75%', make_list(time.time(), FILLER[:2400] + LISTED), 'held'),
            ]
            for name, body, expected in cases:
                r.all_lists(None)
                r.set_list(0, body)
                r.set_list(1, make_list(time.time(), FILLER + LISTED + ['wrong-mirror.test']))
                r.servers.clear()
                res = r.check_now(opts)
                assert res['status'] == expected, (name, res)
                assert r.storage()['list']['version'] == before, name
                assert not r.servers.seen(host=LIST_HOSTS[1]), '%s: a rejected download must not fall back to a mirror' % name
                out[name] = res['status']
            assert r.storage()['meta']['pendingBig'], 'the last case waits for 48 hours'
            r.set_list(0, b'broken')
            assert r.check_now(opts)['status'] == 'rejected'
            assert r.storage()['meta']['pendingBig'] is None, 'after a bad file the 48 hours start again'
            tab.goto('http://%s/' % SCAM)
            assert tab.url().startswith(BLOCKED), 'old list still blocks'
            return out
        r.check('bad lists: rejected or held, the current list is kept, and no other copy is tried', bad_lists)

        def fallback_and_offline():
            r.all_lists(None)
            r.set_list(0, b'down', status=503)
            r.set_list(1, make_list(time.time(), FILLER + LISTED + ['scam-d.test']), etag='"m1"')
            res = r.check_now(opts)
            assert res['status'] == 'updated' and r.storage()['list']['source'] == 1, res
            r.all_lists(b'down', status=503)
            res = r.check_now(opts)
            assert res['status'] == 'failed', res
            retry = r.sw("chrome.alarms.get('list-retry')")
            assert retry, 'a retry is scheduled'
            tab.goto('http://scam-d.test/')
            assert tab.url().startswith(BLOCKED), 'blocking works with every host down'
            meta = r.storage()['meta']
            return {'fallback_source': 'cdn.jsdelivr.net', 'all_down': res['status'], 'retry_in_minutes': round((retry['scheduledTime'] / 1000 - time.time()) / 60), 'failures': meta['failures']}
        r.check('reliability: an unreachable host falls back to the next copy; with all down, blocking still works and a retry is set', fallback_and_offline)

        def delisted():
            p = r.page('http://scam-b.test/')
            wait_text(p, 'This site is on a scam list')
            p.click('Continue anyway')
            p.click('Open the site anyway')
            wait_until(lambda: has_reminder(p), what='reminder')
            rest = [d for d in LISTED if d != 'scam-b.test'] + ['scam-d.test']
            r.all_lists(None)
            r.set_list(0, make_list(time.time() + 120, FILLER + rest))
            assert r.check_now(opts)['status'] == 'updated'
            p.goto('http://scam-b.test/')
            time.sleep(1)
            assert not has_reminder(p), 'the list no longer names this site'
            r.set_list(0, make_list(time.time() + 240, FILLER + rest + ['scam-b.test']))
            assert r.check_now(opts)['status'] == 'updated'
            p.goto('http://scam-b.test/')
            wait_until(lambda: has_reminder(p), what='reminder after it is listed again')
            opts.eval("chrome.runtime.sendMessage({type: 'settings:remove', domain: 'scam-b.test'})")
            p.close()
            return {'removed from the list': 'no reminder', 'listed again': 'reminder, choice kept'}
        r.check('reminder: stops when the list drops a site, and returns if it is listed again', delisted)

        # ---- attacks -------------------------------------------------------------------------
        def page_cannot_open_extension_pages():
            p = r.page('http://links.test/')
            token = r.storage()['meta']['token']
            out = {}
            for name, js in [
                ('navigate to warning page', "location.href = %s" % json.dumps('%s?t=%s#http://normal-shop.test/' % (BLOCKED, token))),
                ('navigate to settings', "location.href = %s" % json.dumps(EXT + '/pages/options.html')),
            ]:
                p.goto('http://links.test/')
                try:
                    p.eval(js + '; true')
                except CDPError:
                    pass
                time.sleep(1)
                url = p.url()
                texts = p.texts()
                out[name] = 'refused' if ('This site is on a scam list' not in texts and 'LookTwice settings' not in texts) else 'OPENED'
            for name, url, marker in [('frame settings page', EXT + '/pages/options.html', 'LookTwice settings'),
                                      ('frame warning page', '%s?t=%s#http://normal-shop.test/' % (BLOCKED, token), 'This site is on a scam list')]:
                p.goto('http://links.test/')
                p.eval("document.getElementById('frame').src = %s; true" % json.dumps(url))
                time.sleep(1)
                out[name] = 'refused' if marker not in p.texts() else 'OPENED'
            p.close()
            assert all(v == 'refused' for v in out.values()), out
            return out
        r.check('attack: a web page cannot open or frame LookTwice pages', page_cannot_open_extension_pages)

        def forged_messages():
            token = r.storage()['meta']['token']
            before = dict(r.storage().get('exceptions', {}))
            res1 = opts.eval("chrome.runtime.sendMessage({type: 'blocked:continue', token: %s, url: 'http://scam-a.test/'}).then(r => r === undefined ? 'ignored' : r, () => 'ignored')" % json.dumps(token))
            w = r.page('%s?t=%s#http://scam-a.test/' % (BLOCKED, token))
            wait_text(w, 'This site is on a scam list')
            res2 = w.eval("chrome.runtime.sendMessage({type: 'blocked:continue', token: 'ffffffffffffffffffffffffffffffff', url: 'http://scam-a.test/'})")
            res3 = w.eval("chrome.runtime.sendMessage({type: 'blocked:continue', token: %s, url: 'http://normal-shop.test/'})" % json.dumps(token))
            res4 = w.eval("chrome.runtime.sendMessage({type: 'blocked:continue', token: %s, url: 'javascript:alert(1)//scam-a.test'})" % json.dumps(token))
            res5 = w.eval("chrome.runtime.sendMessage({type: 'settings:remove', domain: 'scam-a.test'}).then(r => r === undefined ? 'ignored' : r, () => 'ignored')")
            w.close()
            assert res1 == 'ignored', res1
            assert res2 == {'ok': False, 'reason': 'token'}, res2
            assert res3 == {'ok': False, 'reason': 'not-listed'}, res3
            assert res4 == {'ok': False, 'reason': 'url'}, res4
            assert res5 == 'ignored', res5
            assert r.storage().get('exceptions', {}) == before
            return {'from settings page': res1, 'wrong token': res2['reason'], 'unlisted site': res3['reason'],
                    'javascript: url': res4['reason'], 'settings message from warning page': res5}
        r.check('attack: forged or misdirected messages change nothing', forged_messages)

        def other_extension():
            folder = os.path.join(r.tmp, 'other-extension')
            os.mkdir(folder)
            for name, body in [('manifest.json', json.dumps({'manifest_version': 3, 'name': 'Other', 'version': '1'})), ('page.html', '<!doctype html><title>Other</title>')]:
                with open(os.path.join(folder, name), 'w') as f:
                    f.write(body)
            other = r.browser.send('Extensions.loadUnpacked', {'path': folder})['id']
            p = r.page('chrome-extension://%s/page.html' % other)
            # LookTwice listens here only for this test. Even so, nothing may arrive.
            r.sw("void chrome.runtime.onMessageExternal.addListener((m, s, reply) => reply('got it'))")
            send = "chrome.runtime.sendMessage(%s, {type: 'settings:get'}).then((x) => x ?? 'nothing', (e) => e.message)" % json.dumps(EXT_ID)
            answer = p.eval(send)
            p.close()
            assert 'Receiving end does not exist' in answer, answer
            return {'another extension': answer}
        r.check('attack: another extension cannot send LookTwice a message', other_extension)

        def no_complaints():
            r.developer_mode()
            shown = r.chrome_complaints()
            assert not [x for x in shown if 'externally_connectable' in x or 'manifest' in x.lower()], shown
            return {'warnings on the extensions page': 0}
        r.check('tidy: Chrome lists no warning about LookTwice on the extensions page', no_complaints)

        def hostile_fragment():
            token = r.storage()['meta']['token']
            p = r.page('%s?t=%s#http://scam-a.test/%%22%%3E%%3Cimg%%20src=x%%20onerror=alert(1)%%3E<img src=x onerror=alert(1)>' % (BLOCKED, token))
            heading = bool(wait_text(p, 'This site is on a scam list'))
            imgs = p.eval("document.querySelectorAll('img:not(.shield)').length")
            p.close()
            p = r.page('%s?t=%s#javascript:alert(1)' % (BLOCKED, token))
            invalid = bool(wait_text(p, "This warning can't be shown"))
            p.close()
            assert imgs == 0 and heading and invalid, (imgs, heading, invalid)
            return {'html_in_address': 'shown as text only', 'javascript_address': 'refused'}
        r.check('attack: HTML or javascript: in the blocked address is never run', hostile_fragment)

        # ---- privacy: network ------------------------------------------------------------
        def network():
            reqs = r.extension_requests()
            external = sorted({u.split('?')[0] for u in reqs if not u.startswith(EXT + '/')})
            unexpected = [u for u in external if u not in SOURCES]
            assert not unexpected, 'LookTwice contacted unexpected addresses: %r' % unexpected
            assert SOURCES[0] in external and SOURCES[1] in external, 'the capture must see the list downloads: %r' % external
            return {'requests_by_extension': len(reqs), 'distinct_outside_addresses': external}
        r.check('privacy: in the whole run, LookTwice contacted only the scam-list addresses', network)

        sizes = static_checks.sizes()
        r.metrics['sizes'] = sizes

        def still_locked():
            env = dict(os.environ, HOME=r.home)
            v = subprocess.run(['sh', os.path.join(REPO, 'scripts', 'install.sh'), 'verify'], env=env, capture_output=True, text=True)
            assert v.returncode == 0, v.stdout + v.stderr
            return {'verify': v.stdout.strip()}
        r.check('install: the installed copy is unchanged after the whole run', still_locked)

        def tampering():
            env = dict(os.environ, HOME=r.home)
            script = os.path.join(REPO, 'scripts', 'install.sh')
            verify = lambda: subprocess.run(['sh', script, 'verify'], env=env, capture_output=True, text=True).returncode
            found = {}
            changes = {'one byte changed': lambda: open(os.path.join(installed, 'background.js'), 'a').write(' '),
                       'a file added': lambda: open(os.path.join(installed, 'extra.js'), 'w').write(''),
                       'a file removed': lambda: os.remove(os.path.join(installed, 'manifest.json'))}
            for name, change in changes.items():
                assert subprocess.run(['sh', script], env=env, capture_output=True).returncode == 0
                assert verify() == 0
                if sys.platform == 'darwin':
                    subprocess.run(['chflags', '-R', 'nouchg', installed], check=True)
                subprocess.run(['chmod', '-R', 'u+w', installed], check=True)
                change()
                found[name] = verify() == 2
            assert all(found.values()), found
            return found
        r.check('tampering: the verify command notices any changed, added or removed file', tampering)
    finally:
        if r.browser:
            r.browser.close()
        r.servers.close()
        if installed:
            subprocess.run(['sh', os.path.join(REPO, 'scripts', 'install.sh'), 'uninstall'],
                           env=dict(os.environ, HOME=r.home), capture_output=True)
        out_path = os.path.join(r.tmp, 'results.json')
        with open(out_path, 'w') as f:
            json.dump({'results': r.results, 'metrics': r.metrics}, f, indent=2)
        if os.environ.get('LOOKTWICE_KEEP_TMP') is None:
            shutil.rmtree(os.path.join(r.tmp, 'profile'), ignore_errors=True)
    return r


if __name__ == '__main__':
    run = main()
    failed = [x for x in run.results if not x['ok']]
    print('\n%d passed, %d failed' % (len(run.results) - len(failed), len(failed)))
    print('metrics:', json.dumps(run.metrics, indent=2))
    sys.exit(1 if failed else 0)
