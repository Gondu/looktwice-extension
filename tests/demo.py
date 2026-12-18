"""A harmless fake shop on your own computer, to see LookTwice's amber caution.

    python3 tests/demo.py

Then open http://francescas-sale.localhost:8765/ in Chrome. Addresses ending in
.localhost always mean your own computer; nothing is sent over the internet.
Press Ctrl+C to stop. Another port: python3 tests/demo.py 9000
"""
import http.server
import os
import sys

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sites', '_copycat')


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=SITE, **kwargs)

    def translate_path(self, path):
        full = super().translate_path(path)
        return full if os.path.exists(full) or os.path.splitext(full)[1] else full + '.html'

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    with http.server.ThreadingHTTPServer(('127.0.0.1', PORT), Handler) as server:
        print('Open http://francescas-sale.localhost:%d/ in Chrome. Press Ctrl+C here to stop.' % server.server_port, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print()
