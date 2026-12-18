"""Minimal Chrome DevTools Protocol client. Standard library only.

Chrome is started with --remote-debugging-pipe: it reads commands from file
descriptor 3 and writes replies to file descriptor 4. Each message is JSON
followed by a NUL byte. No network port is opened, so nothing else on the
machine can connect to the test browser.
"""
import fcntl
import json
import os
import queue
import signal
import threading
import time

CHROME_PATHS = (
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/usr/bin/google-chrome',
    '/usr/bin/google-chrome-stable',
    '/opt/google/chrome/chrome',
)


class CDPError(RuntimeError):
    pass


def find_chrome():
    path = os.environ.get('CHROME_BIN')
    if path:
        return path
    for p in CHROME_PATHS:
        if os.path.exists(p):
            return p
    raise SystemExit('Google Chrome was not found. Set CHROME_BIN to its path.')


def _move_high(fd):
    """Return a copy of fd numbered 10 or higher, and close the original."""
    high = fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10)
    os.close(fd)
    return high


class Browser:
    def __init__(self, args, log_path):
        cmd_r, cmd_w = os.pipe()
        res_r, res_w = os.pipe()
        cmd_r, res_w = _move_high(cmd_r), _move_high(res_w)
        log_fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_CLOEXEC, 0o600)
        null_fd = os.open(os.devnull, os.O_RDONLY | os.O_CLOEXEC)
        actions = [
            (os.POSIX_SPAWN_DUP2, null_fd, 0),
            (os.POSIX_SPAWN_DUP2, log_fd, 1),
            (os.POSIX_SPAWN_DUP2, log_fd, 2),
            (os.POSIX_SPAWN_DUP2, cmd_r, 3),
            (os.POSIX_SPAWN_DUP2, res_w, 4),
        ]
        self.pid = os.posix_spawn(args[0], list(args), dict(os.environ),
                                  file_actions=actions, setpgroup=0)
        for fd in (cmd_r, res_w, log_fd, null_fd):
            os.close(fd)
        self._w = cmd_w
        self._r = res_r
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()  # a large message takes several writes; keep them together
        self._next_id = 0
        self._pending = {}
        self._events = []
        self._events_cv = threading.Condition()
        self._handlers = {}
        self._jobs = queue.Queue()
        self.closed = False
        threading.Thread(target=self._read_loop, daemon=True).start()
        threading.Thread(target=self._job_loop, daemon=True).start()

    # ---- transport -------------------------------------------------------
    def _read_loop(self):
        buf = bytearray()
        while True:
            try:
                chunk = os.read(self._r, 1 << 20)
            except OSError:
                chunk = b''
            if not chunk:
                break
            start = len(buf)
            buf += chunk
            pos = 0
            idx = buf.find(b'\0', start)
            while idx >= 0:
                self._dispatch(json.loads(bytes(buf[pos:idx])))
                pos = idx + 1
                idx = buf.find(b'\0', pos)
            del buf[:pos]
        self.closed = True
        with self._lock:
            for slot in self._pending.values():
                slot[0].set()

    def _dispatch(self, msg):
        if 'id' in msg:
            with self._lock:
                slot = self._pending.pop(msg['id'], None)
            if slot:
                slot[1] = msg
                slot[0].set()
            return
        with self._events_cv:
            self._events.append(msg)
            self._events_cv.notify_all()
        for fn in self._handlers.get(msg.get('method'), ()):
            self._jobs.put((fn, msg))

    def _job_loop(self):
        while True:
            fn, msg = self._jobs.get()
            try:
                fn(msg.get('params', {}), msg.get('sessionId'))
            except Exception as exc:  # keep the loop alive; tests assert separately
                print('cdp handler error:', exc)

    def send(self, method, params=None, session=None, timeout=30):
        slot = self.post(method, params, session)
        if not slot[0].wait(timeout):
            raise CDPError('timed out: ' + method)
        msg = slot[1]
        if msg is None:
            raise CDPError('browser closed during ' + method)
        if 'error' in msg:
            raise CDPError('%s: %s' % (method, msg['error'].get('message')))
        return msg.get('result', {})

    def post(self, method, params=None, session=None):
        """Sends a command without waiting for the answer: a paused target doesn't always give one."""
        if self.closed:
            raise CDPError('browser closed')
        with self._lock:
            self._next_id += 1
            mid = self._next_id
            slot = self._pending[mid] = [threading.Event(), None]
        payload = {'id': mid, 'method': method, 'params': params or {}}
        if session:
            payload['sessionId'] = session
        data = json.dumps(payload).encode() + b'\0'
        with self._write_lock:
            while data:
                n = os.write(self._w, data)
                data = data[n:]
        return slot

    # ---- events ----------------------------------------------------------
    def on(self, method, fn):
        self._handlers.setdefault(method, []).append(fn)

    def mark(self):
        with self._events_cv:
            return len(self._events)

    def wait_event(self, method, pred=None, since=0, timeout=15, session=None, with_index=False):
        deadline = time.time() + timeout
        i = since
        with self._events_cv:
            while True:
                while i < len(self._events):
                    ev = self._events[i]
                    i += 1
                    if ev.get('method') != method:
                        continue
                    if session and ev.get('sessionId') != session:
                        continue
                    if pred is None or pred(ev.get('params', {})):
                        return (ev.get('params', {}), i) if with_index else ev.get('params', {})
                left = deadline - time.time()
                if left <= 0:
                    raise CDPError('no %s event within %ss' % (method, timeout))
                self._events_cv.wait(left)

    def events(self, method):
        with self._events_cv:
            return [e for e in self._events if e.get('method') == method]

    # ---- lifecycle -------------------------------------------------------
    def close(self):
        try:
            self.send('Browser.close', timeout=5)
        except Exception:
            pass
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                pid, _ = os.waitpid(self.pid, os.WNOHANG)
            except ChildProcessError:
                return  # closed before
            if pid:
                break
            time.sleep(0.1)
        else:
            try:
                os.killpg(self.pid, signal.SIGKILL)
                os.waitpid(self.pid, 0)
            except (ProcessLookupError, ChildProcessError):
                pass
        for fd in (self._w, self._r):
            try:
                os.close(fd)
            except OSError:
                pass


class Page:
    """A tab, attached with a flat session."""

    def __init__(self, browser, url='about:blank', context=None, target_id=None):
        """Opens a new tab, or takes over the one with this target_id."""
        self.b = browser
        params = {'url': 'about:blank', **({'browserContextId': context} if context else {})}
        self.target_id = target_id or browser.send('Target.createTarget', params)['targetId']
        self.session = browser.send('Target.attachToTarget',
                                    {'targetId': self.target_id, 'flatten': True})['sessionId']
        self.send('Page.enable')
        self.send('Runtime.enable')
        if url != 'about:blank':
            self.goto(url)

    def send(self, method, params=None, timeout=30):
        return self.b.send(method, params, session=self.session, timeout=timeout)

    def goto(self, url, wait=True, timeout=15):
        mark = self.b.mark()
        res = self.send('Page.navigate', {'url': url})
        if wait:
            # Wait for the load of the new document, not of the blank page it replaced.
            _, idx = self.b.wait_event('Page.frameNavigated', lambda p: not p['frame'].get('parentId')
                                       and p['frame'].get('url') != 'about:blank', since=mark,
                                       session=self.session, timeout=timeout, with_index=True)
            self.b.wait_event('Page.loadEventFired', since=idx, session=self.session, timeout=timeout)
        return res

    def url(self):
        info = self.b.send('Target.getTargetInfo', {'targetId': self.target_id})
        return info['targetInfo']['url']

    def eval(self, expr, timeout=15):
        res = self.send('Runtime.evaluate', {'expression': expr, 'awaitPromise': True,
                                             'returnByValue': True}, timeout=timeout)
        if 'exceptionDetails' in res:
            d = res['exceptionDetails']
            desc = d.get('exception', {}).get('description') or d.get('text')
            raise CDPError('page threw: %s' % desc)
        return res['result'].get('value')

    def texts(self):
        """All text in the page, including closed shadow roots, but not what is marked hidden."""
        doc = self.send('DOM.getDocument', {'depth': -1, 'pierce': True})['root']
        out = []

        def walk(n):
            if 'hidden' in n.get('attributes', [])[::2]:
                return
            if n.get('nodeType') == 3 and n.get('nodeValue', '').strip():
                out.append(n['nodeValue'].strip())
            for key in ('children', 'shadowRoots'):
                for c in n.get(key, ()):
                    walk(c)
            if 'contentDocument' in n:
                walk(n['contentDocument'])

        walk(doc)
        return out

    def find_button(self, text):
        """nodeId of the first <button> or <summary> whose text matches."""
        doc = self.send('DOM.getDocument', {'depth': -1, 'pierce': True})['root']
        found = []

        def own_text(n):
            parts = []
            for c in n.get('children', ()):
                if c.get('nodeType') == 3:
                    parts.append(c.get('nodeValue', ''))
                else:
                    parts.append(own_text(c))
            return ''.join(parts)

        def walk(n):
            if found:
                return
            if n.get('nodeName') in ('BUTTON', 'SUMMARY', 'A') and (
                    own_text(n).strip() == text or dict(zip(n.get('attributes', [])[::2], n.get('attributes', [])[1::2])).get('aria-label') == text):
                found.append(n['nodeId'])
                return
            for key in ('children', 'shadowRoots'):
                for c in n.get(key, ()):
                    walk(c)

        walk(doc)
        return found[0] if found else None

    def click(self, text, timeout=5):
        deadline = time.time() + timeout
        quad = None
        while quad is None:
            node = self.find_button(text)
            try:
                if node:
                    self.send('DOM.scrollIntoViewIfNeeded', {'nodeId': node})
                    quad = self.send('DOM.getBoxModel', {'nodeId': node})['model']['content']
                    break
            except CDPError:
                pass  # there, but not on screen yet
            if time.time() > deadline:
                raise CDPError('no visible button %r' % text)
            time.sleep(0.1)
        x = (quad[0] + quad[2] + quad[4] + quad[6]) / 4
        y = (quad[1] + quad[3] + quad[5] + quad[7]) / 4
        for kind in ('mousePressed', 'mouseReleased'):
            self.send('Input.dispatchMouseEvent', {'type': kind, 'x': x, 'y': y,
                                                   'button': 'left', 'clickCount': 1})

    def close(self):
        try:
            self.b.send('Target.closeTarget', {'targetId': self.target_id}, timeout=5)
        except CDPError:
            pass


def wait_until(fn, timeout=10, interval=0.1, what='condition'):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            last = fn()
            if last:
                return last
        except CDPError:
            pass
        time.sleep(interval)
    raise AssertionError('timed out waiting for %s (last value: %r)' % (what, last))
