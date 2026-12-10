"""llama.cpp backend under the same Windows ownership and controller admission."""

import json
import os
from pathlib import Path
import subprocess
import time

from model_controller import Backend, Busy, ROOT, RUNTIME, file_hash
from generation_meter import GenerationMeter
from lmstudio_backend import LMStudioBackend


LOAD_FALLBACK_KEY = "interactive_load_fallback"


class LoadRejected(Busy):
    """A guarded admission rejection requires a change, not automatic replay."""

    status = 422


class Idle:
    def poll(self):
        return None


def scoped_thinking(model, payload):
    """Selected27B thinking caps; all other models pass through unchanged."""
    bonsai = model == "ternary-bonsai-2-27b-q2-llamacpp"
    if not bonsai and not model.startswith("qwopus3.8-27b-coder-flash-"):
        return payload
    kwargs = payload.get("chat_template_kwargs") or {}
    if not isinstance(kwargs, dict):
        raise ValueError("Hey_Dummy! 27B template kwargs must be an object")
    effort = kwargs.get("reasoning_effort", payload.get("reasoning_effort", "medium"))
    effort = effort if effort in ("low", "medium") else "medium"
    if bonsai:
        effort = "medium"  # Publisher says low behaves close to xhigh.
    return {
        **payload,
        "reasoning_effort": effort,
        "chat_template_kwargs": {
            **kwargs,
            "enable_thinking": True,
            "reasoning_effort": effort,
        },
    }


class RoutingBackend(Backend):
    llama = False
    active = 0
    last = 0

    def __init__(
        self,
        key,
        owner,
        port=19082,
        *,
        cybertiel_benchmark_seconds=None,
        cybertiel_benchmark_no_op_offload=False,
        cybertiel_benchmark_cpu_gate_up23=False,
        cybertiel_benchmark_cpu24_v2_vision_min1024=False,
        cybertiel_benchmark_cpu24_min1024_rebar=False,
    ):
        super().__init__(key, owner, port)
        if type(cybertiel_benchmark_no_op_offload) is not bool or (
            cybertiel_benchmark_no_op_offload and cybertiel_benchmark_seconds is None
        ):
            raise ValueError(
                "No-op-offload requires explicit bounded CyberTiel benchmark mode"
            )
        if type(cybertiel_benchmark_cpu_gate_up23) is not bool or (
            cybertiel_benchmark_cpu_gate_up23
            and (
                cybertiel_benchmark_seconds is None
                or not cybertiel_benchmark_no_op_offload
            )
        ):
            raise ValueError(
                "CPUgate/up23 requires bounded no-op-offload benchmark mode"
            )
        if type(cybertiel_benchmark_cpu24_v2_vision_min1024) is not bool or (
            cybertiel_benchmark_cpu24_v2_vision_min1024
            and (
                cybertiel_benchmark_seconds is None
                or cybertiel_benchmark_no_op_offload
                or cybertiel_benchmark_cpu_gate_up23
            )
        ):
            raise ValueError(
                "CPU24/min1024 requires its own bounded CyberTiel benchmark mode"
            )
        if type(cybertiel_benchmark_cpu24_min1024_rebar) is not bool or (
            cybertiel_benchmark_cpu24_min1024_rebar
            and (
                cybertiel_benchmark_seconds is None
                or cybertiel_benchmark_no_op_offload
                or cybertiel_benchmark_cpu_gate_up23
                or cybertiel_benchmark_cpu24_v2_vision_min1024
            )
        ):
            raise ValueError(
                "CPU24/min1024/ReBAR requires its own bounded CyberTiel benchmark mode"
            )
        if cybertiel_benchmark_seconds is not None:
            from guarded_qwen_backend import benchmark_guard_options

            benchmark_guard_options(cybertiel_benchmark_seconds)
        self.cybertiel_benchmark_seconds = cybertiel_benchmark_seconds
        self.cybertiel_benchmark_no_op_offload = cybertiel_benchmark_no_op_offload
        self.cybertiel_benchmark_cpu_gate_up23 = cybertiel_benchmark_cpu_gate_up23
        self.cybertiel_benchmark_cpu24_v2_vision_min1024 = (
            cybertiel_benchmark_cpu24_v2_vision_min1024
        )
        self.cybertiel_benchmark_cpu24_min1024_rebar = (
            cybertiel_benchmark_cpu24_min1024_rebar
        )

    def start(self, model, entry):
        comparison = entry.get("host_ram_comparison")
        if "host_ram_comparison" in entry:
            from guarded_qwen_backend import benchmark_guard_options

            if (
                self.cybertiel_benchmark_seconds is not None
                or LOAD_FALLBACK_KEY in entry
                or not isinstance(comparison, dict)
                or set(comparison) != {"seconds", "guard_revision"}
                or not isinstance(comparison["guard_revision"], str)
                or len(comparison["guard_revision"]) != 64
                or any(
                    c not in "0123456789abcdef" for c in comparison["guard_revision"]
                )
            ):
                raise LoadRejected("Invalid private Host-RAM comparison registration")
            benchmark_guard_options(comparison["seconds"])
        cfg = json.loads(Path(entry["profile"]).read_text("utf-8-sig"))
        from backend_updates import runtime_config

        cfg = runtime_config(cfg)
        if comparison is not None and (
            cfg.get("engine") != "llamacpp"
            or cfg.get("qwen_guard") != "cybertiel-conservative-v1"
            or "native_allocation" not in cfg
        ):
            raise LoadRejected(
                "Host-RAM comparison requires a native CyberTiel profile"
            )
        if self.cybertiel_benchmark_seconds is not None:
            from cybertiel_model import NATIVE

            if (
                model != NATIVE
                or cfg.get("engine") != "llamacpp"
                or cfg.get("qwen_guard") != "cybertiel-conservative-v1"
            ):
                raise LoadRejected(
                    "Benchmark controller is restricted to the guarded CyberTiel profile"
                )
        self.lmstudio = (
            LMStudioBackend(cfg, self.owner)
            if cfg.get("engine") == "lmstudio"
            else None
        )
        self.llama = cfg.get("engine") in ("llamacpp", "lmstudio")
        self.meter = GenerationMeter()
        if not self.llama:
            return super().start(model, entry)
        if (self.process and self.process.poll() is None) or self._engine_processes():
            raise Busy("Previous engine has not retired")
        if file_hash(entry["profile"]) != entry["profile_sha256"]:
            raise RuntimeError("Profile changed")
        if not self.lmstudio and file_hash(cfg["exe"]) != cfg["exe_sha256"]:
            raise RuntimeError("llama.cpp binary changed")
        self.config, self.selected, self.process = cfg, model, Idle()
        self.host_ram_comparison = dict(comparison) if comparison is not None else None
        self.qwen_session = None
        self.load_guard = None
        self.load_fallback_entry = (
            entry
            if self.cybertiel_benchmark_seconds is None and LOAD_FALLBACK_KEY in entry
            else None
        )
        self.active = 0
        self.last = 0

    def status(self):
        if not self.llama:
            return super().status()
        if getattr(self, "lmstudio", None):
            return self.lmstudio.status()
        if getattr(self, "qwen_session", None):
            self.load_guard = self.qwen_session.snapshot()
        return {
            "loaded": self.process is not None
            and not isinstance(self.process, Idle)
            and self.process.poll() is None,
            "activity": {
                "in_flight": self.active,
                "requests": 0,
                "last_request_at": self.last,
            },
        }

    def guard_snapshot(self):
        session = getattr(self, "qwen_session", None)
        return (
            session.snapshot()
            if session is not None
            else getattr(self, "load_guard", None)
        )

    def api(self, method, path, body=None, timeout=10):
        if not self.llama:
            return super().api(method, path, body, timeout)
        if path == "/health":
            return {
                "service": "strata",
                "model": self.selected,
                "max_context": 131072,
                **self.status(),
            }
        if path == "/metrics":
            live = self.meter.snapshot(self.active)
            if not self.active and not self.status()["loaded"]:
                live["state"] = "unloaded"
            return {
                "engine": {
                    "backend": "lmstudio"
                    if getattr(self, "lmstudio", None)
                    else "llamacpp",
                    "model": self.selected,
                },
                "hardware": {},
                "hardware_static": {},
                "history": {},
                "requests": [],
                "totals": {},
                "live": live,
            }
        return super().api(method, path, body, timeout)

    def request(
        self, method, path, body=None, headers=None, timeout=10, observe_connection=None
    ):
        generation = (
            self.llama
            and method == "POST"
            and path.split("?")[0]
            in (
                "/v1/chat/completions",
                "/v1/responses",
                "/v1/messages",
                "/v1/completions",
            )
        )
        if generation:
            session = getattr(self, "qwen_session", None)
            if session is not None:
                session.wait_for_capacity()
            payload = json.loads(body)
            payload = scoped_thinking(self.selected, payload)
            if getattr(self, "lmstudio", None):
                payload["model"] = self.lmstudio.instance
                # Counts are engine token metadata, not chunk/character estimates.
                payload["timings_per_token"] = True
                payload["stream_options"] = {
                    **payload.get("stream_options", {}),
                    "include_usage": True,
                    "continuous_usage_stats": True,
                }
            else:
                payload["timings_per_token"] = True
            body = json.dumps(payload).encode()
            headers = {
                k: v
                for k, v in (headers or {}).items()
                if k.lower() != "content-length"
            }
            self.meter.reset()
        requester = (
            self.lmstudio.request
            if getattr(self, "lmstudio", None)
            else super().request
        )
        connection, response = (
            requester(
                method,
                path,
                body,
                headers,
                timeout,
                observe_connection=observe_connection,
            )
            if observe_connection is not None and not getattr(self, "lmstudio", None)
            else requester(method, path, body, headers, timeout)
        )
        if generation:
            self.active += 1
            if getattr(self, "lmstudio", None):
                self.lmstudio.active += 1
            read1 = response.read1

            def observe(size=-1):
                chunk = read1(size)
                self.meter.observe(chunk)
                return chunk

            response.read1 = observe
            close = response.close
            closed = False

            def release():
                nonlocal closed
                try:
                    close()
                finally:
                    if not closed:
                        closed = True
                        self.active -= 1
                        if getattr(self, "lmstudio", None):
                            self.lmstudio.active -= 1
                            self.lmstudio.last = time.time()
                        self.last = time.time()

            response.close = release
        return connection, response

    def load(self):
        if (
            self.llama
            and not getattr(self, "lmstudio", None)
            and self.config.get("qwen_guard")
        ):
            if self.status()["loaded"]:
                return
            from guarded_qwen_backend import GuardedQwen
            from interactive_guard_settings import load

            if self.qwen_session:
                self.qwen_session.close()
            try:
                settings = (
                    load()
                    if self.cybertiel_benchmark_seconds is None
                    and self.config.get("qwen_guard") != "agentic9b-q8-screen-v1"
                    else None
                )
            except ValueError as error:
                raise LoadRejected(str(error)) from error
            config = self.config
            comparison = getattr(self, "host_ram_comparison", None)
            if comparison is not None and (
                settings is None or settings["revision"] != comparison["guard_revision"]
            ):
                raise LoadRejected(
                    "Saved guard revision changed before comparison load"
                )
            fallback_options = {}
            fallback_entry = getattr(self, "load_fallback_entry", None)
            if fallback_entry is not None:
                from interactive_load_fallback import select_load_config

                try:
                    config, cutoffs = select_load_config(
                        fallback_entry, self.selected, self.port
                    )
                    fallback_options["recipe_startup_cutoffs"] = cutoffs
                except (
                    OSError,
                    ValueError,
                    RuntimeError,
                    KeyError,
                    TypeError,
                    AttributeError,
                ) as error:
                    raise LoadRejected(
                        "Interactive load fallback refused: " + str(error)
                    ) from error
            self.qwen_session = GuardedQwen(
                config,
                self.selected,
                self.port,
                self.owner,
                self.key,
                benchmark_seconds=(
                    comparison["seconds"]
                    if comparison is not None
                    else self.cybertiel_benchmark_seconds
                ),
                benchmark_no_op_offload=self.cybertiel_benchmark_no_op_offload,
                benchmark_cpu_gate_up23=self.cybertiel_benchmark_cpu_gate_up23,
                benchmark_cpu24_v2_vision_min1024=self.cybertiel_benchmark_cpu24_v2_vision_min1024,
                benchmark_cpu24_min1024_rebar=self.cybertiel_benchmark_cpu24_min1024_rebar,
                interactive_settings=settings,
                host_ram_comparison=comparison is not None,
                **fallback_options,
            )
            try:
                self.qwen_session.start()
                self.process = self.qwen_session.process
            except RuntimeError as error:
                raise LoadRejected(
                    "Inference controller: llama.cpp load rejected: "
                    + self.qwen_session.rejection_message()
                ) from error
            finally:
                self.load_guard = self.qwen_session.snapshot()
            return
        if not getattr(self, "lmstudio", None):
            # Other clients may load a model directly in LM Studio. Never start
            # a competing managed GPU engine while that model is resident.
            studio = LMStudioBackend({"model_key": "__admission_only__"})
            try:
                if studio.instances():
                    raise Busy(
                        "An LM Studio model is resident; unload it in LM Studio before loading another engine"
                    )
            except ConnectionRefusedError:
                # The app can keep models resident with its REST server off.
                # Its supported local CLI can still report those instances.
                result = subprocess.run(
                    [str(Path.home() / ".lmstudio/bin/lms.exe"), "ps", "--json"],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                if result.returncode or json.loads(result.stdout):
                    raise Busy(
                        "LM Studio residency is present or unknown; no competing engine started"
                    )
        if not self.llama:
            return super().load()
        if getattr(self, "lmstudio", None):
            try:
                self.lmstudio.load()
                self.meter = self.lmstudio.meter
                return
            except RuntimeError as error:
                raise Busy(str(error)) from error
        if self.status()["loaded"]:
            return
        if self._engine_processes():
            raise Busy("An engine remains; preserved")
        cfg = self.config
        environment = os.environ.copy()
        environment.update(LLAMA_API_KEY=self.key)
        self.logs = [
            (RUNTIME / "llama9b.stdout.log").open("ab"),
            (RUNTIME / "llama9b.stderr.log").open("ab"),
        ]
        self.process = subprocess.Popen(
            [
                cfg["exe"],
                *cfg["args"],
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
                "--alias",
                self.selected,
            ],
            cwd=ROOT,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=self.logs[0],
            stderr=self.logs[1],
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.owner.attach(self.process)
        deadline = time.monotonic() + 600
        while time.monotonic() < deadline and self.process.poll() is None:
            try:
                if super().api("GET", "/health", timeout=2).get("status") == "ok":
                    return
            except (OSError, ValueError, Busy):
                pass
            time.sleep(0.25)
        self.unload()
        raise RuntimeError("llama.cpp readiness failed; inspect owned log")

    def unload(self):
        if not self.llama:
            return super().unload()
        if getattr(self, "lmstudio", None):
            try:
                return self.lmstudio.unload()
            except RuntimeError as error:
                raise Busy(str(error)) from error
        if self.active:
            raise Busy("llama.cpp request is active")
        if getattr(self, "qwen_session", None):
            try:
                self.qwen_session.close()
            except RuntimeError as error:
                raise Busy(
                    "Hey_Dummy! guarded llama.cpp retirement: " + str(error)
                ) from error
            self.load_guard = self.qwen_session.snapshot()
            self.qwen_session = None
            self.process = Idle()
            return
        if self.process is not None and not isinstance(self.process, Idle):
            if self.process.poll() is None:
                self.process.terminate()
                self.process.wait(timeout=30)
            if self.process.poll() is None:
                raise Busy("llama.cpp retirement unconfirmed")
        self.process = Idle()
        for log in self.logs:
            log.close()
        self.logs = []

    def stop(self):
        if not self.llama:
            return super().stop()
        self.unload()
        self.process = None
