"""End-to-end tests of the amber caution in real Google Chrome. Standard library only.

Same setup as e2e.py: a throwaway profile, and every address resolves to the
local test server or not at all. Uses the repo's extension folder directly.

    python3 tests/e2e_amber.py            all parts
    python3 tests/e2e_amber.py show       when and where the caution shows
    python3 tests/e2e_amber.py attack     pages that fight the caution
    python3 tests/e2e_amber.py overlay    pages that draw over it, or slow the check down
"""
import base64
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import zlib
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cdp import CDPError, wait_until  # noqa: E402
from e2e import BLOCKED, EXT, EXT_ID, FILLER, LISTED, Run, make_list, wait_text  # noqa: E402
import static_checks  # noqa: E402

CAUTION = EXT + '/pages/caution.html'
TITLE = 'This may be a fake shop'
REGISTRY = 'rdap.verisign.com'
REMINDER = 'this may be a fake shop.'
TEST_SITE = 'looktwice-test.invalid'
SHOP = 'francescasonlinestore.com'
REPO_EXT = os.path.join(static_checks.REPO, 'extension')


def has_caution(page):
    return TITLE in page.texts() and not page.url().startswith(EXT)


def has_small_reminder(page):
    return REMINDER in page.texts()


def quiet(page, seconds=4.5):
    """No caution and no reminder, also after the page check's second look at 3 s."""
    end = time.time() + seconds
    while time.time() < end:
        if has_caution(page) or has_small_reminder(page) or page.url().startswith(EXT):
            return False
        time.sleep(0.3)
    return True


def on_site(page, host):
    return re.match(r'https?://%s/' % re.escape(host), page.url())  # Chrome may switch to https


def pixel(page, x, y):
    """The color really on screen at a point, from a 1x1 screenshot."""
    shot = page.send('Page.captureScreenshot', {'format': 'png', 'clip': {'x': x, 'y': y, 'width': 1, 'height': 1, 'scale': 1}})
    data, pos, idat = base64.b64decode(shot['data']), 8, b''
    while pos < len(data):
        size, kind = struct.unpack('>I4s', data[pos:pos + 8])
        if kind == b'IDAT':
            idat += data[pos + 8:pos + 8 + size]
        pos += size + 12
    return tuple(zlib.decompress(idat)[1:4])  # one filter byte, then R, G, B


def drawn(page):
    """True if the caution's amber edge is really visible on screen."""
    box = card_box(page)
    return bool(box) and pixel(page, box['x'] + 1, box['y'] + box['height'] // 2) in ((0xb5, 0x47, 0x08), (0xfd, 0xb0, 0x22))  # light, dark


def main(part):
    r = Run()
    print('Amber caution tests: %s. Working folder %s' % (part, r.tmp), flush=True)
    try:
        now = datetime.now(timezone.utc)
        r.servers.registries[REGISTRY] = {
            'francescas-newshop.com': (now - timedelta(days=12)).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'francescas.com': '1999-05-14T04:00:00Z',
        }
        b = r.browser = r.launch(extra_hosts=['*francescas*.com', 'nordstromrack.com', REGISTRY])
        # In the 'show' part no list knows francescasonlinesale.com.
        listed = LISTED if part == 'attack' else LISTED[1:]
        r.set_list(0, make_list(time.time() - 3600, FILLER + listed), etag='"v1"')
        tab = r.page()

        def install():
            res = b.send('Extensions.loadUnpacked', {'path': REPO_EXT})
            assert res['id'] == EXT_ID, res
            wait_until(lambda: len((r.storage().get('list') or {}).get('domains', [])) > 9000, timeout=30, what='list')
            return {'version': static_checks.manifest()['version']}
        r.check('setup: the extension loads and downloads the test list', install)

        if part == 'show':
            # ---- when it shows -----------------------------------------------------------
            def copycat():
                start = time.time()
                tab.goto('http://%s/' % SHOP)
                wait_until(lambda: has_caution(tab), what='caution')
                ms = round((time.time() - start) * 1000)
                wait_until(lambda: r.sw("chrome.storage.session.get('cautions')")['cautions'][SHOP].get('seen'), what='long enough to read')
                texts = tab.texts()
                assert "It uses the name Francesca's, but the official site is francescas.com." in texts, texts
                badge = r.sw("chrome.tabs.query({url: '*://%s/*'}).then(([t]) => chrome.action.getBadgeText({tabId: t.id}))" % SHOP)
                assert badge == '!', badge
                assert SHOP not in json.dumps(r.storage()), 'a flagged shop must not be written to disk'
                r.metrics['caution shown (ms after opening the page)'] = ms
                return {'ms': ms, 'signs': sign_lines(tab)}
            r.check('amber: an unlisted copy of francescas.com shows the caution, kept in memory only', copycat)

            def the_original():
                p = r.page('http://%s/' % LISTED[0])
                wait_until(lambda: has_caution(p), what='caution')
                signs = sign_lines(p)
                p.close()
                return {'signs': signs}
            r.check('amber: francescasonlinesale.com itself gets the caution when no list knows it', the_original)

            def careful_copy():
                p = r.page('http://francescasglobalstore.com/careful')
                wait_until(lambda: has_caution(p), what='caution')
                signs = sign_lines(p)
                p.close()
                return {'signs': signs}
            r.check('amber: a careful copy whose title has other words around the brand name', careful_copy)

            def moves_on():
                host, out = 'http://francescas-hop.com', []
                p = r.page(host + '/')
                wait_until(lambda: has_caution(p), what='caution')
                p.goto(host + '/dresses')  # after a blink: nobody could read it
                wait_until(lambda: has_caution(p), what='the full caution again')
                out.append('full caution')
                time.sleep(3.5)
                p.goto(host + '/dresses')
                wait_until(lambda: has_small_reminder(p), what='reminder')
                time.sleep(1)
                assert not has_caution(p), 'the full caution was already read'
                out.append('reminder')
                p.close()
                return out
            r.check('amber: a shop that moves you on at once cannot use up the full caution', moves_on)

            def odd_addresses():
                urls = ['http://my_shop.francescas-odd1.com/', 'http://-shop-.francescas-odd2.com/',
                        'http://francescas-odd4.com/?ad=%s' % ('a' * 20000), 'http://francescas-odd5.com/#%s' % ('a' * 1000000)]
                for url in urls:
                    p = r.page(url)
                    wait_until(lambda: has_caution(p), what='caution at ' + url[:60])
                    p.close()
                return {'addresses': len(urls), 'longest': max(map(len, urls))}
            r.check('amber: odd subdomains and very long addresses do not get a shop past the check', odd_addresses)

            def demo():
                server = subprocess.Popen([sys.executable, os.path.join(static_checks.REPO, 'tests', 'demo.py'), '0'], stdout=subprocess.PIPE, text=True)
                try:
                    url = re.search(r'http://\S+', server.stdout.readline()).group()
                    p = r.page(url)
                    wait_until(lambda: has_caution(p), what='caution')
                    time.sleep(3.5)  # time to read it
                    p.goto(url + 'dresses')
                    wait_until(lambda: has_small_reminder(p), what='reminder')
                    p.close()
                finally:
                    server.terminate()
                    server.wait()
                return {'address': url}
            r.check('demo: the fake shop on your own computer shows the caution', demo)

            def no_warning():
                # All at once, next to a copycat that must show the caution in the same time.
                pages = []
                for name, url in [('official site, same page', 'http://francescas.com/'),
                                  ('small shop, 70% off sale, real contact details', 'http://marias-knits.test/'),
                                  ('its checkout', 'http://marias-knits.test/checkout'),
                                  ('very popular shop', 'http://nordstromrack.com/'),
                                  ('ordinary page', 'http://normal-shop.test/'), ('long article', 'http://article.test/')]:
                    pages.append((name, r.page(url)))
                control = r.page('http://francescas-control.com/')
                wait_until(lambda: has_caution(control), what='caution on the control page')
                end = time.time() + 5  # past the page check's second look at 3 s
                while time.time() < end:
                    for name, p in pages:
                        assert quiet(p, 0.01), '%s: %r' % (name, p.texts()[:5])
                    time.sleep(0.3)
                for _, p in pages + [('', control)]:
                    p.close()
                return {name: 'nothing shown' for name, _ in pages}
            r.check('no warning: francescas.com, honest shops, popular shops and ordinary pages', no_warning)

            def generic():
                p = r.page('http://crypto-shop.test/')
                wait_until(lambda: has_caution(p), what='caution')
                signs = sign_lines(p)
                p.close()
                return {'signs': signs}
            r.check('amber: a no-name fake shop (80% off, crypto and Zelle only) shows the caution', generic)

            # ---- on every page ---------------------------------------------------------------
            def every_page():
                out = {}
                for path, want in [('/dresses', has_small_reminder), ('/about', has_small_reminder), ('/strict', has_small_reminder),
                                   ('/checkout', has_caution)]:
                    tab.goto('http://%s%s' % (SHOP, path))
                    wait_until(lambda: want(tab), what=path)
                    time.sleep(0.3)
                    assert has_caution(tab) != has_small_reminder(tab), '%s: one card at a time' % path
                    out[path] = 'full caution' if has_caution(tab) else 'reminder'
                tab.goto('http://www.%s/about' % SHOP)
                wait_until(lambda: has_small_reminder(tab), what='www')
                return out
            r.check('every page: small reminder on later pages, full caution again at checkout', every_page)

            def spa():
                tab.goto('http://%s/spa' % SHOP)
                wait_until(lambda: has_small_reminder(tab), what='reminder')
                tab.click('Hide reminder on this page')
                wait_until(lambda: not has_small_reminder(tab), what='hidden')
                tab.click('Next page')
                wait_until(lambda: has_small_reminder(tab), what='back after in-page navigation')
                tab.click('Pay now')
                wait_until(lambda: has_caution(tab), what='full caution at in-page checkout')
                return {'next page': 'reminder', 'in-page checkout': 'full caution'}
            r.check('every page: also when the site changes pages without reloading', spa)

            def buttons():
                p = r.page('http://francescas-buttons.com/')
                wait_until(lambda: has_caution(p), what='caution')
                time.sleep(0.6)
                labels = button_labels(p)
                assert sorted(labels) == sorted(['Hide this caution on this page', 'Leave this site', 'Check domain age']), labels
                p.click('Hide this caution on this page')
                wait_until(lambda: not has_caution(p), what='closed')
                p.goto('http://francescas-buttons.com/checkout')
                wait_until(lambda: has_caution(p), what='back at checkout')
                time.sleep(0.6)
                p.click('Leave this site')
                wait_until(lambda: p.url().startswith('chrome://new'), what='left')
                p.close()
                return {'buttons': labels}
            r.check('caution: closes, leaves the site, and has no button that turns warnings off', buttons)

            # ---- domain age ------------------------------------------------------------------
            def age():
                host = 'francescas-newshop.com'
                p = r.page('http://%s/' % host)
                wait_until(lambda: has_caution(p), what='caution')
                time.sleep(4)
                assert r.servers.seen(host=REGISTRY) == [], 'the registry was asked before any click'
                p.click('Why, and how to check')
                p.click('Check domain age')
                line = wait_until(lambda: next((t for t in p.texts() if t.startswith('Registered ')), None), what='age')
                asked = r.servers.seen(host=REGISTRY)
                assert [x['path'] for x in asked] == ['/com/v1/domain/' + host], asked
                sent = {k.lower() for k in asked[0]['headers']}
                for h in ('cookie', 'referer', 'authorization'):
                    assert h not in sent, h
                assert line.endswith('(12 days ago).'), line
                p.close()
                p = r.page('http://%s/checkout' % host)
                wait_until(lambda: line in p.texts(), what='age remembered')
                p.close()
                assert len(r.servers.seen(host=REGISTRY)) == 1, 'asked once'
                p = r.page('http://francescas-unknown.com/')
                wait_until(lambda: has_caution(p), what='caution')
                time.sleep(0.6)
                p.click('Why, and how to check')
                p.click('Check domain age')
                wait_text(p, 'The registry gave no date for this web address.')
                p.close()
                return {'line': line, 'requests_before_click': 0, 'request': asked[0]['path']}
            r.check('domain age: the registry is asked only after a click, once, without cookies', age)

            def closed_early():
                r.developer_mode()
                for i in range(24):
                    p = r.page('http://francescas-early%d.com/' % i)
                    time.sleep(0.01 * i)
                    p.close()
                time.sleep(1.5)
                shown = r.chrome_complaints()
                assert shown == [], shown
                return {'tabs closed while being checked': 24, 'errors listed by Chrome': 0}
            r.check('tidy: closing a shop early leaves no error on the extensions page', closed_early)

            # ---- popup, settings, test address ----------------------------------------------------
            def popup():
                p = r.page(EXT + '/pages/popup.html')
                ask = lambda u: p.eval("chrome.runtime.sendMessage({type: 'popup:status', url: %s, tabId: -1}).then(r => r.site)" % json.dumps(u))
                flagged, clear = ask('http://%s/x' % SHOP), ask('http://marias-knits.test/')
                assert flagged['state'] == 'caution' and flagged['lines'], flagged
                assert clear['state'] == 'clear' and clear['canCheckAge'], clear
                # No caution on this one, but its address does borrow a brand's name.
                q = r.page('http://francescas-global-shop.com/unnamed')
                assert quiet(q), 'an address alone gives no caution'
                q.close()
                named = ask('http://francescas-global-shop.com/unnamed')
                assert named['state'] == 'named' and named['lines'] == ["The web address uses the name Francesca's, but the official site is francescas.com."], named
                official = ask('http://francescas.com/')
                assert official['state'] == 'clear', official
                p.close()
                return {'flagged': flagged['lines'], 'other': clear['state'], 'only the address': named['lines']}
            r.check('popup: shows the caution and its reasons', popup)

            opts = r.page(EXT + '/pages/options.html')

            def stop_and_again():
                wait_text(opts, SHOP)
                opts.click('Stop caution warnings for ' + SHOP)
                wait_until(lambda: 'Shops you trust' in opts.texts() and list(r.storage().get('trusted', {})) == [SHOP], what='trusted')
                tab.goto('http://%s/' % SHOP)
                assert quiet(tab), 'trusted shop must stay quiet'
                opts.goto(EXT + '/pages/options.html')
                opts.click('Show caution warnings for %s again' % SHOP)
                wait_until(lambda: r.storage().get('trusted') == {}, what='not trusted')
                tab.goto('http://%s/' % SHOP)
                wait_until(lambda: has_caution(tab), what='caution again')
                return {'stop warnings': 'quiet', 'warn again': 'caution is back'}
            r.check('settings: "Stop warnings" and "Warn again" work', stop_and_again)

            def test_address():
                mark = b.mark()
                opts.goto(EXT + '/pages/options.html')
                opts.click('Show a test warning')
                created = b.wait_event('Target.attachedToTarget', lambda e: e['targetInfo']['type'] == 'page', since=mark)
                tid = created['targetInfo']['targetId']
                url = wait_until(lambda: (lambda u: u if u.startswith(BLOCKED) else None)(
                    b.send('Target.getTargetInfo', {'targetId': tid})['targetInfo']['url']), what='test warning')
                b.send('Target.closeTarget', {'targetId': tid})
                assert TEST_SITE in url, url
                p = r.page('http://%s/' % TEST_SITE)
                wait_text(p, 'This is a test. LookTwice is working, and there is no real site behind this address.')
                assert p.eval("document.getElementById('continue').hidden && document.getElementById('why').hidden")
                p.close()
                return {'settings button': 'opens the red page', 'continue button': 'hidden'}
            r.check('test address: always shows the red page and says it is a test', test_address)

        if part == 'attack':
            # ---- attacks ------------------------------------------------------------------------
            def tamper(path):
                def run():
                    host = 'francescas-%s.com' % path
                    p = r.page('http://%s/%s' % (host, path))
                    wait_until(lambda: p.url().startswith(CAUTION), timeout=20, what='full-page caution')
                    wait_text(p, TITLE)
                    texts = p.texts()
                    assert '%s kept hiding this warning, so LookTwice is showing it here.' % host in texts, texts
                    p.click('Go back to the site')
                    wait_until(lambda: on_site(p, host), what='back on the site')
                    time.sleep(4)
                    assert on_site(p, host), 'must not loop after the user chose to go back'
                    p.close()
                    return {'result': 'full page, then respects "Go back to the site"'}
                return run
            r.check('attack: a page that deletes the caution gets the full-page warning', tamper('remove'))
            r.check('attack: a page that covers the caution gets the full-page warning', tamper('cover'))

            def css_hide():
                out = {}
                for path in ('hide', 'fade'):
                    p = r.page('http://francescas-%s.com/%s' % (path, path))
                    wait_until(lambda: has_caution(p) and drawn(p), what=path + ': caution on screen')
                    time.sleep(3)
                    assert drawn(p), '%s: the caution must stay on screen' % path
                    page_color = pixel(p, 20, 20)
                    assert path != 'fade' or min(page_color) > 240, 'the page itself is faded out: %r' % (page_color,)
                    p.close()
                    out[path] = 'caution still on screen (checked by pixel)'
                return out
            r.check('attack: page styles cannot hide, move or fade the caution', css_hide)

            def clobber():
                p = r.page('http://francescas-clobber.com/clobber')
                wait_until(lambda: has_caution(p), what='caution')
                p.close()
                return {'result': 'caution shown'}
            r.check('attack: page elements named after browser functions do not break the check', clobber)

            def swallow():
                p = r.page('http://francescas-swallow.com/swallow')
                wait_until(lambda: has_caution(p), what='caution')
                time.sleep(1.5)
                assert has_caution(p), 'scripted clicks must not close it'
                assert p.eval('window.leaks') == [], p.eval('window.leaks')
                p.click('Hide this caution on this page')
                wait_until(lambda: not has_caution(p), what='a real click works although the page swallows clicks')
                p.close()
                return {'scripted clicks': 'ignored', 'real click': 'works', 'leaks': []}
            r.check('attack: pages cannot press, read or disable the buttons', swallow)

            def cached_listed():
                # A page from a site's own offline cache never passes Chrome's blocking rules.
                # Switching the rules off for a moment gives the same situation.
                rules = r.sw('chrome.declarativeNetRequest.getDynamicRules()')
                r.sw('chrome.declarativeNetRequest.updateDynamicRules({removeRuleIds: %s}).then(() => 1)' % [x['id'] for x in rules])
                p = r.page()
                try:
                    p.goto('http://%s/' % LISTED[0])
                    wait_until(lambda: p.url().startswith(BLOCKED), what='red warning')
                    wait_text(p, 'This site is on a scam list')
                finally:
                    p.close()
                    r.sw('chrome.declarativeNetRequest.updateDynamicRules({addRules: %s}).then(() => 1)' % json.dumps(rules))
                return {'result': 'red warning'}
            r.check('red: a listed shop that slips past the blocking rules is caught by the page check', cached_listed)

            def fake_messages():
                p = r.page('http://marias-knits.test/')
                time.sleep(1)
                world = [e['params']['context']['id'] for e in b.events('Runtime.executionContextCreated')
                         if e.get('sessionId') == p.session and e['params']['context'].get('name') == 'LookTwice'][-1]
                out = {}
                for name, msg in [('turn warnings off', {'type': 'settings:trust', 'domain': SHOP}),
                                  ('look up an age', {'type': 'popup:age', 'tabId': 1}),
                                  ('age on an unflagged site', {'type': 'caution:age'}),
                                  ('full page on an unflagged site', {'type': 'caution:tampered'}),
                                  ('malformed summary', {'type': 'page:features', 'features': {'claims': '<b>'}})]:
                    res = p.send('Runtime.evaluate', {'contextId': world, 'awaitPromise': True, 'returnByValue': True,
                                 'expression': 'chrome.runtime.sendMessage(%s).then(r => r === undefined ? "ignored" : r, () => "ignored")' % json.dumps(msg)})
                    out[name] = res['result']['value']
                assert out['turn warnings off'] == out['look up an age'] == out['malformed summary'] == 'ignored', out
                assert out['age on an unflagged site'] == out['full page on an unflagged site'] == {'ok': False}, out
                p.close()
                return out
            before = len(r.servers.seen(host=REGISTRY))
            r.check('attack: even a hijacked page script cannot turn warnings off or start lookups', fake_messages)
            assert len(r.servers.seen(host=REGISTRY)) == before

        if part == 'overlay':
            def readable(p):
                """The caution has its normal size, an opaque background, and text in another color."""
                box = card_box(p)
                if not box or box['width'] < 250 or not drawn(p):
                    return False
                return pixel(p, box['x'] + box['width'] // 2, box['y'] + 5) in ((0xff, 0xff, 0xff), (0x20, 0x22, 0x27))

            def leave_works(p):
                p.click('Leave this site')
                wait_until(lambda: p.url().startswith('chrome://new'), timeout=3, what='"Leave this site" to work')

            def fights(path, full):
                def run():
                    p = r.page('http://francescas-%s.com/%s' % (path, path))
                    wait_until(lambda: has_caution(p) or p.url().startswith(CAUTION), what='caution')
                    if full:
                        wait_until(lambda: p.url().startswith(CAUTION), timeout=15, what='full-page caution')
                        wait_text(p, TITLE)
                    else:
                        time.sleep(7)  # longer than the guard needs to take over
                        assert not p.url().startswith(CAUTION), 'must not take over the page for this'
                        assert readable(p), 'not readable: %r' % card_box(p)
                    leave_works(p)
                    p.close()
                    return {'caution': 'full page' if full else 'readable on the page', 'Leave button': 'works'}
                return run
            r.check('overlay: a page that shrinks everything to 5% gets the full page', fights('zoom', full=True))
            r.check('overlay: a page cannot repaint the caution', fights('paint', full=False))
            r.check('overlay: the caution still works while a dialog is open, without overreacting', fights('dialog', full=False))
            r.check('overlay: a page that switches off all clicks gets the full page', fights('inert', full=True))
            r.check('overlay: a page that draws an old picture of itself on top gets the full page', fights('transition', full=True))
            r.check('overlay: a page that rewrites itself completely gets the full page', fights('reopen', full=True))

            def check_time(p):
                world = [e['params']['context']['id'] for e in b.events('Runtime.executionContextCreated')
                         if e.get('sessionId') == p.session and e['params']['context'].get('name') == 'LookTwice'][-1]
                read = lambda: p.send('Runtime.evaluate', {'contextId': world, 'returnByValue': True,
                                      'expression': "(l => l.runs ? l.ms / l.runs : 0)(globalThis[Symbol.for('looktwice')])"}, timeout=40)['result']['value']
                return wait_until(read, timeout=45, what='page check to finish')

            def slow_text():
                out = {}
                for name, url in [('hostile shop', 'http://francescas-slowtext.com/slowtext'), ('200,000 digits', 'http://article.test/digits')]:
                    p = r.page(url)
                    out[name] = round(check_time(p), 1)
                    if 'slowtext' in url:
                        wait_until(lambda: has_caution(p), what='caution')
                    p.close()
                assert max(out.values()) < 150, 'the page check took %r ms' % out
                return {k + ' (ms)': v for k, v in out.items()}
            r.check('slow text: no text can make the page check hang', slow_text)

            def flood():
                p = r.page('http://article.test/')
                p.eval("(async () => { for (let i = 0; i < 400; i++) { history.replaceState({}, '', '/p' + i); if (i % 20 === 0) await new Promise((d) => setTimeout(d, 50)); } return 1 })()")
                time.sleep(2)
                world = [e['params']['context']['id'] for e in b.events('Runtime.executionContextCreated')
                         if e.get('sessionId') == p.session and e['params']['context'].get('name') == 'LookTwice'][-1]
                runs = p.send('Runtime.evaluate', {'contextId': world, 'returnByValue': True, 'expression': "globalThis[Symbol.for('looktwice')].runs"})['result']['value']
                p.close()
                assert runs <= 6, runs
                return {'page changes': 400, 'checks run': runs}
            r.check('flood: a page that changes its address all the time is not checked each time', flood)

            def many_pages():
                # A long visit to a shop that never reloads. The test speeds up LookTwice's clock.
                p = r.page('http://article.test/')
                time.sleep(1)
                world = [e['params']['context']['id'] for e in b.events('Runtime.executionContextCreated')
                         if e.get('sessionId') == p.session and e['params']['context'].get('name') == 'LookTwice'][-1]
                inside = lambda js: p.send('Runtime.evaluate', {'contextId': world, 'returnByValue': True, 'awaitPromise': True, 'expression': js})['result'].get('value')
                wait_until(lambda: inside("globalThis[Symbol.for('looktwice')].runs") >= 2, what='the first two checks')
                inside('''(() => { const wait = setTimeout, clock = performance.now.bind(performance); self.skipped = 0; self.waits = [];
                  setTimeout = (fn, ms) => { self.waits.push(ms); return wait(fn, 5); }; performance.now = () => clock() + self.skipped; })()''')
                runs = []
                for step in range(30):
                    p.eval("history.pushState({}, '', '/item%d')" % step)
                    time.sleep(0.06)
                tired = inside('self.waits.slice(-1)[0]')
                inside('self.skipped = 60000')  # a minute later, at the checkout
                before = inside("globalThis[Symbol.for('looktwice')].runs")
                p.eval("history.pushState({}, '', '/checkout')")
                wait_until(lambda: inside("globalThis[Symbol.for('looktwice')].runs") > before, what='checked again')
                after = inside('self.waits.slice(-1)[0]')
                p.close()
                assert tired >= 10000 and after <= 1000, (tired, after)
                return {'wait after 30 quick pages (ms)': tired, 'wait a minute later (ms)': after}
            r.check('flood: but a long visit without reloading is still checked, also at the checkout', many_pages)

        def privacy():
            external = sorted({u.split('?')[0] for u in r.extension_requests() if not u.startswith(EXT + '/')})
            registry = [u for u in external if urlsplit(u).hostname == REGISTRY]
            rest = [u for u in external if u not in registry and u not in static_checks.config_sources()]
            assert not rest, 'unexpected addresses: %r' % rest
            clicked = ('francescas-newshop.com', 'francescas-unknown.com') if part == 'show' else ()
            assert sorted(registry) == ['https://%s/com/v1/domain/%s' % (REGISTRY, h) for h in clicked], registry
            stored = json.dumps(r.storage())
            leaked = [d for d in (SHOP, 'crypto-shop.test', 'marias-knits.test', 'francescas-newshop.com', 'nordstromrack.com') if d in stored]
            assert not leaked, 'visited sites written to disk: %r' % leaked
            return {'registry lookups': len(registry), 'all after a click': True, 'visited sites on disk': 0}
        r.check('privacy: no contact except the list and clicked age lookups; no visited site on disk', privacy)
    finally:
        if r.browser:
            r.browser.close()
        r.servers.close()
        shutil.rmtree(r.tmp, ignore_errors=True)
    return r


def sign_lines(page):
    return page_list(page, 'LI')


def page_list(page, name):
    """Text of every <li> inside LookTwice's card (it holds the only closed shadow root)."""
    doc = page.send('DOM.getDocument', {'depth': -1, 'pierce': True})['root']
    out = []

    def text(n):
        return n.get('nodeValue', '') if n.get('nodeType') == 3 else ''.join(text(c) for c in n.get('children', ()))

    def walk(n, inside):
        if inside and n.get('nodeName') == name:
            out.append(text(n))
        for c in n.get('children', ()):
            walk(c, inside)
        for c in n.get('shadowRoots', ()):
            walk(c, c.get('shadowRootType') == 'closed')

    walk(doc, False)
    links = ('Google Safe Browsing', 'VirusTotal', 'ScamAdviser', 'BBB')
    return [t for t in out if not t.startswith(links)]


def button_labels(page):
    doc = page.send('DOM.getDocument', {'depth': -1, 'pierce': True})['root']
    out = []

    def text(n):
        return n.get('nodeValue', '') if n.get('nodeType') == 3 else ''.join(text(c) for c in n.get('children', ()))

    def walk(n, inside):
        if inside and n.get('nodeName') == 'BUTTON':
            a = n.get('attributes', [])
            out.append(dict(zip(a[::2], a[1::2])).get('aria-label') or text(n))
        for c in n.get('children', ()):
            walk(c, inside)
        for c in n.get('shadowRoots', ()):
            walk(c, c.get('shadowRootType') == 'closed')

    walk(doc, False)
    return out


def card_box(page):
    doc = page.send('DOM.getDocument', {'depth': -1, 'pierce': True})['root']
    found = []

    def walk(n):
        a = n.get('attributes') or []
        if n.get('nodeName') == 'DIV' and 'card' in (dict(zip(a[::2], a[1::2])).get('class') or '').split():
            found.append(n['nodeId'])
        for key in ('children', 'shadowRoots'):
            for c in n.get(key, ()):
                walk(c)

    walk(doc)
    if not found:
        return None
    q = page.send('DOM.getBoxModel', {'nodeId': found[0]})['model']['border']
    return {'x': round(q[0]), 'y': round(q[1]), 'width': round(q[2] - q[0]), 'height': round(q[5] - q[1])}


if __name__ == '__main__':
    failed = 0
    for part in sys.argv[1:] or ('show', 'attack', 'overlay'):
        run = main(part)
        bad = sum(not x['ok'] for x in run.results)
        print('\n%d passed, %d failed' % (len(run.results) - bad, bad))
        print('metrics:', json.dumps(run.metrics))
        failed += bad
    sys.exit(1 if failed else 0)
