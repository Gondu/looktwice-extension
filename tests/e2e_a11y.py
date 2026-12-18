"""Can everyone use LookTwice? Checks every screen in real Chrome against WCAG 2.2 AA
points that a program can measure: names, contrast, button size, keyboard use,
narrow windows and large text, high-contrast mode, and language.

    python3 tests/e2e_a11y.py

What it can't judge: how the warnings sound in a real screen reader.
"""
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cdp import CDPError, wait_until  # noqa: E402
from e2e import BLOCKED, EXT, EXT_ID, FILLER, LISTED, SCAM, Run, has_reminder, make_list, wait_text  # noqa: E402
from e2e_amber import CAUTION, has_caution, has_small_reminder  # noqa: E402
import static_checks  # noqa: E402


def rgb(text):
    return [float(x) for x in re.findall(r'[\d.]+', text)][:4]


def luminance(color):
    parts = [c / 255 for c in color[:3]]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class Screen:
    """One LookTwice screen: a whole page, or LookTwice's card inside a shop's page."""

    def __init__(self, page, card=False):
        self.page, self.card = page, card
        page.send('DOM.enable')
        page.send('CSS.enable')

    def nodes(self):
        """Every element of the screen, with its own text. Closed shadow roots included."""
        root = self.page.send('DOM.getDocument', {'depth': -1, 'pierce': True})['root']
        out = []

        def walk(n, inside, above=()):
            if n.get('nodeType') == 1:
                above = (n, *above)
            for shadow in n.get('shadowRoots', ()):
                walk(shadow, inside or (self.card and shadow.get('shadowRootType') == 'closed'), above)
            for c in n.get('children', ()):
                walk(c, inside, above)
            if inside and n.get('nodeType') == 1 and n['nodeName'] not in ('HEAD', 'SCRIPT', 'STYLE', 'TITLE', 'LINK', 'META'):
                text = ''.join(c.get('nodeValue', '') for c in n.get('children', ()) if c.get('nodeType') == 3).strip()
                attrs = n.get('attributes', [])
                out.append({'id': n['nodeId'], 'backend': n['backendNodeId'], 'tag': n['nodeName'], 'text': text, 'attrs': dict(zip(attrs[::2], attrs[1::2])),
                            'above': [a['nodeId'] for a in above],
                            'in_sentence': len(above) > 1 and any(c.get('nodeType') == 3 and len(c['nodeValue'].strip()) > 3 for c in above[1].get('children', ()))})
        walk(root, not self.card)
        return out

    def box(self, node):
        try:
            quad = self.page.send('DOM.getBoxModel', {'nodeId': node['id']})['model']['border']
        except CDPError:
            return None  # not shown
        return {'x': quad[0], 'y': quad[1], 'w': quad[2] - quad[0], 'h': quad[5] - quad[1]}

    def style(self, node):
        return {p['name']: p['value'] for p in self.page.send('CSS.getComputedStyleForNode', {'nodeId': node['id']})['computedStyle']}

    def open_details(self):
        for n in self.nodes():
            if n['tag'] == 'DETAILS' and 'open' not in n['attrs'] and self.box(n):
                self.page.send('DOM.setAttributeValue', {'nodeId': n['id'], 'name': 'open', 'value': ''})

    def problems(self):
        """Contrast, text size, names and button size."""
        found, checked, lowest = [], 0, 99
        for n in self.nodes():
            box = self.box(n)
            if not box or not box['w']:
                continue
            style = self.style(n)
            if n['text']:
                back = next((c for c in (rgb(self.style({'id': i})['background-color']) for i in n['above']) if len(c) == 3), [255, 255, 255])
                size, bold = float(style['font-size'][:-2]), int(style['font-weight']) >= 700
                need = 3 if size >= 24 or (bold and size >= 18.66) else 4.5
                ratio = contrast(rgb(style['color']), back)
                lowest = min(lowest, ratio)
                checked += 1
                if ratio < need:
                    found.append('contrast %.2f for %r' % (ratio, n['text'][:40]))
                if size < 13:
                    found.append('text of only %g pixels: %r' % (size, n['text'][:40]))
            if n['tag'] in ('BUTTON', 'A', 'SUMMARY'):
                ax = self.page.send('Accessibility.getPartialAXTree', {'backendNodeId': n['backend'], 'fetchRelatives': False})['nodes'][0]
                if not ax.get('name', {}).get('value', '').strip():
                    found.append('no name: %s %r' % (n['tag'], n['text']))
                if min(box['w'], box['h']) < 23.5 and not n['in_sentence']:  # links inside a sentence are exempt
                    found.append('smaller than 24x24: %r is %dx%d' % (n['attrs'].get('aria-label') or n['text'], box['w'], box['h']))
        return found, checked, round(lowest, 1)


def main():
    r = Run()
    print('Accessibility tests. Working folder %s' % r.tmp, flush=True)
    try:
        b = r.launch(extra_hosts=['*francescas*.com'])
        r.set_list(0, make_list(time.time() - 3600, FILLER + LISTED), etag='"v1"')
        assert b.send('Extensions.loadUnpacked', {'path': os.path.join(static_checks.REPO, 'extension')})['id'] == EXT_ID
        wait_until(lambda: r.storage().get('list'), timeout=20, what='list')

        def key(p, name, modifiers=0):
            code = {'Tab': 9, 'Enter': 13, ' ': 32}[name]
            text = {'Enter': '\r', ' ': ' '}.get(name)
            for kind in ('keyDown', 'keyUp'):
                p.send('Input.dispatchKeyEvent', {'type': kind, 'key': name, 'code': {' ': 'Space'}.get(name, name), 'windowsVirtualKeyCode': code,
                                                  'modifiers': modifiers, **({'text': text} if text and kind == 'keyDown' else {})})

        def shop(name, path=''):
            p = r.page('http://francescas-%s.com/%s' % (name, path))
            wait_until(lambda: has_caution(p), what='caution')
            return p

        p = r.page('http://scam-a.test/')
        p.click('Continue anyway')
        p.click('Open the site anyway')
        wait_until(lambda: has_reminder(p), what='reminder')
        screens = {'red reminder': Screen(p, card=True)}
        screens['caution'] = Screen(shop('one'), card=True)
        p = shop('two')
        p.goto('http://francescas-two.com/about')
        wait_until(lambda: has_small_reminder(p), what='amber reminder')
        screens['amber reminder'] = Screen(p, card=True)
        p = r.page('http://%s/' % SCAM)
        wait_text(p, 'This site is on a scam list')
        screens['red warning'] = Screen(p)
        p = r.page('http://%s/' % LISTED[2])
        wait_text(p, 'This site is on a scam list')
        p.click('Continue anyway')
        screens['red warning, confirm'] = Screen(p)
        p = shop('three', 'zoom')
        wait_until(lambda: p.url().startswith(CAUTION), timeout=15, what='full-page caution')
        wait_until(lambda: p.eval("Boolean(document.querySelector('main:not([hidden])'))"), what='text')
        screens['full-page caution'] = Screen(p)
        for name, path in {'settings': 'options.html', 'popup': 'popup.html', 'notice': 'notice.html?reason=access-lost'}.items():
            p = r.page(EXT + '/pages/' + path)
            time.sleep(0.5)
            screens[name] = Screen(p)

        for name, screen in screens.items():
            def look(screen=screen):
                screen.open_details()
                out = {}
                for scheme in ('light', 'dark'):
                    screen.page.send('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-color-scheme', 'value': scheme}]})
                    time.sleep(0.2)
                    found, checked, lowest = screen.problems()
                    assert checked >= 2, 'only %d texts found' % checked
                    out[scheme] = found or 'lowest contrast %s in %d texts' % (lowest, checked)
                screen.page.send('Emulation.setEmulatedMedia', {'features': []})
                assert all(isinstance(v, str) for v in out.values()), json.dumps(out)
                return out
            r.check('%s: contrast, text size, names and button size, light and dark' % name, look)

        def narrow():
            out = {}
            for name in ('red warning', 'red warning, confirm', 'full-page caution', 'settings', 'notice', 'caution', 'red reminder'):
                s = screens[name]
                if s.card:  # a scrollbar that takes up space, as on Windows and Linux
                    s.page.eval('''(() => { const css = new CSSStyleSheet(); css.replaceSync('html::-webkit-scrollbar { width: 17px } body { min-height: 3000px }');
                        document.adoptedStyleSheets = [css]; })()''')
                s.page.send('Emulation.setDeviceMetricsOverride', {'width': 320, 'height': 640, 'deviceScaleFactor': 1, 'mobile': False})
                time.sleep(0.2)
                boxes = [(n, s.box(n)) for n in s.nodes()]
                wide = [(n['text'] or n['tag'])[:30] for n, box in boxes if box and box['w'] and (box['x'] < -1 or box['x'] + box['w'] > 321)]
                s.page.send('Emulation.clearDeviceMetricsOverride')
                out[name] = wide
            assert not any(out.values()), out
            return {'screens that fit in 320 pixels': len(out)}
        r.check('narrow window, or text at 400%: nothing is cut off sideways', narrow)

        def high_contrast():
            out = {}
            for name, s in screens.items():
                s.page.send('Emulation.setEmulatedMedia', {'features': [{'name': 'forced-colors', 'value': 'active'}]})
                time.sleep(0.2)
                for n in s.nodes():
                    is_card = 'card' in n['attrs'].get('class', '').split()  # its shadow disappears in this mode
                    if (n['tag'] == 'BUTTON' or is_card) and s.box(n):
                        style = s.style(n)
                        if float(style['border-top-width'][:-2]) < 1 or style['border-top-style'] == 'none':
                            out.setdefault(name, []).append(n['attrs'].get('aria-label') or n['text'] or 'the card')
                s.page.send('Emulation.setEmulatedMedia', {'features': []})
            assert not out, 'without a border: %s' % json.dumps(out)
            return {'screens': len(screens)}
        r.check('high-contrast mode: every button and card still has a visible edge', high_contrast)

        def keyboard_card():
            p = shop('keys')
            p.send('Page.bringToFront')
            tabs = 0
            card = Screen(p, card=True)
            focused = lambda: [n for n in card.nodes() if n['tag'] in ('BUTTON', 'SUMMARY', 'A') and 'focused' in [
                x['name'] for x in p.send('Accessibility.getPartialAXTree', {'backendNodeId': n['backend'], 'fetchRelatives': False})['nodes'][0].get('properties', []) if x['value'].get('value') is True]]
            for tabs in range(1, 15):
                key(p, 'Tab')
                if focused():
                    break
            assert focused(), 'not reached with 14 presses of Tab'
            assert tabs == 1, 'reached only after %d presses of Tab' % tabs
            seen = []
            for _ in range(8):
                now = focused()
                if not now:
                    break
                style = card.style(now[0])
                seen.append(now[0]['attrs'].get('aria-label') or now[0]['text'])
                assert style['outline-style'] != 'none' and float(style['outline-width'][:-2]) >= 2, 'focus on %r is not visible' % seen[-1]
                if seen[-1] == 'Leave this site':
                    break
                key(p, 'Tab')
            assert seen[-1] == 'Leave this site', seen
            key(p, 'Enter')
            wait_until(lambda: p.url().startswith('chrome://new'), timeout=4, what='Enter to leave the site')
            p.close()
            return {'presses of Tab to reach LookTwice': tabs, 'order': seen, 'Enter': 'leaves the site'}
        r.check('keyboard: the caution is the first thing Tab reaches, and Enter leaves the site', keyboard_card)

        def keyboard_red():
            p = r.page('http://%s/' % SCAM)
            wait_text(p, 'This site is on a scam list')
            p.send('Page.bringToFront')
            name = lambda: p.eval('document.activeElement.textContent.trim()')
            order = [name()]
            key(p, 'Tab')
            order.append(name())
            key(p, 'Enter')
            order.append(name())
            assert order == ['Leave this site', 'Continue anyway', 'Open the site anyway'], order
            key(p, 'Tab')
            key(p, ' ')
            assert name() == 'Leave this site', name()
            p.close()
            return {'order': order, 'Cancel': 'goes back to "Leave this site"'}
        r.check('keyboard: the red warning works without a mouse', keyboard_red)

        def languages():
            p = shop('lang')
            p.eval("document.documentElement.lang = 'ar'; document.documentElement.dir = 'rtl'; 1")
            card = Screen(p, card=True)
            box = [n for n in card.nodes() if 'card' in n['attrs'].get('class', '').split()][0]
            assert box['attrs'].get('lang') == 'en', 'no language set'
            assert card.style(box)['direction'] == 'ltr', 'takes over the reading direction of the page'
            p.close()
            for name in ('red warning', 'settings', 'popup', 'notice', 'full-page caution'):
                lang, title = screens[name].page.eval('[document.documentElement.lang, document.title]')
                assert lang == 'en' and title, (name, lang, title)
            return {'card on an Arabic page': 'marked as English, left to right'}
        r.check('language: screen readers get the right language, also on foreign pages', languages)

        def announced():
            roles = {}
            for name in ('caution', 'red reminder', 'amber reminder'):
                box = [n for n in screens[name].nodes() if 'card' in n['attrs'].get('class', '').split()][0]
                ax = screens[name].page.send('Accessibility.getPartialAXTree', {'backendNodeId': box['backend'], 'fetchRelatives': False})['nodes'][0]
                roles[name] = ax['role']['value']
            assert roles == {'caution': 'alert', 'red reminder': 'status', 'amber reminder': 'status'}, roles
            return roles
        r.check('screen readers: the caution is marked to be read out when it appears', announced)
    finally:
        if r.browser:
            r.browser.close()
        r.servers.close()
        shutil.rmtree(r.tmp, ignore_errors=True)
    return r


if __name__ == '__main__':
    run = main()
    failed = sum(not x['ok'] for x in run.results)
    print('\n%d passed, %d failed' % (len(run.results) - failed, failed))
    sys.exit(1 if failed else 0)
