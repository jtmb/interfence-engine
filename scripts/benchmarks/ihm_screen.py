"""Guarded IHM Phase 2 screening runner for one llama-server configuration.

Launches one llama-server on an isolated localhost port, sends frozen requests,
and records load time, server timings, correctness, RAM/VRAM and retirement.

Guards (never weakened to obtain a number):
- refuses when the controller's private backend port (19082) or the screening
  port is already listening, so it never runs beside another model server;
- refuses when available RAM at admission is below ``--admit-ram-mib``;
- a watchdog samples available RAM every 0.25 s and kills the server when it
  falls below the saved interactive floor (``--floor-ram-mib``, default 200);
- the server is always terminated and its port verified closed in ``finally``.
Raw output goes under the artifact root; nothing is overwritten.
"""

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
from artifact_root import ensure_owned_root, require_owned  # noqa: E402

CONTROLLER_BACKEND_PORT = 19082
MIB = 2**20

# Frozen screening prompts: (id, user message, max_tokens, exact answer check)
PROMPTS = {
    "arith": ("What is 17 * 23? Reply with only the number.", 2048, r"(?<!\d)391(?!\d)"),
    "code": ("Write a Python function `is_prime(n: int) -> bool` that returns True for prime numbers. "
             "Reply with only one Python code block.", 4096, r"def is_prime\(n"),
    "recall": (None, 2048, None),  # built at runtime: filler with a code at a fixed depth
    # the frozen Pelican prompt and 8192-token cap of pelican_decode.py; the regex only checks
    # that an SVG closed - pelican_decode.verified_svg is the real validity check
    "pelican": ("Generate an SVG of a pelican riding a bicycle", 8192, r"</svg>"),
}
NEEDLE = "ZX-4471-QK"


def performance_info():
    """System memory counters in MiB from GetPerformanceInfo (Windows), else {}."""
    if os.name != "nt":
        return {}
    import ctypes
    from ctypes import wintypes

    class PERFORMANCE_INFORMATION(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("CommitTotal", ctypes.c_size_t), ("CommitLimit", ctypes.c_size_t),
                    ("CommitPeak", ctypes.c_size_t), ("PhysicalTotal", ctypes.c_size_t),
                    ("PhysicalAvailable", ctypes.c_size_t), ("SystemCache", ctypes.c_size_t),
                    ("KernelTotal", ctypes.c_size_t), ("KernelPaged", ctypes.c_size_t),
                    ("KernelNonpaged", ctypes.c_size_t), ("PageSize", ctypes.c_size_t),
                    ("HandleCount", wintypes.DWORD), ("ProcessCount", wintypes.DWORD),
                    ("ThreadCount", wintypes.DWORD)]

    info = PERFORMANCE_INFORMATION()
    info.cb = ctypes.sizeof(info)
    if not ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(info), info.cb):
        return {}
    page = info.PageSize
    return {k: getattr(info, k) * page // MIB for k in
            ("CommitTotal", "CommitLimit", "PhysicalAvailable", "SystemCache", "KernelPaged", "KernelNonpaged")}


def saved_residency_policy():
    """The saved interactive guard values (read-only); documented defaults when none are saved."""
    import interactive_guard_settings
    return interactive_guard_settings.load()["values"]


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def vram_used_mib():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=15).stdout.strip().splitlines()
        return int(out[0])
    except Exception:
        return None


def gpu_process_memory_mib(pid):
    """Dedicated and shared (system-memory) GPU usage of one process from the WDDM counters, or None.

    Shared usage is where the driver places allocations that do not fit in dedicated VRAM.
    """
    if os.name != "nt" or not pid:
        return None
    script = ("$s=(Get-Counter -ErrorAction SilentlyContinue "
              f"'\\GPU Process Memory(pid_{int(pid)}_*)\\Dedicated Usage',"
              f"'\\GPU Process Memory(pid_{int(pid)}_*)\\Shared Usage').CounterSamples;"
              "$d=($s|?{$_.Path -like '*dedicated usage'}|Measure-Object CookedValue -Sum).Sum;"
              "$h=($s|?{$_.Path -like '*shared usage'}|Measure-Object CookedValue -Sum).Sum;"
              "\"$d $h\"")
    try:
        out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], capture_output=True,
                             text=True, timeout=30).stdout.split()
        return {"dedicated_mib": int(float(out[0])) // MIB, "shared_mib": int(float(out[1])) // MIB}
    except Exception:
        return None


def recall_prompt(tokens_target):
    """Synthetic log haystack of roughly ``tokens_target`` tokens with the needle at 70% depth."""
    line = "2026-12-12T10:{m:02d}:{s:02d} worker-{w} status=ok latency_ms={l} queue={q}\n"
    lines, i = [], 0
    approx_tokens_per_line = 30
    total = max(1, tokens_target // approx_tokens_per_line)
    for i in range(total):
        lines.append(line.format(m=(i // 60) % 60, s=i % 60, w=i % 17, l=(i * 37) % 900, q=(i * 13) % 50))
        if i == int(total * 0.7):
            lines.append("2026-12-12T11:00:00 security audit code=" + NEEDLE + " recorded\n")
    return ("Below is a service log. Find the security audit code and reply with only that code.\n\n"
            + "".join(lines))


class Watchdog(threading.Thread):
    def __init__(self, process, floor_bytes, residency_policy=None, commit_floor_bytes=0):
        super().__init__(daemon=True)
        self.process, self.floor, self.commit_floor = process, floor_bytes, commit_floor_bytes
        self.residency = None
        self.residency_error = None
        if residency_policy is not None:
            # the controller's adaptive working-set bound for the owned backend; the RAM stop floor is unchanged
            from physical_residency import OwnedWorkingSetControl

            def verify_owned():
                if self.process.poll() is not None:
                    raise RuntimeError("backend process is not running")

            self.residency = OwnedWorkingSetControl(process, residency_policy, verify_owned)
        self.min_available = psutil.virtual_memory().available
        self.peak_private = 0
        self.tripped = None
        self.stop_event = threading.Event()
        self.timeline = []  # (seconds, available MiB, server private MiB, server working set MiB) per second
        self.ring = []  # the last 40 fast samples (0.25 s) with system counters, kept for a guard stop
        self.start_time = time.time()

    def run(self):
        proc = psutil.Process(self.process.pid)
        last = -1.0
        while not self.stop_event.is_set() and self.process.poll() is None:
            available = psutil.virtual_memory().available
            self.min_available = min(self.min_available, available)
            private = rss = None
            try:
                info = proc.memory_info()
                private, rss = info.private, info.rss
                self.peak_private = max(self.peak_private, private)
            except psutil.Error:
                pass
            now = time.time() - self.start_time
            perf = performance_info()
            self.ring.append((round(now, 2), available // MIB, (private or 0) // MIB, (rss or 0) // MIB, perf))
            del self.ring[:-40]
            if self.residency is not None and rss is not None and perf and self.residency_error is None:
                sample = {"available_ram": available, "commit_limit": perf["CommitLimit"] * MIB,
                          "committed": perf["CommitTotal"] * MIB, "pages_input": 0, "pages_output": 0,
                          "at": time.time()}
                try:
                    self.residency.observe(sample, {"wset": rss}, now)
                except Exception as exc:  # report, keep the RAM stop guard running
                    self.residency_error = repr(exc)
            reason = None
            if now - last >= 1.0:
                self.timeline.append((round(now, 1), available // MIB, (private or 0) // MIB, (rss or 0) // MIB))
                last = now
                if listening(CONTROLLER_BACKEND_PORT):
                    reason = "controller_backend_started"  # one model server at a time
            if available < self.floor:
                reason = "ram_floor"
            elif perf and self.commit_floor and (perf["CommitLimit"] - perf["CommitTotal"]) * MIB < self.commit_floor:
                reason = "commit_floor"
            if reason:
                self.process.kill()
                holders = []
                for other in psutil.process_iter(["pid", "name"]):
                    try:
                        held = other.memory_info().private
                    except psutil.Error:
                        continue
                    if held > 400 * MIB:
                        holders.append((other.info["pid"], other.info["name"], held // MIB))
                self.tripped = {"reason": reason, "available_bytes": available,
                                "commit_headroom_mib": (perf["CommitLimit"] - perf["CommitTotal"]) if perf else None,
                                "at_s": round(time.time() - self.start_time, 1),
                                "last_10s": list(self.ring),
                                "server_private_mib": (private or 0) // MIB,
                                "large_private_holders_mib": sorted(holders, key=lambda h: -h[2])[:8]}
                return
            time.sleep(0.25)


def request(port, messages, max_tokens, timeout, extra):
    body = {"messages": messages, "max_tokens": max_tokens, "temperature": 0, "top_k": 1, "seed": 42,
            "cache_prompt": False}
    body.update(extra)
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    start = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as response:
        data = json.loads(response.read())
    data["_wall_s"] = time.time() - start
    return data


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--name", required=True, help="descriptive run name")
    p.add_argument("--exe", required=True, type=Path)
    p.add_argument("--model", required=True, type=Path, help="first GGUF shard")
    p.add_argument("--ctx", type=int, default=8192)
    p.add_argument("--port", type=int, default=18082)
    p.add_argument("--prompts", default="arith,code")
    p.add_argument("--recall-tokens", type=int, default=0, help="add a recall prompt of about N tokens")
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--admit-ram-mib", type=int, default=2048)
    p.add_argument("--floor-ram-mib", type=int, default=200)
    p.add_argument("--load-timeout", type=int, default=900)
    p.add_argument("--request-timeout", type=int, default=1800)
    p.add_argument("--request-extra", default="{}", help="JSON merged into each request body")
    p.add_argument("--wait-quiet-minutes", type=float, default=0,
                   help="before admission, wait up to N minutes for no build processes (other work is never stopped)")
    p.add_argument("--quiet-processes", default="cargo.exe,rustc.exe,link.exe,cl.exe,nvcc.exe,msbuild.exe")
    p.add_argument("--residency", action="store_true",
                   help="attach the saved interactive adaptive working-set control (pageable buffers only)")
    p.add_argument("server_args", nargs=argparse.REMAINDER, help="after --, extra llama-server arguments")
    a = p.parse_args(argv)
    server_args = [x for x in a.server_args if x != "--"]

    if a.port == CONTROLLER_BACKEND_PORT:
        raise SystemExit("--port must not be the controller's private backend port")
    saved = saved_residency_policy()
    if a.floor_ram_mib * MIB < saved["ram_stop_bytes"]:
        raise SystemExit("--floor-ram-mib is below the saved interactive RAM stop; guards are never weakened")
    if a.admit_ram_mib < a.floor_ram_mib:
        raise SystemExit("--admit-ram-mib must be at least the RAM floor")
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out = require_owned(ensure_owned_root() / "ihm-phase2" / f"{stamp}_{a.name}")
    out.mkdir(parents=True)
    report = {"name": a.name, "run_id": out.name, "exe": str(a.exe), "model": str(a.model), "ctx": a.ctx,
              "server_args": server_args, "prompts": [], "stopped_by_guard": None,
              "guards": {"ram_floor_bytes": a.floor_ram_mib * MIB, "admission_bytes": a.admit_ram_mib * MIB,
                         "commit_floor_bytes": saved["commit_stop_bytes"],
                         "saved_ram_stop_bytes": saved["ram_stop_bytes"],
                         "controller_backend_port_watched": CONTROLLER_BACKEND_PORT,
                         "wait_quiet_minutes": a.wait_quiet_minutes, "residency": a.residency},
              "environment": {k: os.environ.get(k) for k in ("LLAMA_LAZY_RELEASE", "CUDA_CACHE_MAXSIZE",
                                                                      "LLAMA_DIO_MAP_HOST", "GGML_CUDA_REGISTER_HOST",
                                                                      "LLAMA_RS_OFFLOAD")},
              "correctness_check": "regex on the final answer (code is not executed)"}

    if listening(CONTROLLER_BACKEND_PORT) or listening(a.port):
        report["refused"] = "a model server port is already listening"
        (out / "result.json").write_text(json.dumps(report, indent=2))
        raise SystemExit(report["refused"])
    if a.wait_quiet_minutes > 0:
        names = {n.strip().lower() for n in a.quiet_processes.split(",") if n.strip()}
        waited_from, quiet_since = time.time(), None
        while time.time() - waited_from < a.wait_quiet_minutes * 60:
            busy = sorted({q.info["name"] for q in psutil.process_iter(["name"])
                           if (q.info["name"] or "").lower() in names})
            quiet = not busy and psutil.virtual_memory().available >= a.admit_ram_mib * MIB
            quiet_since = (quiet_since or time.time()) if quiet else None
            if quiet_since and time.time() - quiet_since >= 30:
                break
            time.sleep(5)
        report["quiet_wait_s"] = round(time.time() - waited_from, 1)
        report["quiet_reached"] = bool(quiet_since and time.time() - quiet_since >= 30)
    available = psutil.virtual_memory().available
    report["admission_available_bytes"] = available
    report["vram_before_mib"] = vram_used_mib()
    perf = performance_info()
    report["admission_commit_headroom_mib"] = (perf["CommitLimit"] - perf["CommitTotal"]) if perf else None
    if perf and (perf["CommitLimit"] - perf["CommitTotal"]) * MIB < saved["commit_stop_bytes"]:
        report["refused"] = "commit headroom below the saved commit stop"
        (out / "result.json").write_text(json.dumps(report, indent=2))
        raise SystemExit(report["refused"])
    if available < a.admit_ram_mib * MIB:
        report["refused"] = "available RAM below admission"
        (out / "result.json").write_text(json.dumps(report, indent=2))
        raise SystemExit(report["refused"])

    command = [str(a.exe), "-m", str(a.model), "-c", str(a.ctx), "--host", "127.0.0.1", "--port", str(a.port),
               "-np", "1", "--jinja", "--no-webui", "--metrics"] + server_args
    report["command"] = command
    log = (out / "server.log").open("w", encoding="utf-8", errors="replace")
    t0 = time.time()
    proc = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, cwd=str(a.exe.parent),
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    policy = None
    if a.residency:
        policy = saved
        report["residency_policy"] = {k: policy[k] for k in (
            "ram_stop_bytes", "commit_stop_bytes", "pressure_headroom_margin_bytes", "pressure_settle_seconds",
            "physical_residency_headroom_bytes", "physical_residency_minimum_working_set_bytes")}
        report["residency_note"] = "paging counters not sampled (pages_input/output passed as 0)"
    dog = Watchdog(proc, a.floor_ram_mib * MIB, policy, commit_floor_bytes=saved["commit_stop_bytes"])
    dog.start()
    try:
        while True:
            if proc.poll() is not None:
                raise RuntimeError("server exited during load (code %s)" % proc.returncode)
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{a.port}/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:
                pass
            if time.time() - t0 > a.load_timeout:
                raise RuntimeError("load timeout")
            time.sleep(1)
        report["load_s"] = round(time.time() - t0, 1)
        report["vram_loaded_mib"] = vram_used_mib()
        report["gpu_process_memory_after_load"] = gpu_process_memory_mib(proc.pid)
        report["available_after_load_bytes"] = psutil.virtual_memory().available
        names = [n for n in a.prompts.split(",") if n]
        if a.recall_tokens:
            names.append("recall")
        extra = json.loads(a.request_extra)
        for rep in range(a.repeat):
            for name in names:
                text, max_tokens, check = PROMPTS[name]
                if name == "recall":
                    text, check = recall_prompt(a.recall_tokens), re.escape(NEEDLE)
                data = request(a.port, [{"role": "user", "content": text}], max_tokens, a.request_timeout, extra)
                msg = data["choices"][0]["message"]
                content = msg.get("content") or ""
                t = data.get("timings", {})
                row = {"prompt": name, "repeat": rep, "finish": data["choices"][0].get("finish_reason"),
                       "correct": bool(re.search(check, content)), "content_chars": len(content),
                       "reasoning_chars": len(msg.get("reasoning_content") or ""),
                       "usage": data.get("usage"), "wall_s": round(data["_wall_s"], 2),
                       "prompt_n": t.get("prompt_n"), "prompt_ms": t.get("prompt_ms"),
                       "prefill_tps": t.get("prompt_per_second"), "predicted_n": t.get("predicted_n"),
                       "predicted_ms": t.get("predicted_ms"), "decode_tps": t.get("predicted_per_second"),
                       "draft_n": t.get("draft_n"), "draft_n_accepted": t.get("draft_n_accepted"),
                       "content_sha256": hashlib.sha256(content.encode()).hexdigest()}
                row["gpu_process_memory"] = gpu_process_memory_mib(proc.pid)
                report["prompts"].append(row)
                (out / f"answer-{name}-{rep}.txt").write_text(content, encoding="utf-8")
                print(json.dumps({k: row[k] for k in ("prompt", "repeat", "finish", "correct", "prompt_n",
                                                      "prefill_tps", "predicted_n", "decode_tps")}), flush=True)
    except Exception as exc:
        report["error"] = repr(exc)
    finally:
        dog.stop_event.set()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(30)
        log.close()
        report["stopped_by_guard"] = dog.tripped
        report["min_available_bytes"] = dog.min_available
        report["peak_private_bytes"] = dog.peak_private
        report["ram_timeline"] = dog.timeline
        if dog.residency is not None:
            report["residency"] = dog.residency.snapshot()
            report["residency_error"] = dog.residency_error
            dog.residency.close()
        time.sleep(2)
        report["retired"] = not listening(a.port) and proc.poll() is not None
        report["vram_retired_mib"] = vram_used_mib()
        text = (out / "server.log").read_text(encoding="utf-8", errors="replace")
        report["log_lines"] = [l for l in text.splitlines() if re.search(
            r"moe_cache|buffer size|CUDA0 model|CPU_Mapped|KV buffer|compute buffer|offload|ple|error|failed",
            l, re.I)][-60:]
        decode = [r for r in report["prompts"] if r.get("predicted_ms")]
        if decode:
            report["pooled_decode_tps"] = round(sum(r["predicted_n"] for r in decode)
                                                / sum(r["predicted_ms"] for r in decode) * 1000, 2)
        report["all_correct"] = bool(report["prompts"]) and all(r["correct"] for r in report["prompts"])
        (out / "result.json").write_text(json.dumps(report, indent=2))
        print(json.dumps({k: report.get(k) for k in ("run_id", "load_s", "pooled_decode_tps", "all_correct",
                                                     "min_available_bytes", "stopped_by_guard", "retired",
                                                     "vram_loaded_mib", "error")}), flush=True)
    return report


if __name__ == "__main__":
    main()
