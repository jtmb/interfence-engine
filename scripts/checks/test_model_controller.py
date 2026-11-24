"""Independent CPU-only concurrency, ownership and HTTP boundary checks."""
import concurrent.futures
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
import time
import unittest
import select
import socket

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from model_controller import Backend, Busy, Controller, Gate, handler, cybertiel_benchmark_catalog


class Process:
    def poll(self):
        return None


class FakeBackend:
    def __init__(self):
        self.selected = None
        self.process = None
        self.loaded = False
        self.fail_unload = False
        self.events = []
        self.maximum_loaded = 0

    def status(self):
        return {'loaded': self.loaded, 'activity': {'in_flight': 0, 'requests': 0, 'last_request_at': 0}}

    def start(self, model, entry):
        assert not self.loaded and self.process is None
        self.events.append(('start', model))
        self.selected, self.process = model, Process()

    def load(self):
        assert self.selected is not None
        self.loaded = True
        self.maximum_loaded = max(self.maximum_loaded, int(self.loaded))
        self.events.append(('load', self.selected))

    def unload(self):
        self.events.append(('unload', self.selected))
        if self.fail_unload:
            raise Busy('fixture unload not confirmed')
        self.loaded = False

    def stop(self):
        self.unload()
        self.process = None
        self.events.append(('retired', self.selected))


def fixture():
    backend = FakeBackend()
    catalog = {'default_model': 'a', 'models': {x: {'name': x, 'profile': x} for x in 'abc'}}
    return Controller(catalog, backend, 'fixture-key'), backend


class ControllerTests(unittest.TestCase):
    def test_loading_status_reads_guard_progress_without_blocking_on_backend_health(self):
        c,b=fixture();c.transition='loading';c.transition_loaded=None
        b.status=lambda:(_ for _ in ()).throw(AssertionError('No health query during transition'))
        progress=dict(phase='weights',label='Loading model weights',fraction=None,source='native_log')
        b.guard_snapshot=lambda:dict(state='starting',load_progress=progress)
        value=c.status();self.assertEqual(value['loading_progress'],progress)
        self.assertEqual(value['load_memory_guard']['state'],'starting')
        self.assertFalse(value['loaded'])
    def test_runtime_guard_stop_remains_visible_after_successful_load_reply(self):
        c,b=fixture()
        b.guard_snapshot=lambda:dict(state='stopped',reason='new WHEA/display/System error')
        self.assertEqual(c.status()['last_error'],'new WHEA/display/System error')
        self.assertIsNone(c.last_error)  # Status inspection is read-only.
    def test_private_benchmarks_are_routable_but_never_advertised_or_unprotected(self):
        from unittest.mock import patch
        c,b=fixture();c.catalog['benchmark_models']={'bench':{'name':'private test','profile':'bench'}}
        server=ThreadingHTTPServer(('127.0.0.1',0),handler(c));worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        client=http.client.HTTPConnection(*server.server_address,timeout=5)
        try:
            client.request('GET','/v1/models',headers={'Authorization':'Bearer fixture-key'})
            response=client.getresponse();self.assertEqual(response.status,200)
            self.assertEqual({r['id'] for r in json.loads(response.read())['data']},set('abc'))
            with patch.object(c,'model_available',return_value=False):
                with self.assertRaises(ValueError):c.resolve('bench')
            self.assertEqual(b.events,[])
            with c.gate.enter():c.select('bench')
            self.assertEqual(b.selected,'bench');self.assertTrue(b.loaded)
            self.assertEqual(c.default,'a')
        finally:client.close();server.shutdown();server.server_close();worker.join()

    def test_startup_load_and_backend_updates_cannot_replace_a_loaded_model(self):
        from unittest.mock import patch
        c,b=fixture();c.select('a');b.events.clear()
        server=ThreadingHTTPServer(('127.0.0.1',0),handler(c))
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        client=http.client.HTTPConnection(*server.server_address,timeout=5)
        try:
            with patch('backend_updates.activate') as activate:
                for route,payload in (('/v1/load',{'model':'b','only_if_unloaded':True}),
                    ('/v1/backend-updates/activate',{'engine':'llamacpp','version':'b123'})):
                    client.request('POST',route,json.dumps(payload),{'Authorization':'Bearer fixture-key'})
                    response=client.getresponse();response.read();self.assertEqual(response.status,503)
                activate.assert_not_called()
            self.assertEqual(c.selected,'a');self.assertTrue(b.loaded);self.assertEqual(b.events,[])
        finally:
            client.close();server.shutdown();server.server_close();worker.join()
    def test_benchmark_catalog_is_explicit_process_local_and_rejects_foreign_requests(self):
        from cybertiel_model import NATIVE
        source={'host':'127.0.0.1','port':8082,'default_model':'other',
                'models':{'other':{'profile':'other'},NATIVE:{'profile':'cybertiel'}}}
        before=json.dumps(source,sort_keys=True)
        selected=cybertiel_benchmark_catalog(source,NATIVE,900)
        self.assertEqual(selected['default_model'],NATIVE)
        self.assertEqual(list(selected['models']),[NATIVE])
        self.assertEqual(json.dumps(source,sort_keys=True),before)
        backend=FakeBackend();controller=Controller(selected,backend,'fixture')
        with self.assertRaises(ValueError):controller.select('other')
        self.assertEqual(backend.events,[])
        for model,seconds in ((None,900),('other',900),(NATIVE,0),(NATIVE,True)):
            with self.subTest(model=model,seconds=seconds),self.assertRaises(ValueError if seconds==900 else RuntimeError):
                cybertiel_benchmark_catalog(source,model,seconds)

    def test_guard_stop_midstream_preserves_events_and_reports_the_reason(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        c, backend = fixture()
        prefix = b'data: {"choices":[{"index":0,"delta":{"content":"partial"}}]}\r\n\r\n'
        for completed in (False, True):
            with self.subTest(completed=completed):
                end = (b'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n'
                       b'data: [DONE]\n\n') if completed else b'data: {"choices":'
                finished = threading.Event()
                finished.set()
                backend.qwen_session = SimpleNamespace(done=finished,
                    snapshot=lambda: {'state': 'stopped', 'reason': 'physical RAM admission/early-stop limit'})
                upstream = Mock(status=200)
                upstream.getheaders.return_value = [('Content-Type', 'text/event-stream'),
                                                   ('Content-Length', str(len(prefix) + len(end)))]
                upstream.read1.side_effect = [prefix[:13], prefix[13:] + end, b'']
                backend.request = Mock(return_value=(Mock(strata_socket=None), upstream))
                server = ThreadingHTTPServer(('127.0.0.1', 0), handler(c))
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                client = http.client.HTTPConnection(*server.server_address, timeout=5)
                try:
                    client.request('POST', '/v1/chat/completions', json.dumps({'model': 'a'}),
                                   {'Authorization': 'Bearer fixture-key'})
                    reply = client.getresponse()
                    self.assertEqual(reply.status, 200)
                    self.assertIsNone(reply.getheader('Content-Length'))
                    data = reply.read()
                    self.assertTrue(data.startswith(prefix))
                    if completed:
                        self.assertEqual(data, prefix + end)
                    else:
                        event = json.loads(data[len(prefix):].removeprefix(b'data: '))
                        self.assertEqual(event['error']['code'], 422)
                        self.assertIn('model stopped: physical RAM', event['error']['message'])
                finally:
                    client.close()
                    server.shutdown()
                    server.server_close()
                    worker.join()

    def test_upstream_disconnect_reports_guard_stop_without_retry(self):
        from types import SimpleNamespace
        c, b = fixture()
        finished = threading.Event(); finished.set()
        b.qwen_session = SimpleNamespace(process=SimpleNamespace(poll=lambda: 1), done=finished,
            snapshot=lambda: {'state': 'stopped', 'reason': 'sustained shared GPU growth'})
        def disconnected(*args, **kwargs):
            raise http.client.RemoteDisconnected('upstream exited')
        b.request = disconnected
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler(c))
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        client = http.client.HTTPConnection(*server.server_address, timeout=5)
        try:
            client.request('POST', '/v1/chat/completions', json.dumps({'model': 'a'}),
                           {'Authorization': 'Bearer fixture-key'})
            response = client.getresponse()
            self.assertEqual(response.status, 422)
            self.assertIsNone(response.getheader('Retry-After'))
            self.assertIn('model stopped: sustained shared GPU growth', json.loads(response.read())['error']['message'])
            self.assertFalse(c.gate.busy)
        finally:
            client.close(); server.shutdown(); server.server_close(); thread.join()

    def test_loading_refreshes_hardware_but_never_reuses_a_decode_rate(self):
        c, b = fixture()
        c.transition = 'loading'
        c.last_metrics = {'hardware': {'gpu_util': 1}, 'live': {'state': 'generating', 'tok_s': 999}}
        calls = []
        def metrics(method, path, timeout):
            calls.append((method, path, timeout))
            return {'hardware': {'gpu_util': 90}, 'live': {'state': 'generating', 'tok_s': 99}}
        b.api = metrics
        current = c.metrics()
        self.assertEqual(current['hardware']['gpu_util'], 90)
        self.assertIsNone(current['live']['tok_s'])
        self.assertEqual(calls, [('GET', '/metrics', 1)])
        b.api = lambda *_args, **_kwargs: (_ for _ in ()).throw(TimeoutError())
        fallback = c.metrics()
        self.assertEqual(fallback['hardware']['gpu_util'], 1)
        self.assertIsNone(fallback['live']['tok_s'])

    def test_switch_order_and_failed_unload(self):
        c, b = fixture()
        with c.gate.enter(): c.select('a')
        b.events.clear()
        with c.gate.enter(): c.select('b')
        self.assertEqual(b.events, [('unload', 'a'), ('retired', 'a'), ('start', 'b'), ('load', 'b')])
        b.fail_unload = True
        with self.assertRaises(Busy), c.gate.enter(): c.select('c')
        self.assertEqual(c.selected, 'b')
        self.assertTrue(b.loaded)
        self.assertNotIn(('start', 'c'), b.events)

    def test_active_stream_blocks_switch_and_cancellation_drops_queued_switch(self):
        c, b = fixture()
        entered, finish = threading.Event(), threading.Event()
        def active():
            with c.gate.enter():
                c.select('a'); entered.set(); finish.wait(3)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            work = pool.submit(active); self.assertTrue(entered.wait(1))
            with self.assertRaises(Busy), c.gate.enter(timeout=.03): c.select('b')
            with self.assertRaises(ConnectionAbortedError), c.gate.enter(cancelled=lambda: True): c.select('c')
            self.assertEqual(c.selected, 'a')
            self.assertEqual(len(c.gate.waiters), 0)
            finish.set(); work.result()
        with c.gate.enter(): c.select('b')
        self.assertEqual(c.selected, 'b')

    def test_global_idle_and_read_only_status(self):
        c, b = fixture()
        c.clock = lambda: 1000
        c.last_request = 701
        with c.gate.enter(): c.select('a')
        for _ in range(5): c.status()
        c.idle(); self.assertTrue(b.loaded)

    def test_fresh_native_backend_has_nullable_last_request_time(self):
        c, b = fixture()
        b.status = lambda: {'loaded': False, 'activity': {'in_flight': 0, 'last_request_at': None}}
        self.assertGreater(c.status()['activity']['last_request_at'], 0)
        c.idle()
        with c.gate.enter(kind='maintenance'):
            self.assertEqual(c.status()['activity']['in_flight'], 0)
        c.last_request = 700
        c.idle(); self.assertFalse(b.loaded)
        with c.gate.enter(): c.select('a')
        c.idle_seconds = 0
        c.idle(); self.assertTrue(b.loaded)

    def test_http_auth_catalog_selection_and_no_secret_errors(self):
        c, b = fixture()
        with c.gate.enter(): c.select('a', load=False)
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler(c))
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        def request(method, path, payload=None, authenticated=True, origin=None):
            conn = http.client.HTTPConnection(*server.server_address)
            headers = {'Authorization': 'Bearer fixture-key'} if authenticated else {}
            if origin: headers['Origin'] = origin
            try:
                conn.request(method, path, json.dumps(payload) if payload is not None else None, headers)
                response = conn.getresponse()
                return response.status, json.loads(response.read())
            finally: conn.close()
        try:
            original_status = b.status
            b.status = lambda: {**original_status(), 'machine': {'private_sensor': 42},
                               'last_timings': {'prompt_n': 99}}
            self.assertEqual(request('GET', '/v1/models', authenticated=False)[0], 401)
            self.assertEqual(len(request('GET', '/v1/models')[1]['data']), 3)
            code, public = request('GET', '/health', authenticated=False)
            self.assertEqual(code, 200)
            for key in ('machine', 'activity', 'last_timings'):
                self.assertNotIn(key, public)
            self.assertEqual(request('GET', '/v1/status', authenticated=False)[0], 401)
            self.assertIn('machine', request('GET', '/v1/status')[1])
            self.assertEqual(request('POST', '/v1/load', {'model': 'b'})[0], 200)
            self.assertEqual(c.selected, 'b')
            self.assertEqual(request('POST', '/v1/load', {'model': 'unknown'})[0], 404)
            self.assertEqual(c.selected, 'b')
            self.assertEqual(request('POST', '/v1/unload', {}, origin='https://other.example')[0], 403)
            self.assertTrue(b.loaded)
            self.assertEqual(request('POST', '/v1/unload', {})[0], 200)
            self.assertFalse(b.loaded)
            self.assertEqual(request('POST', '/v1/retire', {})[0], 200)
            self.assertEqual(request('POST', '/v1/load', {'model': 'a'})[0], 503)
            self.assertFalse(b.loaded)
            self.assertEqual(c.requests, 0)
            before = c.last_request
            self.assertEqual(request('POST', '/v1/idle', {'timeout_seconds': 0})[0], 200)
            self.assertEqual(c.idle_seconds, 0)
            self.assertEqual(c.last_request, before)
            self.assertEqual(request('POST', '/v1/idle', {'timeout_seconds': True})[0], 400)
            self.assertFalse(b.loaded)
        finally:
            server.shutdown(); server.server_close(); thread.join()

    def test_real_stream_is_incremental_and_disconnect_releases_switch(self):
        sent, cancelled = threading.Event(), threading.Event()
        class Upstream(BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length', '0')))
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(b'data: first\n\n'); self.wfile.flush(); sent.set()
                deadline = time.monotonic() + 4
                while time.monotonic() < deadline:
                    readable, _, _ = select.select([self.connection], [], [], .05)
                    if readable and not self.connection.recv(1, socket.MSG_PEEK):
                        cancelled.set(); return
                self.wfile.write(b'data: final\n\n'); self.wfile.flush()
        upstream = ThreadingHTTPServer(('127.0.0.1', 0), Upstream)
        upstream_thread = threading.Thread(target=upstream.serve_forever, daemon=True); upstream_thread.start()
        c, b = fixture()
        transport = Backend('fixture-key', None, port=upstream.server_port)
        b.request = transport.request
        with c.gate.enter(): c.select('a')
        gateway = ThreadingHTTPServer(('127.0.0.1', 0), handler(c))
        gateway_thread = threading.Thread(target=gateway.serve_forever, daemon=True); gateway_thread.start()
        client = http.client.HTTPConnection(*gateway.server_address, timeout=3)
        try:
            started = time.monotonic()
            client.request('POST', '/v1/chat/completions', json.dumps({'model': 'a'}), {'Authorization': 'Bearer fixture-key'})
            response = client.getresponse()
            self.assertEqual(response.readline(), b'data: first\n')
            self.assertLess(time.monotonic() - started, 2)
            self.assertTrue(sent.is_set())
            response.close(); client.close()
            self.assertTrue(cancelled.wait(2), 'Client cancellation did not reach the backend')
            deadline = time.monotonic() + 2
            while c.gate.busy and time.monotonic() < deadline: time.sleep(.01)
            self.assertFalse(c.gate.busy)
            with c.gate.enter(timeout=.5): c.select('b')
            self.assertEqual(c.selected, 'b')
        finally:
            client.close(); gateway.shutdown(); gateway.server_close(); gateway_thread.join()
            upstream.shutdown(); upstream.server_close(); upstream_thread.join()


if __name__ == '__main__': unittest.main()
