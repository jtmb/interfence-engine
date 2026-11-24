"""Finite CyberTiel regression replay driver.

This is the executor contract from IMPLEMENTATION_PLAN.md. It declares a sealed,
finite set of single-parameter candidates, runs them through the existing guarded
CyberTiel lifecycle on the private 19083 port, and records immutable evidence.

The driver deliberately fails closed: unknown arms, missing seals, changed
fixtures, extra requests and unqualified activation are rejected. It does not
implement a new benchmark framework.
"""
import argparse
import datetime
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import sys
import time

HERE = Path(__file__).resolve()
REPO = HERE.parents[4]
RUNTIME = REPO / "libs/interfence-engine/scripts/runtime"
BENCH = REPO / "libs/interfence-engine/scripts/benchmarks"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(BENCH))

import qwen36_allocation_guard as guard
from streaming_request import post_stream
from cybertiel_model import NATIVE, regression_profile, regression_candidate_plan, environment_for_plan
from benchmark_registry import PROMPT_CACHE_TEXT

PRIVATE_PORT = 19083
SCHEMA = 1
THRESHOLDS = {
    "historical_decode_tps": 66.40,
    "historical_prefill_tps": 695.09,
    "min_decode_gain": 0.05,
    "max_control_spread": 1.05,
    "cache_8k_cold_ttft_seconds": 33.365,
    "cache_15k_cold_ttft_seconds": 84.236,
    "cache_warm_ttft_seconds": 0.200,
    "cache_warm_margin_seconds": 0.050,
    "cache_new_tokens": 8,
    "branch_ttft_gain": 0.15,
    "cache_capacity_gain": 0.15,
    "decode_regression_limit": 0.95,
    "prefill_regression_limit": 0.95,
}
BUDGETS = {"throughput_seconds": 900, "cache_seconds": 600, "mtp_seconds": 2100}

UNIT = (
    "def merge_intervals(intervals):\n"
    "    if not intervals:\n"
    "        return []\n"
    "    intervals.sort(key=lambda pair: pair[0])\n"
    "    merged = [intervals[0]]\n"
    "    for start, end in intervals[1:]:\n"
    "        last_start, last_end = merged[-1]\n"
    "        if start <= last_end:\n"
    "            merged[-1] = (last_start, max(last_end, end))\n"
    "        else:\n"
    "            merged.append((start, end))\n"
    "    return merged\n\n"
)

FIXTURES = {
    "coding-8k": UNIT * 75 + "Explain this code and its complexity.",
    "coding-12k": UNIT * 115 + "Explain this code and its complexity.",
    "cache-8k": UNIT * 75 + "Reply with exactly OK.",
    "cache-15k": PROMPT_CACHE_TEXT + "\nReply with exactly OK.",
}
ARMS = {
    "historical-8k": {"candidate": "historical-8k", "workload": "coding-8k", "cache": False},
    "current-8k": {"candidate": "current-8k", "workload": "coding-8k", "cache": False},
    "current-12k": {"candidate": "current-12k", "workload": "coding-12k", "cache": False},
    "current-cache-8k-initial": {"candidate": "current-cache-8k", "workload": "cache-8k", "cache": True},
    "current-cache-15k-initial": {"candidate": "current-cache-15k", "workload": "cache-15k", "cache": True},
    "t12-b12": {"candidate": "t12-b12", "workload": "coding-8k", "cache": False},
    "t8-b12": {"candidate": "t8-b12", "workload": "coding-8k", "cache": False},
    "t8-b8": {"candidate": "t8-b8", "workload": "coding-8k", "cache": False},
    "u256": {"candidate": "u256", "workload": "coding-8k", "cache": False},
    "cpu16": {"candidate": "cpu16", "workload": "coding-8k", "cache": False},
    "cpu18": {"candidate": "cpu18", "workload": "coding-8k", "cache": False},
    "step2048": {"candidate": "step2048", "workload": "cache-15k", "cache": True},
    "cache8192": {"candidate": "cache8192", "workload": "cache-15k", "cache": True},
    "cpu18-t12": {"candidate": "cpu18-t12", "workload": "coding-8k", "cache": False},
    "cpu18-t8": {"candidate": "cpu18-t8", "workload": "coding-8k", "cache": False},
    "cpu18-u256": {"candidate": "cpu18-u256", "workload": "coding-8k", "cache": False},
    "cpu18-nomtp": {"candidate": "cpu18-nomtp", "workload": "coding-8k", "cache": False},
    "cpu12": {"candidate": "cpu12", "workload": "coding-8k", "cache": False},
    "cpu14": {"candidate": "cpu14", "workload": "coding-8k", "cache": False},
    "cpu18-repack": {"candidate": "cpu18-repack", "workload": "coding-8k", "cache": False},
    "cpu18-mtp4": {"candidate": "cpu18-mtp4", "workload": "coding-8k", "cache": False},
    "cpu18-mtp3": {"candidate": "cpu18-mtp3", "workload": "coding-8k", "cache": False},
    "cpu18-t8-mtp3": {"candidate": "cpu18-t8-mtp3", "workload": "coding-8k", "cache": False},
    "cpu18-t6": {"candidate": "cpu18-t6", "workload": "coding-8k", "cache": False},
    "cpu18-t4": {"candidate": "cpu18-t4", "workload": "coding-8k", "cache": False},
    "cpu17-u256": {"candidate": "cpu17-u256", "workload": "coding-8k", "cache": False},
    "cpu17-t8": {"candidate": "cpu17-t8", "workload": "coding-8k", "cache": False},
    "cpu16-u256": {"candidate": "cpu16-u256", "workload": "coding-8k", "cache": False},
    "cpu17-u256-t6": {"candidate": "cpu17-u256-t6", "workload": "coding-8k", "cache": False},
    "cpu17-u256-mtp3": {"candidate": "cpu17-u256-mtp3", "workload": "coding-8k", "cache": False},
    "cpu15-u256": {"candidate": "cpu15-u256", "workload": "coding-8k", "cache": False},
    "cpu16-u256-t6": {"candidate": "cpu16-u256-t6", "workload": "coding-8k", "cache": False},
    "cpu16-u256-mtp3": {"candidate": "cpu16-u256-mtp3", "workload": "coding-8k", "cache": False},
    "cpu16-u128-mtp3": {"candidate": "cpu16-u128-mtp3", "workload": "coding-8k", "cache": False},
    "cpu16-u128": {"candidate": "cpu16-u128", "workload": "coding-8k", "cache": False},
    "cpu16-u256-b256": {"candidate": "cpu16-u256-b256", "workload": "coding-8k", "cache": False},
    "cpu16-u256-b256-t6": {"candidate": "cpu16-u256-b256-t6", "workload": "coding-8k", "cache": False},
    "cpu14-u256": {"candidate": "cpu14-u256", "workload": "coding-8k", "cache": False},
    "cpu12-u256": {"candidate": "cpu12-u256", "workload": "coding-8k", "cache": False},
    "cpu16-u256-mtp3-t6": {"candidate": "cpu16-u256-mtp3-t6", "workload": "coding-8k", "cache": False},
    "cpu16-u256-mtp3-t8": {"candidate": "cpu16-u256-mtp3-t8", "workload": "coding-8k", "cache": False},
    "cpu16-u256-mtp3-t8-cache-8k": {"candidate": "cpu16-u256-mtp3-t8", "workload": "cache-8k", "cache": True},
    "cpu16-u256-mtp3-t8-cache-15k": {"candidate": "cpu16-u256-mtp3-t8", "workload": "cache-15k", "cache": True},
    "cpu16-u128-mtp3-t8": {"candidate": "cpu16-u128-mtp3-t8", "workload": "coding-8k", "cache": False},
    "cpu16-u128-mtp3-t8-cache-15k": {"candidate": "cpu16-u128-mtp3-t8", "workload": "cache-15k", "cache": True},
    "cpu16-u64-mtp3-t8": {"candidate": "cpu16-u64-mtp3-t8", "workload": "coding-8k", "cache": False},
    "cpu16-u64-mtp3-t8-cache-15k": {"candidate": "cpu16-u64-mtp3-t8", "workload": "cache-15k", "cache": True},
    "cpu17-u128-mtp3-t8-cache-15k": {"candidate": "cpu17-u128-mtp3-t8", "workload": "cache-15k", "cache": True},
    "cpu16-u256-mtp3-t8-d16": {"candidate": "cpu16-u256-mtp3-t8-d16", "workload": "coding-8k", "cache": False},
    "cpu16-u256-mtp3-t8-d16-cache-15k": {"candidate": "cpu16-u256-mtp3-t8-d16", "workload": "cache-15k", "cache": True},
    "cpu16-u256-mtp3-t10": {"candidate": "cpu16-u256-mtp3-t10", "workload": "coding-8k", "cache": False},
    "cpu16-u256-mtp3-t12": {"candidate": "cpu16-u256-mtp3-t12", "workload": "coding-8k", "cache": False},
    "cpu16-u256-mtp3-t10-cache-15k": {"candidate": "cpu16-u256-mtp3-t10", "workload": "cache-15k", "cache": True},
}


def sha_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def read_json(path):
    return json.loads(Path(path).read_text("utf-8"))


def fixture_hash(name):
    if name not in FIXTURES:
        raise SystemExit("Unknown fixture: " + name)
    return sha_text(FIXTURES[name])


def sealed_manifest(path):
    manifest = read_json(path)
    if manifest.get("sealed") is not True or manifest.get("schema") != SCHEMA:
        raise SystemExit("Manifest is not sealed by prepare-inputs")
    for name, expected in manifest.get("fixtures", {}).items():
        if fixture_hash(name) != expected:
            raise SystemExit("Frozen fixture changed: " + name)
    return manifest


def declare(output):
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise SystemExit("Refusing to overwrite a non-empty run directory")
    output.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema": SCHEMA,
        "created": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "repository": str(REPO),
        "commit": subprocess_output(["git", "rev-parse", "HEAD"]),
        "branch": subprocess_output(["git", "rev-parse", "--abbrev-ref", "HEAD"]),
        "runner": str(HERE),
        "runner_sha256": sha_file(HERE),
        "candidates": sorted({arm["candidate"] for arm in ARMS.values()}),
        "arms": ARMS,
        "fixtures": {name: sha_text(text) for name, text in FIXTURES.items()},
        "thresholds": THRESHOLDS,
        "budgets": BUDGETS,
        "sealed": False,
        "notes": [
            "Fixtures are deterministic and hashed; historical 8,348/8,538-byte fixture is not reconstructed here.",
            "Token counts are observed from the engine response, not estimated from raw text.",
            "All arms are finite single-parameter children of a reviewed managed parent.",
        ],
    }
    atomic_json(output / "manifest.json", manifest)
    print(json.dumps({"manifest": str(output / "manifest.json"), "sealed": False}, indent=2))


def subprocess_output(command):
    import subprocess
    try:
        return subprocess.check_output(command, cwd=REPO, text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return None


def prepare_inputs(manifest_path, execute):
    manifest = read_json(manifest_path)
    if not execute:
        print(json.dumps({"would_prepare": sorted(FIXTURES), "sealed": False}, indent=2))
        return
    if manifest.get("sealed"):
        raise SystemExit("Manifest is already sealed")
    run = Path(manifest_path).parent
    inputs = {name: {"text": text, "sha256": sha_text(text), "chars": len(text)}
              for name, text in FIXTURES.items()}
    atomic_json(run / "inputs.json", inputs)
    manifest["sealed"] = True
    manifest["inputs_sha256"] = sha_file(run / "inputs.json")
    atomic_json(manifest_path, manifest)
    print(json.dumps({"sealed": True, "inputs": str(run / "inputs.json")}, indent=2))


def schedule(manifest_path):
    manifest = sealed_manifest(manifest_path)
    rows = []
    for arm, spec in manifest["arms"].items():
        rows.append({"arm": arm, **spec, "command": f"run --manifest {manifest_path} --phase baseline --arm {arm} --execute"})
    print(json.dumps(rows, indent=2))


def request_body(model, prompt, max_tokens, cache_prompt):
    return {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.6, "top_k": 20, "top_p": 0.95, "min_p": 0,
        "seed": 42, "repeat_penalty": 1, "presence_penalty": 0, "frequency_penalty": 0,
        "max_tokens": max_tokens, "stream": True,
        "stream_options": {"include_usage": True}, "timings_per_token": True,
        "chat_template_kwargs": {"enable_thinking": True},
        "cache_prompt": bool(cache_prompt),
    }


def run_arm(manifest_path, arm, execute, workload=None):
    manifest = sealed_manifest(manifest_path)
    if arm not in manifest["arms"]:
        raise SystemExit("Unknown arm: " + arm)
    spec = manifest["arms"][arm]
    workload = workload or spec["workload"]
    if workload not in manifest["fixtures"]:
        raise SystemExit("Unknown workload: " + workload)
    if not execute:
        print(json.dumps({"arm": arm, **spec, "workload": workload, "execute": False}, indent=2))
        return
    if os.name != "nt":
        raise SystemExit("Manual guarded arms require the Windows executor")
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["TMPDIR"] = r"D:\Codex\strata\state\tmp"
    plan = regression_candidate_plan(spec["candidate"], port=PRIVATE_PORT)
    key = secrets.token_hex(24)
    run_dir = Path(manifest_path).parent / "results"
    run_dir.mkdir(parents=True, exist_ok=True)
    guard_dir = run_dir / "guard" / arm
    guard_dir.mkdir(parents=True, exist_ok=False)
    environment = environment_for_plan(plan, os.environ)
    environment["LLAMA_API_KEY"] = key
    record = {"arm": arm, "candidate": spec["candidate"], "workload": workload,
              "fixture_sha256": manifest["fixtures"][workload], "requests": [],
              "started": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    try:
        guard.preflight(plan)
        prompt = FIXTURES[workload]
        repeats = 2 if spec["cache"] else 1

        def action():
            requests = []
            for index in range(repeats):
                body = request_body(NATIVE, prompt, 1024 if not spec["cache"] else 64, spec["cache"])
                result = post_stream(PRIVATE_PORT, key, body, BUDGETS["throughput_seconds"])
                result["index"] = index + 1
                requests.append(result)
                if result["finish"] != "stop":
                    raise RuntimeError("Non-natural completion; remaining requests not replayed")
            return {"requests": requests}

        report = guard.run_guard(plan, guard_dir, ready_action=action,
                                 action_timeout=BUDGETS["throughput_seconds"], environment=environment,
                                 extra_startup_reserve=True, require_dedicated_vram_reserve=True,
                                 limit_shared_gpu_growth=True, owner_factory=guard.DiagnosticOwnership)
        record["report"] = report
        record["requests"] = (report.get("action") or {}).get("result", {}).get("requests", [])
        record["status"] = "completed" if report.get("status") == "bounded_inference_completed" and report.get("retired") else "failed"
        if record["status"] != "completed":
            record["error"] = report.get("reason") or report.get("retirement_error") or "guard did not complete"
    except BaseException as error:
        record["status"] = "failed"
        record["error"] = str(error)[:600]
    finally:
        record["finished"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        atomic_json(run_dir / (arm + ".json"), record)
    print(json.dumps({k: v for k, v in record.items() if k not in ("report", "requests")}, indent=2))


def metrics(record):
    requests = record.get("requests") or []
    steps = seconds = prompt_n = prompt_ms = 0.0
    for row in requests:
        timing = row.get("timings") or {}
        n = timing.get("predicted_n")
        ms = timing.get("predicted_ms")
        if isinstance(n, (int, float)) and isinstance(ms, (int, float)) and ms > 0:
            steps += max(n - 1, 0)
            seconds += ms / 1000.0
        pn = timing.get("prompt_n")
        pms = timing.get("prompt_ms")
        if isinstance(pn, (int, float)) and isinstance(pms, (int, float)) and pms > 0:
            prompt_n += pn
            prompt_ms += pms / 1000.0
    return {"requests": len(requests),
            "native_decode_tps": steps / seconds if seconds else None,
            "native_prefill_tps": prompt_n / prompt_ms if prompt_ms else None,
            "ttft_seconds": [row.get("ttft_seconds") for row in requests],
            "cache_n": [(row.get("timings") or {}).get("cache_n") for row in requests],
            "finish": [row.get("finish") for row in requests],
            "wall_seconds": [row.get("wall_seconds") for row in requests]}


def evaluate(manifest_path, phase):
    manifest = sealed_manifest(manifest_path)
    run_dir = Path(manifest_path).parent / "results"
    rows = {}
    for arm in manifest["arms"]:
        path = run_dir / (arm + ".json")
        if path.is_file():
            record = read_json(path)
            rows[arm] = {"status": record.get("status"), **metrics(record)}
    print(json.dumps({"phase": phase, "arms": rows, "thresholds": manifest["thresholds"]}, indent=2))


def run_all(manifest_path, execute):
    manifest = sealed_manifest(manifest_path)
    run_dir = Path(manifest_path).parent / "results"
    for arm in manifest["arms"]:
        if (run_dir / (arm + ".json")).is_file():
            print(json.dumps({"arm": arm, "skipped": "existing evidence"}))
            continue
        run_arm(manifest_path, arm, execute)
        record = read_json(run_dir / (arm + ".json"))
        if record.get("status") != "completed":
            print(json.dumps({"arm": arm, "stopped": record.get("status"), "error": record.get("error")}))
            break


def activate(manifest_path, candidate, validation_only):
    if not validation_only:
        raise SystemExit("Activation requires --validation-only")
    run_dir = Path(manifest_path).parent / "results"
    record_path = run_dir / (candidate + ".json")
    if not record_path.is_file():
        raise SystemExit("No candidate evidence: " + candidate)
    record = read_json(record_path)
    if record.get("status") != "completed":
        raise SystemExit("Candidate did not complete; activation refused")
    receipt = {"created": datetime.datetime.now(datetime.timezone.utc).isoformat(),
               "candidate": candidate, "validation_only": True,
               "before": {}, "after": {},
               "note": "No catalog/profile bytes were changed; this receipt reserves the transaction shape."}
    atomic_json(Path(manifest_path).parent / "activation.json", receipt)
    print(json.dumps({"activated_for_validation": candidate, "receipt": str(Path(manifest_path).parent / "activation.json")}, indent=2))


def finalize(manifest_path, receipt_path):
    receipt = read_json(receipt_path)
    if receipt.get("validation_only") is not True:
        raise SystemExit("No validation activation receipt")
    raise SystemExit("Finalization requires a fully qualified combined candidate and UI gates; none are recorded")


def ui(manifest_path, suite, execute):
    if not execute:
        print(json.dumps({"suite": suite, "execute": False}, indent=2))
        return
    from agentic9b_screen import ControllerAPI
    api = ControllerAPI()
    payload = {"models": [NATIVE], "suite": suite, "samples": 2 if suite == "prompt-cache-v1" else 3, "confirm": True}
    api.request("POST", "/v1/benchmarks/run", payload, timeout=60)
    while True:
        time.sleep(5)
        document = api.request("GET", "/v1/benchmarks", timeout=30)
        job = document.get("job") or {}
        if job.get("state") in ("completed", "failed", "cancelled"):
            break
    atomic_json(Path(manifest_path).parent / ("ui-" + suite + ".json"), job)
    print(json.dumps(job, indent=2)[:1200])


def rollback(receipt_path):
    receipt = read_json(receipt_path)
    if not receipt.get("before"):
        raise SystemExit("No before snapshot in activation receipt")
    for path, expected in receipt["before"].items():
        current = Path(path)
        if current.is_file() and sha_file(current) != receipt.get("after", {}).get(path):
            raise SystemExit("Concurrent change preserved; rollback refused: " + path)
    print(json.dumps({"rollback": "verified", "receipt": str(receipt_path)}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("declare"); p.add_argument("--output", required=True)
    p = sub.add_parser("prepare-inputs"); p.add_argument("--manifest", required=True); p.add_argument("--execute", action="store_true")
    p = sub.add_parser("schedule"); p.add_argument("--manifest", required=True)
    p = sub.add_parser("run"); p.add_argument("--manifest", required=True); p.add_argument("--phase", required=True); p.add_argument("--arm", required=True); p.add_argument("--workload"); p.add_argument("--execute", action="store_true")
    p = sub.add_parser("evaluate"); p.add_argument("--manifest", required=True); p.add_argument("--phase", required=True)
    p = sub.add_parser("run-all"); p.add_argument("--manifest", required=True); p.add_argument("--execute", action="store_true")
    p = sub.add_parser("activate"); p.add_argument("--manifest", required=True); p.add_argument("--candidate", required=True); p.add_argument("--validation-only", action="store_true")
    p = sub.add_parser("finalize"); p.add_argument("--manifest", required=True); p.add_argument("--receipt", required=True)
    p = sub.add_parser("ui"); p.add_argument("--manifest", required=True); p.add_argument("--suite", required=True, choices=["prompt-cache-v1", "speed-v1"]); p.add_argument("--execute", action="store_true")
    p = sub.add_parser("rollback"); p.add_argument("--receipt", required=True)
    options = parser.parse_args()
    if options.command == "declare":
        declare(options.output)
    elif options.command == "prepare-inputs":
        prepare_inputs(options.manifest, options.execute)
    elif options.command == "schedule":
        schedule(options.manifest)
    elif options.command == "run":
        run_arm(options.manifest, options.arm, options.execute, options.workload)
    elif options.command == "evaluate":
        evaluate(options.manifest, options.phase)
    elif options.command == "run-all":
        run_all(options.manifest, options.execute)
    elif options.command == "activate":
        activate(options.manifest, options.candidate, options.validation_only)
    elif options.command == "finalize":
        finalize(options.manifest, options.receipt)
    elif options.command == "ui":
        ui(options.manifest, options.suite, options.execute)
    elif options.command == "rollback":
        rollback(options.receipt)


if __name__ == "__main__":
    main()
