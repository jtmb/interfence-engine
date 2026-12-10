"""Independent CPU-only concurrency, ownership and HTTP boundary checks."""

import concurrent.futures
from datetime import datetime, timezone
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
import select
import socket
from unittest.mock import patch

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
from editable_model_profiles import (
    ProfileEditor,
    ProfileEditConflict,
    ProfileEditDenied,
)
from model_controller import (
    Backend,
    Busy,
    Controller,
    Gate,
    ModelMissing,
    handler,
    cybertiel_benchmark_catalog,
)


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
        self.prepared_entry = None

    def status(self):
        return {
            "loaded": self.loaded,
            "activity": {"in_flight": 0, "requests": 0, "last_request_at": 0},
        }

    def start(self, model, entry):
        assert not self.loaded and self.process is None
        self.events.append(("start", model))
        self.selected, self.process = model, Process()
        self.prepared_entry = entry

    def load(self):
        assert self.selected is not None
        self.loaded = True
        self.maximum_loaded = max(self.maximum_loaded, int(self.loaded))
        self.events.append(("load", self.selected))

    def unload(self):
        self.events.append(("unload", self.selected))
        if self.fail_unload:
            raise Busy("fixture unload not confirmed")
        self.loaded = False

    def stop(self):
        self.unload()
        self.process = None
        self.events.append(("retired", self.selected))


def fixture():
    backend = FakeBackend()
    catalog = {
        "default_model": "a",
        "models": {x: {"name": x, "profile": x} for x in "abc"},
    }
    return Controller(catalog, backend, "fixture-key"), backend


class ControllerTests(unittest.TestCase):
    def test_comparison_binding_refuses_missing_permit_and_stale_catalog(self):
        from unittest.mock import patch

        c, b = fixture()
        permit = ("private-arm", "a" * 64, "b" * 64)
        entry = {
            "profile": "arm",
            "profile_sha256": "c" * 64,
            "host_ram_comparison": {"guard_revision": permit[2]},
        }
        c.catalog["benchmark_models"] = {permit[0]: entry}
        with self.assertRaisesRegex(ModelMissing, "No controller authorization"):
            c.comparison_binding(*permit, authorization=permit)
        c._authorized_comparison_position = permit
        with self.assertRaisesRegex(ModelMissing, "differs from the controller pin"):
            c.comparison_binding(*permit, authorization=permit)
        entry["profile_sha256"] = permit[1]
        with patch("model_controller.file_hash", return_value=permit[1]):
            self.assertIs(c.comparison_binding(*permit, authorization=permit), entry)
        self.assertEqual(b.events, [])

    def test_comparison_engine_stop_or_replacement_does_not_reload(self):
        c, b = fixture()
        c.select("a")
        original = b.process
        c.require_comparison_engine("a", original)
        prior = list(b.events)
        original.poll = lambda: 1
        with self.assertRaisesRegex(Busy, "no reload"):
            c.require_comparison_engine("a", original)
        b.process = Process()
        with self.assertRaisesRegex(Busy, "no reload"):
            c.require_comparison_engine("a", original)
        self.assertEqual(b.events, prior)

    def test_unqualified_host_ram_route_refuses_before_backend_selection(self):
        c, b = fixture()
        entry = {"host_ram_comparison": {"seconds": 90, "guard_revision": "a" * 64}}
        c.catalog["benchmark_models"] = {"private-arm": entry}
        c.catalog["models"]["public-arm"] = entry
        for alias in ("public-arm", "private-arm"):
            with self.subTest(alias=alias):
                with self.assertRaisesRegex(ModelMissing, "not qualified"):
                    c.select(alias, load=True)
        self.assertFalse(c.status()["host_ram_comparison_supported"])
        self.assertEqual(b.events, [])

    def test_loading_status_reads_guard_progress_without_blocking_on_backend_health(
        self,
    ):
        c, b = fixture()
        c.transition = "loading"
        c.transition_loaded = None
        b.status = lambda: (_ for _ in ()).throw(
            AssertionError("No health query during transition")
        )
        progress = dict(
            phase="weights",
            label="Loading model weights",
            fraction=None,
            source="native_log",
        )
        b.guard_snapshot = lambda: dict(state="starting", load_progress=progress)
        value = c.status()
        self.assertEqual(value["loading_progress"], progress)
        self.assertEqual(value["load_memory_guard"]["state"], "starting")
        self.assertFalse(value["loaded"])

    def test_runtime_guard_stop_remains_visible_after_successful_load_reply(self):
        c, b = fixture()
        b.guard_snapshot = lambda: dict(
            state="stopped", reason="new WHEA/display/System error"
        )
        self.assertEqual(c.status()["last_error"], "new WHEA/display/System error")
        self.assertIsNone(c.last_error)  # Status inspection is read-only.

    def test_private_benchmarks_are_routable_but_never_advertised_or_unprotected(self):
        from unittest.mock import patch

        c, b = fixture()
        c.catalog["benchmark_models"] = {
            "bench": {"name": "private test", "profile": "bench"}
        }
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(c))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        client = http.client.HTTPConnection(*server.server_address, timeout=5)
        try:
            client.request(
                "GET", "/v1/models", headers={"Authorization": "Bearer fixture-key"}
            )
            response = client.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(
                {r["id"] for r in json.loads(response.read())["data"]}, set("abc")
            )
            with patch.object(c, "model_available", return_value=False):
                with self.assertRaises(ValueError):
                    c.resolve("bench")
            self.assertEqual(b.events, [])
            with c.gate.enter():
                c.select("bench")
            self.assertEqual(b.selected, "bench")
            self.assertTrue(b.loaded)
            self.assertEqual(c.default, "a")
        finally:
            client.close()
            server.shutdown()
            server.server_close()
            worker.join()

    def test_startup_load_and_backend_updates_cannot_replace_a_loaded_model(self):
        from unittest.mock import patch

        c, b = fixture()
        c.select("a")
        b.events.clear()
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(c))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        client = http.client.HTTPConnection(*server.server_address, timeout=5)
        try:
            with patch("backend_updates.activate") as activate:
                for route, payload in (
                    ("/v1/load", {"model": "b", "only_if_unloaded": True}),
                    (
                        "/v1/backend-updates/activate",
                        {"engine": "llamacpp", "version": "b123"},
                    ),
                ):
                    client.request(
                        "POST",
                        route,
                        json.dumps(payload),
                        {"Authorization": "Bearer fixture-key"},
                    )
                    response = client.getresponse()
                    response.read()
                    self.assertEqual(response.status, 503)
                activate.assert_not_called()
            self.assertEqual(c.selected, "a")
            self.assertTrue(b.loaded)
            self.assertEqual(b.events, [])
        finally:
            client.close()
            server.shutdown()
            server.server_close()
            worker.join()

    def test_benchmark_catalog_is_explicit_process_local_and_rejects_foreign_requests(
        self,
    ):
        from cybertiel_model import NATIVE

        source = {
            "host": "127.0.0.1",
            "port": 8082,
            "default_model": "other",
            "models": {"other": {"profile": "other"}, NATIVE: {"profile": "cybertiel"}},
        }
        before = json.dumps(source, sort_keys=True)
        selected = cybertiel_benchmark_catalog(source, NATIVE, 900)
        self.assertEqual(selected["default_model"], NATIVE)
        self.assertEqual(list(selected["models"]), [NATIVE])
        self.assertEqual(json.dumps(source, sort_keys=True), before)
        backend = FakeBackend()
        controller = Controller(selected, backend, "fixture")
        with self.assertRaises(ValueError):
            controller.select("other")
        self.assertEqual(backend.events, [])
        for model, seconds in (
            (None, 900),
            ("other", 900),
            (NATIVE, 0),
            (NATIVE, True),
        ):
            with (
                self.subTest(model=model, seconds=seconds),
                self.assertRaises(ValueError if seconds == 900 else RuntimeError),
            ):
                cybertiel_benchmark_catalog(source, model, seconds)

    def test_guard_stop_midstream_preserves_events_and_reports_the_reason(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        c, backend = fixture()
        prefix = (
            b'data: {"choices":[{"index":0,"delta":{"content":"partial"}}]}\r\n\r\n'
        )
        for completed in (False, True):
            with self.subTest(completed=completed):
                end = (
                    (
                        b'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n'
                        b"data: [DONE]\n\n"
                    )
                    if completed
                    else b'data: {"choices":'
                )
                finished = threading.Event()
                finished.set()
                backend.qwen_session = SimpleNamespace(
                    done=finished,
                    snapshot=lambda: {
                        "state": "stopped",
                        "reason": "physical RAM admission/early-stop limit",
                    },
                )
                upstream = Mock(status=200)
                upstream.getheaders.return_value = [
                    ("Content-Type", "text/event-stream"),
                    ("Content-Length", str(len(prefix) + len(end))),
                ]
                upstream.read1.side_effect = [prefix[:13], prefix[13:] + end, b""]
                backend.request = Mock(
                    return_value=(Mock(strata_socket=None), upstream)
                )
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler(c))
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                client = http.client.HTTPConnection(*server.server_address, timeout=5)
                try:
                    client.request(
                        "POST",
                        "/v1/chat/completions",
                        json.dumps({"model": "a"}),
                        {"Authorization": "Bearer fixture-key"},
                    )
                    reply = client.getresponse()
                    self.assertEqual(reply.status, 200)
                    self.assertIsNone(reply.getheader("Content-Length"))
                    data = reply.read()
                    self.assertTrue(data.startswith(prefix))
                    if completed:
                        self.assertEqual(data, prefix + end)
                    else:
                        event = json.loads(data[len(prefix) :].removeprefix(b"data: "))
                        self.assertEqual(event["error"]["code"], 422)
                        self.assertIn(
                            "model stopped: physical RAM", event["error"]["message"]
                        )
                finally:
                    client.close()
                    server.shutdown()
                    server.server_close()
                    worker.join()

    def test_upstream_disconnect_reports_guard_stop_without_retry(self):
        from types import SimpleNamespace

        c, b = fixture()
        finished = threading.Event()
        finished.set()
        b.qwen_session = SimpleNamespace(
            process=SimpleNamespace(poll=lambda: 1),
            done=finished,
            snapshot=lambda: {
                "state": "stopped",
                "reason": "sustained shared GPU growth",
            },
        )

        def disconnected(*args, **kwargs):
            raise http.client.RemoteDisconnected("upstream exited")

        b.request = disconnected
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(c))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        client = http.client.HTTPConnection(*server.server_address, timeout=5)
        try:
            client.request(
                "POST",
                "/v1/chat/completions",
                json.dumps({"model": "a"}),
                {"Authorization": "Bearer fixture-key"},
            )
            response = client.getresponse()
            self.assertEqual(response.status, 422)
            self.assertIsNone(response.getheader("Retry-After"))
            self.assertIn(
                "model stopped: sustained shared GPU growth",
                json.loads(response.read())["error"]["message"],
            )
            self.assertFalse(c.gate.busy)
        finally:
            client.close()
            server.shutdown()
            server.server_close()
            thread.join()

    def test_loading_refreshes_hardware_but_never_reuses_a_decode_rate(self):
        c, b = fixture()
        c.transition = "loading"
        c.last_metrics = {
            "hardware": {"gpu_util": 1},
            "live": {"state": "generating", "tok_s": 999},
        }
        calls = []

        def metrics(method, path, timeout):
            calls.append((method, path, timeout))
            return {
                "hardware": {"gpu_util": 90},
                "live": {"state": "generating", "tok_s": 99},
            }

        b.api = metrics
        current = c.metrics()
        self.assertEqual(current["hardware"]["gpu_util"], 90)
        self.assertIsNone(current["live"]["tok_s"])
        self.assertEqual(calls, [("GET", "/metrics", 1)])
        b.api = lambda *_args, **_kwargs: (_ for _ in ()).throw(TimeoutError())
        fallback = c.metrics()
        self.assertEqual(fallback["hardware"]["gpu_util"], 1)
        self.assertIsNone(fallback["live"]["tok_s"])

    def test_switch_order_and_failed_unload(self):
        c, b = fixture()
        with c.gate.enter():
            c.select("a")
        b.events.clear()
        with c.gate.enter():
            c.select("b")
        self.assertEqual(
            b.events, [("unload", "a"), ("retired", "a"), ("start", "b"), ("load", "b")]
        )
        b.fail_unload = True
        with self.assertRaises(Busy), c.gate.enter():
            c.select("c")
        self.assertEqual(c.selected, "b")
        self.assertTrue(b.loaded)
        self.assertNotIn(("start", "c"), b.events)

    def test_active_stream_blocks_switch_and_cancellation_drops_queued_switch(self):
        c, b = fixture()
        entered, finish = threading.Event(), threading.Event()

        def active():
            with c.gate.enter():
                c.select("a")
                entered.set()
                finish.wait(3)

        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            work = pool.submit(active)
            self.assertTrue(entered.wait(1))
            with self.assertRaises(Busy), c.gate.enter(timeout=0.03):
                c.select("b")
            with (
                self.assertRaises(ConnectionAbortedError),
                c.gate.enter(cancelled=lambda: True),
            ):
                c.select("c")
            self.assertEqual(c.selected, "a")
            self.assertEqual(len(c.gate.waiters), 0)
            finish.set()
            work.result()
        with c.gate.enter():
            c.select("b")
        self.assertEqual(c.selected, "b")

    def test_global_idle_and_read_only_status(self):
        c, b = fixture()
        c.clock = lambda: 1000
        c.last_request = 701
        with c.gate.enter():
            c.select("a")
        for _ in range(5):
            c.status()
        c.idle()
        self.assertTrue(b.loaded)

    def test_unloaded_idle_sentinel_is_not_resident(self):
        from routing_backend import Idle

        c, b = fixture()
        with c.gate.enter():
            c.select("a", load=False)
        b.process = Idle()
        b.loaded = False
        # A prepared backend holds the Idle sentinel, whose poll() is None.
        self.assertIsNone(b.process.poll())
        self.assertFalse(c.resident("a"))
        b.process = Process()
        self.assertFalse(c.resident("a"))
        b.loaded = True
        self.assertTrue(c.resident("a"))

    def test_resident_requires_explicit_json_bool_loaded(self):
        c, b = fixture()
        with c.gate.enter():
            c.select("a", load=False)

        def status(value):
            return {
                "loaded": value,
                "activity": {"in_flight": 0, "last_request_at": 0},
            }

        for ambiguous in (None, 1, 0, "true", "false", [], {}):
            with self.subTest(loaded=ambiguous):
                b.status = lambda value=ambiguous: status(value)
                # An ambiguous status is never proof that the engine is unloaded.
                self.assertTrue(c.resident("a"))
        b.status = lambda: {"activity": {}}
        self.assertTrue(c.resident("a"))

        def unavailable():
            raise OSError("status unavailable")

        b.status = unavailable
        self.assertTrue(c.resident("a"))
        b.status = lambda: status(True)
        self.assertTrue(c.resident("a"))
        b.status = lambda: status(False)
        self.assertFalse(c.resident("a"))

    def test_stale_same_model_reprepare_requires_explicit_loaded_bool(self):
        def status(value):
            return {
                "loaded": value,
                "activity": {"in_flight": 0, "last_request_at": 0},
            }

        for ambiguous in (None, 1, 0, "true", "false"):
            with self.subTest(loaded=ambiguous):
                c, b = fixture()
                with c.gate.enter():
                    c.select("a", load=False)
                c.catalog["models"]["a"]["profile_sha256"] = "f" * 64
                b.status = lambda value=ambiguous: status(value)
                events = list(b.events)
                with c.gate.enter(), self.assertRaises(Busy):
                    c.select("a")
                self.assertEqual(b.events, events)
                self.assertFalse(b.loaded)
        for broken in (
            lambda: {"activity": {}},
            lambda: (_ for _ in ()).throw(OSError("status unavailable")),
        ):
            with self.subTest(broken=broken):
                c, b = fixture()
                with c.gate.enter():
                    c.select("a", load=False)
                c.catalog["models"]["a"]["profile_sha256"] = "f" * 64
                b.status = broken
                events = list(b.events)
                with c.gate.enter(), self.assertRaises(Busy):
                    c.select("a")
                self.assertEqual(b.events, events)
        c, b = fixture()
        with c.gate.enter():
            c.select("a", load=False)
        b.events.clear()
        c.catalog["models"]["a"]["profile_sha256"] = "f" * 64
        b.status = lambda: status(False)
        with c.gate.enter():
            c.select("a")
        self.assertEqual(
            b.events,
            [
                ("unload", "a"),
                ("retired", "a"),
                ("start", "a"),
                ("load", "a"),
            ],
        )
        self.assertTrue(b.loaded)
        c, b = fixture()
        with c.gate.enter():
            c.select("a", load=False)
        b.loaded = True
        c.catalog["models"]["a"]["profile_sha256"] = "f" * 64
        b.status = lambda: status(True)
        events = list(b.events)
        with c.gate.enter():
            c.select("a", load=False)
        self.assertEqual(b.events, events)
        self.assertTrue(b.loaded)

    def test_fresh_native_backend_has_nullable_last_request_time(self):
        c, b = fixture()
        b.status = lambda: {
            "loaded": False,
            "activity": {"in_flight": 0, "last_request_at": None},
        }
        self.assertGreater(c.status()["activity"]["last_request_at"], 0)
        c.idle()
        with c.gate.enter(kind="maintenance"):
            self.assertEqual(c.status()["activity"]["in_flight"], 0)
        c.last_request = 700
        c.idle()
        self.assertFalse(b.loaded)
        with c.gate.enter():
            c.select("a")
        c.idle_seconds = 0
        c.idle()
        self.assertTrue(b.loaded)

    def test_http_auth_catalog_selection_and_no_secret_errors(self):
        c, b = fixture()
        with c.gate.enter():
            c.select("a", load=False)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(c))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def request(method, path, payload=None, authenticated=True, origin=None):
            conn = http.client.HTTPConnection(*server.server_address)
            headers = {"Authorization": "Bearer fixture-key"} if authenticated else {}
            if origin:
                headers["Origin"] = origin
            try:
                conn.request(
                    method,
                    path,
                    json.dumps(payload) if payload is not None else None,
                    headers,
                )
                response = conn.getresponse()
                return response.status, json.loads(response.read())
            finally:
                conn.close()

        try:
            original_status = b.status
            b.status = lambda: {
                **original_status(),
                "machine": {"private_sensor": 42},
                "last_timings": {"prompt_n": 99},
            }
            self.assertEqual(request("GET", "/v1/models", authenticated=False)[0], 401)
            self.assertEqual(len(request("GET", "/v1/models")[1]["data"]), 3)
            code, public = request("GET", "/health", authenticated=False)
            self.assertEqual(code, 200)
            for key in ("machine", "activity", "last_timings", "strict_retirement"):
                self.assertNotIn(key, public)
            self.assertEqual(request("GET", "/v1/status", authenticated=False)[0], 401)
            status = request("GET", "/v1/status")[1]
            self.assertIn("machine", status)
            self.assertEqual(status["strict_retirement"], 1)
            self.assertIs(type(status["strict_retirement"]), int)
            self.assertEqual(request("GET", "/status")[1]["strict_retirement"], 1)
            self.assertEqual(request("POST", "/v1/load", {"model": "b"})[0], 200)
            self.assertEqual(c.selected, "b")
            self.assertEqual(request("POST", "/v1/load", {"model": "unknown"})[0], 404)
            self.assertEqual(c.selected, "b")
            self.assertEqual(
                request("POST", "/v1/unload", {}, origin="https://other.example")[0],
                403,
            )
            self.assertTrue(b.loaded)
            self.assertEqual(request("POST", "/v1/unload", {})[0], 200)
            self.assertFalse(b.loaded)
            self.assertEqual(request("POST", "/v1/retire", {})[0], 200)
            self.assertEqual(request("POST", "/v1/load", {"model": "a"})[0], 503)
            self.assertFalse(b.loaded)
            self.assertEqual(c.requests, 0)
            before = c.last_request
            self.assertEqual(
                request("POST", "/v1/idle", {"timeout_seconds": 0})[0], 200
            )
            self.assertEqual(c.idle_seconds, 0)
            self.assertEqual(c.last_request, before)
            self.assertEqual(
                request("POST", "/v1/idle", {"timeout_seconds": True})[0], 400
            )
            self.assertFalse(b.loaded)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_real_stream_is_incremental_and_disconnect_releases_switch(self):
        sent, cancelled = threading.Event(), threading.Event()

        class Upstream(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", "0")))
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(b"data: first\n\n")
                self.wfile.flush()
                sent.set()
                deadline = time.monotonic() + 4
                while time.monotonic() < deadline:
                    readable, _, _ = select.select([self.connection], [], [], 0.05)
                    if readable and not self.connection.recv(1, socket.MSG_PEEK):
                        cancelled.set()
                        return
                self.wfile.write(b"data: final\n\n")
                self.wfile.flush()

        upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        upstream_thread = threading.Thread(target=upstream.serve_forever, daemon=True)
        upstream_thread.start()
        c, b = fixture()
        transport = Backend("fixture-key", None, port=upstream.server_port)
        b.request = transport.request
        with c.gate.enter():
            c.select("a")
        gateway = ThreadingHTTPServer(("127.0.0.1", 0), handler(c))
        gateway_thread = threading.Thread(target=gateway.serve_forever, daemon=True)
        gateway_thread.start()
        client = http.client.HTTPConnection(*gateway.server_address, timeout=3)
        try:
            started = time.monotonic()
            client.request(
                "POST",
                "/v1/chat/completions",
                json.dumps({"model": "a"}),
                {"Authorization": "Bearer fixture-key"},
            )
            response = client.getresponse()
            self.assertEqual(response.readline(), b"data: first\n")
            self.assertLess(time.monotonic() - started, 2)
            self.assertTrue(sent.is_set())
            response.close()
            client.close()
            self.assertTrue(
                cancelled.wait(2), "Client cancellation did not reach the backend"
            )
            deadline = time.monotonic() + 2
            while c.gate.busy and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertFalse(c.gate.busy)
            with c.gate.enter(timeout=0.5):
                c.select("b")
            self.assertEqual(c.selected, "b")
        finally:
            client.close()
            gateway.shutdown()
            gateway.server_close()
            gateway_thread.join()
            upstream.shutdown()
            upstream.server_close()
            upstream_thread.join()


class FixtureDatasets:
    """Synthetic dataset store; a call would prove setup actually started."""

    def __init__(self):
        self.calls = []

    def prepare(self, name):
        self.calls.append(name)
        return {"ready": False}


class StrictRetirementTests(unittest.TestCase):
    """Synthetic supervisor receipt; no model, service or live process operation."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="strict-retire-fixture-")
        self.addCleanup(self.temporary.cleanup)
        self.runtime = Path(self.temporary.name)
        patcher = patch("model_controller.RUNTIME", self.runtime)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.controller, self.backend = fixture()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.controller))
        worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def receipt(self, pid=None, startUtc=None):
        created = psutil.Process().create_time()
        value = {
            "pid": os.getpid() if pid is None else pid,
            "startUtc": startUtc
            or datetime.fromtimestamp(created, timezone.utc)
            .isoformat()
            .replace("+00:00", "Z"),
            "consumer": "synthetic fixture",
        }
        (self.runtime / "owner.json").write_text(json.dumps(value))
        return value

    def owner(self, receipt):
        return {"pid": receipt["pid"], "startUtc": receipt["startUtc"]}

    def request(self, method, path, payload=None):
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        try:
            connection.request(
                method,
                path,
                json.dumps(payload) if payload is not None else None,
                {"Authorization": "Bearer fixture-key"},
            )
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def wait_until(self, predicate, timeout=5):
        """Bounded condition wait; no fixed sleep and no unbounded block."""
        deadline = time.monotonic() + timeout
        with self.controller.gate.condition:
            while not predicate():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self.fail("condition was not reached")
                self.controller.gate.condition.wait(min(remaining, 0.05))

    def blocking_stop(self):
        """Hold strict retirement inside backend.stop until the test releases it."""
        started, release = threading.Event(), threading.Event()
        original = self.backend.stop

        def stop():
            started.set()
            release.wait(10)
            original()

        self.backend.stop = stop
        return started, release

    def benchmark_manager(self):
        from benchmark_service import BenchmarkManager

        datasets = FixtureDatasets()
        manager = BenchmarkManager(
            self.controller,
            root=self.runtime / "benchmarks",
            datasets=datasets,
        )
        # The same initialization lock the controller's lazy path uses.
        with self.controller.gate.condition:
            self.controller.benchmarks = manager
        return manager, datasets

    def test_legacy_retirement_queues_instead_of_refusing(self):
        """The default contract waits FIFO; the strict option is additive."""
        self.receipt()
        holding, release = threading.Event(), threading.Event()

        def hold():
            with self.controller.gate.enter():
                holding.set()
                release.wait(5)

        holder = threading.Thread(target=hold)
        holder.start()
        self.assertTrue(holding.wait(2))
        outcome = {}
        try:
            request = threading.Thread(
                target=lambda: outcome.update(
                    reply=self.request("POST", "/v1/retire", {})
                )
            )
            request.start()
            self.wait_until(lambda: len(self.controller.gate.waiters) == 1)
            self.assertEqual(self.backend.events, [])
            self.assertFalse(self.controller.retiring)
        finally:
            release.set()
            holder.join()
        request.join(5)
        self.assertFalse(request.is_alive())
        self.assertEqual(outcome["reply"], (200, {"retired": True, "loaded": False}))
        self.assertTrue(self.controller.retiring)

    def test_strict_retirement_refuses_busy_without_stopping_the_backend(self):
        receipt = self.receipt()
        with self.controller.gate.enter():
            code, reply = self.request(
                "POST", "/v1/retire", {"strict": True, "owner": self.owner(receipt)}
            )
            self.assertEqual(code, 503)
            self.assertIn("busy", reply["error"]["message"])
            self.assertEqual(self.backend.events, [])
            self.assertFalse(self.controller.retiring)

    def test_strict_retirement_refuses_when_a_request_is_already_queued(self):
        receipt = self.receipt()
        holding, release = threading.Event(), threading.Event()

        def hold():
            with self.controller.gate.enter():
                holding.set()
                release.wait(5)

        holder = threading.Thread(target=hold)
        holder.start()
        self.assertTrue(holding.wait(2))
        queued = threading.Thread(
            target=lambda: self.request("POST", "/v1/load", {"model": "b"})
        )
        queued.start()
        self.wait_until(lambda: len(self.controller.gate.waiters) == 1)
        code, _ = self.request(
            "POST", "/v1/retire", {"strict": True, "owner": self.owner(receipt)}
        )
        self.assertEqual(code, 503)
        self.assertEqual(self.backend.events, [])
        self.assertFalse(self.controller.retiring)
        release.set()
        holder.join()
        queued.join(5)

    def test_strict_retirement_refuses_inexact_or_missing_owner(self):
        receipt = self.receipt()
        correct = self.owner(receipt)
        for owner, expected in (
            ({**correct, "pid": correct["pid"] + 1}, 503),
            ({**correct, "startUtc": "2000-01-01T00:00:00.0000000Z"}, 503),
            ({"pid": correct["pid"]}, 400),
            ({**correct, "extra": True}, 400),
        ):
            with self.subTest(owner=owner):
                code, _ = self.request(
                    "POST", "/v1/retire", {"strict": True, "owner": owner}
                )
                self.assertEqual(code, expected)
                self.assertEqual(self.backend.events, [])
                self.assertFalse(self.controller.retiring)
        stale = self.receipt(startUtc="2000-01-01T00:00:00.0000000Z")
        code, _ = self.request(
            "POST", "/v1/retire", {"strict": True, "owner": self.owner(stale)}
        )
        self.assertEqual(code, 503)
        self.assertEqual(self.backend.events, [])
        self.assertFalse(self.controller.retiring)
        (self.runtime / "owner.json").unlink()
        code, _ = self.request("POST", "/v1/retire", {"strict": True, "owner": correct})
        self.assertEqual(code, 503)
        self.assertEqual(self.backend.events, [])
        self.assertFalse(self.controller.retiring)

    def test_strict_retirement_refuses_transition_and_benchmark_work(self):
        from types import SimpleNamespace

        receipt = self.receipt()
        payload = {"strict": True, "owner": self.owner(receipt)}
        self.controller.transition = "loading"
        self.assertEqual(self.request("POST", "/v1/retire", payload)[0], 503)
        self.controller.transition = None
        with self.controller.gate.condition:
            self.controller.benchmarks = SimpleNamespace(
                lock=threading.RLock(),
                worker=SimpleNamespace(is_alive=lambda: True),
                setup_worker=None,
                job=None,
            )
        self.assertEqual(self.request("POST", "/v1/retire", payload)[0], 503)
        self.assertEqual(self.backend.events, [])
        self.assertFalse(self.controller.retiring)

    def test_strict_retirement_drains_then_blocks_following_loads(self):
        receipt = self.receipt()
        with self.controller.gate.enter():
            self.controller.select("a")
        self.assertTrue(self.backend.loaded)
        owner = self.owner(receipt)
        code, reply = self.request(
            "POST", "/v1/retire", {"strict": True, "owner": owner}
        )
        self.assertEqual(code, 200)
        self.assertTrue(reply["retired"])
        self.assertFalse(reply["loaded"])
        self.assertTrue(reply["strict"])
        self.assertTrue(reply["retiring"])
        self.assertEqual(reply["owner"], owner)
        self.assertEqual(reply["gate"], "maintenance")
        self.assertFalse(self.backend.loaded)
        self.assertTrue(self.controller.retiring)
        self.assertEqual(self.request("POST", "/v1/load", {"model": "b"})[0], 503)
        self.assertEqual(
            self.request("POST", "/v1/retire", {"strict": True, "owner": owner})[0],
            503,
        )
        self.assertEqual(self.backend.selected, "a")

    def test_dataset_setup_cannot_start_during_strict_retirement(self):
        from benchmark_datasets import SOURCES
        from benchmark_service import BenchmarkManager

        receipt = self.receipt()
        self.assertIsNone(self.controller.benchmarks)
        datasets, waiting, managers = FixtureDatasets(), threading.Event(), []

        class Observed:
            def __init__(self, inner):
                self.inner = inner

            def __enter__(self):
                waiting.set()
                return self.inner.__enter__()

            def __exit__(self, *exc):
                return self.inner.__exit__(*exc)

        def build(controller):
            manager = BenchmarkManager(
                controller, root=self.runtime / "benchmarks", datasets=datasets
            )
            manager.lock = Observed(manager.lock)
            managers.append(manager)
            return manager

        started, release = self.blocking_stop()
        outcome, setup = {}, {}
        with patch("benchmark_service.BenchmarkManager", side_effect=build):
            retiring = threading.Thread(
                target=lambda: outcome.update(
                    reply=self.request(
                        "POST",
                        "/v1/retire",
                        {"strict": True, "owner": self.owner(receipt)},
                    )
                )
            )
            retiring.start()
            self.assertTrue(started.wait(5))
            self.assertEqual(len(managers), 1)
            self.assertIs(self.controller.benchmarks, managers[0])
            waiting.clear()
            attempt = threading.Thread(
                target=lambda: setup.update(
                    reply=self.request(
                        "POST",
                        "/v1/benchmarks/datasets",
                        {"dataset": next(iter(SOURCES))},
                    )
                )
            )
            attempt.start()
            self.assertTrue(waiting.wait(5))
            self.assertEqual(datasets.calls, [])
            self.assertIsNone(managers[0].setup_worker)
            release.set()
            retiring.join(10)
            attempt.join(10)
        self.assertFalse(retiring.is_alive())
        self.assertFalse(attempt.is_alive())
        self.assertEqual(outcome["reply"][0], 200)
        self.assertEqual(setup["reply"][0], 503)
        self.assertIn("retiring", setup["reply"][1]["error"]["message"])
        self.assertEqual(datasets.calls, [])
        self.assertIsNone(managers[0].setup_worker)
        self.assertTrue(self.controller.retiring)

    def test_request_queued_during_strict_retirement_is_refused(self):
        receipt = self.receipt()
        with self.controller.gate.enter():
            self.controller.select("a")
        started, release = self.blocking_stop()
        outcome, queued = {}, {}
        retiring = threading.Thread(
            target=lambda: outcome.update(
                reply=self.request(
                    "POST",
                    "/v1/retire",
                    {"strict": True, "owner": self.owner(receipt)},
                )
            )
        )
        retiring.start()
        self.assertTrue(started.wait(5))
        load = threading.Thread(
            target=lambda: queued.update(
                reply=self.request("POST", "/v1/load", {"model": "b"})
            )
        )
        load.start()
        self.wait_until(lambda: len(self.controller.gate.waiters) == 1)
        self.assertEqual(self.backend.selected, "a")
        self.assertNotIn(("start", "b"), self.backend.events)
        release.set()
        retiring.join(10)
        load.join(10)
        self.assertEqual(outcome["reply"][0], 200)
        self.assertEqual(queued["reply"][0], 503)
        self.assertEqual(self.backend.selected, "a")
        self.assertNotIn(("start", "b"), self.backend.events)

    def test_stop_failure_leaves_no_retirement_or_lock(self):
        receipt = self.receipt()
        manager, _ = self.benchmark_manager()
        with self.controller.gate.enter():
            self.controller.select("a")
        self.backend.fail_unload = True
        code, _ = self.request(
            "POST", "/v1/retire", {"strict": True, "owner": self.owner(receipt)}
        )
        self.assertEqual(code, 503)
        self.assertFalse(self.controller.retiring)
        self.assertFalse(self.controller.gate.busy)
        self.assertTrue(manager.lock.acquire(blocking=False))
        manager.lock.release()
        self.backend.fail_unload = False
        code, reply = self.request(
            "POST", "/v1/retire", {"strict": True, "owner": self.owner(receipt)}
        )
        self.assertEqual(code, 200)
        self.assertTrue(reply["retired"])
        self.assertTrue(self.controller.retiring)


def guarded_profile_fixture(
    model="fixture-model",
    temperature=0.7,
    capability=True,
    guard="conservative-v1",
    settings=("temperature",),
    top_p=0.95,
    top_k=40,
    repeat_penalty=1.1,
):
    declared = {
        "temperature": ("--temp", f"{temperature:g}"),
        "top-p": ("--top-p", f"{top_p:g}"),
        "top-k": ("--top-k", str(top_k)),
        "repeat-penalty": ("--repeat-penalty", f"{repeat_penalty:g}"),
    }
    args = [
        "-m",
        "C:/fixture/model.gguf",
        "--ctx-size",
        "131072",
        "--parallel",
        "1",
        "--device",
        "Vulkan0",
        "--cache-type-k",
        "q8_0",
        "--cache-type-v",
        "q8_0",
        "--flash-attn",
        "on",
        "--load-mode",
        "none",
        "--spec-type",
        "draft-mtp",
        "--no-host",
    ]
    for name in settings:
        flag, token = declared[name]
        args += [flag, token]
    profile = {
        "engine": "llamacpp",
        "exe": "C:/fixture/llama-server.exe",
        "exe_sha256": "a" * 64,
        "model_name": model,
        "qwen_guard": guard,
        "args": args,
    }
    if capability:
        profile["sampling_edit"] = {"version": 1, "settings": list(settings)}
    return profile


def fake_sampling_plan(config, model, port):
    args = list(config["args"])
    return {
        "argv": args + ["--host", "127.0.0.1", "--port", str(port), "--alias", model],
        "exe": config["exe"],
        "model": {"path": "fixture"},
        "profile_args_sha256": hashlib.sha256(json.dumps(args).encode()).hexdigest(),
    }


class ProfileEditTests(unittest.TestCase):
    """Synthetic owned catalog and profile; no model, GPU, service or admission."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="profile-edit-fixture-")
        self.root = Path(self.temporary.name)
        self.catalog_path = self.root / "models.json"
        self.profile_path = self.root / "fixture.json"
        self.catalog = {
            "host": "127.0.0.1",
            "port": 8082,
            "default_model": "fixture",
            "models": {},
            "benchmark_models": {},
        }
        self.write_profile(guarded_profile_fixture())
        self.write_catalog()
        self.editor = ProfileEditor(
            self.catalog_path, self.root / "profile-edits", anchor=self.root
        )

    def tearDown(self):
        self.temporary.cleanup()

    def write_profile(self, profile):
        self.profile_path.write_text(json.dumps(profile, indent=2) + "\n")
        return hashlib.sha256(self.profile_path.read_bytes()).hexdigest()

    def write_catalog(self):
        self.catalog["models"]["fixture"] = {
            "name": "Fixture model",
            "profile": str(self.profile_path),
            "profile_sha256": hashlib.sha256(
                self.profile_path.read_bytes()
            ).hexdigest(),
        }
        self.catalog_path.write_text(json.dumps(self.catalog, indent=2) + "\n")
        return hashlib.sha256(self.catalog_path.read_bytes()).hexdigest()

    def store_root(self, model="fixture"):
        namespace = hashlib.sha256(model.encode("utf-8")).hexdigest()
        return self.root / "profile-edits" / namespace

    MULTI_SETTINGS = ("temperature", "top-p", "top-k", "repeat-penalty")

    def use_multi_setting_profile(self, **changes):
        changes.setdefault("settings", self.MULTI_SETTINGS)
        self.write_profile(guarded_profile_fixture(**changes))
        self.write_catalog()

    def synthetic_validation(self):
        from contextlib import contextmanager
        from unittest.mock import patch

        import guarded_qwen_backend as guarded

        @contextmanager
        def accepted():
            with (
                patch.object(guarded, "runtime_plan", fake_sampling_plan),
                patch.object(guarded.guard, "verify_artifact", lambda plan: None),
            ):
                yield

        return accepted()

    def save(self, value=0.5, **changes):
        document = self.editor.document("fixture")
        payload = {
            "model": "fixture",
            "setting": "temperature",
            "value": value,
            "profile_sha256": document["profile_sha256"],
            "catalog_sha256": document["catalog_sha256"],
        }
        payload.update(changes)
        with self.synthetic_validation():
            return self.editor.save(
                payload["model"],
                payload["setting"],
                payload["value"],
                payload["profile_sha256"],
                payload["catalog_sha256"],
            )

    def revert(self, target, **changes):
        document = self.editor.document("fixture")
        payload = {
            "model": "fixture",
            "target": target,
            "profile_sha256": document["profile_sha256"],
            "catalog_sha256": document["catalog_sha256"],
        }
        payload.update(changes)
        with self.synthetic_validation():
            return self.editor.revert(
                payload["model"],
                payload["target"],
                payload["profile_sha256"],
                payload["catalog_sha256"],
            )

    def request(
        self, server, method, path, payload=None, authenticated=True, origin=None
    ):
        connection = http.client.HTTPConnection(*server.server_address, timeout=5)
        headers = {"Authorization": "Bearer fixture-key"} if authenticated else {}
        if origin:
            headers["Origin"] = origin
        try:
            connection.request(
                method,
                path,
                json.dumps(payload) if payload is not None else None,
                headers,
            )
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def serve(self, controller):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(controller))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def test_only_declared_typed_sampling_is_exposed(self):
        document = self.editor.document("fixture")
        self.assertTrue(document["editable"])
        self.assertEqual(
            document["capability"]["settings"],
            [
                {
                    "name": "temperature",
                    "flag": "--temp",
                    "minimum": 0.0,
                    "maximum": 2.0,
                    "kind": "number",
                }
            ],
        )
        self.assertEqual(document["values"], {"temperature": 0.7})
        self.assertEqual(document["history"], [])
        self.assertEqual(
            document["applies"], "Next load; a resident model is never hot-modified."
        )
        for setting in ("top_p", "temperature "):
            with self.subTest(setting=setting), self.assertRaises(ProfileEditDenied):
                self.save(setting=setting)
        with self.assertRaises(ValueError):
            self.save(value=3.0)
        self.assertFalse((self.root / "profile-edits" / "overlay.json").exists())
        self.assertFalse(self.store_root().exists())
        self.write_profile(guarded_profile_fixture(capability=False))
        self.write_catalog()
        document = self.editor.document("fixture")
        self.assertFalse(document["editable"])
        self.assertIn("does not declare", document["reason"])
        with self.assertRaises(ProfileEditDenied):
            self.save()
        with self.assertRaises(KeyError):
            self.editor.document("missing")

    def test_save_is_pinned_validated_and_revertible(self):
        original = self.profile_path.read_bytes()
        document = self.editor.document("fixture")
        with self.assertRaises(ProfileEditConflict):
            self.save(catalog_sha256="0" * 64)
        with self.assertRaises(ProfileEditConflict):
            self.save(profile_sha256="0" * 64)
        result = self.save(value=0.5)
        self.assertEqual(result["previous"], document["profile_sha256"])
        self.assertNotEqual(result["current"], result["previous"])
        self.assertEqual(
            result["history"], [document["profile_sha256"], result["current"]]
        )
        self.assertEqual(self.profile_path.read_bytes(), original)
        revision = self.store_root() / (result["current"] + ".profile")
        self.assertEqual(json.loads(revision.read_text())["args"][-1], "0.5")
        entry = self.editor.effective("fixture", self.catalog["models"]["fixture"])
        self.assertEqual(entry["profile"], str(revision))
        self.assertEqual(entry["profile_sha256"], result["current"])
        self.assertEqual(entry["profile_base_sha256"], document["profile_sha256"])
        second = ProfileEditor(
            self.catalog_path, self.root / "profile-edits", anchor=self.root
        )
        self.assertEqual(
            second.document("fixture")["profile_sha256"], result["current"]
        )
        backend = FakeBackend()
        controller = Controller(
            self.catalog, backend, "fixture-key", editor=self.editor
        )
        _, resolved = controller.resolve("fixture")
        self.assertEqual(resolved["profile_sha256"], result["current"])
        self.assertEqual(Path(resolved["profile"]).name, result["current"] + ".profile")
        self.assertEqual(backend.events, [])
        reverted = self.revert(document["profile_sha256"])
        self.assertEqual(reverted["current"], document["profile_sha256"])
        self.assertEqual(reverted["previous"], result["current"])
        self.assertEqual(reverted["history"], result["history"])
        with self.assertRaises(ProfileEditConflict):
            self.revert("f" * 64)

    def test_multi_setting_get_reports_kind_and_exact_integer_json(self):
        self.use_multi_setting_profile()
        backend = FakeBackend()
        controller = Controller(
            self.catalog, backend, "fixture-key", editor=self.editor
        )
        server = self.serve(controller)
        code, document = self.request(server, "GET", "/v1/profile-edits?model=fixture")
        self.assertEqual(code, 200)
        self.assertTrue(document["editable"])
        self.assertEqual(document["capability"]["version"], 1)
        self.assertEqual(
            {
                entry["name"]: entry["kind"]
                for entry in document["capability"]["settings"]
            },
            {
                "temperature": "number",
                "top-p": "number",
                "top-k": "integer",
                "repeat-penalty": "number",
            },
        )
        values = document["values"]
        # A canonical integer token is an exact JSON int, never 40.0.
        self.assertEqual(values["top-k"], 40)
        self.assertIs(type(values["top-k"]), int)
        # The legacy temperature parser still reports a float.
        self.assertEqual(values["temperature"], 0.7)
        self.assertIs(type(values["temperature"]), float)
        self.assertEqual(values["top-p"], 0.95)
        self.assertEqual(values["repeat-penalty"], 1.1)
        self.assertEqual(backend.events, [])

    def test_integer_document_values_are_exact_or_unrounded(self):
        for token, expected, kind in (
            ("40", 40, int),
            ("40.5", 40.5, float),
            ("40.0", 40.0, float),
            ("1e2", 100.0, float),
            ("040", 40.0, float),
        ):
            with self.subTest(token=token):
                self.write_profile(
                    guarded_profile_fixture(settings=("top-k",), top_k=token)
                )
                self.write_catalog()
                value = self.editor.document("fixture")["values"]["top-k"]
                self.assertEqual(value, expected)
                self.assertIs(type(value), kind)

    def test_multi_setting_integer_save_resolves_and_restores_other_args(self):
        self.use_multi_setting_profile()
        original = self.profile_path.read_bytes()
        original_args = json.loads(original)["args"]
        document = self.editor.document("fixture")
        receipt = self.save(setting="top-k", value=20)
        # The fixed eight-field receipt the native client parses.
        self.assertEqual(
            set(receipt),
            {
                "model",
                "editable",
                "current",
                "previous",
                "base_profile_sha256",
                "history",
                "setting",
                "applies",
            },
        )
        self.assertEqual(receipt["setting"], "top-k")
        self.assertEqual(receipt["previous"], document["profile_sha256"])
        self.assertEqual(receipt["base_profile_sha256"], document["profile_sha256"])
        self.assertEqual(receipt["history"][-1], receipt["current"])
        revision = self.store_root() / (receipt["current"] + ".profile")
        saved_args = json.loads(revision.read_text())["args"]
        expected = list(original_args)
        expected[expected.index("--top-k") + 1] = "20"
        self.assertEqual(saved_args, expected)

        refreshed = self.editor.document("fixture")
        self.assertEqual(refreshed["profile_sha256"], receipt["current"])
        self.assertEqual(refreshed["values"]["top-k"], 20)
        self.assertIs(type(refreshed["values"]["top-k"]), int)
        for name in ("temperature", "top-p", "repeat-penalty"):
            self.assertEqual(refreshed["values"][name], document["values"][name])

        backend = FakeBackend()
        controller = Controller(
            self.catalog, backend, "fixture-key", editor=self.editor
        )
        _, resolved = controller.resolve("fixture")
        self.assertEqual(resolved["profile_sha256"], receipt["current"])
        self.assertEqual(
            Path(resolved["profile"]).name, receipt["current"] + ".profile"
        )
        self.assertEqual(backend.events, [])

        restored = self.revert(document["profile_sha256"])
        self.assertEqual(restored["current"], document["profile_sha256"])
        self.assertIsNone(restored["setting"])
        entry = self.editor.effective("fixture", self.catalog["models"]["fixture"])
        self.assertEqual(Path(entry["profile"]).read_bytes(), original)
        self.assertEqual(
            json.loads(Path(entry["profile"]).read_text())["args"], original_args
        )

    def test_integer_saves_accept_exact_ints_only_and_stay_bounded(self):
        self.use_multi_setting_profile()
        document = self.editor.document("fixture")
        for value in (20.5, 20.0, True, "20", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.save(setting="top-k", value=value)
        self.assertEqual(
            self.editor.document("fixture")["profile_sha256"],
            document["profile_sha256"],
        )
        self.assertFalse((self.root / "profile-edits" / "overlay.json").exists())
        for value in (-1, 1025):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.save(setting="top-k", value=value)
        self.assertEqual(self.save(setting="top-k", value=1024)["setting"], "top-k")
        # The legacy number parser still accepts an int temperature.
        self.assertEqual(
            self.save(setting="temperature", value=1)["setting"], "temperature"
        )
        self.assertEqual(self.editor.document("fixture")["values"]["temperature"], 1.0)

    def test_pinned_and_undeclared_settings_are_refused(self):
        self.use_multi_setting_profile(settings=("temperature", "top-k"))
        with self.assertRaises(ProfileEditDenied):
            self.save(setting="top-p", value=0.5)
        with self.assertRaises(ProfileEditConflict):
            self.save(profile_sha256="0" * 64)
        self.write_profile(guarded_profile_fixture(capability=False))
        self.write_catalog()
        self.assertFalse(self.editor.document("fixture")["editable"])
        with self.assertRaises(ProfileEditDenied):
            self.save(setting="temperature", value=0.5)
        self.assertFalse((self.root / "profile-edits" / "overlay.json").exists())

    def test_http_top_k_save_requires_an_exact_json_integer(self):
        self.use_multi_setting_profile()
        backend = FakeBackend()
        controller = Controller(
            self.catalog, backend, "fixture-key", editor=self.editor
        )
        server = self.serve(controller)
        document = self.editor.document("fixture")
        payload = {
            "model": "fixture",
            "setting": "top-k",
            "value": 20,
            "profile_sha256": document["profile_sha256"],
            "catalog_sha256": document["catalog_sha256"],
        }
        with self.synthetic_validation():
            for value in (20.5, 20.0, True):
                with self.subTest(value=value):
                    code, reply = self.request(
                        server,
                        "POST",
                        "/v1/profile-edits/save",
                        {**payload, "value": value},
                    )
                    self.assertEqual(code, 400)
                    self.assertIn("exact JSON integer", reply["error"]["message"])
            code, reply = self.request(
                server, "POST", "/v1/profile-edits/save", payload
            )
        self.assertEqual(code, 200)
        self.assertEqual(reply["setting"], "top-k")
        self.assertIn(reply["current"], reply["history"])

    def test_external_catalog_change_is_never_overwritten(self):
        document = self.editor.document("fixture")
        external = json.loads(self.catalog_path.read_text())
        external["idle_timeout_seconds"] = 7
        self.catalog_path.write_text(json.dumps(external, indent=2) + "\n")
        changed = self.catalog_path.read_bytes()
        with self.assertRaises(ProfileEditConflict):
            self.save(catalog_sha256=document["catalog_sha256"])
        self.assertEqual(self.catalog_path.read_bytes(), changed)
        self.assertFalse((self.root / "profile-edits" / "overlay.json").exists())
        self.assertFalse(self.store_root().exists())

    def test_resident_model_is_refused_and_never_hot_modified(self):
        backend = FakeBackend()
        controller = Controller(
            self.catalog, backend, "fixture-key", editor=self.editor
        )
        with controller.gate.enter():
            controller.select("fixture")
        events = list(backend.events)
        server = self.serve(controller)
        document = self.editor.document("fixture")
        payload = {
            "model": "fixture",
            "setting": "temperature",
            "value": 0.5,
            "profile_sha256": document["profile_sha256"],
            "catalog_sha256": document["catalog_sha256"],
        }
        with self.synthetic_validation():
            code, reply = self.request(
                server, "POST", "/v1/profile-edits/save", payload
            )
        self.assertEqual(code, 503)
        self.assertIn("resident process is never modified", reply["error"]["message"])
        self.assertEqual(backend.events, events)
        self.assertTrue(backend.loaded)
        self.assertFalse((self.root / "profile-edits" / "overlay.json").exists())
        backend.stop()
        with self.synthetic_validation():
            code, reply = self.request(
                server, "POST", "/v1/profile-edits/save", payload
            )
        self.assertEqual(code, 200)
        self.assertNotEqual(reply["current"], document["profile_sha256"])

    def test_routes_require_auth_and_deny_unmanaged_models(self):
        backend = FakeBackend()
        controller = Controller(
            self.catalog, backend, "fixture-key", editor=self.editor
        )
        server = self.serve(controller)
        self.catalog["benchmark_models"]["bench"] = {
            "name": "Private benchmark",
            "profile": str(self.profile_path),
            "profile_sha256": hashlib.sha256(
                self.profile_path.read_bytes()
            ).hexdigest(),
        }
        self.write_catalog()
        self.assertEqual(
            self.request(
                server,
                "GET",
                "/v1/profile-edits?model=fixture",
                authenticated=False,
            )[0],
            401,
        )
        code, document = self.request(server, "GET", "/v1/profile-edits?model=fixture")
        self.assertEqual(code, 200)
        self.assertTrue(document["editable"])
        payload = {
            "model": "fixture",
            "setting": "temperature",
            "value": 0.5,
            "profile_sha256": document["profile_sha256"],
            "catalog_sha256": document["catalog_sha256"],
        }
        self.assertEqual(
            self.request(
                server,
                "POST",
                "/v1/profile-edits/save",
                payload,
                authenticated=False,
            )[0],
            401,
        )
        self.assertEqual(
            self.request(
                server,
                "POST",
                "/v1/profile-edits/save",
                payload,
                origin="https://other.example",
            )[0],
            403,
        )
        for model in ("bench", "missing"):
            with self.subTest(model=model):
                self.assertEqual(
                    self.request(
                        server,
                        "GET",
                        "/v1/profile-edits?model=" + model,
                    )[0],
                    404,
                )
                self.assertEqual(
                    self.request(
                        server,
                        "POST",
                        "/v1/profile-edits/save",
                        {**payload, "model": model},
                    )[0],
                    404,
                )
        self.assertEqual(backend.events, [])

    def test_same_model_next_load_prepares_exact_resolved_revision(self):
        backend = FakeBackend()
        controller = Controller(
            self.catalog, backend, "fixture-key", editor=self.editor
        )
        with controller.gate.enter():
            controller.select("fixture", load=False)
        baseline = self.editor.document("fixture")["profile_sha256"]
        self.assertEqual(backend.prepared_entry["profile_sha256"], baseline)
        saved = self.save(value=0.5)
        with controller.gate.enter():
            controller.select("fixture")
        # The stale prepared config is never used: the resolved revision is prepared.
        self.assertEqual(backend.prepared_entry["profile_sha256"], saved["current"])
        self.assertTrue(backend.loaded)
        stable = list(backend.events)
        with controller.gate.enter():
            controller.select("fixture", load=False)
        self.assertEqual(backend.events, stable)  # No unnecessary re-preparation.
        backend.unload()
        self.assertFalse(backend.loaded)
        self.assertEqual(self.revert(baseline)["current"], baseline)
        with controller.gate.enter():
            controller.select("fixture")
        self.assertEqual(backend.prepared_entry["profile_sha256"], baseline)

    def test_unretained_older_history_fails_closed_with_valid_current(self):
        saved = self.save(value=0.5)
        overlay_path = self.root / "profile-edits" / "overlay.json"
        overlay = json.loads(overlay_path.read_text())
        record = overlay["models"]["fixture"]
        self.assertIn(saved["current"], record["history"])
        foreign = "f" * 64
        record["history"] = [record["history"][0], foreign, record["current"]]
        overlay_path.write_text(json.dumps(overlay, indent=2))
        entry = self.catalog["models"]["fixture"]
        # Current revision is valid and retained; the older foreign digest is not.
        with self.assertRaises(ProfileEditConflict):
            self.editor.document("fixture")
        with self.assertRaises(ProfileEditConflict):
            self.editor.effective("fixture", entry)
        backend = FakeBackend()
        controller = Controller(
            self.catalog, backend, "fixture-key", editor=self.editor
        )
        with self.assertRaises(Busy):
            controller.resolve("fixture")
        self.assertEqual(backend.events, [])

    def test_foreign_history_and_redirected_store_fail_closed(self):
        from unittest.mock import patch

        document = self.editor.document("fixture")
        base = document["profile_sha256"]
        foreign = "f" * 64
        overlay = self.root / "profile-edits" / "overlay.json"
        overlay.parent.mkdir(parents=True)
        overlay.write_text(
            json.dumps(
                {
                    "version": 1,
                    "models": {
                        "fixture": {
                            "base_profile_sha256": base,
                            "current": foreign,
                            "history": [base, foreign],
                        }
                    },
                }
            )
        )
        entry = self.catalog["models"]["fixture"]
        with self.assertRaises(ProfileEditConflict):
            self.editor.effective("fixture", entry)
        with self.assertRaises(ProfileEditConflict):
            self.editor.document("fixture")
        overlay.write_text(
            json.dumps(
                {
                    "version": 1,
                    "models": {
                        "fixture": {
                            "base_profile_sha256": "e" * 64,
                            "current": base,
                            "history": [base],
                        }
                    },
                }
            )
        )
        with self.assertRaises(ProfileEditConflict):
            self.editor.effective("fixture", entry)
        with self.assertRaises(ProfileEditConflict):
            ProfileEditor(
                self.catalog_path,
                self.root / "outside",
                anchor=self.root / "inside",
            )
        with (
            patch("editable_model_profiles._reparse", return_value=True),
            self.assertRaises(ProfileEditConflict),
        ):
            ProfileEditor(
                self.catalog_path,
                self.root / "profile-edits",
                anchor=self.root,
            )

    def test_corrupt_baseline_after_save_refuses_resolution(self):
        document = self.editor.document("fixture")
        with self.synthetic_validation():
            self.editor.save(
                "fixture",
                "temperature",
                0.5,
                document["profile_sha256"],
                document["catalog_sha256"],
            )
        self.profile_path.write_text(
            json.dumps(guarded_profile_fixture(temperature=0.9))
        )
        with self.assertRaises(ProfileEditConflict):
            self.editor.effective("fixture", self.catalog["models"]["fixture"])
        with self.assertRaises(ProfileEditConflict):
            self.editor.document("fixture")
        backend = FakeBackend()
        controller = Controller(
            self.catalog, backend, "fixture-key", editor=self.editor
        )
        with self.assertRaises(Busy):
            controller.resolve("fixture")
        self.assertEqual(backend.events, [])

    def test_cross_process_lock_is_bounded_and_never_stolen(self):
        import subprocess

        runtime = str(Path(__file__).resolve().parents[1] / "runtime")
        code = (
            "import sys\n"
            f"sys.path.insert(0, {runtime!r})\n"
            "from editable_model_profiles import ProfileEditor, ProfileEditConflict\n"
            f"editor = ProfileEditor({str(self.catalog_path)!r}, "
            f"{str(self.root / 'profile-edits')!r}, anchor={str(self.root)!r})\n"
            "try:\n"
            "    with editor._process_lock(0.5):\n"
            "        print('acquired')\n"
            "except ProfileEditConflict:\n"
            "    print('blocked')\n"
        )
        with self.editor._process_lock(1):
            result = subprocess.run(
                [sys.executable, "-B", "-c", code],
                capture_output=True,
                text=True,
                timeout=60,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "blocked")
        with self.editor._process_lock(1):
            pass
        self.assertTrue((self.root / "profile-edits" / "overlay.lock").exists())

    def test_independent_instances_keep_history_and_reads_are_stable(self):
        second = ProfileEditor(
            self.catalog_path, self.root / "profile-edits", anchor=self.root
        )
        document = self.editor.document("fixture")
        with self.synthetic_validation():
            winner = self.editor.save(
                "fixture",
                "temperature",
                0.5,
                document["profile_sha256"],
                document["catalog_sha256"],
            )
        with self.synthetic_validation(), self.assertRaises(ProfileEditConflict):
            second.save(
                "fixture",
                "temperature",
                0.6,
                document["profile_sha256"],
                document["catalog_sha256"],
            )
        document = second.document("fixture")
        self.assertEqual(document["profile_sha256"], winner["current"])
        with self.synthetic_validation():
            later = second.save(
                "fixture",
                "temperature",
                0.6,
                document["profile_sha256"],
                document["catalog_sha256"],
            )
        self.assertEqual(
            later["history"],
            [document["base_profile_sha256"], winner["current"], later["current"]],
        )
        overlay = self.root / "profile-edits" / "overlay.json"
        before = (overlay.read_bytes(), overlay.stat().st_mtime_ns)
        for _ in range(3):
            second.document("fixture")
            second.effective("fixture", self.catalog["models"]["fixture"])
        self.assertEqual((overlay.read_bytes(), overlay.stat().st_mtime_ns), before)

    def test_foreign_model_revision_is_rejected_even_when_file_exists(self):
        other_profile = self.root / "other.json"
        other_profile.write_text(
            json.dumps(
                guarded_profile_fixture(model="other-model", temperature=0.4),
                indent=2,
            )
            + "\n"
        )
        self.catalog["models"]["other"] = {
            "name": "Other model",
            "profile": str(other_profile),
            "profile_sha256": hashlib.sha256(other_profile.read_bytes()).hexdigest(),
        }
        self.write_catalog()
        document = self.editor.document("fixture")
        with self.synthetic_validation():
            saved = self.editor.save(
                "fixture",
                "temperature",
                0.5,
                document["profile_sha256"],
                document["catalog_sha256"],
            )
        foreign = self.store_root() / (saved["current"] + ".profile")
        self.assertTrue(foreign.is_file())
        overlay_path = self.root / "profile-edits" / "overlay.json"
        overlay = json.loads(overlay_path.read_text())
        other_base = self.catalog["models"]["other"]["profile_sha256"]
        overlay["models"]["other"] = {
            "base_profile_sha256": other_base,
            "current": saved["current"],
            "history": [other_base, saved["current"]],
        }
        overlay_path.write_text(json.dumps(overlay, indent=2))
        entry = self.catalog["models"]["other"]
        with self.assertRaises(ProfileEditConflict):
            self.editor.effective("other", entry)
        other_store = self.store_root("other")
        other_store.mkdir(parents=True, exist_ok=True)
        (other_store / (saved["current"] + ".profile")).write_bytes(
            foreign.read_bytes()
        )
        with self.assertRaises(ProfileEditConflict):
            self.editor.effective("other", entry)
        with self.synthetic_validation(), self.assertRaises(ProfileEditConflict):
            self.editor.revert(
                "other",
                saved["current"],
                saved["current"],
                hashlib.sha256(self.catalog_path.read_bytes()).hexdigest(),
            )

    def test_anchor_reparse_is_refused(self):
        import os
        from unittest.mock import patch

        with (
            patch(
                "editable_model_profiles._reparse",
                side_effect=lambda path: Path(path) == self.root,
            ),
            self.assertRaises(ProfileEditConflict),
        ):
            ProfileEditor(
                self.catalog_path,
                self.root / "profile-edits",
                anchor=self.root,
            )
        link = self.root / "anchor-link"
        try:
            os.symlink(self.root, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            return
        try:
            with self.assertRaises(ProfileEditConflict):
                ProfileEditor(self.catalog_path, link / "profile-edits", anchor=link)
        finally:
            link.unlink()


if __name__ == "__main__":
    unittest.main()
