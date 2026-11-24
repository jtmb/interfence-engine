"""One authenticated public endpoint, one owned backend, at most one resident model."""
from collections import deque
from contextlib import contextmanager
import copy
import ctypes
import hashlib
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit

import psutil

ROOT = Path(r'D:\Codex\strata')
CONTROL = ROOT / 'candidate-0.1.52/control'
RUNTIME = ROOT / 'runtime'
HOP = {'connection', 'transfer-encoding', 'keep-alive', 'proxy-authenticate',
       'proxy-authorization', 'te', 'trailer', 'upgrade'}
SSE_BOUNDARY = re.compile(rb'\r?\n\r?\n')
MAX_SSE_EVENT = 8 * 2**20


class Busy(RuntimeError):
    pass


class ModelMissing(ValueError):
    pass


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def monitor_javascript():
    """Small pinned UI overlay; installed upstream assets remain byte-identical."""
    body = (CONTROL / 'serve/web/app.js').read_bytes()
    anchor = b'hw.gpu_pcie_rx_mb == null ? "" : '
    if body.count(anchor) != 1:
        raise RuntimeError('Pinned PCIe display changed; review the monitor overlay')
    return body.replace(anchor,
        b'hw.gpu_pcie_rx_mb == null ? "Transfer speed unsupported on Windows AMD" : ', 1)


class Gate:
    """FIFO admission includes the complete response stream, including backpressure."""
    def __init__(self):
        self.condition = threading.Condition()
        self.waiters = deque()
        self.busy = False
        self.kind = None

    @contextmanager
    def enter(self, timeout=600, cancelled=lambda: False, kind='request'):
        token = object()
        deadline = time.monotonic() + timeout
        with self.condition:
            self.waiters.append(token)
            try:
                while self.busy or self.waiters[0] is not token:
                    if cancelled():
                        raise ConnectionAbortedError('Client disconnected while queued')
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise Busy('Strata is busy; the active request was preserved')
                    self.condition.wait(min(left, .2))
                if cancelled():
                    raise ConnectionAbortedError('Client disconnected before admission')
                self.waiters.popleft()
                self.busy = True
                self.kind = kind
            except BaseException:
                if token in self.waiters:
                    self.waiters.remove(token)
                self.condition.notify_all()
                raise
        try:
            yield
        finally:
            with self.condition:
                self.busy = False
                self.kind = None
                self.condition.notify_all()


class WindowsOwnership:
    """OS ownership survives threads; closing the controller retires its backend tree."""
    def __init__(self):
        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.kernel.CreateMutexW.restype = ctypes.c_void_p
        self.kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        self.mutex = self.kernel.CreateMutexW(None, True, 'Local\\StrataSingleModel-8082')
        if not self.mutex or ctypes.get_last_error() == 183:
            if self.mutex:
                self.close_handle(self.mutex)
            raise Busy('Another Strata controller owns this endpoint')
        self.kernel.CreateJobObjectW.restype = ctypes.c_void_p
        self.kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        self.job = self.kernel.CreateJobObjectW(None, None)
        # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, 64-bit Windows layout.
        limits = ctypes.create_string_buffer(144)
        ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000  # KILL_ON_JOB_CLOSE
        self.kernel.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        if not self.job or not self.kernel.SetInformationJobObject(self.job, 9, limits, len(limits)):
            raise OSError('Could not establish Strata process-tree ownership')

    def close_handle(self, handle):
        self.kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        self.kernel.CloseHandle(handle)

    def attach(self, process):
        self.kernel.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        if not self.kernel.AssignProcessToJobObject(self.job, int(process._handle)):
            process.terminate()
            process.wait(timeout=15)
            raise OSError('Backend could not join the owned process job')


class Backend:
    def __init__(self, key, owner, port=19082):
        self.key, self.owner, self.port = key, owner, port
        self.process = None
        self.selected = None
        self.config = None
        self.logs = []
        self.load_guard = None

    def request(self, method, path, body=None, headers=None, timeout=10, observe_connection=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=timeout)
        if observe_connection is not None: observe_connection(connection)
        outgoing = dict(headers or {})
        outgoing['Authorization'] = 'Bearer ' + self.key
        outgoing['Connection'] = 'close'
        try:
            connection.request(method, path, body=body, headers=outgoing)
            connection.strata_socket = connection.sock
            response = connection.getresponse()
            return connection, response
        except BaseException:
            connection.close()
            raise

    def api(self, method, path, body=None, timeout=10):
        raw = json.dumps(body).encode() if body is not None else None
        connection, response = self.request(method, path, raw, {'Content-Type': 'application/json'}, timeout)
        try:
            value = json.loads(response.read())
            if response.status >= 400:
                error = Busy(f'Backend control returned HTTP {response.status}; no replacement was started')
                error.status = response.status
                raise error
            return value
        finally:
            connection.close()

    def status(self):
        if not self.process or self.process.poll() is not None:
            return {'loaded': False, 'activity': {'in_flight': 0, 'requests': 0, 'last_request_at': 0}}
        return self.api('GET', '/v1/status')

    def _engine_processes(self):
        return [p for p in psutil.process_iter(['name'])
                if (p.info['name'] or '').lower() in ('strata.exe', 'strata-vision.exe', 'strata-vision-hip.exe')]

    def start(self, model, entry):
        if self.process and self.process.poll() is None:
            raise RuntimeError('Backend must retire before selecting a profile')
        if self._engine_processes():
            raise Busy('An existing Strata engine remains; it was preserved')
        path = Path(entry['profile'])
        if file_hash(path) != entry['profile_sha256']:
            raise RuntimeError('Allowlisted profile changed; refusing load')
        cfg = json.loads(path.read_text('utf-8-sig'))
        from backend_updates import runtime_config
        cfg=runtime_config(cfg)
        cfg.update(host='127.0.0.1', port=self.port, lazy_load=True, open_browser=False)
        backend_config = RUNTIME / 'backend-config.json'
        backend_config.write_text(json.dumps(cfg, indent=2) + '\n')
        environment = os.environ.copy()
        environment.update(PYTHONPATH=str(CONTROL), PYTHONDONTWRITEBYTECODE='1',
                           PYTHONNOUSERSITE='1', STRATA_API_KEY=self.key)
        self.logs = [(RUNTIME / 'backend.stdout.log').open('ab'), (RUNTIME / 'backend.stderr.log').open('ab')]
        self.process = subprocess.Popen([str(CONTROL / 'python/python.exe'), '-B', '-u',
            str(Path(__file__).with_name('native_backend.py')), '--engine', 'strata', '--config', str(backend_config),
            '--host', '127.0.0.1', '--port', str(self.port)],
            cwd=ROOT, env=environment, stdin=subprocess.DEVNULL, stdout=self.logs[0], stderr=self.logs[1],
            close_fds=True, creationflags=subprocess.CREATE_NO_WINDOW)
        self.owner.attach(self.process)
        self.config, self.selected = cfg, model
        (RUNTIME / 'backend-owner.json').write_text(json.dumps({'pid': self.process.pid,
            'created': psutil.Process(self.process.pid).create_time(), 'model': model,
            'profile_sha256': entry['profile_sha256'], 'config': str(backend_config)}, indent=2))
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and self.process.poll() is None:
            try:
                health = self.api('GET', '/health')
                if health.get('service') == 'strata' and health.get('model') == model and health.get('max_context') == 131072:
                    return
            except (OSError, ValueError, Busy):
                pass
            time.sleep(.2)
        raise RuntimeError('Backend readiness was not confirmed; inspect owned backend logs')

    def unload(self):
        deadline = time.monotonic() + 600
        while True:
            status = self.status()
            if status.get('activity', {}).get('in_flight') == 0:
                if not status['loaded']:
                    if self._engine_processes():
                        raise Busy('Engine retirement was not confirmed; no replacement will start')
                    return
                try:
                    answer = self.api('POST', '/v1/unload', {}, timeout=120)
                    if answer.get('status') not in ('unloaded', 'busy'):
                        raise Busy('Unload was not confirmed; no replacement will start')
                    if answer.get('loaded') is False and not self._engine_processes():
                        return
                except Busy as error:
                    if getattr(error, 'status', None) != 503:
                        raise
            if time.monotonic() >= deadline:
                raise Busy('Backend still has active work; preserved')
            time.sleep(.1)

    def stop(self):
        self.unload()
        if self.process and self.process.poll() is None:
            descendants = psutil.Process(self.process.pid).children(recursive=True)
            if any(p.name().lower() != 'conhost.exe' for p in descendants):
                raise Busy('Unknown backend descendants remain; preserved')
            self.process.terminate()
            self.process.wait(timeout=15)
            _, alive = psutil.wait_procs(descendants, timeout=10)
            if alive:
                raise Busy('Backend descendants did not retire; preserved')
        for log in self.logs:
            log.close()
        self.logs = []

    def load(self):
        if self.status()['loaded']:
            return
        descendants = {p.pid for p in psutil.Process(self.process.pid).children(recursive=True)}
        if any(p.pid not in descendants for p in self._engine_processes()):
            raise Busy('Another Strata engine is present; preserved')
        # Interactive loading keeps upstream Strata's native behavior. Memory
        # admission and cancellation belong to the explicit benchmark harness.
        self.api('POST', '/v1/load', {'model': self.selected}, timeout=600)
        status = self.status()
        health = self.api('GET', '/health')
        if not status['loaded'] or health.get('model') != self.selected or health.get('max_context') != 131072:
            raise RuntimeError('Requested model did not confirm ready')


class Controller:
    def __init__(self, catalog, backend, key, clock=time.time):
        self.catalog, self.backend, self.key, self.clock = catalog, backend, key, clock
        self.gate = Gate()
        self.default = catalog['default_model']
        self.selected = self.default
        self.transition = None
        self.transition_loaded = None
        self.last_request = clock()
        self.requests = 0
        self.idle_seconds = catalog.get('idle_timeout_seconds', 300)
        self.last_error = None
        self.last_metrics = None
        self.retiring = False
        self.benchmarks = None

    def benchmark_manager(self):
        # Reads never create output directories, load a model or download datasets.
        if self.benchmarks is None:
            from benchmark_service import BenchmarkManager
            with self.gate.condition:
                if self.benchmarks is None: self.benchmarks = BenchmarkManager(self)
        return self.benchmarks

    def resolve(self, model):
        model = model or self.selected
        # Explicit benchmark IDs remain routable, but are never advertised in
        # /v1/models or the native app's public `models` map.
        public = self.catalog['models']
        private = self.catalog.get('benchmark_models', {})
        entry = public.get(model)
        if entry is None and isinstance(private, dict):
            entry = private.get(model)
        if entry is None:
            raise ModelMissing('model not found')
        if not self.model_available(model,entry):
            raise ModelMissing('Model is not in the owned model library; LM Studio and external folders are excluded')
        return model, entry

    def model_available(self, model, entry):
        root=self.catalog.get('model_library_root')
        if not root:return True  # Explicit policy added to installed catalogs, not legacy test fixtures.
        if model.lower().startswith('lmstudio:'):return False
        from model_library import profile_in_library
        try:
            profile=Path(entry['profile'])
            if file_hash(profile)!=entry['profile_sha256']:return False
            return profile_in_library(json.loads(profile.read_text('utf-8-sig')),root)
        except (OSError,ValueError,KeyError):return False

    def select(self, model, load=True):
        model, entry = self.resolve(model)
        try:
            if self.backend.selected != model or not self.backend.process or self.backend.process.poll() is not None:
                self.transition_loaded = self.selected if self.backend.status()['loaded'] else None
                self.transition = 'switching'
                self.backend.stop()
                self.transition_loaded = None
                self.backend.start(model, entry)
                self.selected = model
            if load:
                self.transition = 'loading'
                self.backend.load()
            self.last_error = None
        except Exception as error:
            self.last_error = type(error).__name__
            raise
        finally:
            self.transition = None
            self.transition_loaded = None

    def status(self):
        if self.transition:
            native = {'loaded': self.transition_loaded is not None, 'activity': {}}
        else:
            native = self.backend.status()
        activity = native.get('activity', {})
        guard_snapshot = getattr(self.backend, 'guard_snapshot', None)
        memory_guard = guard_snapshot() if callable(guard_snapshot) else getattr(self.backend, 'load_guard', None)
        return {**native, 'service': 'strata', 'controller': 1, 'model': self.selected,
            'loaded_model': self.selected if native.get('loaded') else None,
            'max_context': getattr(self.backend, 'config', {}).get('max_context', 131072),
            'api_key': True, 'transition': self.transition,
            'retiring': self.retiring,
            'idle_timeout_seconds': self.idle_seconds, 'last_error': self.last_error or (
                (memory_guard or {}).get('reason') if (memory_guard or {}).get('state') == 'stopped' else None),
            'load_memory_guard': memory_guard,
            'loading_progress': (memory_guard or {}).get('load_progress'),
            'activity': {'in_flight': int(self.gate.busy and self.gate.kind != 'maintenance') + len(self.gate.waiters),
                'requests': self.requests, 'last_request_at': max(self.last_request, activity.get('last_request_at') or 0)}}

    def metrics(self):
        if self.transition:
            fresh = None
            if self.transition == 'loading':
                try:
                    # Hardware sampling stays live while the engine warms up;
                    # the native metrics route does not load or touch idle time.
                    fresh = self.backend.api('GET', '/metrics', timeout=1)
                except (OSError, ValueError, Busy):
                    pass
            value = copy.deepcopy(fresh or self.last_metrics or {'engine': {}, 'hardware': {},
                'hardware_static': {}, 'history': {}, 'requests': [], 'totals': {}})
            value['live'] = {'state': 'reading', 'tok_s': None, 'phase': self.transition, 'queued': len(self.gate.waiters)}
        else:
            value = self.backend.api('GET', '/metrics')
            value['live']['queued'] = value['live'].get('queued', 0) + len(self.gate.waiters)
            self.last_metrics = value
        value.update(model=self.selected, transition=self.transition)
        return value

    def idle(self):
        if not self.idle_seconds or self.gate.busy or self.gate.waiters or self.clock() - self.last_request < self.idle_seconds:
            return
        try:
            with self.gate.enter(timeout=0, kind='maintenance'):
                status = self.backend.status()
                last = max(self.last_request, status.get('activity', {}).get('last_request_at') or 0)
                if status['loaded'] and self.clock() - last >= self.idle_seconds:
                    self.backend.unload()
        except (Busy, OSError):
            pass


def handler(controller):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *_):
            pass  # URLs, prompts, headers and keys never enter a gateway access log.

        def gone(self):
            try:
                readable, _, _ = select.select([self.connection], [], [], 0)
                return bool(readable and not self.connection.recv(1, socket.MSG_PEEK))
            except OSError:
                return True

        def reply(self, code, value):
            if getattr(self, 'response_started', False):
                self.close_connection = True
                return
            body = json.dumps(value).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            if code >= 400:
                # Rejected credentials/origins/oversize bodies may leave unread
                # request bytes. Never reinterpret those bytes as a next method.
                self.close_connection = True
                self.send_header('Connection', 'close')
            if code == 503:
                self.send_header('Retry-After', '15')
            self.end_headers()
            self.wfile.write(body)

        def authenticated(self):
            return hmac.compare_digest(self.headers.get('Authorization', ''), 'Bearer ' + controller.key)

        def backend_failure(self, error):
            if self.gone():
                return
            guarded = getattr(controller.backend, 'qwen_session', None)
            if guarded is not None:
                # RemoteDisconnected also inherits ConnectionResetError. A dead
                # upstream is not evidence that the downstream client cancelled.
                if (isinstance(error, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError))
                        or guarded.process is not None and guarded.process.poll() is not None):
                    guarded.done.wait(3)
                stopped = guarded.snapshot()
                if stopped.get('state') == 'stopped' and stopped.get('reason'):
                    controller.last_error = str(stopped['reason'])
                    return self.reply(422, {'error': {'message': 'Inference controller: model stopped: '+str(stopped['reason'])}})
                if isinstance(error, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
                    controller.last_error = 'Managed backend disconnected'
                    return self.reply(422, {'error': {'message': 'Inference controller: managed backend disconnected; inspect load status before retrying'}})
            controller.last_error = type(error).__name__
            self.reply(503, {'error': {'message': 'Inference controller backend unavailable; inspect owned runtime logs'}})

        def do_GET(self):
            self.dispatch()

        def do_POST(self):
            self.dispatch()

        def do_DELETE(self):
            self.dispatch()

        def do_OPTIONS(self):
            self.dispatch()

        def dispatch(self):
            self.response_started = False
            path = urlsplit(self.path).path
            protected = path.startswith(('/v1/', '/api/')) or path in ('/metrics', '/metrics/prometheus', '/status', '/models', '/settings', '/config', '/mcp')
            if (protected or self.command != 'GET') and not self.authenticated():
                return self.reply(401, {'error': {'message': 'API key required'}})
            # Browser credential requests must stay on this origin. CLI clients send no Origin.
            origin = self.headers.get('Origin')
            if origin and urlsplit(origin).netloc != self.headers.get('Host'):
                return self.reply(403, {'error': {'message': 'Origin differs from Strata endpoint'}})
            try:
                if self.command == 'GET' and path == '/health':
                    status = controller.status()
                    # Keep the existing public identity check, without expanding
                    # it into unauthenticated hardware or request telemetry.
                    public = ('service', 'controller', 'model', 'loaded', 'auto_load',
                              'max_context', 'api_key', 'engine', 'cache_max_tokens', 'context', 'concurrency')
                    return self.reply(200, {key: status[key] for key in public if key in status})
                if self.command == 'GET' and path in ('/v1/status', '/status'):
                    return self.reply(200, controller.status())
                if self.command == 'GET' and path == '/v1/benchmarks':
                    return self.reply(200, controller.benchmark_manager().document())
                if self.command == 'GET' and path == '/v1/guard-settings':
                    from interactive_guard_settings import document
                    return self.reply(200, {**document(), 'current_load': getattr(controller.backend, 'load_guard', None)})
                if self.command == 'GET' and path in ('/v1/models', '/models'):
                    return self.reply(200, {'object': 'list', 'data': [{'id': model, 'object': 'model',
                        'owned_by': 'strata', 'name': entry['name']} for model, entry in controller.catalog['models'].items()
                        if controller.model_available(model,entry)]})
                if self.command == 'GET' and path == '/metrics':
                    return self.reply(200, controller.metrics())
                if self.command == 'GET' and path == '/web/app.js':
                    body = monitor_javascript()
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/javascript; charset=utf-8')
                    self.send_header('Content-Length', str(len(body)))
                    self.send_header('Cache-Control', 'no-cache')
                    self.end_headers()
                    self.wfile.write(body)
                    return
                body = None
                if self.command in ('POST', 'DELETE'):
                    if self.headers.get('Transfer-Encoding'):
                        return self.reply(400, {'error': {'message': 'Content-Length is required'}})
                    length = int(self.headers.get('Content-Length', '0'))
                    if not 0 <= length <= 32 * 1024**2:
                        return self.reply(413, {'error': {'message': 'Request body exceeds 32 MiB'}})
                    self.connection.settimeout(30)
                    body = self.rfile.read(length)
                    if len(body) != length:
                        return
                if self.command == 'POST':
                    payload = json.loads(body or b'{}')
                    if path in ('/v1/benchmarks/run','/v1/benchmarks/cancel','/v1/benchmarks/datasets'):
                        manager=controller.benchmark_manager()
                        action={'/v1/benchmarks/run':manager.start,'/v1/benchmarks/cancel':manager.cancel,
                                '/v1/benchmarks/datasets':manager.prepare}[path]
                        try: return self.reply(200, action(payload))
                        except ValueError as error: return self.reply(400, {'error':{'message':str(error)}})
                    if path == '/v1/guard-settings':
                        from interactive_guard_settings import save, SettingsConflict
                        if not isinstance(payload, dict) or set(payload) != {'values', 'revision'}:
                            return self.reply(400, {'error': {'message': 'Expected guard values and revision'}})
                        try:
                            with controller.gate.enter(timeout=0, kind='maintenance'):
                                if controller.retiring or controller.transition:
                                    raise Busy('Controller is transitioning; settings unchanged')
                                result = save(payload['values'], payload['revision'])
                            return self.reply(200, result)
                        except SettingsConflict as error:
                            return self.reply(409, {'error': {'message': str(error)}})
                        except ValueError as error:
                            return self.reply(400, {'error': {'message': str(error)}})
                    if path == '/v1/idle':
                        timeout = payload.get('timeout_seconds') if isinstance(payload, dict) else None
                        if type(timeout) is not int or not 0 <= timeout <= 86400:
                            return self.reply(400, {'error': {'message': 'timeout_seconds must be an integer in 0..86400'}})
                        controller.idle_seconds = timeout
                        return self.reply(200, {'idle_timeout_seconds': timeout})
                    control = path in ('/load', '/v1/load', '/unload', '/v1/unload')
                    model = payload.get('model') if isinstance(payload, dict) else None
                    if model is not None:
                        controller.resolve(model)
                    with controller.gate.enter(cancelled=self.gone):
                        if path == '/v1/retire':
                            manager=controller.benchmarks
                            if manager and manager.setup_worker and manager.setup_worker.is_alive():
                                raise Busy('Dataset setup is active; its owned worker was preserved')
                            controller.backend.stop()
                            controller.retiring = True
                            return self.reply(200, {'retired': True, 'loaded': False})
                        if controller.retiring:
                            raise Busy('Strata controller is retiring; retry after its restart')
                        if path == '/v1/backend-updates/activate':
                            from backend_updates import activate, verify_compatibility, REPOS
                            engine=payload.get('engine');rollback=payload.get('rollback') is True
                            if engine not in REPOS:raise ValueError('Unknown backend')
                            if controller.backend.status().get('loaded'):
                                raise Busy('Unload the model before activating or rolling back a backend update')
                            if not rollback:verify_compatibility(engine,payload.get('version',''),controller.catalog)
                            controller.backend.stop()
                            result=activate(engine,payload.get('version'),rollback=rollback)
                            controller.backend.selected=None
                            controller.backend.process=None
                            return self.reply(200,result)
                        if control and path.endswith('/unload'):
                            controller.backend.unload()
                            return self.reply(200, {'status': 'unloaded', **controller.status(), 'loaded': False, 'loaded_model': None})
                        if control:
                            if payload.get('only_if_unloaded') is True and controller.backend.status().get('loaded'):
                                raise Busy('Startup load skipped: a model is already loaded; existing work preserved')
                            controller.select(model)
                            controller.last_request = controller.clock()
                            return self.reply(200, {'status': 'loaded', **controller.status()})
                        generation = path in ('/v1/chat/completions', '/v1/completions', '/v1/responses', '/v1/messages')
                        controller.select(model, load=generation)
                        if self.gone():
                            return  # A cancellation during cold load must never start inference.
                        if generation:
                            controller.requests += 1
                            controller.last_request = controller.clock()
                        try:
                            return self.proxy(body)
                        finally:
                            if generation:
                                controller.last_request = controller.clock()
                return self.proxy(body)
            except ModelMissing:
                self.reply(404, {'error': {'message': 'model not found'}})
            except Busy as error:
                self.reply(getattr(error, 'status', 503), {'error': {'message': str(error)}})
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError) as error:
                return self.backend_failure(error)
            except (ValueError, TypeError):
                self.reply(400, {'error': {'message': 'Invalid request'}})
            except Exception as error:
                return self.backend_failure(error)

        def proxy(self, body):
            headers = {key: value for key, value in self.headers.items() if key.lower() not in HOP}
            guarded = getattr(controller.backend, 'qwen_session', None)
            chat_stream = guarded is not None and urlsplit(self.path).path == '/v1/chat/completions'
            if chat_stream:
                headers = {key: value for key, value in headers.items() if key.lower() != 'accept-encoding'}
                headers['Accept-Encoding'] = 'identity'
            connection, response = controller.backend.request(self.command, self.path, body, headers, timeout=600)
            response_headers = response.getheaders()
            content_type = next((value for key, value in response_headers if key.lower() == 'content-type'), '')
            encoded = any(key.lower() == 'content-encoding' and value.lower() != 'identity'
                          for key, value in response_headers)
            report_stream_errors = (chat_stream and response.status == 200 and not encoded
                                    and content_type.split(';', 1)[0].strip().lower() == 'text/event-stream')
            complete = threading.Event()

            def watch_client():
                while not complete.wait(.2):
                    if self.gone():
                        try:
                            if connection.strata_socket:
                                connection.strata_socket.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                        connection.close()
                        return

            watcher = threading.Thread(target=watch_client, daemon=True)
            watcher.start()
            try:
                self.send_response(response.status)
                self.response_started = True
                for key, value in response_headers:
                    if key.lower() not in HOP and not (report_stream_errors and key.lower() == 'content-length'):
                        self.send_header(key, value)
                self.send_header('Connection', 'close')
                self.end_headers()
                self.close_connection = True
                if report_stream_errors:
                    self.proxy_guarded_chat_stream(response, guarded)
                else:
                    while block := response.read1(16384):
                        self.wfile.write(block)
                        self.wfile.flush()
            finally:
                # Closing the upstream stream propagates cancellation; its active-work
                # counters must clear before a later switch can unload the backend.
                complete.set()
                response.close()
                connection.close()

        def proxy_guarded_chat_stream(self, response, guarded):
            pending = bytearray()
            terminal = False
            while True:
                try:
                    block = response.read1(16384)
                except (OSError, http.client.HTTPException):
                    break
                if not block:
                    break
                pending.extend(block)
                while boundary := SSE_BOUNDARY.search(pending):
                    event = pending[:boundary.end()]
                    del pending[:boundary.end()]
                    data = b'\n'.join(line[5:].lstrip(b' ') for line in event.splitlines()
                                     if line.startswith(b'data:'))
                    if data and data != b'[DONE]':
                        try:
                            value = json.loads(data)
                        except (ValueError, UnicodeError):
                            value = None
                        if isinstance(value, dict):
                            choices = value.get('choices')
                            terminal = terminal or bool(value.get('error')) or (
                                isinstance(choices, list) and any(
                                    isinstance(choice, dict) and choice.get('finish_reason') is not None
                                    for choice in choices))
                    if data == b'[DONE]' and not terminal:
                        # Keep the parser open for the actual upstream error.
                        continue
                    self.wfile.write(event)
                    self.wfile.flush()
                if len(pending) > MAX_SSE_EVENT:
                    break
            if terminal or self.gone():
                return
            guarded.done.wait(3)
            stopped = guarded.snapshot()
            reason = stopped.get('reason') if stopped.get('state') == 'stopped' else None
            controller.last_error = str(reason) if reason else 'Managed backend stream ended before completion'
            message = ('Inference controller: model stopped: ' + str(reason) if reason else
                       'Inference controller: managed backend stream ended before completion')
            payload = json.dumps({'error': {'message': message, 'code': 422}}).encode()
            self.wfile.write(b'data: ' + payload + b'\n\n')
            self.wfile.flush()
    return Handler


def cybertiel_benchmark_catalog(catalog, initial_model, seconds):
    """A process-local one-model catalog; never change the installed catalog."""
    from cybertiel_model import NATIVE
    from guarded_qwen_backend import benchmark_guard_options
    benchmark_guard_options(seconds)
    if initial_model != NATIVE or NATIVE not in catalog['models']:
        raise ValueError('CyberTiel benchmark requires its explicit allowlisted --initial-model')
    return {**catalog, 'default_model': NATIVE, 'models': {NATIVE: catalog['models'][NATIVE]}}


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', type=Path, required=True)
    parser.add_argument('--initial-model', help='Initial unloaded selection only; does not change the catalog default')
    parser.add_argument('--cybertiel-benchmark-seconds', type=int,
                        help='Opt-in CyberTiel-only benchmark, 60..3600 seconds after readiness; stricter resource guards')
    parser.add_argument('--cybertiel-benchmark-no-op-offload', action='store_true',
                        help='Bounded CyberTiel benchmark only: disable host-operation promotion; no profile edit')
    parser.add_argument('--cybertiel-benchmark-cpu-gate-up23', action='store_true',
                        help='Bounded no-op-offload trial only: move layer22 gate/up experts to CPU')
    parser.add_argument('--cybertiel-benchmark-cpu24-v2-vision-min1024', action='store_true',
                        help='Use only the qualified bounded CPU24/no-op-offload/min1024 CyberTiel vision candidate')
    parser.add_argument('--cybertiel-benchmark-cpu24-min1024-rebar', action='store_true',
                        help='Bounded CPU24/min1024 candidate; enable host-visible device-local Vulkan memory only after exact-GPU verification')
    parser.add_argument('--check-benchmark', action='store_true',
                        help='Verify benchmark profile/artifacts and print policy without starting a controller or model')
    args = parser.parse_args()
    if args.cybertiel_benchmark_no_op_offload and args.cybertiel_benchmark_seconds is None:
        parser.error('--cybertiel-benchmark-no-op-offload requires --cybertiel-benchmark-seconds')
    if args.cybertiel_benchmark_cpu_gate_up23 and not args.cybertiel_benchmark_no_op_offload:
        parser.error('--cybertiel-benchmark-cpu-gate-up23 requires --cybertiel-benchmark-no-op-offload')
    if args.cybertiel_benchmark_cpu24_v2_vision_min1024 and args.cybertiel_benchmark_seconds is None:
        parser.error('--cybertiel-benchmark-cpu24-v2-vision-min1024 requires --cybertiel-benchmark-seconds')
    if args.cybertiel_benchmark_cpu24_v2_vision_min1024 and (
            args.cybertiel_benchmark_no_op_offload or args.cybertiel_benchmark_cpu_gate_up23):
        parser.error('--cybertiel-benchmark-cpu24-v2-vision-min1024 is a complete candidate; do not combine other placement flags')
    if args.cybertiel_benchmark_cpu24_min1024_rebar and args.cybertiel_benchmark_seconds is None:
        parser.error('--cybertiel-benchmark-cpu24-min1024-rebar requires --cybertiel-benchmark-seconds')
    if args.cybertiel_benchmark_cpu24_min1024_rebar and (
            args.cybertiel_benchmark_no_op_offload or args.cybertiel_benchmark_cpu_gate_up23 or
            args.cybertiel_benchmark_cpu24_v2_vision_min1024):
        parser.error('--cybertiel-benchmark-cpu24-min1024-rebar is a complete candidate; do not combine other placement flags')
    catalog = json.loads(args.catalog.read_text('utf-8-sig'))
    if args.check_benchmark and args.cybertiel_benchmark_seconds is None:
        parser.error('--check-benchmark requires --cybertiel-benchmark-seconds')
    if args.cybertiel_benchmark_seconds is not None:
        catalog = cybertiel_benchmark_catalog(catalog, args.initial_model, args.cybertiel_benchmark_seconds)
    if args.check_benchmark:
        from guarded_qwen_backend import GuardedQwen, guard
        entry = catalog['models'][args.initial_model]
        if file_hash(entry['profile']) != entry['profile_sha256']:
            raise RuntimeError('Allowlisted benchmark profile changed; refusing check')
        cfg = json.loads(Path(entry['profile']).read_text('utf-8-sig'))
        session = GuardedQwen(cfg, args.initial_model, 19082, None, '',
                              benchmark_seconds=args.cybertiel_benchmark_seconds,
                              benchmark_no_op_offload=args.cybertiel_benchmark_no_op_offload,
                              benchmark_cpu_gate_up23=args.cybertiel_benchmark_cpu_gate_up23,
                              benchmark_cpu24_v2_vision_min1024=args.cybertiel_benchmark_cpu24_v2_vision_min1024,
                              benchmark_cpu24_min1024_rebar=args.cybertiel_benchmark_cpu24_min1024_rebar)
        guard.verify_artifact(session.plan)
        print(json.dumps({'status': 'benchmark_configuration_verified_no_load',
            'spawn_attempted': False, 'profile_sha256': entry['profile_sha256'],
            'allowed_models': list(catalog['models']), 'guard': {**session.snapshot(), 'state': 'not_started'},
            'plan': session.plan}, indent=2))
        return
    if args.initial_model is not None and args.initial_model not in catalog['models']:
        raise RuntimeError('Initial model is not in the reviewed catalog')
    key = os.environ.get('STRATA_API_KEY')
    if not key:
        raise RuntimeError('Existing protected API key is required')
    ownership = WindowsOwnership()
    sys.modules.setdefault('model_controller', sys.modules[__name__])
    from routing_backend import RoutingBackend
    backend = RoutingBackend(key, ownership, cybertiel_benchmark_seconds=args.cybertiel_benchmark_seconds,
                             cybertiel_benchmark_no_op_offload=args.cybertiel_benchmark_no_op_offload,
                             cybertiel_benchmark_cpu_gate_up23=args.cybertiel_benchmark_cpu_gate_up23,
                             cybertiel_benchmark_cpu24_v2_vision_min1024=args.cybertiel_benchmark_cpu24_v2_vision_min1024,
                             cybertiel_benchmark_cpu24_min1024_rebar=args.cybertiel_benchmark_cpu24_min1024_rebar)
    controller = Controller(catalog, backend, key)
    with controller.gate.enter():
        controller.select(args.initial_model or controller.default, load=False)
    server = ThreadingHTTPServer((catalog['host'], catalog['port']), handler(controller))
    server.daemon_threads = True
    server.timeout = 1
    while True:
        server.handle_request()
        controller.idle()


if __name__ == '__main__':
    main()
