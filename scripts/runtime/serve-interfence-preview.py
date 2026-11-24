"""Loopback-only design preview; serves no controller endpoints or credentials."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import ssl
from urllib.parse import unquote, urlsplit

ROOT=Path(r'D:\Codex\strata\interfence-engine\preview')
STATE=Path(r'D:\Codex\strata\interfence-engine\preview-state')


class Handler(SimpleHTTPRequestHandler):
    def send_head(self):
        requested=unquote(urlsplit(self.path).path).lstrip('/') or 'design-v2.html'
        path=(ROOT/requested).resolve()
        if not path.is_relative_to(ROOT.resolve()) or path.suffix not in ('.html','.png') or not path.is_file():
            self.send_error(404);return None
        return super().send_head()

    def list_directory(self,path):
        self.send_error(403);return None

    def end_headers(self):
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        super().end_headers()


if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',8791),partial(Handler,directory=str(ROOT)))
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(STATE/'localhost.crt',STATE/'localhost.key')
    server.socket=context.wrap_socket(server.socket,server_side=True)
    print('Design preview: https://localhost:8791/design-v2.html',flush=True)
    try:server.serve_forever()
    finally:server.server_close()
