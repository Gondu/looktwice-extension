"""Does LookTwice keep working when things go wrong? In real Google Chrome, standard library only.

    python3 tests/e2e_reliability.py            all parts
    python3 tests/e2e_reliability.py restart    quitting, crashing and starting Chrome again
    python3 tests/e2e_reliability.py faults     killed workers, damaged storage, updates, Incognito
    python3 tests/e2e_reliability.py stall      list hosts that hang, with Chrome free to stop the worker
"""
import json
import os
import sys
import threading
import time
import shutil
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cdp import CDPError, wait_until  # noqa: E402
from e2e import BLOCKED, EXT, EXT_ID, FILLER, LISTED, LIST_HOSTS, SCAM, Run, has_reminder, make_list, wait_text  # noqa: E402
from e2e_amber import CAUTION, REGISTRY, has_caution, has_small_reminder, quiet  # noqa: E402
import static_checks  # noqa: E402

REPO_EXT = os.path.join(static_checks.REPO, 'extension')
RULES = "chrome.declarativeNetRequest.getDynamicRules().then(rs => rs.map(x => [x.id, (x.condition.requestDomains || []).length]))"
DAY = 86400


class Rig(Run):
    """A Chrome with LookTwice installed and the first list downloaded."""

    def __init__(self, **options):
        super().__init__()
        self.version = 0
        self.serve([])
        self.launch(extra_hosts=['*francescas*.com', REGISTRY], **options)
        self.install_like_a_user(REPO_EXT)
        self.wait_listed(SCAM)

    def serve(self, extra):
        """Host 0 gets a newer list with these extra sites; the others are down."""
        self.version += 1
        self.all_lists(b'down', status=503)
        self.set_list(0, make_list(time.time() - 7200 + self.version * 60, FILLER + LISTED + extra), etag='"v%d"' % self.version)

    def wait_listed(self, domain, timeout=20):
        def listed():
            stored = self.storage().get('list')
            return isinstance(stored, dict) and domain in stored['domains']
        wait_until(listed, timeout=timeout, what='%s on the stored list' % domain)

    def set_meta(self, **values):
        self.sw('chrome.storage.local.get("meta").then(({meta}) => chrome.storage.local.set({meta: {...meta, ...%s}})).then(() => 1)' % json.dumps(values))

    def wake(self):
        """Any LookTwice page wakes the worker, like a click on the toolbar button."""
        p = self.page(EXT + '/pages/popup.html')
        p.close()

    def blocked(self, url):
        self.servers.clear()
        p = self.page(url)
        ok = p.url().startswith(BLOCKED) and not self.site_hits(urlsplit(url).hostname)
        if ok:
            wait_text(p, 'This site is on a scam list')
        p.close()
        return ok

    def in_sync(self):
        """The blocking rules say exactly what the stored list and choices say."""
        st = self.storage()
        rules = dict(self.sw(RULES))
        want = {1: len(st['list']['domains']) + 1, 2: len(st['list']['domains']) + 1}  # + the test address
        if st.get('exceptions') and isinstance(st['exceptions'], dict):
            want[3] = len(st['exceptions'])
        assert rules == want, 'rules %r, storage %r' % (rules, want)
        return True


def restart_tests(r):
    def setup():
        p = r.page('http://scam-a.test/')
        p.click('Continue anyway')
        p.click('Open the site anyway')
        wait_until(lambda: has_reminder(p), what='reminder')
        for host in ('francescas-trusted.com', 'francescas-flagged.com'):
            p.goto('http://%s/' % host)
            wait_until(lambda: has_caution(p), what='caution')
        p.goto(EXT + '/pages/options.html')
        p.click('Stop caution warnings for francescas-trusted.com')
        wait_until(lambda: 'francescas-trusted.com' in r.storage().get('trusted', {}), what='trusted')
        p.close()
        return {'continued': 'scam-a.test', 'trusted': 'francescas-trusted.com', 'flagged': 'francescas-flagged.com'}
    r.check('setup: one site continued, one shop trusted, one shop flagged', setup)

    def normal():
        r.restart()
        assert r.blocked('http://%s/' % SCAM), 'the first page after a restart'
        p = r.page('http://scam-a.test/')
        wait_until(lambda: has_reminder(p), what='reminder on the continued site')
        p.goto('http://francescas-trusted.com/')
        assert quiet(p), 'a trusted shop stays quiet'
        p.goto('http://francescas-flagged.com/about')
        assert quiet(p, 2), 'flagged shops are forgotten when Chrome closes'
        p.goto('http://francescas-flagged.com/')
        wait_until(lambda: has_caution(p), what='caution again')
        p.close()
        folder = os.path.join(r.tmp, 'profile', 'Default', 'Local Extension Settings', EXT_ID)
        data = b''.join(open(os.path.join(folder, f), 'rb').read() for f in os.listdir(folder))
        assert b'francescas-trusted' in data and b'francescas-flagged' not in data, 'flagged shops must never reach the disk'
        return {'first page': 'blocked, no request sent', 'choices': 'kept', 'flagged shops': 'forgotten, not on disk', 'in sync': r.in_sync()}
    r.check('restart: protected from the first page, choices kept, flagged shops forgotten', normal)

    # Before the crash tests: after a crash Chrome restores no tabs by itself.
    def restored():
        tabs = [r.page('http://%s/cart?id=7' % SCAM), r.page('http://scam-later.test/')]
        assert tabs[0].url().startswith(BLOCKED) and not tabs[1].url().startswith(EXT)
        time.sleep(4)  # Chrome saves its open tabs a few seconds late
        r.serve(['scam-c.test', 'scam-later.test'])
        b = r.restart(extra_args=['--restore-last-session'])
        urls = lambda: [t['url'] for t in b.send('Target.getTargets')['targetInfos'] if t['type'] == 'page']
        p = r.page(EXT + '/pages/options.html')
        r.check_now(p)
        wait_until(lambda: sum(u.startswith(BLOCKED) for u in urls()) >= 2, what='both tabs on the warning: %r' % urls())
        assert any(u.endswith('/cart?id=7') for u in urls()), urls()
        p.close()
        return {'restored warning': 'still a warning', 'restored tab, listed since': 'warning'}
    r.check('restart: restored tabs show the warning, also if the site was listed since', restored)

    def crash_in_update():
        r.serve(['scam-crash.test'])
        r.set_meta(lastSuccessAt=(time.time() - 1.1 * DAY) * 1000, lastAttemptAt=0)
        gate = threading.Event()
        r.servers.list_host(LIST_HOSTS[0]).gate = gate
        r.servers.clear()
        p = r.page(EXT + '/pages/options.html')
        p.eval("chrome.runtime.sendMessage({type: 'settings:check'}); 1")
        wait_until(lambda: r.servers.seen(host=LIST_HOSTS[0]), what='download started')
        r.restart(kill=True)
        gate.set()
        r.servers.list_host(LIST_HOSTS[0]).gate = None
        assert r.blocked('http://%s/' % SCAM), 'old list still blocks'
        r.wait_listed('scam-crash.test')
        assert r.blocked('http://scam-crash.test/')
        return {'after the crash': 'old list still blocks', 'new list': 'arrives by itself', 'in sync': r.in_sync()}
    r.check('crash: Chrome dies in the middle of a list download', crash_in_update)

    def crash_after_choice():
        out = []
        for delay in (0, 0.01, 0.05):
            p = r.page('http://scam-b.test/')
            p.click('Continue anyway')
            p.click('Open the site anyway')
            time.sleep(delay)
            r.restart(kill=True)
            kept = 'scam-b.test' in r.storage().get('exceptions', {})
            r.in_sync()
            assert r.blocked('http://scam-b.test/') != kept, 'rules and settings disagree'
            assert r.blocked('http://%s/' % SCAM)
            out.append('kept' if kept else 'asks again')
            p = r.page(EXT + '/pages/options.html')
            if kept:
                p.click('Block scam-b.test again')
                wait_until(lambda: 'scam-b.test' not in r.storage()['exceptions'], what='undone')
            p.close()
        return {'choice': out}
    r.check('crash: Chrome dies right after "Open the site anyway"', crash_after_choice)

    def overlap():
        for i in range(4):
            r.serve(['scam-c.test'] + ['scam-new-%d.test' % n for n in range(i + 1)])
            r.set_meta(lastSuccessAt=(time.time() - 1.1 * DAY) * 1000, lastAttemptAt=0)
            r.restart(kill=bool(i % 2))
            r.wait_listed('scam-new-%d.test' % i)
            time.sleep(0.5)
            r.in_sync()
        return {'restarts with a new list waiting': 4}
    r.check('restart: the startup work never undoes a list that arrives at the same time', overlap)


def fault_tests(r):
    def worker():
        r.stop_worker()
        assert r.blocked('http://%s/' % SCAM), 'blocking needs no worker'
        r.stop_worker()
        p = r.page('http://francescas-worker.com/')
        wait_until(lambda: has_caution(p), what='caution')
        r.stop_worker()
        p.goto('http://francescas-worker.com/about')
        wait_until(lambda: has_small_reminder(p), what='reminder after another stop')
        r.stop_worker()
        p.click('Leave this site')
        wait_until(lambda: p.url().startswith('chrome://new'), what='left')
        p.close()
        return {'stopped 4 times': 'blocking, caution, reminder and buttons all work'}
    r.check('worker: Chrome may stop the background worker at any time', worker)

    def worker_in_download():
        r.serve(['scam-w.test'])
        gate = threading.Event()
        r.servers.list_host(LIST_HOSTS[0]).gate = gate
        r.servers.clear()
        p = r.page(EXT + '/pages/options.html')
        p.eval("chrome.runtime.sendMessage({type: 'settings:check'}).catch(() => {}); 1")
        wait_until(lambda: r.servers.seen(host=LIST_HOSTS[0]), what='download started')
        p.close()
        r.stop_worker()
        gate.set()
        r.servers.list_host(LIST_HOSTS[0]).gate = None
        r.wake()
        alarm = r.sw("chrome.alarms.get('list-retry').then(a => a ?? null)")
        assert alarm, 'no retry is planned'
        r.sw("chrome.alarms.create('list-retry', {delayInMinutes: 0.01}).then(() => 1)")  # don't wait five minutes
        r.wait_listed('scam-w.test')
        wait_until(lambda: not r.sw("chrome.alarms.get('list-retry').then(a => a ?? null)"), what='no more retries')
        return {'retry planned in minutes': round((alarm['scheduledTime'] / 1000 - time.time()) / 60), 'new list': 'arrived', 'in sync': r.in_sync()}
    r.check('worker: stopped in the middle of a download, the retry is already planned', worker_in_download)

    def storage(name, damage):
        def run():
            r.sw(damage + '.then(() => 1)')
            r.stop_worker()
            r.wake()
            r.wait_listed(SCAM)
            assert r.storage()['meta']['token'] and r.storage()['meta']['installedAt'] > 0
            assert r.blocked('http://%s/' % SCAM), 'blocked, and the warning page accepts its token'
            return {'healed': True, 'in sync': r.in_sync()}
        return name, run
    r.check(*storage('storage: erased', 'chrome.storage.local.clear()'))
    r.check(*storage('storage: damaged', "chrome.storage.local.set({list: 'x', meta: {token: 5, installedAt: 'x', etags: 3}, exceptions: [1], trusted: null})"))

    def rules_lost():
        r.sw('chrome.declarativeNetRequest.updateDynamicRules({removeRuleIds: [1, 2, 3]}).then(() => 1)')
        p = r.page(EXT + '/pages/options.html')
        res = r.check_now(p)
        p.close()
        assert res['status'] == 'unchanged', res
        return {'after the next daily check': r.in_sync()}
    r.check('rules: lost blocking rules come back with the next check, even if the list is unchanged', rules_lost)

    def listed_while_open():
        p = r.page('http://scam-open.test/')
        assert not p.url().startswith(EXT)
        r.serve(['scam-open.test'])
        o = r.page(EXT + '/pages/options.html')
        assert r.check_now(o)['status'] == 'updated'
        wait_until(lambda: p.url().startswith(BLOCKED), what='open tab sent to the warning')
        p.close()
        o.close()
        return {'open tab': 'sent to the warning'}
    r.check('list: a site that gets listed while it is open is stopped', listed_while_open)

    def back():
        p = r.page('http://marias-knits.test/')
        p.goto('http://article.test/')
        r.serve(['scam-open.test', 'marias-knits.test'])
        o = r.page(EXT + '/pages/options.html')
        assert r.check_now(o)['status'] == 'updated'
        o.close()
        history = p.send('Page.getNavigationHistory')
        p.send('Page.navigateToHistoryEntry', {'entryId': history['entries'][history['currentIndex'] - 1]['id']})
        wait_until(lambda: p.url().startswith(BLOCKED), timeout=6, what='warning')
        p.close()  # Chrome drops pages it kept in memory whenever the blocking rules change
        return {'Back button to a site listed since': 'warning'}
    r.check('list: going back to a page that was listed in the meantime', back)

    def notices():
        notes = lambda: [t['url'].split('reason=')[1] for t in r.browser.send('Target.getTargets')['targetInfos'] if '/notice.html' in t['url']]
        o = r.page(EXT + '/pages/options.html')
        r.sw('chrome.storage.local.get("list").then(({list}) => chrome.storage.local.set({list: {...list, modified: %d}})).then(() => 1)' % ((time.time() - 31 * DAY) * 1000))
        for _ in range(3):
            r.check_now(o)
        assert notes() == ['list-old'], notes()
        r.all_lists(b'down', status=503)
        r.set_meta(lastSuccessAt=(time.time() - 31 * DAY) * 1000)
        for _ in range(3):
            assert r.check_now(o)['status'] == 'failed'
        assert sorted(notes()) == ['list-old', 'list-unreachable'], notes()
        assert r.blocked('http://%s/' % SCAM), 'the old list still blocks'
        o.close()
        return {'list 31 days old': 'one notice', 'hosts down for 31 days': 'one notice', 'blocking': 'still works'}
    r.check('stale list: one quiet notice each, never repeated, and blocking goes on', notices)

    def lost_and_offline():
        r.sw('chrome.storage.local.clear().then(() => 1)')
        r.stop_worker()
        r.wake()
        wait_until(lambda: r.sw("chrome.alarms.get('list-retry').then(a => a ?? null)"), timeout=20, what='retry planned')
        assert r.blocked('http://%s/' % SCAM), "Chrome's blocking rules still know the list"
        p = r.page('http://looktwice-test.invalid/')
        wait_text(p, 'This site is on a scam list')
        p.close()
        r.serve([])
        r.sw("chrome.alarms.create('list-retry', {delayInMinutes: 0.01}).then(() => 1)")
        r.wait_listed(SCAM)
        assert r.blocked('http://%s/' % SCAM)
        return {'offline': 'retry planned, listed sites still blocked', 'back online': 'list arrives by itself'}
    r.check('offline: all stored data lost and no internet: still protected, and recovers by itself', lost_and_offline)

    def at_once():
        p = r.page()
        hosts = ['francescas-one.com', 'francescas-two.com', 'francescas-three.com']
        for h in hosts:
            p.goto('http://%s/' % h)
            wait_until(lambda: has_caution(p), what='caution')
        p.goto(EXT + '/pages/options.html')
        p.eval("Promise.all(%s.map(domain => chrome.runtime.sendMessage({type: 'settings:trust', domain})))" % json.dumps(hosts))
        assert sorted(r.storage()['trusted']) == sorted(hosts), r.storage()['trusted']
        p.close()
        return {'three choices at the same moment': 'all kept'}
    r.check('settings: choices made at the same moment do not overwrite each other', at_once)

    def update_extension():
        p = r.page('http://francescas-update.com/')
        wait_until(lambda: has_caution(p), what='caution')
        before = r.storage()
        r.extensions_page('chrome.developerPrivate.reload(%s, {failQuietly: true})' % json.dumps(EXT_ID))
        time.sleep(1)
        p.click('Leave this site')  # the caution of the old version, cut off from LookTwice
        wait_until(lambda: not p.url().startswith('http'), what='the old caution can still leave the site')
        after = r.storage()
        assert after['trusted'] == before['trusted'] and after['meta']['token'] == before['meta']['token']
        assert r.blocked('http://%s/' % SCAM)
        p.goto('http://francescas-update.com/')
        wait_until(lambda: has_caution(p), what='caution from the new version')
        p.close()
        return {'choices': 'kept', 'open caution': 'its Leave button still works', 'in sync': r.in_sync()}
    r.check('update: reloading LookTwice keeps choices and protection', update_extension)

    def off_and_on():
        r.extensions_page('chrome.management.setEnabled(%s, false)' % json.dumps(EXT_ID))
        p = r.page('http://%s/' % SCAM)
        assert not p.url().startswith(EXT), 'LookTwice is off'
        r.extensions_page('chrome.management.setEnabled(%s, true)' % json.dumps(EXT_ID))
        wait_until(lambda: p.url().startswith(BLOCKED), what='the open scam site is caught when LookTwice is back')
        p.close()
        return {'opened while off': 'sent to the warning when LookTwice is switched on again'}
    r.check('off and on: sites opened while LookTwice was off are caught', off_and_on)

    def incognito():
        r.extensions_page('chrome.developerPrivate.updateExtensionConfiguration({extensionId: %s, incognitoAccess: true})' % json.dumps(EXT_ID))
        wait_until(lambda: r.sw('chrome.extension.isAllowedIncognitoAccess()'), what='Incognito allowed')
        win = r.sw("chrome.windows.create({incognito: true, url: 'http://%s/'}).then(w => w.id)" % SCAM)
        tab = lambda: r.sw('chrome.tabs.query({windowId: %d}).then(t => t[0].url || "")' % win)
        wait_until(lambda: tab().startswith(BLOCKED), what='red warning in Incognito')
        r.sw("chrome.tabs.query({windowId: %d}).then(t => chrome.tabs.update(t[0].id, {url: 'http://francescas-secret.com/'})).then(() => 1)" % win)
        flagged = lambda: sorted(r.sw('chrome.storage.session.get("cautions").then(s => Object.keys(s.cautions || {}))'))
        wait_until(lambda: 'francescas-secret.com' in flagged(), what='caution in Incognito')
        r.sw('chrome.windows.remove(%d).then(() => 1)' % win)
        wait_until(lambda: 'francescas-secret.com' not in flagged(), what='forgotten')
        scripts = r.sw('chrome.scripting.getRegisteredContentScripts()')
        assert 'francescas-secret' not in json.dumps([scripts, r.storage()]), scripts
        return {'red and amber': 'work', 'after closing the window': 'nothing remembered'}
    r.check('Incognito: both warnings work, and everything is forgotten with the window', incognito)

    def hostile_registry():
        answer = lambda d, **more: json.dumps({'ldhName': d, 'events': [{'eventAction': 'registration', 'eventDate': '2026-12-01T00:00:00Z'}], **more}).encode()
        bad = {'francescas-ra.com': (302, b'', [('Location', 'http://elsewhere.test/track')]),
               'francescas-rb.com': (200, answer('francescas-rb.com', notices=['x' * 1000000]), []),
               'francescas-rc.com': (200, b'<html><script>alert(1)</script>', []),
               'francescas-rd.com': (200, answer('other.com'), []),
               'francescas-re.com': (500, b'error', [])}
        r.servers.registries[REGISTRY] = bad
        r.servers.clear()
        pop = r.page(EXT + '/pages/popup.html')
        p = r.page()
        for host in bad:
            p.goto('http://%s/about' % host)
            tid = r.sw("chrome.tabs.query({url: '*://%s/*'}).then(t => t[0].id)" % host)
            res = pop.eval("chrome.runtime.sendMessage({type: 'popup:age', tabId: %d})" % tid)
            assert res == {'ok': False, 'age': 'The registry gave no date for this web address.'}, (host, res)
        assert len(r.servers.seen(host=REGISTRY)) == len(bad) and not r.servers.seen(host='elsewhere.test')
        p.close()
        pop.close()
        return {'redirect, 1 MB, HTML, wrong domain, error': 'all refused, redirect not followed'}
    r.check('registry: broken or hostile answers are refused', hostile_registry)


def stall_tests(r):
    def stalled():
        r.serve(['scam-s.test'])
        body = r.servers.list_host(LIST_HOSTS[0]).body
        gate = threading.Event()
        r.set_list(0, body, gate=gate)
        r.set_list(1, body, gate=gate)
        r.servers.list_host(LIST_HOSTS[1]).send_half_first = True
        r.set_list(2, body)
        r.set_meta(lastSuccessAt=(time.time() - 1.1 * DAY) * 1000, lastAttemptAt=0)
        r.servers.clear()
        r.sw("chrome.alarms.create('list-retry', {delayInMinutes: 0.01}).then(() => 1)")
        start = wait_until(lambda: r.servers.seen(host=LIST_HOSTS[0]), what='first host asked')[0]['time']
        second = wait_until(lambda: r.servers.seen(host=LIST_HOSTS[1]), timeout=40, what='the second host to be asked')[0]['time']
        third = wait_until(lambda: r.servers.seen(host=LIST_HOSTS[2]), timeout=40, what='the third host to be asked')[0]['time']
        time.sleep(1)
        assert r.blocked('http://scam-s.test/'), 'the new list is in use'
        gate.set()
        return {'seconds until the second and third host were asked': [round(second - start, 1), round(third - start, 1)]}
    r.check('slow network: one host never answers, one stops halfway through the file, and the update still works', stalled)


def main(part):
    r = None
    try:
        r = Rig(watch_workers=part != 'stall')
        print('Reliability tests: %s. Working folder %s' % (part, r.tmp), flush=True)
        {'restart': restart_tests, 'faults': fault_tests, 'stall': stall_tests}[part](r)
    finally:
        if r:
            r.browser.close()
            r.servers.close()
            shutil.rmtree(r.tmp, ignore_errors=True)
    return r


if __name__ == '__main__':
    failed = 0
    for part in sys.argv[1:] or ('restart', 'faults', 'stall'):
        run = main(part)
        bad = sum(not x['ok'] for x in run.results)
        print('\n%d passed, %d failed' % (len(run.results) - bad, bad))
        failed += bad
    sys.exit(1 if failed else 0)
