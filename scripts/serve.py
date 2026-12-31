"""Serve the site locally: python scripts/serve.py [port]"""

import functools
import http.server
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / 'site'


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = http.server.SimpleHTTPRequestHandler.extensions_map | {
        '.mjs': 'text/javascript', '.js': 'text/javascript', '.wasm': 'application/wasm'}

    def log_message(self, *args):
        pass


class Server(http.server.ThreadingHTTPServer):
    # Browsers open several connections at once; with the default of 5, some can be refused
    request_queue_size = 128


def make_server(port=0, site=SITE):
    """Server on this computer only. Port 0 picks a free one."""
    handler = functools.partial(Handler, directory=str(site))
    return Server(('127.0.0.1', port), handler)


if __name__ == '__main__':
    server = make_server(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
    print(f'http://127.0.0.1:{server.server_port}/  (Ctrl+C to stop)', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
