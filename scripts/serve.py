"""Serve the site locally: python scripts/serve.py [port] [--wifi]

With --wifi, other devices in the same network can also open it, e.g. a phone. It uses
https, because Python does not start in Safari with http from another computer. The
certificate is made for each run, so the browser warns that it does not know it.
"""

import argparse
import functools
import http.server
import socket
import ssl
import subprocess
import sys
import tempfile
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / 'site'


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = http.server.SimpleHTTPRequestHandler.extensions_map | {
        '.mjs': 'text/javascript', '.js': 'text/javascript', '.wasm': 'application/wasm'}

    def log_message(self, *args):
        pass


class ToHttps(http.server.BaseHTTPRequestHandler):
    """Answers http with the same address in https."""

    def do_GET(self):
        host, port = self.server.server_address
        self.send_response(307)
        self.send_header('Location', f'https://{host}:{port}{self.path}')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def log_message(self, *args):
        pass


class Server(http.server.ThreadingHTTPServer):
    # Browsers open several connections at once; with the default of 5, some can be refused
    request_queue_size = 128
    certificate = None   # an SSLContext, to use https

    def finish_request(self, request, client_address):
        """Answer a connection, in its own thread: a slow device does not stop the others."""
        if self.certificate is None:
            return super().finish_request(request, client_address)
        request.settimeout(30)
        if request.recv(1, socket.MSG_PEEK) != b'\x16':   # encrypted connections start with this byte
            return ToHttps(request, client_address, self)
        with self.certificate.wrap_socket(request, server_side=True) as encrypted:
            super().finish_request(encrypted, client_address)

    def handle_error(self, request, client_address):
        # Browsers leave connections halfway, e.g. until the user accepts the certificate
        if not isinstance(sys.exception(), OSError):
            super().handle_error(request, client_address)


def make_server(port=0, site=SITE, host='127.0.0.1'):
    """Server on this computer only, unless another host is given. Port 0 picks a free one."""
    handler = functools.partial(Handler, directory=str(site))
    return Server((host, port), handler)


def new_certificate(host):
    """Certificate for this run, which is not kept."""
    with tempfile.TemporaryDirectory() as folder:
        certificate, key = f'{folder}/certificate.pem', f'{folder}/key.pem'
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=choicedesign-app',
                        '-addext', f'subjectAltName=IP:{host}', '-keyout', key, '-out', certificate], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate, key)
    return context


def network_address():
    """Address of this computer in its network."""
    if sys.platform == 'darwin':   # asks for the network cards, because a VPN would give its own address
        for card in ('en0', 'en1', 'en2'):
            found = subprocess.run(['ipconfig', 'getifaddr', card], capture_output=True, text=True).stdout.strip()
            if found:
                return found
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(('192.0.2.1', 80))   # sends nothing: only chooses the network that would be used
        return s.getsockname()[0]


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('port', nargs='?', type=int, default=8000)
    parser.add_argument('--wifi', action='store_true', help='let other devices in the network open it')
    options = parser.parse_args()
    # Only the address of this network, not every one the computer may have
    host = network_address() if options.wifi else '127.0.0.1'
    server = make_server(options.port, host=host)
    if options.wifi:
        server.certificate = new_certificate(host)
    print(f'{"https" if options.wifi else "http"}://{host}:{server.server_port}/  (Ctrl+C to stop)', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
