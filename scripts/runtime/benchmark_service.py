"""User-started local benchmark jobs under the controller's existing exclusive gate."""

import copy
import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import socket
import statistics
import subprocess
import threading
import time
import uuid

from benchmark_datasets import DatasetStore, SOURCES, atomic_json, read_json, sha
from benchmark_registry import SUITES, adapter_for, incompatible_reason
from benchmark_history import historical_results
from model_controller import Busy

ROOT = Path(r"D:\Codex\strata\benchmarks")
PROTOCOL = {
    "version": 2,
    "seed": 42,
    "temperature": 0,
    "top_p": 1,
    "top_k": 1,
    "min_p": 0,
    "repeat_penalty": 1,
    "presence_penalty": 0,
    "frequency_penalty": 0,
    "max_tokens": 8192,
    "thinking": True,
    "request_timeout_seconds": 180,
    "job_timeout_seconds": 3600,
    "repetitions_are_unpaired": True,
}


class RequestFailure(RuntimeError):
    def __init__(self, message, partial):
        super().__init__(message)
        self.partial = partial


def number(value):
    return (
        float(value)
        if type(value) in (float, int) and math.isfinite(value) and value >= 0
        else None
    )


def score(suite, text, target):
    evaluate = SUITES[suite].evaluate
    return evaluate(text, target) if evaluate else None


def prompt(suite, task):
    return SUITES[suite].make_prompt(task)


def native_totals(cases):
    steps = seconds = prompt_n = prompt_ms = cache = 0.0
    seen_steps = seen_prompt = seen_cache = False
    for row in cases:
        n = number(row.get("predicted_n"))
        ms = number(row.get("predicted_ms"))
        if n is not None and ms is not None and ms > 0:
            steps += max(n - 1, 0.0)
            seconds += ms / 1000.0
            seen_steps = True
        pn = number(row.get("prompt_n"))
        pms = number(row.get("prompt_ms"))
        if pn is not None and pms is not None and pms > 0:
            prompt_n += pn
            prompt_ms += pms / 1000.0
            seen_prompt = True
        cn = number(row.get("cache_n"))
        if cn is not None:
            cache += cn
            seen_cache = True
    return {
        "native_decode_steps": steps if seen_steps else None,
        "native_decode_seconds": seconds if seen_steps else None,
        "native_decode_tps": steps / seconds if seen_steps and seconds > 0 else None,
        "native_prefill_tps": prompt_n / prompt_ms
        if seen_prompt and prompt_ms > 0
        else None,
        "cache_reused_tokens": cache if seen_cache else None,
        "cold_cases": sum(1 for row in cases if number(row.get("cache_n")) == 0),
        "warm_cases": sum(1 for row in cases if (number(row.get("cache_n")) or 0) > 0),
    }


def aggregate(cases, expected, suite):
    finished = len(cases) == expected and all(
        row.get("finish") == "stop" for row in cases
    )
    scored = SUITES[suite].evaluate is not None
    correct = (
        finished and all(row.get("correct") is True for row in cases)
        if scored
        else None
    )
    timed = finished and all(
        not row.get("counter_mismatch")
        and row.get("request_id")
        and number(row.get("output_tokens")) is not None
        and number(row.get("decode_seconds")) not in (None, 0)
        for row in cases
    )
    raw = (
        sum(row["output_tokens"] for row in cases)
        / sum(row["decode_seconds"] for row in cases)
        if timed
        else None
    )
    values = lambda key: [row[key] for row in cases if number(row.get(key)) is not None]
    return {
        "completed": len(cases),
        "scheduled": expected,
        "natural_completions": sum(row.get("finish") == "stop" for row in cases),
        "correct": correct,
        "accuracy": sum(row.get("correct") is True for row in cases) / expected
        if scored and finished
        else None,
        "raw_tps": raw,
        "eligible_correct_tps": raw if correct else None,
        "prefill_tps": statistics.mean(values("prefill_tps"))
        if values("prefill_tps")
        else None,
        "ttft_seconds": statistics.median(values("ttft_seconds"))
        if values("ttft_seconds")
        else None,
        "wall_seconds": sum(values("wall_seconds")),
        "output_tokens": sum(values("output_tokens")),
        "metrics_version": 2,
        **native_totals(cases),
        "status": "completed" if finished else "incomplete",
        "qualification": "unpaired screen; no automatic promotion",
    }


class HostMonitor:
    def __init__(self):
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.error = None
        self.last = None
        self.extrema = {}
        self.model_extrema = {}
        self.samples = []
        self.abort_sample = None
        self.thread = threading.Thread(target=self.collect, daemon=True)

    def collect(self):
        import qwen36_allocation_guard as guard

        reader = None
        try:
            reader = guard.NativeTelemetry()
            policy = None
            while not self.stop.is_set():
                sample = reader.sample()
                now = time.monotonic()
                self.last = sample
                self.samples.append(sample)
                if len(self.samples) > 16000:
                    raise RuntimeError("Bounded benchmark telemetry history exceeded")
                if policy is None:
                    policy = guard.Policy(sample, now)
                    reason = policy.check(sample, now, admission=True)
                else:
                    reason = policy.check(sample, now)
                for key, value in {
                    "min_available_ram": sample["available_ram"],
                    "min_commit_headroom": sample["commit_limit"] - sample["committed"],
                    "peak_gpu_dedicated": sample["gpu_dedicated"],
                    "peak_gpu_shared": sample["gpu_shared"],
                }.items():
                    self.extrema[key] = (min if key.startswith("min_") else max)(
                        self.extrema.get(key, value), value
                    )
                    self.model_extrema[key] = (min if key.startswith("min_") else max)(
                        self.model_extrema.get(key, value), value
                    )
                if reason:
                    self.abort_sample = sample
                    raise RuntimeError(reason)
                self.ready.set()
                self.stop.wait(guard.INTERVAL)
        except BaseException as error:
            self.error = str(error)
            self.ready.set()
        finally:
            if reader:
                reader.close()

    def start(self):
        import qwen36_allocation_guard as guard

        self.thread.start()
        if not self.ready.wait(guard.INITIAL_TELEMETRY_TIMEOUT):
            raise RuntimeError("Benchmark telemetry initialization timed out")
        self.check()

    def check(self):
        import qwen36_allocation_guard as guard

        if self.error:
            raise RuntimeError(self.error)
        if not self.last or time.monotonic() - self.last["at"] > guard.MAX_AGE:
            raise RuntimeError("Benchmark telemetry is stale")

    def admit(self):
        import qwen36_allocation_guard as guard

        self.check()
        sample = self.last
        now = time.monotonic()
        reason = guard.Policy(sample, now).check(sample, now, admission=True)
        if reason:
            raise RuntimeError(reason)

    def close(self):
        self.stop.set()
        if self.thread.ident is not None:
            self.thread.join(timeout=3)
        if self.thread.is_alive():
            raise RuntimeError("Benchmark telemetry has not retired")


class BenchmarkManager:
    def __init__(
        self, controller, *, root=ROOT, datasets=None, monitor_factory=HostMonitor
    ):
        self.controller = controller
        self.root = Path(root)
        self.datasets = datasets or DatasetStore(
            owner=getattr(controller.backend, "owner", None)
        )
        self.monitor_factory = monitor_factory
        self.lock = threading.RLock()
        self.job = None
        self.worker = None
        self.cancelled = threading.Event()
        self.connection = None
        self.setup = {"state": "idle"}
        self.setup_worker = None

    def profile(self, model):
        entry = self.controller.catalog["models"][model]
        path = Path(entry["profile"])
        profile = read_json(path, 1024 * 1024)
        if not isinstance(profile, dict):
            raise ValueError("Model profile must be an object")
        if entry.get("profile_sha256") and sha(path) != entry["profile_sha256"]:
            raise ValueError("Profile integrity changed; saved model was preserved")
        return profile

    def models(self):
        records = []
        for model, entry in self.controller.catalog["models"].items():
            row = {
                "id": model,
                "name": entry.get("display_name") or entry.get("name", model),
                "available": False,
                "capabilities": {},
                "supported_suites": [],
                "suite_reasons": {},
            }
            try:
                profile = self.profile(model)
                adapter = adapter_for(profile)
                row["engine"] = str(profile.get("engine") or "strata")
                if adapter is None:
                    raise ValueError(
                        "No registered benchmark/runtime adapter for backend "
                        + row["engine"]
                    )
                row["capabilities"] = adapter.model_capabilities(profile)
                row["effective_parameters"] = adapter.parameters(profile, PROTOCOL)
                if not self.controller.model_available(model, entry):
                    raise ValueError(
                        "Profile is unavailable under the owned model-library policy"
                    )
                row["available"] = True
                for suite in SUITES.values():
                    reason = incompatible_reason(suite, row["capabilities"])
                    if reason:
                        row["suite_reasons"][suite.id] = reason
                    else:
                        row["supported_suites"].append(suite.id)
            except (OSError, ValueError, KeyError, TypeError) as error:
                row["reason"] = str(error)
            records.append(row)
        return records

    def document(self):
        suites = []
        for suite in SUITES.values():
            source = SOURCES.get(suite.dataset, {})
            suites.append(
                {
                    **suite.document(),
                    "ready": not suite.dataset
                    or self.datasets.status(suite.dataset)["ready"],
                    "setup_description": source.get(
                        "setup_description",
                        "Download and verify the registered dataset; no model inference.",
                    ),
                }
            )
        with self.lock:
            job = copy.deepcopy(self.job)
            setup = dict(self.setup)
        rows = historical_results()
        # This feature's own manifest names only; do not crawl raw benchmark trees.
        for path in sorted(
            self.root.glob("????-??-??/*_app-benchmark-*/summary.json"), reverse=True
        )[:50]:
            try:
                result = read_json(path, 1024 * 1024)
                for row in result.get("models", []):
                    public = {k: v for k, v in row.items() if k != "cases"}
                    if (
                        result.get("status") != "completed"
                        or result.get("retired") is not True
                    ):
                        public.update(
                            raw_tps=None,
                            eligible_correct_tps=None,
                            accuracy=None,
                            status="incomplete"
                            if result.get("status") == "running"
                            else result.get("status", "incomplete"),
                        )
                    rows.append(
                        {
                            **public,
                            "id": result["id"] + ":" + row["model"],
                            "suite": result["suite"],
                            "suite_name": SUITES[result["suite"]].name
                            if result["suite"] in SUITES
                            else result.get("suite_name", result["suite"]),
                            "created": result["created"],
                            "historical": False,
                            "protocol": result["protocol"],
                        }
                    )
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return {
            "suites": suites,
            "models": self.models(),
            "job": job,
            "setup": setup,
            "results": rows,
            "protocol": PROTOCOL,
            "limits": {
                "max_models": None,
                "estimated_result_bytes_per_task": 4 * 1024 * 1024,
                "job_timeout_seconds": PROTOCOL["job_timeout_seconds"],
            },
            "notice": "Sampled/unpaired local screens, not official leaderboard scores or automatic model qualification.",
        }

    def prepare(self, payload):
        if (
            not isinstance(payload, dict)
            or set(payload) != {"dataset"}
            or payload["dataset"] not in SOURCES
        ):
            raise ValueError("Choose a registered benchmark dataset")
        with self.lock:
            if self.controller.retiring:
                raise Busy("The controller is retiring; dataset setup was not started")
            if (
                self.worker
                and self.worker.is_alive()
                or self.setup_worker
                and self.setup_worker.is_alive()
            ):
                raise Busy("A benchmark or dataset setup is already running")
            self.setup = {"state": "downloading", "dataset": payload["dataset"]}

            def work():
                try:
                    result = self.datasets.prepare(payload["dataset"])
                    with self.lock:
                        self.setup = {
                            "state": "ready",
                            "dataset": payload["dataset"],
                            **result,
                        }
                except BaseException as error:
                    with self.lock:
                        self.setup = {
                            "state": "failed",
                            "dataset": payload["dataset"],
                            "error": str(error)[:400],
                        }

            self.setup_worker = threading.Thread(target=work, daemon=True)
            self.setup_worker.start()
            return dict(self.setup)

    def start(self, payload):
        if (
            not isinstance(payload, dict)
            or set(payload) != {"models", "suite", "samples", "confirm"}
            or payload["confirm"] is not True
        ):
            raise ValueError("Explicit benchmark confirmation is required")
        models = payload["models"]
        suite = payload["suite"]
        count = payload["samples"]
        if (
            suite not in SUITES
            or type(count) is not int
            or not 1 <= count <= SUITES[suite].max_samples
        ):
            raise ValueError("Choose a known suite and a bounded sample count")
        if (
            not isinstance(models, list)
            or not models
            or any(not isinstance(x, str) for x in models)
            or len(set(models)) != len(models)
        ):
            raise ValueError("Choose registered models with no duplicate entries")
        available = {row["id"]: row for row in self.models()}
        for model in models:
            if model not in self.controller.catalog["models"]:
                raise ValueError("Private benchmark variants are not app choices")
            row = available[model]
            if not row["available"]:
                raise ValueError(model + ": " + row.get("reason", "Model unavailable"))
            if suite not in row["supported_suites"]:
                raise ValueError(
                    model
                    + ": "
                    + row["suite_reasons"].get(suite, "Suite capability is unavailable")
                )
            self.controller.resolve(model)
        dataset = SUITES[suite].dataset
        if dataset and not self.datasets.status(dataset)["ready"]:
            raise ValueError("Download and verify the dataset first")
        with self.lock:
            if (
                self.worker
                and self.worker.is_alive()
                or self.setup_worker
                and self.setup_worker.is_alive()
            ):
                raise Busy("A benchmark or dataset setup is already running")
            lease = self.controller.gate.enter(timeout=0, kind="benchmark")
            lease.__enter__()
            try:
                if (
                    self.controller.retiring
                    or self.controller.transition
                    or self.controller.backend.status().get("loaded")
                ):
                    raise Busy(
                        "Unload the idle model before starting; existing models and work were preserved"
                    )
                self.cancelled.clear()
                self.job = {
                    "id": uuid.uuid4().hex,
                    "state": "starting",
                    "suite": suite,
                    "models": models,
                    "samples": count,
                    "completed": 0,
                    "total": count * len(models),
                    "phase": "Checking benchmark admission",
                    "estimated_output_bytes": max(
                        3 * 2**30,
                        count * len(models) * 4 * 1024 * 1024
                        + len(models) * 8 * 1024 * 1024
                        + 16 * 1024 * 1024,
                    ),
                }
                saved = copy.deepcopy(self.job)

                def work():
                    try:
                        self.run(saved)
                    except BaseException as error:
                        self.update(
                            state="failed",
                            phase="Benchmark worker failed safely",
                            error=str(error)[:500],
                        )
                    finally:
                        lease.__exit__(None, None, None)

                self.worker = threading.Thread(target=work, daemon=True)
                self.worker.start()
                return copy.deepcopy(self.job)
            except BaseException:
                lease.__exit__(None, None, None)
                raise

    def cancel(self, payload):
        with self.lock:
            if (
                not isinstance(payload, dict)
                or set(payload) != {"id"}
                or not self.job
                or payload["id"] != self.job["id"]
            ):
                raise ValueError("Cancellation must identify the current benchmark")
            if self.worker and self.worker.is_alive():
                self.cancelled.set()
                self.job["phase"] = "Cancelling; waiting for safe model retirement"
            return copy.deepcopy(self.job)

    def update(self, **value):
        with self.lock:
            self.job.update(value)

    def check(self, monitor, deadline):
        if self.cancelled.is_set():
            raise RuntimeError("Cancelled by user")
        if time.monotonic() > deadline:
            raise RuntimeError("Benchmark time limit reached")
        monitor.check()

    def request(self, model, text, monitor, deadline):
        protocol = getattr(self, "protocol", PROTOCOL)
        profile = self.profile(model)
        adapter = adapter_for(profile)
        if adapter is None:
            raise ValueError("No registered protocol adapter for this model")
        body = adapter.payload(model, text, profile, protocol)
        c = self.controller
        started = time.monotonic()
        ended = threading.Event()
        captured = []
        watch_error = []

        def observe(connection):
            captured.append(connection)

        def watch():
            while not ended.wait(0.2):
                try:
                    self.check(
                        monitor,
                        min(deadline, started + protocol["request_timeout_seconds"]),
                    )
                except BaseException as error:
                    watch_error[:] = [str(error)]
                    for connection in captured:
                        try:
                            sock = (
                                getattr(connection, "strata_socket", None)
                                or connection.sock
                            )
                            if sock:
                                sock.shutdown(socket.SHUT_RDWR)
                            connection.close()
                        except OSError:
                            pass

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        response = None
        connection = None
        result = {
            "content": "",
            "reasoning": "",
            "finish": None,
            "request_id": None,
            "ttft_seconds": None,
            "output_tokens": None,
            "decode_seconds": None,
            "prefill_tps": None,
            "prompt_tokens": None,
            "counter_mismatch": False,
            "cache_n": None,
            "prompt_n": None,
            "prompt_ms": None,
            "predicted_n": None,
            "predicted_ms": None,
            "predicted_per_second": None,
            "draft_n": None,
            "draft_n_accepted": None,
        }
        native_tokens = None
        usage_tokens = None
        try:
            self.check(monitor, deadline)
            c.requests += 1
            c.last_request = c.clock()
            connection, response = c.backend.request(
                "POST",
                adapter.route,
                json.dumps(body).encode(),
                {"Content-Type": "application/json"},
                timeout=protocol["request_timeout_seconds"],
                observe_connection=observe,
            )
            if response.status != 200:
                raise RuntimeError(f"Benchmark upstream HTTP {response.status}")
            for event in adapter.events(
                response, lambda: self.check(monitor, deadline)
            ):
                identity = event.get("request_id")
                if identity:
                    if result["request_id"] and result["request_id"] != identity:
                        raise RuntimeError("Request identity changed")
                    result["request_id"] = identity
                if event.get("content") or event.get("reasoning"):
                    if result["ttft_seconds"] is None:
                        result["ttft_seconds"] = time.monotonic() - started
                result["content"] += event.get("content") or ""
                result["reasoning"] += event.get("reasoning") or ""
                if event.get("finish") is not None:
                    result["finish"] = event["finish"]
                if number(event.get("native_tokens")) is not None:
                    native_tokens = event["native_tokens"]
                if number(event.get("usage_tokens")) is not None:
                    usage_tokens = event["usage_tokens"]
                for key in (
                    "prompt_tokens",
                    "output_tokens",
                    "decode_seconds",
                    "prefill_tps",
                    "cache_n",
                    "prompt_n",
                    "prompt_ms",
                    "predicted_n",
                    "predicted_ms",
                    "predicted_per_second",
                    "draft_n",
                    "draft_n_accepted",
                ):
                    if number(event.get(key)) is not None:
                        result[key] = event[key]
            if watch_error:
                raise RuntimeError(watch_error[0])
            if not result["finish"]:
                raise RuntimeError("Incomplete stream: no terminal finish reason")
            result["counter_mismatch"] = (
                native_tokens is not None
                and usage_tokens is not None
                and native_tokens != usage_tokens
            )
            result["wall_seconds"] = time.monotonic() - started
            return result
        except BaseException as error:
            result.update(
                wall_seconds=time.monotonic() - started, error=str(error)[:400]
            )
            raise RequestFailure(str(error), result) from error
        finally:
            ended.set()
            watcher.join(timeout=1)
            if response:
                response.close()
            if connection:
                connection.close()
            c.last_request = c.clock()

    def run(self, job):
        c = self.controller
        original = c.selected
        monitor = self.monitor_factory()
        directory = None
        results = []
        protocol = dict(PROTOCOL, cache_prompt=job["suite"] == "prompt-cache-v1")
        self.protocol = protocol
        deadline = time.monotonic() + protocol["job_timeout_seconds"]
        outcome = "completed"
        failure = None
        seen = set()
        try:
            estimate = job.get("estimated_output_bytes", 3 * 2**30)
            if (
                shutil.disk_usage(self.root.anchor).free < 15 * 2**30 + estimate
                or shutil.disk_usage("C:\\").free < 15 * 2**30
            ):
                raise RuntimeError(
                    f"Keep 15 GiB free on C: and 15 GiB on the runtime drive after the {estimate / 2**30:.2f} GiB job estimate"
                )
            from zoneinfo import ZoneInfo

            try:
                stamp = datetime.datetime.now(ZoneInfo("America/Toronto")).strftime(
                    "%Y-%m-%d_%H%M%S"
                )
            except Exception:
                stamp = subprocess.check_output(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-Command",
                        "[TimeZoneInfo]::ConvertTimeBySystemTimeZoneId([DateTime]::UtcNow,'Eastern Standard Time').ToString('yyyy-MM-dd_HHmmss')",
                    ],
                    text=True,
                ).strip()
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{6}", stamp):
                raise ValueError("Toronto timestamp unavailable")
            directory = (
                self.root / stamp[:10] / (stamp + "_app-benchmark-" + job["id"][:8])
            )
            directory.mkdir(parents=True, exist_ok=False)
            summary = {
                "id": directory.name,
                "created": stamp,
                "suite": job["suite"],
                "suite_name": SUITES[job["suite"]].name,
                "protocol": protocol,
                "models": results,
                "status": "running",
            }
            atomic_json(
                directory / "plan.json",
                {
                    **job,
                    "protocol": protocol,
                    "source_sha256": sha(Path(__file__)),
                    "profiles": {
                        model: {
                            key: value
                            for key, value in c.catalog["models"][model].items()
                            if key in ("profile", "profile_sha256", "name")
                        }
                        for model in job["models"]
                    },
                },
            )
            atomic_json(directory / "summary.json", summary)
            monitor.start()
            dataset = SUITES[job["suite"]].dataset
            tasks = (
                self.datasets.tasks(dataset, job["samples"])
                if dataset
                else [{"id": str(i), "answer": None} for i in range(job["samples"])]
            )
            for model in job["models"]:
                self.check(monitor, deadline)
                self.update(state="running", phase="Loading " + model, model=model)
                monitor.model_extrema = {}
                cases = []
                row = {
                    "model": model,
                    "name": c.catalog["models"][model]["name"],
                    "cases": [],
                    "profile_sha256": c.catalog["models"][model].get("profile_sha256"),
                    **aggregate([], job["samples"], job["suite"]),
                }
                profile = self.profile(model)
                adapter = adapter_for(profile)
                row["effective_parameters"] = adapter.parameters(profile, protocol)
                row["capabilities"] = adapter.model_capabilities(profile)
                row["comparison_key"] = hashlib.sha256(
                    json.dumps(row["effective_parameters"], sort_keys=True).encode()
                ).hexdigest()[:12]
                results.append(row)
                monitor.admit()
                before = time.monotonic()
                c.select(model)
                row["load_seconds"] = time.monotonic() - before
                for task in tasks:
                    self.check(monitor, deadline)
                    self.update(
                        phase=f"Running {len(cases) + 1}/{job['samples']} · {model}"
                    )
                    text = prompt(job["suite"], task)
                    try:
                        case = self.request(model, text, monitor, deadline)
                    except RequestFailure as error:
                        with (directory / "responses.jsonl").open(
                            "a", encoding="utf-8"
                        ) as stream:
                            stream.write(
                                json.dumps(
                                    {
                                        "model": model,
                                        "task_id": task["id"],
                                        "prompt": text,
                                        **error.partial,
                                    },
                                    ensure_ascii=False,
                                )
                                + "\n"
                            )
                        raise
                    if case["request_id"]:
                        if case["request_id"] in seen:
                            raise RuntimeError("Duplicate native request identity")
                        seen.add(case["request_id"])
                    case.update(
                        task_id=task["id"],
                        prompt_sha256=hashlib.sha256(text.encode()).hexdigest(),
                        correct=score(job["suite"], case["content"], task["answer"])
                        if case["finish"] == "stop"
                        else False,
                    )
                    with (directory / "responses.jsonl").open(
                        "a", encoding="utf-8"
                    ) as stream:
                        stream.write(
                            json.dumps(
                                {"model": model, "prompt": text, **case},
                                ensure_ascii=False,
                            )
                            + "\n"
                        )
                    cases.append(
                        {
                            key: value
                            for key, value in case.items()
                            if key not in ("content", "reasoning")
                        }
                    )
                    row.update(
                        aggregate(cases, job["samples"], job["suite"]),
                        cases=list(cases),
                    )
                    self.update(completed=self.job["completed"] + 1)
                    atomic_json(directory / "summary.json", summary)
                    if case["finish"] != "stop":
                        raise RuntimeError(
                            "Truncated/non-natural answer; remaining tasks were not replayed"
                        )
                self.update(phase="Retiring " + model)
                c.backend.unload()
                row["retired"] = True
                row["load_guard"] = getattr(c.backend, "guard_snapshot", lambda: None)()
                row["host_extrema"] = dict(monitor.model_extrema)
            self.check(monitor, deadline)
        except BaseException as error:
            outcome = "cancelled" if self.cancelled.is_set() else "failed"
            failure = str(error)[:600]
        finally:
            retired = False
            try:
                self.update(phase="Verifying retirement")
                c.backend.unload()
                monitor.close()
                if c.backend.status().get("loaded"):
                    raise RuntimeError("Benchmark model is still resident")
                c.select(original, load=False)
                retired = True
            except BaseException as error:
                outcome = "failed"
                failure = "Retirement not confirmed: " + str(error)[:400]
                try:
                    monitor.close()
                except BaseException:
                    pass
            if directory:
                final = {
                    "id": directory.name,
                    "created": stamp,
                    "suite": job["suite"],
                    "suite_name": SUITES[job["suite"]].name,
                    "protocol": protocol,
                    "models": results,
                    "status": outcome,
                    "error": failure,
                    "retired": retired,
                    "host_extrema": monitor.extrema,
                    "abort_sample": monitor.abort_sample,
                    "telemetry_file": "telemetry.json",
                }
                for row in results:
                    row["retired"] = retired
                    if "host_extrema" not in row:
                        row["host_extrema"] = dict(monitor.model_extrema)
                    if outcome != "completed" or not retired:
                        row["status"] = outcome
                        row["eligible_correct_tps"] = None
                        row["raw_tps"] = None
                        row["accuracy"] = None
                        row["error"] = failure
                try:
                    atomic_json(directory / "telemetry.json", monitor.samples)
                    atomic_json(directory / "summary.json", final)
                except BaseException as error:
                    failure = (
                        "Could not persist benchmark receipt: " + type(error).__name__
                    )
                    outcome = "failed"
            self.update(
                state=outcome,
                phase="Finished" if outcome == "completed" else failure,
                error=failure,
                retired=retired,
            )
