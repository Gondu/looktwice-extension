"""Local test web server. Standard library only.

Chrome is started with --host-resolver-rules so that test sites and the
list hosts all resolve to this machine; every other name fails to resolve.
No test ever reaches a real website.
"""
import http.server
import json
import os
import socket
import ssl
import subprocess
import threading
import time
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SITES = os.path.join(HERE, 'sites')
FOLDERS = {name: os.path.join(SITES, name) for name in os.listdir(SITES)}
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css',
         '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.txt': 'text/plain'}


# Stand-ins for unlisted copies of francescas.com, all served from one folder.
# Each test uses its own address, because LookTwice remembers flagged shops.
def is_copycat(host):
    name, _, ending = (host[4:] if host.startswith('www.') else host).rpartition('.')
    return ending in ('com', 'shop') and '.' not in name and name.startswith('francescas') and name != 'francescas'


class ListHost:
    """What one list mirror serves."""

    def __init__(self):
        self.body = None  # bytes, or None for 404
        self.etag = None
        self.status = 200
        self.gate = None  # threading.Event: hold the reply until set
        self.send_half_first = False  # hold it halfway through the file instead of before it


class Servers:
    def __init__(self, tmpdir):
        self.requests = []
        self.lock = threading.Lock()
        self.lists = {}
        self.registries = {}  # host -> {domain: registration date}
        cert, key = os.path.join(tmpdir, 'cert.pem'), os.path.join(tmpdir, 'key.pem')
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', key,
                        '-out', cert, '-days', '2', '-subj', '/CN=looktwice-test'],
                       check=True, capture_output=True)
        self.server = self._start(cert, key)

    def list_host(self, host):
        return self.lists.setdefault(host, ListHost())

    def seen(self, host=None, path=None):
        with self.lock:
            return [r for r in self.requests if (host is None or r['host'] == host) and (path is None or r['path'] == path)]

    def clear(self):
        with self.lock:
            self.requests.clear()

    def _start(self, cert, key):
        servers = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                tls = isinstance(self.connection, ssl.SSLSocket)
                host = (self.headers.get('Host') or '').split(':')[0].lower()
                path = urlsplit(self.path).path
                with servers.lock:
                    servers.requests.append({'tls': tls, 'host': host, 'path': path, 'url': self.path,
                                             'headers': dict(self.headers), 'time': time.time()})
                if host in servers.lists:
                    self._list(host)
                elif host in servers.registries:
                    self._registry(servers.registries[host], path)
                else:
                    self._site(host, path)

            def _send(self, status, body, ctype='text/html; charset=utf-8', headers=(), cache='no-store'):
                self.send_response(status)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', cache)
                for k, v in headers:
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def _list(self, host):
                state = servers.lists.get(host)
                if state is None or state.body is None:
                    return self._send(404, b'not found', 'text/plain')
                if state.gate is not None and state.send_half_first:
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/plain; charset=utf-8')
                    self.send_header('Content-Length', str(len(state.body)))
                    self.end_headers()
                    half = len(state.body) // 2
                    self.wfile.write(state.body[:half])
                    self.wfile.flush()
                    state.gate.wait(30)
                    return self.wfile.write(state.body[half:])
                if state.gate is not None:
                    state.gate.wait(30)
                if state.status != 200:
                    return self._send(state.status, b'error', 'text/plain')
                if state.etag and self.headers.get('If-None-Match') == state.etag:
                    self.send_response(304)
                    self.send_header('ETag', state.etag)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                headers = [('ETag', state.etag)] if state.etag else []
                self._send(200, state.body, 'text/plain; charset=utf-8', headers)

            def _registry(self, dates, path):
                domain = path.rsplit('/', 1)[-1]
                if domain not in dates:
                    return self._send(404, b'{}', 'application/rdap+json')
                if isinstance(dates[domain], tuple):  # (status, body, headers): a broken or hostile answer
                    status, body, headers = dates[domain]
                    return self._send(status, body, 'application/rdap+json', [('Access-Control-Allow-Origin', '*')] + headers)
                body = json.dumps({'objectClassName': 'domain', 'ldhName': domain.upper(),
                                   'events': [{'eventAction': 'registration', 'eventDate': dates[domain]}]})
                # Real registries allow requests from any page.
                self._send(200, body.encode(), 'application/rdap+json', [('Access-Control-Allow-Origin', '*')])

            def _site(self, host, path):
                if host == 'unit.test':
                    root, rel = REPO, path.lstrip('/')
                else:
                    root = FOLDERS.get(host) or FOLDERS['_copycat' if is_copycat(host) else '_default']
                    rel = path.strip('/') or 'index'
                    if not os.path.splitext(rel)[1]:
                        rel += '.html'
                full = os.path.realpath(os.path.join(root, rel))
                if not full.startswith(os.path.realpath(root) + os.sep) or not os.path.isfile(full):
                    return self._send(404, b'<!doctype html><title>Not found</title><p>Not found</p>')
                with open(full, 'rb') as f:
                    body = f.read()
                body = body.replace(b'{{HOST}}', host.encode())
                headers = []
                if path.startswith('/strict'):
                    headers.append(('Content-Security-Policy', "default-src 'none'; style-src 'none'; script-src 'none'"))
                self._send(200, body, TYPES.get(os.path.splitext(full)[1], 'application/octet-stream'), headers,
                           cache='no-cache')  # like most sites, so Chrome may keep a page in memory for the Back button

        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)

        class DualServer(http.server.ThreadingHTTPServer):
            """Answers http and https on one port, like a real site on 80 and 443."""
            daemon_threads = True

            def finish_request(self, request, client_address):
                try:
                    request.settimeout(10)
                    first = request.recv(1, socket.MSG_PEEK)
                    if first == b'\x16':  # a TLS handshake
                        request = ctx.wrap_socket(request, server_side=True)
                    request.settimeout(None)
                except (OSError, ssl.SSLError):
                    return
                super().finish_request(request, client_address)

            def handle_error(self, request, client_address):
                pass  # a client that hangs up early (e.g. a cut-off download) is expected

        server = DualServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    @property
    def port(self):
        return self.server.server_port

    def close(self):
        self.server.shutdown()
        self.server.server_close()
