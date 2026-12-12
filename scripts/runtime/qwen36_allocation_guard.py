"""Prepared allocation diagnostic. Default is a no-load plan; execution needs later review."""

import argparse
import ctypes
import datetime
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import queue
import re
import socket
import subprocess
import threading
import time
import xml.etree.ElementTree as ET

import psutil
from allocation_adapters import COPIED_RESIDENCY_ADAPTER
from model_library import owned_model_path, owned_profile
from model_controller import WindowsOwnership
from amd_windows import _AmdWindows, luid_instance
from windows_memory_census import host_memory_sample

GIB = 2**30
INTERACTIVE_PHYSICAL_RAM_FLOOR_BYTES = 200_000_000  # Owner-selected decimal 200 MB.
INTERACTIVE_COMMIT_FLOOR_BYTES = (
    200_000_000  # Same cutoff; no extra interactive commit reserve.
)
ROOT = Path(
    r"D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen"
)
PROFILE = Path(r"D:\Codex\strata\profiles\qwen36-hauhaucs-q4km-baseline.json")
PROFILE_HASH = "000f6dfff7a62902351576447a546cc9e572b8a66f922f44cb2fa7dc1facab61"
MODEL = r"F:\models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-Q4_K_M.gguf"
HEAD = r"F:\models\ggml-org\Qwen3.6-35B-A3B-GGUF\mtp-Qwen3.6-35B-A3B-Q8_0.gguf"
UNSLOTH_MODEL = (
    r"F:\models\unsloth\Qwen3.6-35B-A3B-MTP-GGUF\Qwen3.6-35B-A3B-UD-Q4_K_M.gguf"
)
UNSLOTH_BYTES = 22663387424
UNSLOTH_SHA256 = "0b21525e972670ed59e1812e170b27c26355381f0656ecc4e25617ece7dac58b"
QWOPUS_MODEL = r"F:\models\Jackrong\Qwopus3.8-27B-Coder-Flash-GGUF\Qwopus3.8-27B-Coder-Flash-Q4_K_M.gguf"
QWOPUS_BYTES = 16810715392
QWOPUS_SHA256 = "847849a72f535b119fd21a3db63cca3a0340775bf14005acda9b415771d0c565"
QWOPUS_QUANTS = {
    "q4km": (
        QWOPUS_MODEL,
        QWOPUS_BYTES,
        QWOPUS_SHA256,
        "qwopus-coder-flash-q4km-acquisition.json",
        "2026-11-01_qwopus-q4km-gguf-header.json",
        "Q4_K_M",
    ),
    "iq4xs": (
        r"F:\models\mradermacher\Qwopus3.8-27B-Coder-Flash-i1-GGUF\Qwopus3.8-27B-Coder-Flash.i1-IQ4_XS.gguf",
        15309041600,
        "823952864057845a6edffc201f5d4ebe902098763f0efc1756f4c35f45a3f023",
        "2026-11-02_qwopus-iq4xs-acquisition.json",
        "2026-11-02_qwopus-iq4xs-header.json",
        "IQ4_XS",
    ),
    "q3kl": (
        r"F:\models\mradermacher\Qwopus3.8-27B-Coder-Flash-i1-GGUF\Qwopus3.8-27B-Coder-Flash.i1-Q3_K_L.gguf",
        14559801280,
        "a0a04c2fde102c33a63691e3a6672a8f2c720b98ba47e9a23273aae2a3cca16b",
        "2026-11-02_qwopus-q3kl-acquisition.json",
        "2026-11-02_qwopus-i1-q3kl-header.json",
        "Q3_K_L",
    ),
}
# Keep publisher/acquisition provenance unchanged, but current plans use only our
# independent library. Q3 remains an unselected historical path, never migrated.
MODEL, HEAD, UNSLOTH_MODEL, QWOPUS_MODEL = map(
    owned_model_path, (MODEL, HEAD, UNSLOTH_MODEL, QWOPUS_MODEL)
)
QWOPUS_QUANTS = {
    key: ((owned_model_path(value[0]), *value[1:]) if key != "q3kl" else value)
    for key, value in QWOPUS_QUANTS.items()
}
EXE = r"D:\Codex\strata\llamacpp-b11988\llama-server.exe"
PORT = 19083
ALIAS = "qwen36-allocation-no-repack"
INTERVAL = 0.25
MAX_AGE = 1.0
HOST_HEADROOM_FIELDS = ("available_ram_bytes", "commit_headroom_bytes")
COPIED_LOADER_RECORD = re.compile(
    r"^(?:(?:[0-9]+\.[0-9]{2}\.[0-9]{3}\.[0-9]{3} )?I )?"
    r"load_tensors: loading model tensors, this can take a while\.\.\. \(load_mode = none\)\r?\n",
    re.MULTILINE,
)
INITIAL_TELEMETRY_TIMEOUT = 30.0  # No model process exists during sensor setup.
# Cold weight reads can take ~120 s (5.6 GB at ~46 MB/s measured on F:);
# 90 s falsely timed out healthy cold loads and fenced the route.
STARTUP_TIMEOUT = 240.0
NS = {"e": "http://schemas.microsoft.com/win/2004/08/events/event"}


class GuardError(RuntimeError):
    pass


def fresh_host_headroom(sample, now):
    """Read a fresh, complete host capacity sample from the Windows counters."""
    if not isinstance(sample, dict):
        raise ValueError("Host memory capacity telemetry is unavailable")
    at, duration = sample.get("at"), sample.get("query_seconds")
    if (
        type(at) not in (int, float)
        or not math.isfinite(at)
        or type(duration) not in (int, float)
        or not math.isfinite(duration)
        or duration < 0
        or at > now
        or now - at + duration > MAX_AGE
    ):
        raise ValueError("Host memory capacity telemetry is stale or invalid")
    headroom = tuple(sample.get(field) for field in HOST_HEADROOM_FIELDS)
    if any(type(value) is not int or value < 0 for value in headroom):
        raise ValueError("Host RAM or commit headroom is unknown")
    return headroom


def nonfatal_interactive_event(event):
    """Reviewed background failures only; never a hardware/unknown-error exemption."""
    if not (
        isinstance(event, dict)
        and type(event.get("id")) is int
        and type(event.get("level")) is int
        and event["level"] == 2
        and type(event.get("record")) is int
        and event["record"] > 0
    ):
        return False
    return (event.get("provider") == "Volsnap" and event["id"] == 25) or (
        event.get("provider") == "Service Control Manager"
        and event["id"] == 7023
        and event.get("service") == "vgc"
        and event.get("service_error") == "%%1"
    )


def system_event_summary(xml):
    """Bounded event metadata, plus only the reviewed service's nonsecret identity."""
    system = xml.find("e:System", NS)
    event = {
        "record": int(system.findtext("e:EventRecordID", namespaces=NS)),
        "id": int(system.findtext("e:EventID", namespaces=NS)),
        "level": int(system.findtext("e:Level", namespaces=NS)),
        "provider": system.find("e:Provider", NS).get("Name"),
    }
    if event["provider"] == "Service Control Manager" and event["id"] == 7023:
        fields = {
            item.get("Name"): item.text
            for item in xml.findall("e:EventData/e:Data", NS)
        }
        if fields.get("param1") == "vgc" and fields.get("param2") == "%%1":
            event.update(service="vgc", service_error="%%1")
    return event


def observe_load_progress(text):
    """Native milestones only. No percentage is inferred from time, dots or buffer sizes."""
    phase, label = "starting", "Starting the model backend"
    for line in text.splitlines():
        lower = line.lower()
        if "load_tensors:" in lower:
            phase, label = "weights", "Loading model weights"
        if any(
            token in lower
            for token in (
                "llama_kv_cache:",
                "llama_memory_recurrent:",
                "sched_reserve:",
                "reserve_compute_meta:",
            )
        ):
            phase, label = "context", "Allocating context, caches and compute buffers"
        if any(
            token in lower
            for token in ("clip_model_loader:", "loading multimodal projector")
        ):
            phase, label = "vision", "Loading the vision encoder"
        if (
            "warmup" in lower
            or "warming up" in lower
            or "running the model with an empty run" in lower
        ):
            phase, label = "warmup", "Warming up the model"
    return dict(phase=phase, label=label, fraction=None, source="native_log")


def build_plan(profile):
    args = list(owned_profile(profile)["args"])
    required = {
        "-m": MODEL,
        "--ctx-size": "131072",
        "--parallel": "1",
        "--device": "Vulkan0",
        "--n-gpu-layers": "32",
        "--flash-attn": "on",
        "--cache-type-k": "q8_0",
        "--cache-type-v": "q8_0",
        "--batch-size": "512",
        "--ubatch-size": "256",
        "--threads": "12",
        "--threads-batch": "12",
        "--spec-type": "none",
    }
    for key, value in required.items():
        if args.count(key) != 1 or args[args.index(key) + 1] != value:
            raise GuardError("Protected profile setting differs: " + key)
    aliases = (
        "-c",
        "-np",
        "-ngl",
        "--gpu-layers",
        "-dev",
        "-b",
        "-ub",
        "-t",
        "-tb",
        "-fa",
        "-ctk",
        "-ctv",
        "-lm",
        "--load-mode",
    )
    if any(a in aliases or any(a.startswith(k + "=") for k in aliases) for a in args):
        raise GuardError("Unreviewed alias/load-mode override")
    forbidden = {
        "--host",
        "--port",
        "--alias",
        "--no-repack",
        "-nr",
        "--repack",
        "--spec-draft-model",
        "-md",
        "--model-draft",
        "--mlock",
    }
    if any(
        a in forbidden or any(a.startswith(k + "=") for k in forbidden) for a in args
    ):
        raise GuardError("Duplicate/conflicting binding or allocation option")
    if profile["engine"] != "llamacpp" or os.path.normcase(
        profile["exe"]
    ) != os.path.normcase(EXE):
        raise GuardError("Different backend/executable")
    return {
        "exe": EXE,
        "argv": args
        + ["--no-repack", "--host", "127.0.0.1", "--port", str(PORT), "--alias", ALIAS],
        "allocation_variable": "--no-repack",
        "load_mode_requested": "auto (unchanged implicit default)",
        "resolved_load_mode": None,
        "mlock_requested": False,
        "startup_timeout_seconds": STARTUP_TIMEOUT,
        "hard_ram_floor_bytes": 4 * GIB,
        "hard_commit_floor_bytes": 4 * GIB,
        "early_stop_bytes": 5 * GIB,
        "model": {"path": MODEL, "bytes": 21166758016, "quantization": "Q4_K_M"},
        "mtp_requirement": "Retained; no draft/head is loaded in this target-only diagnostic",
        "verified_head": {
            "path": HEAD,
            "bytes": 1990649632,
            "sha256": "f6cb995fab78e7284097b2e13508e8daad4ffc6a747b433aef399f4e48524b5a",
        },
        "allocations": {
            "cpu_model": None,
            "vulkan_model": None,
            "staging": None,
            "kv": None,
            "compute": None,
        },
    }


def load_plan(weights="hauhaucs"):
    raw = PROFILE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PROFILE_HASH:
        raise GuardError("Profile changed since reviewed inventory")
    plan = build_plan(json.loads(raw))
    if weights == "hauhaucs":
        return plan
    if weights != "unsloth":
        raise GuardError("Unreviewed weight selection")
    args = plan["argv"]
    args[args.index("-m") + 1] = UNSLOTH_MODEL
    i = args.index("--mmproj")
    del args[i : i + 2]
    args.remove("--no-mmproj-offload")
    plan["model"] = {
        "path": UNSLOTH_MODEL,
        "bytes": UNSLOTH_BYTES,
        "sha256": UNSLOTH_SHA256,
        "quantization": "Q4_K_M",
        "integrated_mtp": True,
    }
    plan["verified_head"] = {
        "path": UNSLOTH_MODEL,
        "integrated": True,
        "sha256": UNSLOTH_SHA256,
        "bytes": UNSLOTH_BYTES,
    }
    plan["mtp_requirement"] = (
        "Verified integrated block40 NextN tensors; native activation/acceptance still observed per run"
    )
    plan["text_only"] = True
    return plan


def verify_artifact(plan):
    if "placement_policy" in plan:
        # Outermost load-time transformation: restore the exact saved placement,
        # then verify the complete pinned recipe beneath it.
        from expert_placement import restore

        try:
            original = restore(plan)
        except (ValueError, KeyError, TypeError) as error:
            raise GuardError("Unreviewed expert placement transformation") from error
        if "benchmark_guard" in plan:
            raise GuardError("Expert placement fit cannot alter a benchmark")
        verify_artifact(original)
        if "rebar_memory_capability" in original:
            plan["rebar_memory_capability"] = original["rebar_memory_capability"]
        return
    if plan.get("native_allocation_adapter"):
        from native_allocation_runtime import restore_plan

        if "allocation_policy" in plan:
            from allocation_adapters import restore_allocation_recipe

            original = restore_allocation_recipe(plan)
        else:
            original = restore_plan(plan)
        verify_artifact(original)
        if "rebar_memory_capability" in original:
            plan["rebar_memory_capability"] = original["rebar_memory_capability"]
        return
    if plan.get("native_workspace_adapter"):
        from native_workspace_runtime import restore_plan

        # Allocation is the outer transformation; validate it before changing
        # the diagnostic alias back to the original pinned recipe's alias.
        if "allocation_policy" in plan:
            from allocation_adapters import restore_allocation_recipe

            original = restore_allocation_recipe(plan)
        else:
            original = restore_plan(plan)
        verify_artifact(original)
        if "rebar_memory_capability" in original:
            plan["rebar_memory_capability"] = original["rebar_memory_capability"]
        return
    if plan.get("artifact_kind") == "qwen4-35b-a3b-v1":
        from qwen4_runtime import verify_artifact as verify_qwen4

        return verify_qwen4(plan)
    if plan.get("artifact_kind") in (
        "agentic9b-q8-screen-v1",
        "ornith9b-conservative-v1",
    ):
        from agentic9b_runtime import verify_artifact as verify_agentic9b

        return verify_agentic9b(plan)
    if plan.get("artifact_kind") == "cybertiel-mtp-q4xl-v1":
        from cybertiel_model import verify_artifact as verify_cybertiel

        return verify_cybertiel(plan)
    if plan.get("artifact_kind") == "bonsai2-nonmtp-v1":
        # Only this pinned, explicitly verified non-MTP artifact takes this path.
        # Existing Qwen/Qwopus models retain their mandatory verified head.
        from bonsai_model import verify_artifact as verify_bonsai

        return verify_bonsai(plan)
    from nvidia_models import GUARDED_KINDS

    if plan.get("artifact_kind") in GUARDED_KINDS.values():
        from nvidia_models import verify_guarded_plan

        return verify_guarded_plan(plan)
    model = Path(plan["model"]["path"])
    if model.stat().st_size != plan["model"]["bytes"]:
        raise GuardError("Target artifact size differs")
    head = Path(plan["verified_head"]["path"])
    if head.stat().st_size != plan["verified_head"]["bytes"]:
        raise GuardError("Verified head artifact size differs")
    if plan["model"].get("integrated_mtp"):
        artifact = next(
            (v for v in QWOPUS_QUANTS.values() if v[0] == plan["model"]["path"]), None
        )
        expected = (
            (artifact[2], artifact[1], artifact[0])
            if artifact
            else (UNSLOTH_SHA256, UNSLOTH_BYTES, UNSLOTH_MODEL)
        )
        receipt = json.loads(
            (
                ROOT / (artifact[3] if artifact else "unsloth-q4km-acquisition.json")
            ).read_text()
        )
        if (
            receipt.get("state") != "verified"
            or (
                receipt.get("sha256"),
                receipt.get("bytes"),
                owned_model_path(receipt.get("path")),
            )
            != expected
            or (
                plan["model"].get("sha256"),
                plan["model"]["bytes"],
                plan["model"]["path"],
            )
            != expected
        ):
            raise GuardError("Pinned full-artifact verification receipt unavailable")
        verified = datetime.datetime.fromisoformat(receipt["verified_utc"]).timestamp()
        if model.stat().st_mtime > verified:
            raise GuardError("Artifact modified after full-file verification")


class Policy:
    """Conservative abort policy. Samples never establish crash cause or safety."""

    fields = (
        "available_ram",
        "committed",
        "commit_limit",
        "gpu_dedicated",
        "gpu_shared",
        "gpu_total",
        "pages_input",
        "pages_output",
        "at",
    )

    def __init__(
        self,
        baseline,
        now,
        *,
        require_dedicated_vram_reserve=True,
        limit_shared_gpu_growth=True,
        physical_ram_floor_gib=5,
        interactive_physical_ram_floor_bytes=None,
        interactive_commit_floor_bytes=None,
        interactive_policy=None,
    ):
        self.validate(baseline, now)
        if type(physical_ram_floor_gib) is not int or physical_ram_floor_gib not in (
            3,
            4,
            5,
        ):
            raise GuardError(
                "Physical RAM early-stop floor must be 3, 4 or 5 integer GiB"
            )
        self.baseline = baseline
        self.physical_ram_floor_gib = physical_ram_floor_gib
        if interactive_physical_ram_floor_bytes is not None and (
            type(interactive_physical_ram_floor_bytes) is not int
            or interactive_physical_ram_floor_bytes
            != INTERACTIVE_PHYSICAL_RAM_FLOOR_BYTES
        ):
            raise GuardError(
                "Interactive physical RAM cutoff must be the owner-selected 200 MB"
            )
        self.interactive_physical_ram_floor_bytes = interactive_physical_ram_floor_bytes
        if interactive_commit_floor_bytes is not None and (
            type(interactive_commit_floor_bytes) is not int
            or interactive_commit_floor_bytes != INTERACTIVE_COMMIT_FLOOR_BYTES
            or interactive_physical_ram_floor_bytes
            != INTERACTIVE_PHYSICAL_RAM_FLOOR_BYTES
        ):
            raise GuardError(
                "Interactive commit cutoff requires the owner-selected 200 MB RAM/commit policy"
            )
        self.interactive_commit_floor_bytes = interactive_commit_floor_bytes
        if interactive_policy is not None:
            if (
                interactive_physical_ram_floor_bytes is not None
                or interactive_commit_floor_bytes is not None
            ):
                raise GuardError("Conflicting interactive guard policies")
            from interactive_guard_settings import resolve

            interactive_policy = resolve(
                interactive_policy,
                require_dedicated_vram_reserve,
                limit_shared_gpu_growth,
            )
        self.interactive_policy = interactive_policy
        self.violation = None
        self.require_dedicated_vram_reserve = require_dedicated_vram_reserve
        self.limit_shared_gpu_growth = limit_shared_gpu_growth
        self.paging_since = self.spill_since = None
        self.residency = None
        if (
            interactive_policy is not None
            and interactive_policy["adaptive_residency_enabled"]
        ):
            from residency_policy import ResidencyFeedback

            self.residency = ResidencyFeedback(baseline, interactive_policy)

    @classmethod
    def validate(cls, s, now):
        for key in cls.fields:
            if (
                not isinstance(s.get(key), (float, int))
                or not math.isfinite(s[key])
                or s[key] < 0
            ):
                raise GuardError("Required telemetry invalid/missing: " + key)
        if now - s["at"] > MAX_AGE or s["at"] > now + 0.01:
            raise GuardError("Stale/future telemetry")
        if (
            s["committed"] > s["commit_limit"]
            or s["gpu_dedicated"] > s["gpu_total"]
            or not s["gpu_total"]
        ):
            raise GuardError("Inconsistent telemetry")
        if not isinstance(s.get("new_errors"), list) or s.get("events_ok") is not True:
            raise GuardError("Required event-log telemetry unavailable")

    def check(self, s, now, admission=False, mapped_file_reads=False):
        self.validate(s, now)
        self.violation = None
        ram = s["available_ram"]
        commit = s["commit_limit"] - s["committed"]
        threshold = (
            self.interactive_commit_floor_bytes
            if self.interactive_commit_floor_bytes is not None
            else (8 if admission else 5) * GIB
        )
        ram_threshold = self.interactive_physical_ram_floor_bytes
        if ram_threshold is None:
            ram_threshold = (8 if admission else self.physical_ram_floor_gib) * GIB
        policy = self.interactive_policy
        if policy is not None:
            ram_threshold = policy[
                "ram_admission_bytes" if admission else "ram_stop_bytes"
            ]
            threshold = policy[
                "commit_admission_bytes" if admission else "commit_stop_bytes"
            ]
        if ram < ram_threshold:
            self.violation = dict(
                setting="ram_admission_bytes" if admission else "ram_stop_bytes",
                observed_bytes=ram,
                limit_bytes=ram_threshold,
            )
            return "physical RAM admission/early-stop limit"
        if commit < threshold:
            self.violation = dict(
                setting="commit_admission_bytes" if admission else "commit_stop_bytes",
                observed_bytes=commit,
                limit_bytes=threshold,
            )
            return "commit headroom admission/early-stop limit"
        reserve = (
            policy["dedicated_vram_reserve_bytes"]
            if policy is not None
            else GIB
            if self.require_dedicated_vram_reserve
            else 0
        )
        if s["gpu_total"] - s["gpu_dedicated"] < reserve and (
            admission or self.residency is None
        ):
            self.violation = dict(
                setting="dedicated_vram_reserve_bytes",
                observed_bytes=s["gpu_total"] - s["gpu_dedicated"],
                limit_bytes=reserve,
            )
            return "dedicated GPU headroom early-stop limit"
        blocking_events = [
            event
            for event in s["new_errors"]
            if policy is None or not nonfatal_interactive_event(event)
        ]
        if blocking_events:
            return "new WHEA/display/System error"
        if self.residency is not None and not admission:
            self.residency.observe(s, now)
            return None  # Feedback/backpressure, not an adapter-wide performance-triggered kill.
        if (
            policy["shared_gpu_growth_enabled"]
            if policy is not None
            else self.limit_shared_gpu_growth
        ):
            delta = s["gpu_shared"] - self.baseline["gpu_shared"]
            hard = (
                policy["shared_gpu_hard_growth_bytes"]
                if policy is not None
                else 256 * 2**20
            )
            sustained = (
                policy["shared_gpu_sustained_growth_bytes"]
                if policy is not None
                else 128 * 2**20
            )
            seconds = (
                policy["shared_gpu_sustained_seconds"] if policy is not None else 0.5
            )
            if delta > hard:
                self.violation = dict(
                    setting="shared_gpu_hard_growth_bytes",
                    observed_bytes=delta,
                    limit_bytes=hard,
                )
                return "shared GPU growth hard limit"
            self.spill_since = (
                (self.spill_since if self.spill_since is not None else now)
                if delta > sustained
                else None
            )
            if self.spill_since is not None and now - self.spill_since >= seconds:
                self.violation = dict(
                    setting="shared_gpu_sustained_growth_bytes",
                    observed_bytes=delta,
                    limit_bytes=sustained,
                )
                return "sustained shared GPU growth"
        # Hard faults alone also include normal mmap I/O. Require writes or low RAM.
        # Pages Input includes ordinary read-only GGUF mapping faults, not just
        # pagefile reads. For the confirmed mapped CyberTiel loader, require
        # write pressure rather than calling these reads swapping below6GiB.
        # Independent RAM/commit and GPU/error stops still apply first.
        pressure = (
            (policy is None or policy["paging_guard_enabled"])
            and s["pages_input"] > 2048
            and (s["pages_output"] > 256 or (not mapped_file_reads and ram < 6 * GIB))
        )
        self.paging_since = (
            (self.paging_since if self.paging_since is not None else now)
            if pressure
            else None
        )
        if self.paging_since is not None and now - self.paging_since >= 2:
            return "sustained hard-fault/write pressure"
        return None


class WindowsEvents:
    """Read bounded System summaries; never clear events or change Windows services."""

    def __init__(self):
        self.api = ctypes.WinDLL("wevtapi", use_last_error=True)
        self.api.EvtQuery.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.c_uint,
        ]
        self.api.EvtQuery.restype = ctypes.c_void_p
        self.api.EvtNext.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.POINTER(ctypes.c_uint),
        ]
        self.api.EvtRender.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint),
            ctypes.POINTER(ctypes.c_uint),
        ]
        self.api.EvtClose.argtypes = [ctypes.c_void_p]
        latest = self.query("*", limit=1)
        if not latest:
            raise GuardError("Cannot establish System event baseline")
        self.cursor = latest[0]["record"]

    def query(self, xpath, limit=32):
        handle = self.api.EvtQuery(None, "System", xpath, 0x1 | 0x200)
        if not handle:
            raise GuardError("System event query unavailable")
        records = []
        handles = (ctypes.c_void_p * limit)()
        count = ctypes.c_uint()
        try:
            if not self.api.EvtNext(
                handle, limit, handles, 500, 0, ctypes.byref(count)
            ):
                code = ctypes.get_last_error()
                if code == 259:
                    return []
                raise GuardError("System event read failed: WinError " + str(code))
            for h in handles[: count.value]:
                used = ctypes.c_uint()
                props = ctypes.c_uint()
                self.api.EvtRender(
                    None, h, 1, 0, None, ctypes.byref(used), ctypes.byref(props)
                )
                if used.value == 0 or used.value > 1024 * 1024:
                    raise GuardError("Event render size invalid")
                buf = ctypes.create_string_buffer(used.value)
                if not self.api.EvtRender(
                    None, h, 1, used, buf, ctypes.byref(used), ctypes.byref(props)
                ):
                    raise GuardError("Event render failed")
                xml = ET.fromstring(ctypes.wstring_at(ctypes.addressof(buf)))
                records.append(system_event_summary(xml))
        finally:
            for h in handles[: count.value]:
                if h:
                    self.api.EvtClose(h)
            self.api.EvtClose(handle)
        return records

    def read(self):
        # Most polls have no new events. Avoid rendering the same 64 XML records
        # on every 250 ms memory sample; that work can delay otherwise valid PDH
        # readings enough to trip the freshness guard during a long build.
        latest = self.query("*", limit=1)
        if not latest or latest[0]["record"] < self.cursor:
            raise GuardError("System event cursor lost/reset")
        if latest[0]["record"] == self.cursor:
            return []
        # A sparse reverse XPath scan timed out during first compute. Read the
        # bounded unfiltered tail instead, advancing over benign events too.
        # Missing cursor coverage/rollover is unknown, never an empty error set.
        rows = self.query("*", limit=64)
        if not rows or max(x["record"] for x in rows) < self.cursor:
            raise GuardError("System event cursor lost/reset")
        if not any(x["record"] <= self.cursor for x in rows):
            raise GuardError("System event backlog exceeds bounded cursor coverage")
        new = [x for x in rows if x["record"] > self.cursor]
        self.cursor = max(x["record"] for x in rows)
        return [
            x
            for x in new
            if x["level"] <= 2
            or x["provider"] == "Microsoft-Windows-WHEA-Logger"
            or x["id"] == 4101
        ]


class NativeTelemetry:
    class Value(ctypes.Structure):
        _fields_ = [("status", ctypes.c_ulong), ("value", ctypes.c_double)]

    def __init__(self):
        self.gpu = self.query = None
        try:
            self.gpu = _AmdWindows(0)
            if not self.gpu.ok() or not self.gpu.total:
                raise GuardError("AMD identity/VRAM telemetry unavailable")
            if self.gpu.name() != "AMD Radeon RX 7900 XT":
                raise GuardError("Selected GPU identity differs")
            luid = self.gpu._luid_of_bus(self.gpu.bus)
            if luid is None:
                raise GuardError("Cannot match GPU adapter LUID")
            adapter = luid_instance(*luid)
            self.pdh = ctypes.WinDLL("pdh")
            self.query = ctypes.c_void_p()
            self.pdh.PdhOpenQueryW.argtypes = [
                ctypes.c_wchar_p,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_void_p),
            ]
            self.pdh.PdhAddEnglishCounterW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_wchar_p,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_void_p),
            ]
            self.pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
            self.pdh.PdhGetFormattedCounterValue.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_void_p,
                ctypes.POINTER(self.Value),
            ]
            self.pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]
            if self.pdh.PdhOpenQueryW(None, None, ctypes.byref(self.query)):
                raise GuardError("PDH unavailable")
            self.counters = {}
            paths = {
                "available_ram": r"\Memory\Available Bytes",
                "committed": r"\Memory\Committed Bytes",
                "commit_limit": r"\Memory\Commit Limit",
                "pages_input": r"\Memory\Pages Input/sec",
                "pages_output": r"\Memory\Pages Output/sec",
                "gpu_dedicated": f"\\GPU Adapter Memory({adapter})\\Dedicated Usage",
                "gpu_shared": f"\\GPU Adapter Memory({adapter})\\Shared Usage",
            }
            for key, path in paths.items():
                c = ctypes.c_void_p()
                if self.pdh.PdhAddEnglishCounterW(
                    self.query, path, None, ctypes.byref(c)
                ):
                    raise GuardError("Required PDH counter unavailable: " + key)
                self.counters[key] = c
            self.events = WindowsEvents()
            if self.pdh.PdhCollectQueryData(self.query):
                raise GuardError("PDH warmup failed")
            time.sleep(0.3)
        except BaseException:
            self.close()
            raise

    def sample(self):
        # Event-log rendering can be slow. Read it BEFORE collecting memory
        # counters, so the RAM/VRAM timestamp describes those actual readings,
        # not time spent in a preceding event-log query. Do not retimestamp stale
        # counters afterward or relax MAX_AGE/the sampler watchdog.
        self.stage = "System events"
        new_errors = self.events.read()
        sampled_at = time.monotonic()
        self.stage = "PDH collect"
        if self.pdh.PdhCollectQueryData(self.query):
            raise GuardError("PDH collection failed")
        out = {"gpu_total": self.gpu.total, "gpu_name": self.gpu.name()}
        for key, c in self.counters.items():
            self.stage = "PDH format " + key
            v = self.Value()
            if self.pdh.PdhGetFormattedCounterValue(
                c, 0x200, None, ctypes.byref(v)
            ) or v.status not in (0, 1):
                raise GuardError("Required PDH sample invalid: " + key)
            out[key] = v.value
        out.update(new_errors=new_errors, events_ok=True, at=sampled_at)
        self.stage = "idle"
        return out

    def close(self):
        if self.query and self.query.value:
            self.pdh.PdhCloseQuery(self.query)
            self.query = None
        if self.gpu:
            self.gpu.close()
            self.gpu = None


class DiagnosticOwnership(WindowsOwnership):
    """Reuse controller attach/handle machinery with a separate private mutex/job."""

    def __init__(self, mutex_name="Local\\HeyDummyQwenAllocation19083"):
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.job = self.mutex = None
        try:
            self.kernel.CreateMutexW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_bool,
                ctypes.c_wchar_p,
            ]
            self.kernel.CreateMutexW.restype = ctypes.c_void_p
            if mutex_name not in (
                "Local\\HeyDummyQwenAllocation19083",
                "Local\\HeyDummyQwenManaged19082",
            ):
                raise GuardError("Unreviewed guard ownership name")
            self.mutex = self.kernel.CreateMutexW(None, True, mutex_name)
            if not self.mutex or ctypes.get_last_error() == 183:
                raise GuardError("Diagnostic already owned")
            self.kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
            self.kernel.CreateJobObjectW.restype = ctypes.c_void_p
            self.job = self.kernel.CreateJobObjectW(None, None)
            limits = ctypes.create_string_buffer(144)
            ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000
            self.kernel.SetInformationJobObject.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                ctypes.c_void_p,
                ctypes.c_uint32,
            ]
            if not self.job or not self.kernel.SetInformationJobObject(
                self.job, 9, limits, 144
            ):
                raise GuardError("Private Job setup failed")
            self.kernel.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            self.kernel.QueryInformationJobObject.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_void_p,
            ]
            self.kernel.IsProcessInJob.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_int),
            ]
        except BaseException:
            self.close()
            raise

    def contains(self, process):
        result = ctypes.c_int()
        if not self.kernel.IsProcessInJob(
            int(process._handle), self.job, ctypes.byref(result)
        ):
            raise GuardError("Job membership unknown")
        return bool(result.value)

    def active(self):
        buf = ctypes.create_string_buffer(48)
        if not self.kernel.QueryInformationJobObject(self.job, 1, buf, 48, None):
            raise GuardError("Job retirement count unavailable")
        return ctypes.c_uint32.from_buffer(buf, 40).value

    def retire(self, process):
        # Exact retained private Job handle, never process-name/PID sweeping.
        if self.active() and not self.kernel.TerminateJobObject(self.job, 1):
            raise GuardError("Owned Job termination failed")
        process.wait(timeout=5)
        deadline = time.monotonic() + 3
        while self.active() and time.monotonic() < deadline:
            time.sleep(0.05)
        if self.active():
            raise GuardError("Owned Job descendants remain")

    def close(self):
        if self.job:
            self.close_handle(self.job)
            self.job = None
        if self.mutex:
            self.close_handle(self.mutex)
            self.mutex = None


def identity(process, exe, argv):
    p = psutil.Process(process.pid)
    return {
        "pid": p.pid,
        "created": p.create_time(),
        "exe": os.path.normcase(p.exe()),
        "argv": p.cmdline(),
    }


def verify_identity(record, process, exe, argv):
    actual = identity(process, exe, argv)
    expected = [exe, *argv]
    if (
        actual != record
        or actual["exe"] != os.path.normcase(exe)
        or actual["argv"] != expected
    ):
        raise GuardError("Owned process identity changed/unknown")


def observe_allocations(text):
    out = {
        "resolved_load_mode": None,
        "load_mode_evidence": [],
        "cpu_model": [],
        "vulkan_model": [],
        "staging": [],
        "kv": [],
        "recurrent": [],
        "compute": [],
        "native_errors": [],
        "copied_loader_confirmed": bool(COPIED_LOADER_RECORD.search(text)),
    }
    for line in text.splitlines():
        lower = line.lower()
        if re.search(r"\b(?:mmap|use_mmap|load_mode|mlock)\b|\bload mode\b", lower):
            out["load_mode_evidence"].append(line)
        resolved = re.search(r"\buse_mmap\s*[=:]\s*(true|false|0|1)\b", lower)
        if resolved:
            out["resolved_load_mode"] = (
                "mmap"
                if resolved[1] in ("true", "1")
                else "mmap_disabled_other_mode_unknown"
            )
        explicit = re.search(
            r"\bload.mode\s*[=:]\s*(mmap\+mlock|mmap|mlock|dio|none)\b", lower
        )
        if explicit:
            out["resolved_load_mode"] = explicit[1]
        if "buffer" in lower or "allocat" in lower:
            if "model" in lower and "cpu" in lower:
                out["cpu_model"].append(line)
            if "model" in lower and "vulkan" in lower:
                out["vulkan_model"].append(line)
            if "staging" in lower or "upload" in lower or "host buffer" in lower:
                out["staging"].append(line)
            if "kv" in lower or "cache" in lower:
                out["kv"].append(line)
            if "rs buffer" in lower:
                out["recurrent"].append(line)
            if "compute" in lower:
                out["compute"].append(line)
        if re.search(
            r"(?:\sE\s+|GGML_ASSERT|VK_ERROR_|out of (?:host |device )?memory|allocation failed)",
            line,
        ):
            out["native_errors"].append(line)
    return {k: (v or None) for k, v in out.items()}


def startup_expired(started, now):
    return now - started >= STARTUP_TIMEOUT


def mapped_read_evidence(plan, allocations):
    args = plan.get("argv", [])
    return (
        plan.get("artifact_kind") == "cybertiel-mtp-q4xl-v1"
        and args.count("--load-mode") == 1
        and args[args.index("--load-mode") + 1 : args.index("--load-mode") + 2]
        == ["mmap"]
        and allocations.get("resolved_load_mode") == "mmap"
    )


def run_guard(
    plan,
    output,
    telemetry_factory=NativeTelemetry,
    owner_factory=DiagnosticOwnership,
    popen=subprocess.Popen,
    clock=time.monotonic,
    ready_action=None,
    action_timeout=90.0,
    sample_limit=None,
    environment=None,
    extra_startup_reserve=True,
    require_dedicated_vram_reserve=True,
    limit_shared_gpu_growth=True,
    physical_ram_floor_gib=5,
    interactive_physical_ram_floor_bytes=None,
    interactive_commit_floor_bytes=None,
    interactive_policy=None,
    progress_callback=None,
    residency_callback=None,
    physical_residency_factory=None,
    recipe_startup_cutoffs=None,
    comparison_saved_policy=None,
):
    """Guard startup and optional bounded callback; always retire the owned Job."""
    if (
        interactive_physical_ram_floor_bytes is not None
        or interactive_commit_floor_bytes is not None
        or interactive_policy is not None
    ) and (action_timeout is not None or "benchmark_guard" in plan):
        raise GuardError("Interactive RAM policy cannot override a bounded benchmark")
    if comparison_saved_policy is not None:
        if (
            not isinstance(comparison_saved_policy, dict)
            or not callable(ready_action)
            or type(action_timeout) is not int
            or not 60 <= action_timeout <= 3600
            or extra_startup_reserve is not True
            or require_dedicated_vram_reserve is not True
            or limit_shared_gpu_growth is not True
            or physical_ram_floor_gib != 5
            or interactive_policy is not None
            or interactive_physical_ram_floor_bytes is not None
            or interactive_commit_floor_bytes is not None
        ):
            raise GuardError(
                "Host-RAM comparison requires an unchanged bounded strict guard"
            )
        from host_ram_comparison_policy import HostRamComparisonPolicy

        comparison_saved_policy = dict(comparison_saved_policy)
    ram_floor = (
        physical_ram_floor_gib * GIB
        if interactive_physical_ram_floor_bytes is None
        else interactive_physical_ram_floor_bytes
    )
    if interactive_policy is not None:
        from interactive_guard_settings import resolve

        interactive_policy = resolve(
            interactive_policy, require_dedicated_vram_reserve, limit_shared_gpu_growth
        )
        ram_floor = interactive_policy["ram_stop_bytes"]
    if recipe_startup_cutoffs is not None and (
        interactive_policy is None
        or not isinstance(recipe_startup_cutoffs, dict)
        or recipe_startup_cutoffs.keys() != set(HOST_HEADROOM_FIELDS)
        or any(
            type(value) is not int or value <= 0
            for value in recipe_startup_cutoffs.values()
        )
    ):
        raise GuardError(
            "Recipe startup cutoffs require guarded interactive RAM and commit limits"
        )
    report = {
        "plan": plan,
        "samples": [],
        "status": "preflight",
        "retired": False,
        "spawn_attempted": False,
        "dedicated_vram_reserve_bytes": GIB if require_dedicated_vram_reserve else 0,
        "shared_gpu_growth_limit_enabled": limit_shared_gpu_growth,
        "physical_ram_early_stop_gib": ram_floor / GIB,
        "physical_ram_early_stop_bytes": ram_floor,
        "commit_early_stop_bytes": (
            interactive_commit_floor_bytes
            if interactive_commit_floor_bytes is not None
            else 5 * GIB
        ),
        "startup_commit_admission_bytes": (
            interactive_commit_floor_bytes
            if interactive_commit_floor_bytes is not None
            else (8 if extra_startup_reserve else 5) * GIB
        ),
    }
    if interactive_policy is not None:
        report.update(
            effective_interactive_policy=dict(interactive_policy),
            dedicated_vram_reserve_bytes=interactive_policy[
                "dedicated_vram_reserve_bytes"
            ],
            shared_gpu_growth_limit_enabled=interactive_policy[
                "shared_gpu_growth_enabled"
            ],
            commit_early_stop_bytes=interactive_policy["commit_stop_bytes"],
            startup_commit_admission_bytes=interactive_policy["commit_admission_bytes"],
        )
    if recipe_startup_cutoffs is not None:
        report["recipe_startup_cutoffs"] = dict(recipe_startup_cutoffs)
    policy_options = {
        "require_dedicated_vram_reserve": require_dedicated_vram_reserve,
        "limit_shared_gpu_growth": limit_shared_gpu_growth,
        "physical_ram_floor_gib": physical_ram_floor_gib,
        "interactive_physical_ram_floor_bytes": interactive_physical_ram_floor_bytes,
        "interactive_commit_floor_bytes": interactive_commit_floor_bytes,
        "interactive_policy": interactive_policy,
    }
    if comparison_saved_policy is not None:
        report["comparison_saved_policy"] = dict(comparison_saved_policy)

    def make_policy(sample, now):
        if comparison_saved_policy is not None:
            return HostRamComparisonPolicy(
                sample, now, saved_policy=comparison_saved_policy
            )
        return Policy(sample, now, **policy_options)

    def check_policy(policy, sample, now, **options):
        verdict = policy.check(sample, now, **options)
        if comparison_saved_policy is not None and verdict:
            report["comparison_guard_refusals"] = dict(verdict)
            return "; ".join(f"{name}: {reason}" for name, reason in verdict.items())
        return verdict

    process = owner = physical_residency = None
    ended = threading.Event()
    samples = queue.Queue(maxsize=1)
    mapped_reads = threading.Event()
    copied_allocation = (plan.get("allocation_capabilities") or {}).get(
        "physical_residency_adapter"
    ) == COPIED_RESIDENCY_ADAPTER
    copied_control_enabled = (
        copied_allocation
        and interactive_policy is not None
        and interactive_policy["adaptive_residency_enabled"]
        and interactive_policy["physical_residency_headroom_bytes"] > 0
    )
    errors = queue.Queue()
    telemetry_thread = None
    fatal_samples = []
    telemetry_reader = [None]
    action_thread = None
    action_done = threading.Event()
    action_result = {}
    action_started = None
    extra_logs = [Path(p) for p in plan.get("guard_log_paths", [])]
    if any(p.resolve().parent != output.resolve() for p in extra_logs):
        raise GuardError("Additional native log outside owned run directory")
    log_observer = None
    if (
        interactive_policy is not None
        and interactive_policy["adaptive_residency_enabled"]
    ):
        from native_log_observer import NativeLogObserver

        log_observer = NativeLogObserver(
            [output / "stdout.log", output / "stderr.log", *extra_logs],
            observe_allocations,
        )

    def read_logs():
        if log_observer is not None:
            text = log_observer.read()
            report["log_observation"] = log_observer.snapshot()
            return text
        paths = [output / "stdout.log", output / "stderr.log", *extra_logs]
        if any(p.exists() and p.stat().st_size > 8 * 2**20 for p in paths):
            raise GuardError("Bounded log limit")
        return "\n".join(
            p.read_text(errors="replace")[: 8 * 2**20] for p in paths if p.exists()
        )

    def act():
        try:
            action_result["result"] = ready_action()
        except BaseException as e:
            action_result["error"] = str(e)
        finally:
            action_done.set()

    def collect():
        telemetry = None
        try:
            telemetry = telemetry_factory()
            telemetry_reader[0] = telemetry
            worker_policy = None
            while not ended.is_set():
                s = telemetry.sample()
                if worker_policy is None:
                    worker_policy = make_policy(s, clock())
                reason = check_policy(
                    worker_policy, s, clock(), mapped_file_reads=mapped_reads.is_set()
                )
                if reason:
                    if worker_policy.violation:
                        report["violation"] = dict(worker_policy.violation)
                    fatal_samples.append(s)
                    errors.put(reason)
                try:
                    samples.put_nowait(s)
                except queue.Full:
                    try:
                        samples.get_nowait()
                    except queue.Empty:
                        pass
                    samples.put_nowait(s)
                if reason:
                    return
                ended.wait(INTERVAL)
        except BaseException as e:
            errors.put(str(e))
        finally:
            if telemetry:
                telemetry.close()

    def next_sample(initial=False):
        if not errors.empty():
            raise GuardError(errors.get())
        try:
            s = samples.get(timeout=INITIAL_TELEMETRY_TIMEOUT if initial else MAX_AGE)
        except queue.Empty:
            if not errors.empty():
                raise GuardError(errors.get())
            raise GuardError(
                "Required telemetry watchdog timeout at "
                + str(getattr(telemetry_reader[0], "stage", "unknown"))
            )
        if not errors.empty():
            raise GuardError(errors.get())
        Policy.validate(s, clock())
        report["samples"].append(s)
        if interactive_policy is not None:
            warnings = report.setdefault("nonfatal_events", [])
            for event in s["new_errors"]:
                if nonfatal_interactive_event(event) and event not in warnings:
                    warnings.append(dict(event))
                    if len(warnings) > 64:
                        del warnings[0]
                        report["nonfatal_events_truncated"] = True
        extrema = report.setdefault("host_extrema", {})
        values = {
            "min_available_ram": s["available_ram"],
            "min_commit_headroom": s["commit_limit"] - s["committed"],
            "peak_gpu_dedicated": s["gpu_dedicated"],
            "peak_gpu_shared": s["gpu_shared"],
        }
        for k, v in values.items():
            extrema[k] = (min if k.startswith("min_") else max)(extrema.get(k, v), v)
        if sample_limit and len(report["samples"]) > sample_limit:
            del report["samples"][:-sample_limit]
            report["sample_history_truncated"] = True
        return s

    def admission_reason(s, phase):
        reason = check_policy(
            policy,
            s,
            clock(),
            admission=extra_startup_reserve or interactive_policy is not None,
        )
        if reason and policy.violation:
            report["violation"] = dict(policy.violation)
        return reason

    def check_recipe_headroom(phase):
        if recipe_startup_cutoffs is None:
            return
        try:
            headroom = fresh_host_headroom(host_memory_sample(), clock())
        except (OSError, ValueError) as error:
            raise GuardError(f"{phase}: {error}") from error
        for field, available, setting, resource in zip(
            HOST_HEADROOM_FIELDS,
            headroom,
            ("ram_admission_bytes", "commit_admission_bytes"),
            ("physical RAM", "commit headroom"),
        ):
            if available < interactive_policy[setting]:
                report["violation"] = dict(
                    setting=setting,
                    observed_bytes=available,
                    limit_bytes=interactive_policy[setting],
                )
                raise GuardError(f"{phase}: {resource} admission/early-stop limit")
            if available < recipe_startup_cutoffs[field]:
                raise GuardError(
                    f"{phase}: {resource} below the selected load recipe cutoff "
                    f"({available} < {recipe_startup_cutoffs[field]} bytes)"
                )

    def progress(value):
        if value != report.get("load_progress"):
            report["load_progress"] = dict(value)
            if progress_callback is not None:
                progress_callback(dict(value))

    def publish_residency():
        if policy.residency is None:
            return
        report["residency"] = dict(policy.residency.current)
        control = report.get("physical_residency")
        if control is not None:
            report["residency"]["physical_residency"] = control
            if control.get("state") == "unsupported":
                report["residency"]["message"] += " " + control["unavailable_reason"]
            else:
                cap = control["effective_maximum_working_set_bytes"]
                description = (
                    f"{cap / 2**20:.0f} MiB" if cap is not None else "OS default"
                )
                report["residency"]["message"] += (
                    f" Physical residency: {description}; target free RAM {control['target_free_ram_bytes'] / 2**20:.0f} MiB (not guaranteed)."
                )
        if residency_callback is not None:
            residency_callback(report["residency"])

    try:
        progress(
            dict(
                phase="telemetry",
                label="Checking system telemetry and admission",
                fraction=None,
                source="guard",
            )
        )
        telemetry_thread = threading.Thread(target=collect, daemon=True)
        telemetry_thread.start()
        first = next_sample(initial=True)
        report["baseline_sample"] = dict(first)
        policy = make_policy(first, clock())
        reason = admission_reason(first, "initial")
        if reason:
            raise GuardError(reason)
        if interactive_policy is not None:
            from physical_residency import startup_residency_window

            window = startup_residency_window(plan, interactive_policy)
            if window is not None:
                current = first
                while not window.observe(current, clock()):
                    report["startup_residency"] = window.snapshot()
                    progress(
                        dict(
                            phase="waiting",
                            label="Waiting for RAM to settle before starting the model",
                            fraction=None,
                            source="guard",
                        )
                    )
                    current = next_sample()
                    reason = admission_reason(current, "startup_settle")
                    if reason:
                        raise GuardError(reason)
                report["startup_residency"] = window.snapshot()
        check_recipe_headroom("Before ownership")
        owner = owner_factory()
        progress(
            dict(
                phase="starting",
                label="Starting the model backend",
                fraction=None,
                source="guard",
            )
        )
        stdout = output / "stdout.log"
        stderr = output / "stderr.log"
        with stdout.open("xb") as out, stderr.open("xb") as err:
            report["spawn_attempted"] = True
            process = popen(
                [plan["exe"], *plan["argv"]],
                cwd=plan.get("cwd") or ROOT,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                creationflags=0x4 | 0x08000000,
                env=environment if environment is not None else os.environ.copy(),
            )  # CREATE_SUSPENDED, CREATE_NO_WINDOW
            owner.attach(process)
            if not owner.contains(process):
                raise GuardError("Child not in private Job")
            record = identity(process, plan["exe"], plan["argv"])
            verify_identity(record, process, plan["exe"], plan["argv"])
            report["ownership"] = record

            def verify_residency_owner():
                verify_identity(record, process, plan["exe"], plan["argv"])
                if not owner.contains(process):
                    raise GuardError(
                        "Physical residency target is not in the private Job"
                    )

            if interactive_policy is not None and not copied_allocation:
                if physical_residency_factory is None:
                    from physical_residency import create_physical_residency

                    physical_residency_factory = create_physical_residency
                physical_residency = physical_residency_factory(
                    plan, interactive_policy, process, verify_residency_owner
                )
            # Re-check telemetry after setup, still before any model instruction executes.
            before_resume = next_sample()
            reason = admission_reason(before_resume, "pre_resume")
            if reason:
                raise GuardError(reason)
            if physical_residency is not None:
                mem = psutil.Process(process.pid).memory_info()
                report["physical_residency"] = physical_residency.prepare_start(
                    before_resume, mem._asdict(), clock()
                )
            check_recipe_headroom("Before resume")
            psutil.Process(process.pid).resume()
            started = clock()
            report["status"] = "starting"
            while True:
                s = next_sample()
                reason = check_policy(
                    policy, s, clock(), mapped_file_reads=mapped_reads.is_set()
                )
                if reason:
                    if policy.violation:
                        report["violation"] = dict(policy.violation)
                    raise GuardError(reason)
                verify_identity(record, process, plan["exe"], plan["argv"])
                if process.poll() is not None:
                    raise GuardError("Child exited before controlled retirement")
                mem = psutil.Process(process.pid).memory_info()
                s["owned_process_memory"] = mem._asdict()
                if physical_residency is not None:
                    report["physical_residency"] = physical_residency.observe(
                        s, mem._asdict(), clock()
                    )
                publish_residency()
                # vms on psutil Windows is private commitment, not reserved VA size.
                if action_started is None and startup_expired(started, clock()):
                    raise GuardError("Explicit startup timeout")
                if (
                    action_started is not None
                    and action_timeout is not None
                    and clock() - action_started >= action_timeout
                ):
                    raise GuardError("Bounded inference timeout")
                logs = read_logs()
                report["allocations"] = (
                    log_observer.allocations
                    if log_observer is not None
                    else observe_allocations(logs)
                )
                if action_started is None:
                    progress(observe_load_progress(logs))
                if mapped_read_evidence(plan, report["allocations"]):
                    mapped_reads.set()
                    report["paging_classification"] = (
                        "Confirmed CyberTiel mmap: read faults alone are not pagefile-pressure evidence; require sustained writes; RAM/commit/GPU/error stops unchanged"
                    )
                if report["allocations"]["native_errors"]:
                    raise GuardError("New native error")
                if action_started is not None:
                    if action_done.is_set():
                        report["action"] = action_result
                        if "error" in action_result:
                            raise GuardError(action_result["error"])
                        report["status"] = "bounded_inference_completed"
                        break
                    continue
                connection = http.client.HTTPConnection(
                    "127.0.0.1", plan.get("port", PORT), timeout=0.15
                )
                try:
                    connection.request("GET", "/health")
                    r = connection.getresponse()
                    native_ready = (
                        r.status == 200
                        and json.loads(r.read(4096)).get("status") == "ok"
                    )
                except (OSError, ValueError, http.client.HTTPException):
                    continue
                finally:
                    connection.close()
                if not native_ready:
                    continue
                if copied_control_enabled:
                    verify_residency_owner()
                    # Health can follow the loader's last log write between polls.
                    # Make one more bounded read; never wait or guess the mode.
                    read_logs()
                    report["allocations"] = log_observer.allocations
                    if report["allocations"]["native_errors"]:
                        raise GuardError("New native error")
                    if report["allocations"]["copied_loader_confirmed"]:
                        from physical_residency import create_ready_physical_residency

                        physical_residency = create_ready_physical_residency(
                            plan,
                            interactive_policy,
                            process,
                            verify_residency_owner,
                            native_ready=True,
                            resolved_load_mode="none",
                        )
                        report["physical_residency"] = physical_residency.snapshot()
                    else:
                        report["physical_residency"] = dict(
                            adapter=COPIED_RESIDENCY_ADAPTER,
                            state="unsupported",
                            supported=False,
                            enabled=False,
                            active=False,
                            reason="native_copy_mode_unconfirmed",
                            observed_load_mode=report["allocations"][
                                "resolved_load_mode"
                            ],
                            unavailable_reason="Native logs did not confirm load mode none at readiness; RAM control is inactive.",
                            verified_adjustments=0,
                        )
                    publish_residency()
                elif physical_residency is not None:
                    physical_residency.mark_ready()
                report["ready_seconds"] = clock() - started
                progress(
                    dict(
                        phase="ready",
                        label="Model ready",
                        fraction=1.0,
                        source="native_health",
                    )
                )
                if ready_action is None:
                    report["status"] = "ready_no_inference"
                    break
                action_started = clock()
                action_thread = threading.Thread(target=act, daemon=True)
                action_thread.start()
    except BaseException as e:
        report["status"] = "stopped"
        report["reason"] = str(e)
    finally:
        # Guard remains running until exact owned retirement is confirmed.
        if process and owner:
            try:
                owner.retire(process)
                report["retired"] = True
            except BaseException as e:
                report["retirement_error"] = str(e)
        if action_thread:
            action_thread.join(timeout=2)
            report["action_worker_retired"] = not action_thread.is_alive()
            report["action"] = action_result
            if action_thread.is_alive():
                report["retirement_error"] = (
                    "Inference worker still active after owned Job retirement"
                )
        ended.set()
        if telemetry_thread:
            telemetry_thread.join(timeout=2)
        if telemetry_thread:
            report["telemetry_worker_retired"] = not telemetry_thread.is_alive()
        if physical_residency is not None:
            try:
                physical_residency.close()
            except OSError as error:
                report["physical_residency_close_error"] = str(error)
        for s in fatal_samples:
            if s not in report["samples"]:
                report["samples"].append(s)
            extrema = report.setdefault("host_extrema", {})
            values = {
                "min_available_ram": s["available_ram"],
                "min_commit_headroom": s["commit_limit"] - s["committed"],
                "peak_gpu_dedicated": s["gpu_dedicated"],
                "peak_gpu_shared": s["gpu_shared"],
            }
            for k, v in values.items():
                extrema[k] = (min if k.startswith("min_") else max)(
                    extrema.get(k, v), v
                )
        if fatal_samples:
            report["abort_sample"] = fatal_samples[-1]
        report["telemetry_errors"] = list(errors.queue)
        if owner:
            owner.close()
        if output.exists():
            try:
                text = read_logs()
                report["allocations"] = (
                    log_observer.allocations
                    if log_observer is not None
                    else observe_allocations(text)
                )
            except (GuardError, OSError, RuntimeError) as e:
                report["log_error"] = str(e)
        if output.exists():
            (output / "result.json").write_text(json.dumps(report, indent=2))
    return report


def preflight_host(controller_pid=None):
    if os.name != "nt":
        raise GuardError("Windows-only executable")
    if controller_pid is not None:
        this = psutil.Process()
        if controller_pid != this.pid or not any(
            Path(x).name == "model_controller.py" for x in this.cmdline()
        ):
            raise GuardError("Only the current owned controller may admit its backend")
    studio_present = False
    for p in psutil.process_iter(["name", "cmdline"]):
        name = (p.info["name"] or "").lower()
        cmd = p.info.get("cmdline") or []
        if name in ("python.exe", "pythonw.exe") and p.info.get("cmdline") is None:
            raise GuardError("Python/controller activity identity unavailable")
        if name == "lm studio.exe":
            studio_present = True
        controller = name in ("python.exe", "pythonw.exe") and any(
            Path(x).name == "model_controller.py" for x in cmd
        )
        if name in (
            "llama-server.exe",
            "ollama.exe",
            "strata.exe",
            "strata-vision.exe",
            "strata-vision-hip.exe",
        ) or (controller and p.pid != controller_pid):
            raise GuardError("Existing model/controller process present; preserved")
    if studio_present:
        # Read-only existing API. Never invoke lms: its inventory may start a service.
        c = None
        try:
            c = http.client.HTTPConnection("127.0.0.1", 1234, timeout=0.5)
            c.request("GET", "/api/v1/models")
            r = c.getresponse()
            if r.status != 200:
                raise GuardError("LM Studio residency cannot be established")
            models = json.loads(r.read(1024 * 1024))["models"]
            if (
                not isinstance(models, list)
                or any(
                    not isinstance(m, dict)
                    or not isinstance(m.get("loaded_instances"), list)
                    for m in models
                )
                or any(m["loaded_instances"] for m in models)
            ):
                raise GuardError("LM Studio model residency present/unknown; preserve")
        except (OSError, ValueError, KeyError) as e:
            raise GuardError("LM Studio residency unknown; no CLI fallback") from e
        finally:
            if c:
                c.close()
    owned_listener = False
    for conn in psutil.net_connections(kind="tcp"):
        if conn.status == psutil.CONN_LISTEN and conn.laddr.port in (8082, 19082, PORT):
            if (
                controller_pid is not None
                and conn.laddr.port == 8082
                and conn.pid == controller_pid
            ):
                owned_listener = True
                continue
            raise GuardError(
                "Existing listener on protected/diagnostic port; preserved"
            )
    if controller_pid is not None and not owned_listener:
        raise GuardError("Current controller endpoint ownership unavailable")
    for port in (8082, 19082, PORT):
        if port == 8082 and owned_listener:
            continue
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            raise GuardError("Port occupied/unknown: " + str(port))
        finally:
            s.close()
    # Only the named GPU is used; no inherited setting may silently alter allocation.
    for k in os.environ:
        if k.startswith("LLAMA_ARG_"):
            raise GuardError("Inherited llama argument override present")
    for key in ("TEMP", "TMP", "TMPDIR"):
        if not os.environ.get(key) or not Path(
            os.environ[key]
        ).resolve().is_relative_to(Path(r"D:\Codex\strata").resolve()):
            raise GuardError("Process temporary directory outside owned root")


def preflight(plan, controller_pid=None):
    preflight_host(controller_pid)
    expected_engine = "da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036"
    from nvidia_models import GUARDED_KINDS

    # every reviewed NVIDIA declaration, not a list of model names
    nvidia_kind = plan.get("artifact_kind") in GUARDED_KINDS.values()
    if plan.get("artifact_kind") == "qwen4-35b-a3b-v1":
        from qwen4_runtime import verify_engine as verify_qwen4_engine

        expected_engine = verify_qwen4_engine(plan)
    if plan.get("artifact_kind") in (
        "agentic9b-q8-screen-v1",
        "ornith9b-conservative-v1",
    ):
        from agentic9b_runtime import verify_engine

        expected_engine = verify_engine(plan)
    if nvidia_kind:
        from nvidia_models import LLAMACPP_VARIANTS

        pin = LLAMACPP_VARIANTS.get(plan.get("runtime_package") or "")
        if pin is None or plan.get("exe_sha256") != pin["exe_sha256"]:
            raise GuardError("NVIDIA guarded plan does not name a reviewed CUDA package")
        expected_engine = pin["exe_sha256"]
    if hashlib.sha256(Path(plan["exe"]).read_bytes()).hexdigest() != expected_engine:
        raise GuardError("Installed executable identity differs")
    device = subprocess.run(
        [plan["exe"], "--list-devices"],
        capture_output=True,
        text=True,
        timeout=30,
        creationflags=0x08000000,
    )
    if nvidia_kind:
        identity = plan.get("adapter_identity")
        if not isinstance(identity, dict):
            identity = {}
        name = identity.get("name")
        device_name = plan.get("device")
        if not name or not device_name:
            raise GuardError("NVIDIA guarded plan lacks an adapter identity")
        if device.returncode or not re.search(
            re.escape(device_name) + r":\s+" + re.escape(name) + r"\s+\(",
            device.stdout + device.stderr,
        ):
            raise GuardError(
                device_name + " cannot be matched to the declared NVIDIA adapter"
            )
        plan["device_preflight"] = device_name + ": " + name + " (enumeration only)"
    elif device.returncode or not re.search(
        r"Vulkan0:\s+AMD Radeon RX 7900 XT\s+\(", device.stdout + device.stderr
    ):
        raise GuardError("Vulkan0 cannot be matched to the monitored RX7900XT")
    else:
        plan["device_preflight"] = "Vulkan0: AMD Radeon RX 7900 XT (enumeration only)"
    verify_artifact(plan)
    for key in ("TEMP", "TMP", "TMPDIR"):
        if not os.environ.get(key) or not Path(
            os.environ[key]
        ).resolve().is_relative_to(Path(r"D:\Codex\strata").resolve()):
            raise GuardError("Process temporary directory outside owned root")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute-after-review", action="store_true")
    parser.add_argument("--probe-telemetry", action="store_true")
    options = parser.parse_args()
    plan = load_plan()
    if options.execute_after_review and options.probe_telemetry:
        parser.error("Choose one mode")
    if options.probe_telemetry:
        reader = NativeTelemetry()
        try:
            sample = reader.sample()
            policy = Policy(sample, time.monotonic())
            print(
                json.dumps(
                    {
                        "sample": sample,
                        "admission_stop_reason": policy.check(
                            sample, time.monotonic(), admission=True
                        ),
                    }
                )
            )
        finally:
            reader.close()
        return
    if not options.execute_after_review:
        print(json.dumps({"mode": "plan_only_no_process_started", **plan}, indent=2))
        return
    preflight(plan)
    output = ROOT / "no-repack-guarded-diagnostic"
    output.mkdir(exist_ok=False)  # one reviewed attempt; never overwrite witnesses
    report = run_guard(plan, output)
    print(json.dumps(report, indent=2))
    if report["status"] != "ready_no_inference" or not report["retired"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
