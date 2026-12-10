"""Two frozen long-form coding checks through the owned interactive controller.

This observes the installed model without changing its recipe or guard policy.
It is not a matched speed-up comparison or a substitute for benchmark admission.
"""

import argparse
import copy
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "runtime"))
from streaming_request import StreamFailure, post_stream
from artifact_root import ensure_owned_root, owned_root, system_root


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)


def request(model, prompt):
    from cybertiel_regression_replay import request_body

    return request_body(model, prompt, 8192, False)


def fixture(keys, records):
    from compare_models import registry_prompt
    from experiment import SHORT_PROMPT
    from qwen36_performance_screen import EXPLICIT_CONTRACT
    from cybertiel_contract_candidate import CONTRACT_SUFFIX
    from cybertiel_domain_candidate import DOMAIN_SUFFIX

    return (
        registry_prompt(records, keys, SHORT_PROMPT + EXPLICIT_CONTRACT)
        + CONTRACT_SUFFIX
        + DOMAIN_SUFFIX
    )


def validate_row(row, expected_prompt, seen):
    usage = row["usage"]
    timing = row["timings"]
    if row["finish"] != "stop":
        raise RuntimeError("Non-natural completion; no next position")
    if row["request_id"] in seen:
        raise RuntimeError("Repeated request identity")
    seen.add(row["request_id"])
    if (
        usage.get("completion_tokens") != timing.get("predicted_n")
        or usage.get("prompt_tokens") != timing.get("prompt_n")
        or timing.get("cache_n") != 0
    ):
        raise RuntimeError(
            "Native/client counts differ or cold request reused a prefix"
        )
    if expected_prompt is not None and usage["prompt_tokens"] != expected_prompt:
        raise RuntimeError("Frozen templated prompt count differs")
    if timing.get("predicted_n", 0) < 512:
        raise RuntimeError("Natural output too short for the declared long-form gate")
    if not timing.get("draft_n") or not timing.get("draft_n_accepted"):
        raise RuntimeError("No positive native MTP activity/acceptance observed")


def plan_executable(plan, model):
    args = plan.get("argv") or []
    if (
        args.count("--alias") != 1
        or args.index("--alias") + 1 >= len(args)
        or args[args.index("--alias") + 1] != model
    ):
        raise RuntimeError("Effective controller plan alias differs")
    if not isinstance(plan.get("exe"), str) or not plan["exe"]:
        raise RuntimeError("Effective controller executable missing")
    return plan["exe"]


def selected_requests(frozen, fresh_12k, *, fresh_8k=False):
    if len(frozen) != 2:
        raise ValueError("Exactly two frozen reference positions required")
    if fresh_12k and fresh_8k:
        raise ValueError("Select only one fresh diagnostic depth")
    if fresh_8k:
        return [(1, frozen[0], 8538)]
    return (
        [(2, frozen[1], 12392)]
        if fresh_12k
        else [(1, frozen[0], 8538), (2, frozen[1], 12392)]
    )


def registered_entry(catalog, model, private):
    public = catalog["models"]
    hidden = catalog.get("benchmark_models", {})
    if private:
        if model in public or model not in hidden:
            raise ValueError("Explicit private registration required")
        return hidden[model]
    if model not in public:
        raise ValueError("Requested model is not publicly registered")
    return public[model]


def frozen_reference_matches(frozen, reference, reference_model=None):
    compared = copy.deepcopy(frozen)
    if reference_model is not None:
        if not reference_model or any(
            body.get("model") != reference_model for body in reference["requests"]
        ):
            raise ValueError(
                "Declared reference alias differs from the preserved request"
            )
        for body in compared:
            body["model"] = reference_model
    hashes = [
        hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        for body in compared
    ]
    return compared == reference["requests"] and hashes == reference["request_sha256"]


def native_module_hashes(
    executable,
    mappings,
    *,
    members=("llama-server-impl.dll", "llama-common.dll", "ggml-vulkan.dll"),
):
    verified = {}
    for name in members:
        expected = Path(executable).parent / name
        matches = {
            path
            for path in mappings
            if Path(path).suffix.lower() == ".dll" and os.path.samefile(path, expected)
        }
        if len(matches) != 1:
            raise RuntimeError("Exact experiment DLL file identity differs: " + name)
        verified[name] = sha(matches.pop())
    return verified


def openmp_wait_observation(descriptor, environment, stderr):
    wait = descriptor["openmp_wait"]
    blocktime = wait["blocktime_ms"]
    # The pinned CPU backend fills an absent KMP_BLOCKTIME with200 during init.
    expected = "0" if blocktime == 0 else "200"
    observed = {
        key: environment.get(key)
        for key in ("KMP_BLOCKTIME", "OMP_WAIT_POLICY", "KMP_SETTINGS")
    }
    if observed != {
        "KMP_BLOCKTIME": expected,
        "OMP_WAIT_POLICY": None,
        "KMP_SETTINGS": "1",
    }:
        raise RuntimeError("Actual engine OpenMP waiting environment differs")
    values = re.findall(
        r"^\s*KMP_BLOCKTIME\s*=\s*([0-9]+)(?:\s*(?:ms|milliseconds))?\s*$",
        stderr,
        re.MULTILINE,
    )
    if not values or len(set(values)) != 1 or int(values[0]) != int(expected):
        raise RuntimeError(
            "Native libomp settings readback missing, ambiguous or different"
        )
    return {
        "environment": observed,
        "native_blocktime_ms": int(values[0]),
        "explicit_blocktime_ms": blocktime,
    }


def observed_openmp_modules(executable, mappings):
    root = Path(executable).parent
    cpu = [
        path.name
        for path in root.glob("ggml-cpu*.dll")
        if any(os.path.samefile(path, mapped) for mapped in mappings)
    ]
    if not cpu:
        raise RuntimeError("No pinned native CPU backend mapping observed")
    return native_module_hashes(
        executable, mappings, members=("libomp.dll", *sorted(cpu))
    )


def kv_priority_observation(descriptor, environment, stderr):
    level = descriptor["kv_memory_priority"]
    expected = "0.0" if level == "low" else "1.0"
    if level not in ("low", "high"):
        raise RuntimeError("Unknown cache memory-priority treatment")
    keys = (
        "GGML_VK_ENABLE_MEMORY_PRIORITY",
        "GGML_VK_ENABLE_PAGEABLE_MEMORY",
        "LLAMA_KV_MEMORY_PRIORITY",
    )
    observed = {key: environment.get(key) for key in keys}
    if observed != dict(zip(keys, ("1", "1", level))):
        raise RuntimeError("Actual cache memory-priority environment differs")
    hints = re.findall(
        r"llama_kv_cache:\s+(\S+) KV memory priority hint = ([01]\.0) \(not an OS residency guarantee\)",
        stderr,
    )
    buffers = re.findall(r"llama_kv_cache:\s+(Vulkan\d+) KV buffer size =", stderr)
    if (
        not buffers
        or [name for name, value in hints] != buffers
        or any(value != expected for name, value in hints)
    ):
        raise RuntimeError(
            "Native cache-priority owner/hint evidence missing or different"
        )
    return {
        "environment": observed,
        "native_cache_owner_hints": hints,
        "os_priority_or_residency_readback": False,
    }


def cpu_projector_mapping_observation(descriptor, environment, stderr):
    enabled = descriptor["cpu_projector_mapping"]
    flag = "VEYRA_MTMD_CPU_MMAP"
    if type(enabled) is not bool or environment.get(flag) != ("1" if enabled else None):
        raise RuntimeError("Actual CPU projector mapping environment differs")
    loads = re.findall(
        r"readonly CPU mapped projector weights = ([0-9]+\.[0-9]+) MiB, ([0-9]+) tensors",
        stderr,
    )
    if bool(loads) != enabled or any(
        not 0 < float(size) <= 8192 or not 1 <= int(count) <= 65536
        for size, count in loads
    ):
        raise RuntimeError(
            "Actual CPU mapped projector load evidence missing or invalid"
        )
    return {
        "enabled": enabled,
        "environment_flag": environment.get(flag),
        "native_mapped_loads": [
            {"reported_size_mib": size, "tensors": int(count)} for size, count in loads
        ],
        "scope": "Actual owned process selector and native mapped loader path; complete weight/image/private-commit qualification is independently pinned in the runtime manifest.",
    }


def host_ram_admission_observation(descriptor, environment, values, stderr):
    from native_allocation_runtime import policy_record, ENV, RAM_ENV

    enabled = descriptor["host_ram_admission"]
    if type(enabled) is not bool:
        raise RuntimeError("Unknown host RAM admission selection")
    record = policy_record(values, enabled)
    commit = (
        "1;"
        + str(record["commit_floor_bytes"])
        + ";"
        + str(record["headroom_margin_bytes"])
        + ";"
        + str(record["maximum_wait_ms"])
    )
    ram = (
        (
            "1;"
            + str(record["ram_floor_bytes"])
            + ";"
            + str(record["headroom_margin_bytes"])
            + ";"
            + str(record["maximum_wait_ms"])
        )
        if enabled
        else None
    )
    observed = {key: environment.get(key) for key in (ENV, RAM_ENV)}
    if observed != {ENV: commit, RAM_ENV: ram}:
        raise RuntimeError(
            "Actual host RAM/commit admission environment differs from saved guards"
        )
    waits = len(re.findall(r"host_ram_admission: waiting allocation_bytes=", stderr))
    if not enabled and waits:
        raise RuntimeError("Disabled RAM path unexpectedly executed")
    return {
        "enabled": enabled,
        "environment": observed,
        "native_ram_wait_events": waits,
        "scope": "Owned process environment and native wait evidence, not proof of reduced commitment or successful memory recovery.",
    }


def buffer_packing_observation(descriptor, environment, stderr):
    key = "GGML_VK_SUBALLOCATION_BLOCK_SIZE"
    size = descriptor["vulkan_suballocation_bytes"]
    if (
        type(size) is not int
        or not 256 * 2**20 <= size <= 4 * 2**30
        or size & (size - 1)
    ):
        raise RuntimeError("Unknown Vulkan buffer-packing size")
    if environment.get(key) != str(size):
        raise RuntimeError("Actual Vulkan buffer-packing environment differs")
    if "vulkan_memory_policy" in descriptor:
        policy = descriptor["vulkan_memory_policy"]
        keys = (
            "GGML_VK_ENABLE_MEMORY_PRIORITY",
            "GGML_VK_ENABLE_PAGEABLE_MEMORY",
            "LLAMA_KV_MEMORY_PRIORITY",
        )
        expected = (None, None, None) if policy == "default" else ("1", "1", "high")
        if (
            policy not in ("default", "pageable-kv-high")
            or environment.get("LLAMA_KV_OBSERVE_OWNERS") != "1"
            or tuple(environment.get(name) for name in keys) != expected
        ):
            raise RuntimeError("Actual explicit Vulkan memory policy differs")
        observed = re.findall(
            r"llama_kv_cache:\s+(\S+) KV backing observation = (\d+) owners, priority = (\S+)",
            stderr,
        )
        buffers = re.findall(
            r"llama_kv_cache:\s+(Vulkan\d+) KV buffer size =\s*([0-9]+\.[0-9]+) MiB",
            stderr,
        )
        level = "default" if policy == "default" else "high"
        if (
            not buffers
            or [row[0] for row in observed] != [row[0] for row in buffers]
            or any(not 1 <= int(row[1]) <= 1024 or row[2] != level for row in observed)
        ):
            raise RuntimeError(
                "Native policy/cache-owner observation missing or invalid"
            )
        if policy == "default" and "KV memory priority hint =" in stderr:
            raise RuntimeError(
                "Unexpected native priority application on the default path"
            )
        if policy == "pageable-kv-high":
            kv_priority_observation({"kv_memory_priority": "high"}, environment, stderr)
        return {
            "environment": {
                name: environment.get(name)
                for name in (*keys, key, "LLAMA_KV_OBSERVE_OWNERS")
            },
            "vulkan_memory_policy": policy,
            "requested_suballocation_bytes": size,
            "native_cache_buffers": [
                {
                    "backend": owner[0],
                    "priority_hint": owner[2],
                    "backing_owners": int(owner[1]),
                    "reported_size_mib": buffer[1],
                }
                for owner, buffer in zip(observed, buffers)
            ],
            "model_effective_cap_queried": False,
            "os_priority_or_residency_readback": False,
            "scope": "Actual process environment and native cache-owner/policy path; disabled setter refusal and effective cap are checked separately on this exact Vulkan binary, not OS residency proof.",
        }
    owners = re.findall(
        r"llama_kv_cache:\s+(\S+) KV memory priority hint = (1\.0) \(not an OS residency guarantee\), (\d+) backing owners",
        stderr,
    )
    buffers = re.findall(
        r"llama_kv_cache:\s+(Vulkan\d+) KV buffer size =\s*([0-9]+\.[0-9]+) MiB", stderr
    )
    if (
        not buffers
        or [row[0] for row in owners] != [row[0] for row in buffers]
        or any(not 1 <= int(row[2]) <= 1024 for row in owners)
    ):
        raise RuntimeError(
            "Native concrete cache-packing topology evidence missing or invalid"
        )
    return {
        "environment": {key: environment[key]},
        "requested_suballocation_bytes": size,
        "native_cache_buffers": [
            {
                "backend": owner[0],
                "priority_hint": owner[1],
                "backing_owners": int(owner[2]),
                "reported_size_mib": buffer[1],
            }
            for owner, buffer in zip(owners, buffers)
        ],
        "model_effective_cap_queried": False,
        "scope": "Actual model environment and concrete owner counts; exact effective cap was queried separately on the same pinned Vulkan binary in the native fixture.",
    }


def main(
    argv=None,
    *,
    comparison_revision=None,
    comparison_profile_pin=None,
    comparison_oracle_pin=None,
):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument(
        "--reference-inputs",
        type=Path,
        help="Require the exact frozen requests from a preserved earlier attempt",
    )
    parser.add_argument(
        "--private-model",
        action="store_true",
        help="Use only an explicitly registered private experiment ID",
    )
    parser.add_argument(
        "--reference-model",
        help="Normalize ONLY the route alias when comparing private experiment requests with frozen reference bodies",
    )
    parser.add_argument(
        "--fresh-12k",
        action="store_true",
        help="One exact 12K reference request on a fresh engine, to isolate cross-request carryover",
    )
    parser.add_argument(
        "--fresh-8k",
        action="store_true",
        help="One exact frozen 8K request for a declared first-request diagnostic",
    )
    parser.add_argument(
        "--observe-phases",
        action="store_true",
        help="Read-only CPU-tensor sampled residency/CPU/I-O metadata; instrumented, not speed acceptance",
    )
    parser.add_argument(
        "--observe-faults",
        action="store_true",
        help="Eight-second decode fault-address/PC metadata; enables bookkeeping until the owned test engine retires",
    )
    parser.add_argument(
        "--observe-thread-pcs",
        action="store_true",
        help="Eight-second owned Windows snapshot thread-PC/CPU metadata; temporary OS context capture, not speed evidence",
    )
    parser.add_argument(
        "--gpu-budget-luid",
        nargs=2,
        type=int,
        metavar=("HIGH", "LOW"),
        help="Explicit verified native-device LUID for read-only one-second WDDM process budget/usage samples",
    )
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args(argv)
    declaration = {
        "model": args.model,
        "positions": ["retained-8k-input", "new-12k-input"],
        "maximum_completion_requests": 2,
        "maximum_tokenizer_requests": 5,
        "per_request_deadline_seconds": 600,
        "maximum_output_tokens_each": 8192,
        "minimum_natural_output_tokens_each": 512,
        "overall_deadline_seconds": 1500,
        "additional_output_allowance_bytes": 64 * 2**20,
        "retirement_reserve_seconds": 180,
        "scope": "Installed interactive functional baseline; no matched speed upgrade or guard-policy change",
        "decision": "Both positions must stop naturally, pass frozen code/retrieval checks, and retire cleanly; stop on first failure.",
    }
    if args.private_model != bool(args.reference_model) or (
        args.private_model and not args.reference_inputs
    ):
        raise SystemExit(
            "Private routes require explicit frozen reference inputs and reference-model alias"
        )
    declaration.update(
        private_registration=args.private_model,
        reference_model_alias_only=args.reference_model,
    )
    if args.fresh_12k:
        if not args.reference_inputs:
            raise SystemExit(
                "Fresh12K isolation requires exact frozen reference inputs"
            )
        declaration.update(
            positions=["fresh-engine-retained-12k-input"],
            maximum_completion_requests=1,
            overall_deadline_seconds=900,
            scope="One carryover-isolation diagnostic; same exact12K request/settings/cap, no prior8K completion on this engine.",
            decision="Natural completion, exact12392 prompt tokens, frozen correctness/retrieval and clean retirement. Not acceptance of the failed two-position screen.",
        )
    if args.fresh_8k:
        if args.fresh_12k or not args.reference_inputs:
            raise SystemExit(
                "Fresh8K diagnostic needs an exact frozen reference and one depth"
            )
        declaration.update(
            positions=["fresh-engine-retained-8k-input"],
            maximum_completion_requests=1,
            overall_deadline_seconds=900,
        )
    if args.observe_phases:
        declaration.update(
            phase_observation=True,
            instrumented_not_speed_qualification=True,
            additional_output_allowance_bytes=8 * 2**20,
            scope="Finite read-only CPU mapped-tensor residency/CPU/I-O diagnosis on frozen requests; unchanged model/recipe/guards. No prefetch/trim or target page reads.",
        )
    if args.observe_faults:
        if not args.observe_phases or not args.fresh_8k:
            raise SystemExit("Fault provenance requires one fresh8K phase diagnostic")
        declaration.update(
            fault_provenance_seconds=8,
            kernel_working_set_watch_until_owned_engine_retirement=True,
            scope="Finite faulting-PC/address provenance with Windows monitoring bookkeeping; unchanged target data/limits/recipe/guards. Instrumented, not speed qualification.",
        )
    if args.observe_thread_pcs:
        if not args.observe_phases or not args.fresh_8k or args.observe_faults:
            raise SystemExit(
                "Thread-PC diagnosis requires one fresh8K phase request, not a simultaneous fault watch"
            )
        declaration.update(
            thread_pc_seconds=8,
            maximum_thread_pc_snapshots=80,
            scope="Finite owned PSS thread-PC/CPU metadata, temporary OS context capture, no virtual-address clone or target data-page reads. Instrumented, not speed qualification.",
        )
    if args.gpu_budget_luid is not None:
        if (
            not args.observe_phases
            or not args.fresh_8k
            or args.observe_faults
            or args.observe_thread_pcs
        ):
            raise SystemExit(
                "GPU-budget diagnosis requires one fresh8K phase request without a fault/thread-PC watch"
            )
        from owned_gpu_budget import checked_binding

        checked_binding(tuple(args.gpu_budget_luid), 0)
        declaration.update(
            gpu_budget_luid_high_low=args.gpu_budget_luid,
            gpu_budget_physical_adapter_index=0,
            maximum_gpu_budget_samples=900,
            gpu_budget_sample_interval_seconds=1,
            scope="Finite read-only CPU residency/counter and exact-process WDDM segment-group usage diagnosis. No GPU reservation/eviction or target-memory mutation; not allocation/page identities or a speed comparison.",
        )
    if not args.run:
        print(json.dumps(declaration, indent=2))
        return
    if os.name != "nt":
        raise SystemExit("The owned runtime requires the Windows executor")
    import psutil
    from agentic9b_screen import ControllerAPI
    from qwen36_performance_screen import validate_code
    from cybertiel_domain_candidate import CANDIDATE_PROMPT_SHA256
    from verifiers.check_context_keys import extract_keys

    runtime = Path(r"D:\Codex\strata")
    output = Path(args.output)
    reference = None
    if not output.is_absolute() or not output.resolve().is_relative_to(owned_root()):
        raise SystemExit("Output must stay inside the repository artifacts root")
    if output.exists():
        raise SystemExit("Existing attempt preserved; no request sent")
    if args.reference_inputs:
        reference_path = args.reference_inputs
        if (
            not reference_path.resolve().is_relative_to(owned_root())
            or reference_path.stat().st_size > 2 * 2**20
        ):
            raise SystemExit("Frozen reference must be bounded and owned in artifacts")
        reference = json.loads(reference_path.read_text())
        declaration["reference_inputs_sha256"] = sha(reference_path)
    output.mkdir(parents=True)
    api = None
    loaded_report = None
    owner = None
    requests_before = None
    submitted = 0
    phase_probe = None
    result = {"declaration": declaration, "requests": [], "status": "failed"}
    started = time.monotonic()
    try:
        os.environ["STRATA_BENCHMARK_DIR"] = str(output)
        import experiment

        if (
            shutil.disk_usage(system_root()).free < 15 * 2**30
            or shutil.disk_usage(ensure_owned_root()).free < 15 * 2**30 + 64 * 2**20
        ):
            raise RuntimeError("Storage reserve failed before model loading")
        api = ControllerAPI()
        before = api.idle_unloaded()
        if (
            comparison_revision is not None
            and before.get("host_ram_comparison_supported") is not True
        ):
            raise RuntimeError(
                "Controller does not advertise dual guard comparison support"
            )
        result["before"] = before
        catalog = json.loads((runtime / "models.json").read_text())
        entry = registered_entry(catalog, args.model, args.private_model)
        profile_path = Path(entry["profile"])
        if sha(profile_path) != entry["profile_sha256"]:
            raise RuntimeError("Profile pin differs")
        profile = json.loads(profile_path.read_text())
        protected = [
            runtime / "models.json",
            runtime / "runtime/controller-source.json",
            profile_path,
        ]
        if profile.get("native_allocation", {}).get("gpu_timing"):
            declaration.update(
                gpu_timestamp_diagnostic=True,
                instrumented_not_speed_qualification=True,
                scope="Explicit private Vulkan timestamp diagnostic; logger adds graph submission/waits. Kernel fractions are not normal wall fractions or eligible speed evidence.",
            )
        if args.observe_phases:
            from inspect_remote_gguf import inspect
            from owned_phase_probe import cpu_ranges

            model_path = profile["args"][profile["args"].index("-m") + 1]
            header = inspect(
                "local-read-only",
                "pinned-by-managed-plan",
                Path(model_path).name,
                Path(model_path).stat().st_size,
                local_path=model_path,
            )
            tensor_ranges = cpu_ranges(header, profile["args"])
            declaration["phase_probe_source_sha256"] = sha(
                HERE.with_name("owned_phase_probe.py")
            )
            if args.observe_faults:
                declaration["fault_probe_source_sha256"] = sha(
                    HERE.with_name("owned_fault_watch.py")
                )
            if args.observe_thread_pcs:
                declaration["thread_pc_source_sha256"] = sha(
                    HERE.with_name("owned_thread_pc_probe.py")
                )
            if args.gpu_budget_luid is not None:
                declaration["gpu_budget_source_sha256"] = sha(
                    HERE.with_name("owned_gpu_budget.py")
                )
            declaration["local_header_prefix_sha256"] = header["prefix_sha256"]
        keys = json.loads(
            (runtime / "benchmarks/fixtures/intervals-v1.json").read_text()
        )["expected_keys"]
        prompt8 = fixture(keys, 186)
        if hashlib.sha256(prompt8.encode()).hexdigest() != CANDIDATE_PROMPT_SHA256:
            raise RuntimeError("Retained input bytes differ")
        declaration["protected_sha256"] = {str(p): sha(p) for p in protected}
        declaration["guard_settings_before"] = api.request("GET", "/v1/guard-settings")
        if comparison_revision is not None and (
            not args.private_model
            or not args.fresh_8k
            or entry.get("profile_sha256") != comparison_profile_pin
            or entry.get("host_ram_comparison", {}).get("guard_revision")
            != comparison_revision
            or declaration["guard_settings_before"]["revision"] != comparison_revision
        ):
            raise RuntimeError("Expected pinned private Host-RAM comparison route")
        oracle_path = HERE.parent / "verifiers/verify_intervals_v2.py"
        if (
            comparison_revision is not None
            and sha(oracle_path) != comparison_oracle_pin
        ):
            raise RuntimeError(
                "Executable comparison oracle differs from the reviewed hash"
            )
        declaration["sources_sha256"] = {
            str(p): sha(p)
            for p in (
                HERE,
                HERE.with_name("streaming_request.py"),
                HERE.with_name("experiment.py"),
                HERE.with_name("compare_models.py"),
                HERE.with_name("qwen36_performance_screen.py"),
                HERE.parent / "verifiers/verify_intervals_v2.py",
                HERE.parent / "verifiers/check_context_keys.py",
            )
        }
        result["chatgpt_processes_before"] = sum(
            (p.info["name"] or "").lower() == "chatgpt.exe"
            for p in psutil.process_iter(["name"])
        )
        write(output / "declaration.json", declaration)
        load_start = time.monotonic()
        load_at = time.time()
        result["load"] = api.request(
            "POST",
            "/v1/load",
            {"model": args.model, "only_if_unloaded": True},
            timeout=600,
        )
        result["load_wall_seconds"] = time.monotonic() - load_start
        state = api.request("GET", "/v1/status")
        loaded_report = state["load_memory_guard"]["report"]
        if not state["loaded"] or state["model"] != args.model:
            raise RuntimeError("Exact load was not confirmed")
        effective_path = Path(loaded_report).with_name("plan.json")
        if not effective_path.resolve().is_relative_to(
            (runtime / "benchmarks").resolve()
        ):
            raise RuntimeError("Effective plan outside the owned runtime root")
        effective = json.loads(effective_path.read_text())
        effective_exe = plan_executable(effective, args.model)
        if comparison_revision is not None and (
            effective.get("guard_settings_revision") != comparison_revision
            or effective.get("benchmark_guard", {}).get("mode")
            != "host-ram-dual-guard-v1"
        ):
            raise RuntimeError("Live plan lacks the expected dual guard declaration")
        if comparison_revision is not None:
            from host_ram_generation import verify_comparison_argv

            verify_comparison_argv(effective["argv"])
        result["effective_plan_sha256"] = sha(effective_path)
        matches = []
        for p in psutil.process_iter(["exe", "create_time"]):
            if (
                p.info["exe"]
                and p.info["exe"].lower() == effective_exe.lower()
                and p.info["create_time"] >= load_at - 2
            ):
                matches.append(p)
        if len(matches) != 1:
            raise RuntimeError("Exact newly loaded engine identity unavailable")
        p = matches[0]
        owner = {
            "pid": p.pid,
            "created": p.create_time(),
            "parent": p.ppid(),
            "exe": p.exe(),
        }
        result["engine_owner"] = owner
        descriptor = profile.get("native_allocation", {})
        if "sampler_backup_elision" in descriptor:
            flag = "VEYRA_SKIP_UNUSED_SAMPLER_BACKUP"
            expected = "1" if descriptor["sampler_backup_elision"] else None
            observed = p.environ().get(flag)
            if observed != expected:
                raise RuntimeError(
                    "Actual owned engine sampler-backup environment differs"
                )
            result["sampler_backup_environment"] = {
                "expected": expected,
                "observed": observed,
            }
            if descriptor.get("gpu_timing"):
                from native_allocation_runtime import GPU_TIMING_ENV

                observed = {key: p.environ().get(key) for key in GPU_TIMING_ENV}
                if observed != GPU_TIMING_ENV:
                    raise RuntimeError("Actual engine GPU timing environment differs")
                result["gpu_timing_environment"] = observed
        if args.observe_phases:
            from owned_phase_probe import PhaseProbe

            probe_owner = {**owner, "argv": p.cmdline()}
            phase_probe = PhaseProbe(
                probe_owner,
                model_path,
                header["artifact_bytes"],
                tensor_ranges,
                watch_faults=args.observe_faults,
                watch_threads=args.observe_thread_pcs,
                gpu_luid=tuple(args.gpu_budget_luid)
                if args.gpu_budget_luid is not None
                else None,
            )
        count8 = len(
            api.request("POST", "/tokenize", {"content": prompt8}, timeout=30)["tokens"]
        )
        if count8 != 8348:
            raise RuntimeError("Retained raw prompt count differs")
        records = 274
        prompt12 = None
        for _ in range(4):
            candidate = fixture(keys, records)
            count12 = len(
                api.request("POST", "/tokenize", {"content": candidate}, timeout=30)[
                    "tokens"
                ]
            )
            if abs(count12 - 12288) <= 128:
                prompt12 = candidate
                break
            records = max(4, round(records * 12288 / count12))
        if prompt12 is None:
            raise RuntimeError("Bounded 12K tokenizer preparation did not converge")
        frozen = [request(args.model, prompt8), request(args.model, prompt12)]
        write(
            output / "frozen-inputs.json",
            {
                "requests": frozen,
                "raw_counts": [count8, count12],
                "request_sha256": [
                    hashlib.sha256(json.dumps(b, sort_keys=True).encode()).hexdigest()
                    for b in frozen
                ],
                "second_registry_records": records,
            },
        )
        if reference is not None:
            if not frozen_reference_matches(frozen, reference, args.reference_model):
                raise RuntimeError(
                    "Frozen request reference differs; no completion request sent"
                )
            result["frozen_reference_matched"] = True
        seen = set()
        requests_before = api.request("GET", "/v1/status")["activity"]["requests"]
        for index, body, expected_prompt in selected_requests(
            frozen, args.fresh_12k, fresh_8k=args.fresh_8k
        ):
            if (
                time.monotonic() - started
                > declaration["overall_deadline_seconds"] - 600 - 180
            ):
                raise RuntimeError("No full next-request and retirement budget remains")
            state = api.request("GET", "/v1/status")
            if (
                not state["loaded"]
                or state["model"] != args.model
                or state["activity"]["in_flight"]
                or state["load_memory_guard"]["report"] != loaded_report
            ):
                raise RuntimeError("Expected idle model owner changed")
            row = None
            try:
                submitted += 1
                row = post_stream(
                    8082,
                    api.key,
                    body,
                    600,
                    host="192.168.0.13",
                    observe=phase_probe.observe if phase_probe else None,
                )
                result["requests"].append(row)
                validate_row(row, expected_prompt, seen)
                code = validate_code(row["content"], experiment)
                code_path = output / f"answer-{index}.py"
                code_path.write_text(code, encoding="utf-8")
                if (
                    comparison_revision is not None
                    and sha(oracle_path) != comparison_oracle_pin
                ):
                    raise RuntimeError("Executable comparison oracle changed")
                checked = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(oracle_path),
                        str(code_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                row["oracle"] = {
                    "exit": checked.returncode,
                    "stdout": checked.stdout,
                    "stderr": checked.stderr,
                }
                row["ordered_retrieval_correct"] = extract_keys(code) == tuple(keys)
                row["correct"] = (
                    checked.returncode == 0 and row["ordered_retrieval_correct"]
                )
                if not row["correct"]:
                    raise RuntimeError(
                        "Independent code/retrieval check failed; no next position"
                    )
                print(
                    json.dumps(
                        {
                            "position": index,
                            "correct": True,
                            "usage": row["usage"],
                            "timings": row["timings"],
                            "ttft_seconds": row["ttft_seconds"],
                            "wall_seconds": row["wall_seconds"],
                        }
                    ),
                    flush=True,
                )
            except StreamFailure as error:
                row = error.partial
                result["requests"].append(row)
                raise
            finally:
                if row is not None:
                    write(output / f"position-{index}.json", row)
        if "sampler_backup_elision" in descriptor:
            mappings = [
                row.path
                for row in p.memory_maps()
                if Path(row.path).suffix.lower() == ".dll"
            ]
            result["native_mapping_snapshot"] = mappings
            result["observed_native_modules_sha256"] = native_module_hashes(
                effective_exe, mappings
            )
            if descriptor.get("openmp_wait"):
                log = Path(loaded_report).with_name("stderr.log")
                with log.open("r", encoding="utf-8") as stream:
                    text = stream.read(8 * 2**20 + 1)
                if len(text.encode("utf-8")) > 8 * 2**20:
                    raise RuntimeError("Native OpenMP readback log exceeds bound")
                result["openmp_wait_observation"] = openmp_wait_observation(
                    descriptor, p.environ(), text
                )
                result["observed_native_modules_sha256"].update(
                    observed_openmp_modules(effective_exe, mappings)
                )
            if "kv_memory_priority" in descriptor:
                result["kv_memory_priority_observation"] = kv_priority_observation(
                    descriptor, matches[0].environ(), text
                )
                result["observed_native_modules_sha256"].update(
                    native_module_hashes(
                        effective_exe, mappings, members=("llama.dll",)
                    )
                )
            if "vulkan_suballocation_bytes" in descriptor:
                result["buffer_packing_observation"] = buffer_packing_observation(
                    descriptor, p.environ(), text
                )
                if "vulkan_memory_policy" in descriptor:
                    result["observed_native_modules_sha256"].update(
                        native_module_hashes(
                            effective_exe, mappings, members=("llama.dll",)
                        )
                    )
            if "cpu_projector_mapping" in descriptor:
                result["cpu_projector_mapping_observation"] = (
                    cpu_projector_mapping_observation(descriptor, p.environ(), text)
                )
                result["observed_native_modules_sha256"].update(
                    native_module_hashes(effective_exe, mappings, members=("mtmd.dll",))
                )
            if "host_ram_admission" in descriptor:
                result["host_ram_admission_observation"] = (
                    host_ram_admission_observation(
                        descriptor,
                        p.environ(),
                        declaration["guard_settings_before"]["values"],
                        text,
                    )
                )
        result["status"] = "passed"
    except BaseException as error:
        result["error"] = type(error).__name__ + ": " + str(error)[:800]
    finally:
        if phase_probe:
            try:
                phase_probe.close()
                observation = phase_probe.result()
                write(output / "phase-observation.json", observation)
                if observation["error"]:
                    result.update(
                        status="failed", diagnostic_error=observation["error"]
                    )
            except BaseException as error:
                result.update(status="failed", diagnostic_retirement_error=str(error))
        if api is not None:
            try:
                state = api.request("GET", "/v1/status")
                result["before_retirement"] = state
                if loaded_report:
                    if (
                        state["model"] != args.model
                        or state["load_memory_guard"]["report"] != loaded_report
                        or state["activity"]["in_flight"]
                    ):
                        raise RuntimeError(
                            "Active/changed ownership; retirement refused"
                        )
                    if (
                        requests_before is not None
                        and state["activity"]["requests"] != requests_before + submitted
                    ):
                        raise RuntimeError(
                            "Unexpected request activity; shared model preserved"
                        )
                    if state["loaded"]:
                        result["unload"] = api.request(
                            "POST", "/v1/unload", {}, timeout=90
                        )
                    result["after"] = api.request("GET", "/v1/status")
                    path = Path(loaded_report)
                    if not path.resolve().is_relative_to(
                        (runtime / "benchmarks").resolve()
                    ):
                        raise RuntimeError("Guard report outside owned root")
                    report = json.loads(path.read_text())
                    result["guard_report_sha256"] = sha(path)
                    result["guard_outcome"] = {
                        k: report.get(k)
                        for k in (
                            "status",
                            "reason",
                            "retired",
                            "action_worker_retired",
                            "telemetry_worker_retired",
                            "retirement_error",
                            "host_extrema",
                            "physical_residency",
                            "residency",
                            "comparison_saved_policy",
                            "comparison_guard_refusals",
                        )
                    }
                    result["retired"] = (
                        not result["after"]["loaded"]
                        and report.get("retired") is True
                        and report.get("action_worker_retired") is True
                        and report.get("telemetry_worker_retired") is True
                        and not report.get("reason")
                        and not report.get("retirement_error")
                    )
                    if owner:
                        result["exact_engine_retired"] = (
                            not psutil.pid_exists(owner["pid"])
                            or psutil.Process(owner["pid"]).create_time()
                            != owner["created"]
                        )
                        result["retired"] = (
                            result["retired"] and result["exact_engine_retired"]
                        )
                    if not result["retired"]:
                        raise RuntimeError("Clean model retirement not proven")
                after_settings = api.request("GET", "/v1/guard-settings")
                result["guard_settings_unchanged"] = after_settings[
                    "values"
                ] == declaration["guard_settings_before"]["values"] and (
                    comparison_revision is None
                    or after_settings["revision"] == comparison_revision
                )
                result["protected_files_unchanged"] = all(
                    sha(p) == digest
                    for p, digest in declaration.get("protected_sha256", {}).items()
                )
                if (
                    not result["guard_settings_unchanged"]
                    or not result["protected_files_unchanged"]
                ):
                    raise RuntimeError("Protected configuration drift")
            except BaseException as error:
                result.update(status="failed", retirement_error=str(error))
            api.key = None
        result["wall_seconds"] = time.monotonic() - started
        result["chatgpt_processes_after"] = sum(
            (p.info["name"] or "").lower() == "chatgpt.exe"
            for p in psutil.process_iter(["name"])
        )
        write(output / "result.json", result)
        print(
            json.dumps(
                {
                    k: v
                    for k, v in result.items()
                    if k
                    in (
                        "status",
                        "error",
                        "retirement_error",
                        "retired",
                        "exact_engine_retired",
                        "load_wall_seconds",
                        "guard_settings_unchanged",
                        "protected_files_unchanged",
                        "wall_seconds",
                        "chatgpt_processes_before",
                        "chatgpt_processes_after",
                    )
                },
                indent=2,
            ),
            flush=True,
        )
    raise SystemExit(0 if result["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
