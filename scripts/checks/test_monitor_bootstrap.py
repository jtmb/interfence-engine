"""Independent CPU fixture server checks for monitor bootstrap boundaries."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import threading
import unittest

spec = importlib.util.spec_from_file_location('monitor_bootstrap', Path(__file__).resolve().parents[1] / 'runtime/monitor_bootstrap.py')
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)
PUBLIC_KEY = 'a' * 64


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.server.seen.append((self.path, self.headers.get('Authorization')))
        if self.path == '/health':
            value = {'service': 'strata', 'model': self.server.model, 'max_context': 131072}
        elif self.headers.get('Authorization') != 'Bearer ' + PUBLIC_KEY:
            self.send_error(401, 'PUBLIC_SYNTHETIC_ERROR'); return
        elif self.server.redirect:
            self.send_response(302); self.send_header('Location', self.server.origin + '/must-not-follow'); self.end_headers(); return
        elif self.path == '/v1/status':
            value = {'loaded': self.server.loaded, 'activity': {'in_flight': self.server.active}}
        elif self.path == '/metrics':
            value = {'live': {'state': 'generating' if self.server.active else 'unloaded'}, 'private': 'DO_NOT_REPORT'}
        else:
            self.send_error(404); return
        body = json.dumps(value).encode()
        self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)


class MonitorBootstrapTests(unittest.TestCase):
    def test_existing_hex_and_opaque_bearer_keys_are_preserved_without_header_injection(self):
        for key in ('a'*64,'b'*43+'=','A_-.'*10):
            self.assertEqual(bootstrap.validate_protected_key(key),key)
        for key in ('short','a'*64+'\n','a'*40+'\r\nX-Test:yes','a '*32,'é'*44):
            with self.assertRaises(RuntimeError):bootstrap.validate_protected_key(key)

    def setUp(self):
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        self.server.origin = f'http://127.0.0.1:{self.server.server_port}'
        self.server.seen, self.server.model = [], 'fixture-model'
        self.server.active, self.server.loaded, self.server.redirect = 0, False, False
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.profile = {'host': '127.0.0.1', 'port': self.server.server_port, 'model_name': 'fixture-model'}

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()

    def test_idle_preflight_checks_real_routes_without_loading_or_revealing_key(self):
        result = bootstrap.inspect_monitor(self.profile, lambda: PUBLIC_KEY)
        self.assertFalse(result['loaded']); self.assertFalse(result['browser_verified'])
        self.assertTrue(result['authenticated_metrics'])
        self.assertNotIn(PUBLIC_KEY, json.dumps(result)); self.assertNotIn('DO_NOT_REPORT', json.dumps(result))
        self.assertEqual([p for p, _ in self.server.seen], ['/health', '/v1/status', '/metrics'])

    def test_active_work_is_observed_without_unloading_or_interrupting(self):
        self.server.active, self.server.loaded = 1, True
        result = bootstrap.inspect_monitor(self.profile, lambda: PUBLIC_KEY)
        self.assertEqual(result['in_flight'], 1); self.assertFalse(result['model_unload_requested'])
        self.assertEqual(len(self.server.seen), 3)

    def test_wrong_origin_is_refused(self):
        for value in [None, 'http://elsewhere:8082', self.server.origin + '/#monitor', self.server.origin + '?key=secret']:
            with self.assertRaises(ValueError):
                bootstrap.require_origin(self.profile, value)
        self.assertEqual(bootstrap.require_origin(self.profile, self.server.origin), self.server.origin)

    def test_wrong_endpoint_is_rejected_before_key_is_read(self):
        self.server.model = 'another-model'
        def forbidden():
            self.fail('Credential must not be read for the wrong endpoint')
        with self.assertRaises(RuntimeError):
            bootstrap.inspect_monitor(self.profile, forbidden)

    def test_authentication_failure_is_not_readiness(self):
        with self.assertRaises(Exception):
            bootstrap.inspect_monitor(self.profile, lambda: 'wrong-public-fixture-key')

    def test_redirect_cannot_forward_credential_to_another_route(self):
        self.server.redirect = True
        with self.assertRaises(Exception):
            bootstrap.inspect_monitor(self.profile, lambda: PUBLIC_KEY)
        self.assertEqual([p for p, _ in self.server.seen], ['/health', '/v1/status'])


if __name__ == '__main__':
    unittest.main()
