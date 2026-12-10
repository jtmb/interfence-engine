"""Pinned CyberTiel Q4_K_XL/MTP setup; importing never loads a model."""

import datetime
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

import qwen36_allocation_guard as guard
from model_library import owned_model_path, owned_profile

REPO = "peculiar-ragdoll/Cyber-Tiel-Coder-35B-A3B-GGUF-MTP"
REVISION = "b62212407346cb7aafcc8d2788a1844555002fd3"
FILE = "Cyber-Tiel-Coder-35B-A3B-MTP-UD-Q4_K_XL.gguf"
MODEL = (
    Path(
        owned_model_path(
            r"F:\models\peculiar-ragdoll\Cyber-Tiel-Coder-35B-A3B-GGUF-MTP"
        )
    )
    / FILE
)
BYTES = 22749880640
SHA256 = "0bbcf3cc9be4c976bad20e641baf629dad9c178d39ebdc9cd72129179943c06a"
RECEIPT = guard.ROOT / "2026-11-05_cybertiel-mtp-q4xl-acquisition.json"
HEADER = guard.ROOT / "2026-11-05_cybertiel-mtp-q4xl-header.json"
NATIVE = "cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp"
ALIAS = "cybertiel-35b"
EXE_SHA256 = "da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036"
RUNTIME = Path(r"D:\Codex\strata\model-console\loader-build\runtime")
EXE = str(RUNTIME / "llama-server.exe")
RUNTIME_MANIFEST = RUNTIME.parent / "runtime-manifest.json"
VULKANINFO = Path(r"C:\Windows\system32\vulkaninfo.exe")
VULKAN_GPU = "AMD Radeon RX 7900 XT"
DISABLE_HOST_VISIBLE = "GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM"
EXPERT_CACHE_ROOT = Path(r"D:\Codex\strata\model-console\expert-cache-clang-build")
EXPERT_CACHE_RECEIPT_SHA256 = (
    "bbe01d7da43e8ee47386c2a013a9877d84a15a7b523b104ab066b5d7ad5a95e9"
)
EXPERT_CACHE_ENV = "GGML_CPU_EXPERT_RESIDENT_MIB"
EXPERT_STREAM_ROOT = Path(r"D:\Codex\strata\model-console\expert-stream-pageable-build")
EXPERT_STREAM_RECEIPT_SHA256 = (
    "f5cce4b06aff7bdefb8c74cba6e3949639d5ed99b58ffac197368817467e876d"
)
EXPERT_STREAM_ENV = "CYBERTIEL_STREAM_EXPERT_RELEASE"
MANAGED_FAST = "cpu16-mtp2-cpuvision-v1"
MANAGED_FALLBACK = "cpu26-mtp3-gpuvision-v1"
MANAGED_CACHE = "cpu16-mtp2-cpuvision-cache-v1"
MANAGED_CACHE_NONE = "cpu16-mtp2-cpuvision-cache-none-v1"
MANAGED_CACHE_NONE_NOCKPT = "cpu16-mtp2-cpuvision-cache-none-nockpt-v1"
MANAGED_CACHE_OFF = "cpu16-mtp2-cpuvision-cache-off-v1"
MANAGED_FASTEST = "cpu16-u256-mtp3-t10-cache-v1"
MANAGED_ADAPTIVE = "cpu16-u256-mtp3-t10-cache-adaptive-v1"
MANAGED_COPIED = "cpu16-u256-mtp3-t10-cache-copied-ram-v1"
PROJECTOR = str(MODEL.parent / "mmproj-BF16.gguf")


def parse_rebar_memory_capability(text):
    """Require coherent host-visible memory on the exact monitored GPU's local heap."""
    if not isinstance(text, str) or not text:
        raise guard.GuardError("Vulkan memory-property output is empty")
    gpu_sections = re.split(r"(?m)^GPU\d+:\s*$", text)
    matches = []
    for section in gpu_sections[1:]:
        name = re.search(r"(?m)^\s*deviceName\s*=\s*(.*?)\s*$", section)
        if name and name.group(1) == VULKAN_GPU:
            matches.append(section)
    if len(matches) != 1:
        raise guard.GuardError(
            "Vulkan properties do not identify exactly one RX 7900 XT"
        )
    section = matches[0]
    heap_table = re.search(r"(?m)^\s*memoryHeaps:\s*count\s*=\s*(\d+)\s*$", section)
    type_table = re.search(r"(?m)^\s*memoryTypes:\s*count\s*=\s*(\d+)\s*$", section)
    if not heap_table or not type_table or heap_table.end() >= type_table.start():
        raise guard.GuardError(
            "Vulkan memory heap/type tables are missing or malformed"
        )
    heap_count, type_count = int(heap_table.group(1)), int(type_table.group(1))
    heap_text = section[heap_table.end() : type_table.start()]
    heap_rows = list(re.finditer(r"(?m)^\s*memoryHeaps\[(\d+)\]:\s*$", heap_text))
    type_text = section[type_table.end() :]
    type_rows = list(re.finditer(r"(?m)^\s*memoryTypes\[(\d+)\]:\s*$", type_text))
    if [int(row.group(1)) for row in heap_rows] != list(range(heap_count)) or [
        int(row.group(1)) for row in type_rows
    ] != list(range(type_count)):
        raise guard.GuardError("Vulkan memory-property table is incomplete")
    local_heaps = set()
    heaps = []
    for i, row in enumerate(heap_rows):
        end = heap_rows[i + 1].start() if i + 1 < len(heap_rows) else len(heap_text)
        block = heap_text[row.end() : end]
        device_local = bool(
            re.search(r"(?m)^\s*MEMORY_HEAP_DEVICE_LOCAL_BIT\s*$", block)
        )
        if device_local:
            local_heaps.add(int(row.group(1)))
        size = re.search(r"(?m)^\s*heapSize\s*=\s*(\d+)\s*$", block)
        heaps.append(
            {
                "index": int(row.group(1)),
                "device_local": device_local,
                "heap_size": int(size.group(1)) if size else None,
            }
        )
    eligible = []
    memory_types = []
    required = {"DEVICE_LOCAL", "HOST_VISIBLE", "HOST_COHERENT"}
    for i, row in enumerate(type_rows):
        end = type_rows[i + 1].start() if i + 1 < len(type_rows) else len(type_text)
        block = type_text[row.end() : end]
        heap = re.search(r"(?m)^\s*heapIndex\s*=\s*(\d+)\s*$", block)
        flags = set(re.findall(r"(?m)^\s*MEMORY_PROPERTY_([A-Z0-9_]+)_BIT\s*$", block))
        heap_index = int(heap.group(1)) if heap else None
        memory_types.append(
            {
                "index": int(row.group(1)),
                "heap_index": heap_index,
                "flags": sorted(flags),
                "device_local": bool(
                    heap_index is not None and heap_index in local_heaps
                ),
            }
        )
        if heap and heap_index in local_heaps and required.issubset(flags):
            eligible.append(
                {"memory_type": int(row.group(1)), "heap_index": heap_index}
            )
    if not eligible:
        raise guard.GuardError(
            "RX 7900 XT has no coherent host-visible device-local Vulkan memory type"
        )
    return {
        "device_name": VULKAN_GPU,
        "device_local_heaps": sorted(local_heaps),
        "eligible_memory_types": eligible,
        "heaps": heaps,
        "memory_types": memory_types,
        "vulkaninfo_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }


def verify_rebar_memory_capability():
    """Read-only Vulkan enumeration; fail closed on tool, identity or property uncertainty."""
    if os.name != "nt" or not VULKANINFO.is_file():
        raise guard.GuardError(
            "Pinned Windows vulkaninfo capability probe is unavailable"
        )
    try:
        result = subprocess.run(
            [str(VULKANINFO), "--text"], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise guard.GuardError("Vulkan memory-property probe failed") from error
    if (
        result.returncode
        or len(result.stdout.encode("utf-8", errors="replace")) > 8 * 2**20
    ):
        raise guard.GuardError(
            "Vulkan memory-property probe returned an error or exceeded its output bound"
        )
    return parse_rebar_memory_capability(result.stdout)


def environment_for_plan(plan, base=None):
    """Apply only reviewed process-local environment changes, including removals."""
    if declares_copied_ram(plan):
        restore_copied_recipe(plan)
    environment = dict(os.environ if base is None else base)
    removals = plan.get("environment_remove", [])
    if (
        not isinstance(removals, list)
        or len(set(removals)) != len(removals)
        or any(key != DISABLE_HOST_VISIBLE for key in removals)
    ):
        raise guard.GuardError("Unreviewed process environment removal")
    overrides = plan.get("environment_overrides", {})
    if not isinstance(overrides, dict) or any(
        not isinstance(k, str) or not isinstance(v, str) for k, v in overrides.items()
    ):
        raise guard.GuardError("Invalid process environment override")
    for key in removals:
        environment.pop(key, None)
    environment.update(overrides)
    return environment


RUNTIME_MANIFEST_SHA256 = (
    "54d2600bc72ed4e422610ad8560bf5905a13f2b778b5e450a757c986be5c02bb"
)


def verify_header():
    h = json.loads(HEADER.read_text())
    meta = h["metadata"]
    names = {t["name"] for t in h["tensors"]}
    if (
        (h["repo"], h["revision"], h["file"], h["artifact_bytes"])
        != (REPO, REVISION, FILE, BYTES)
        or meta.get("general.architecture") != "qwen35moe"
        or meta.get("qwen35moe.block_count") != 41
        or meta.get("qwen35moe.nextn_predict_layers") != 1
        or meta.get("qwen35moe.context_length", 0) < 131072
        or len(names) != 753
        or not any("blk.40.nextn." in n for n in names)
    ):
        raise guard.GuardError("Pinned CyberTiel header/MTP identity differs")


def build_plan():
    verify_header()
    cpu_pattern = (
        "^blk\\.("
        + "|".join(map(str, range(22)))
        + ")\\.ffn_(gate|up)_exps\\.weight$=CPU"
    )
    args = [
        "-m",
        str(MODEL),
        "--ctx-size",
        "131072",
        "--parallel",
        "1",
        "--device",
        "Vulkan0",
        "--n-gpu-layers",
        "99",
        "--flash-attn",
        "on",
        "--cache-type-k",
        "q8_0",
        "--cache-type-v",
        "q8_0",
        "--batch-size",
        "512",
        "--ubatch-size",
        "128",
        "--threads",
        "8",
        "--threads-batch",
        "8",
        "--jinja",
        "--temp",
        "0.6",
        "--top-k",
        "20",
        "--top-p",
        "0.95",
        "--min-p",
        "0",
        "--repeat-penalty",
        "1",
        "--presence-penalty",
        "0",
        "--fit",
        "off",
        "--no-context-shift",
        "--spec-type",
        "draft-mtp",
        "--load-mode",
        "mmap",
        "--no-host",
        "--no-repack",
        "--log-verbosity",
        "4",
        "--cache-ram",
        "0",
        "--ctx-checkpoints",
        "0",
        "--spec-draft-n-max",
        "3",
        "--spec-draft-n-min",
        "0",
        "--spec-draft-p-min",
        "0.0",
        "--spec-draft-ngl",
        "99",
        "--spec-draft-device",
        "Vulkan0",
        "--spec-draft-type-k",
        "q8_0",
        "--spec-draft-type-v",
        "q8_0",
        "--spec-draft-sampling",
        "greedy",
        "--override-tensor",
        cpu_pattern,
        "--spec-draft-n-ubatch",
        "32",
        "--host",
        "127.0.0.1",
        "--port",
        str(guard.PORT),
        "--alias",
        NATIVE,
    ]
    return {
        "exe": EXE,
        "argv": args,
        "artifact_kind": "cybertiel-mtp-q4xl-v1",
        "environment_overrides": {"GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM": "1"},
        "loader_patch": "Pinned abb76ab38: no eager prefetch,16MiB GPU uploads, release completed upload source pages",
        "runtime_manifest_sha256": RUNTIME_MANIFEST_SHA256,
        "model": {
            "path": str(MODEL),
            "bytes": BYTES,
            "sha256": SHA256,
            "quantization": "UD-Q4_K_XL",
            "integrated_mtp": True,
        },
        "verified_head": {
            "path": str(MODEL),
            "bytes": BYTES,
            "sha256": SHA256,
            "integrated": True,
        },
        "context_capacity": 131072,
        "text_only": True,
        "target_kv": "q8_0",
        "draft_kv": "q8_0",
        "mtp_requirement": "Verified block40 NextN tensors; native MTP enabled, no external draft copy",
        "load_mode_requested": "mmap (file-backed weights; no CPU repacking)",
        "placement_source": "CyberTiel CPUgate/up22 and ubatch128 balance RAM/VRAM for128K; same weights/KV/MTP3/threads8/batch512; no TPS claim",
        "cache_tradeoff": "No RAM prompt snapshots or recurrent rewind checkpoints; more prompt reprocessing",
    }


def declares_copied_ram(plan):
    from allocation_adapters import COPIED_RESIDENCY_ADAPTER, CopiedWeights

    return (
        plan.get("managed_profile_id") == MANAGED_COPIED
        or (plan.get("allocation_capabilities") or {}).get("physical_residency_adapter")
        == COPIED_RESIDENCY_ADAPTER
        or (plan.get("allocation_policy") or {}).get("adapter") == CopiedWeights.id
    )


def restore_copied_recipe(plan):
    """Validate the exact opted-in recipe and recover the retained fast plan."""
    from allocation_adapters import COPIED_RESIDENCY_ADAPTER, restore_allocation_recipe

    try:
        restored = restore_allocation_recipe(plan)
    except (ValueError, KeyError, TypeError) as error:
        raise guard.GuardError("Unreviewed copied RAM allocation record") from error
    identity = restored.get("managed_profile_id")
    if identity == MANAGED_COPIED:
        expected = runtime_plan(managed_profile(MANAGED_COPIED), NATIVE, 19082)
    elif (
        identity == MANAGED_FASTEST
        and (restored.get("allocation_capabilities") or {}).get(
            "physical_residency_adapter"
        )
        == COPIED_RESIDENCY_ADAPTER
    ):
        expected = runtime_plan(
            managed_profile(MANAGED_FASTEST, copied_working_set=True), NATIVE, 19082
        )
    else:
        raise guard.GuardError(
            "Copied RAM control requires a reviewed CyberTiel profile identity"
        )
    # These are appended by the controller and preflight; all other keys are
    # part of the exact recipe. Do not admit fit, benchmark or native wrappers.
    controller_fields = {
        "hard_ram_floor_bytes",
        "early_stop_bytes",
        "hard_commit_floor_bytes",
        "commit_early_stop_bytes",
        "physical_ram_policy",
        "commit_policy",
        "effective_interactive_policy",
        "guard_settings_revision",
    }
    observations = {"device_preflight", "rebar_memory_capability"}
    recipe = {
        key: value
        for key, value in restored.items()
        if key not in controller_fields | observations
    }
    if recipe != expected:
        raise guard.GuardError(
            "Copied RAM control requires the exact canonical CyberTiel recipe without nested adapters"
        )
    if controller_fields & restored.keys():
        from interactive_guard_settings import resolve

        try:
            policy = resolve(restored["effective_interactive_policy"])
            revision = restored["guard_settings_revision"]
        except (ValueError, KeyError, TypeError) as error:
            raise guard.GuardError("Invalid copied RAM interactive guards") from error
        ram, commit = policy["ram_stop_bytes"], policy["commit_stop_bytes"]
        guards = dict(
            hard_ram_floor_bytes=ram,
            early_stop_bytes=ram,
            hard_commit_floor_bytes=commit,
            commit_early_stop_bytes=commit,
            physical_ram_policy="interactive-configurable-v1",
            commit_policy="interactive-configurable-v1",
            effective_interactive_policy=policy,
            guard_settings_revision=revision,
        )
        if (
            not isinstance(revision, str)
            or not revision
            or any(restored.get(k) != v for k, v in guards.items())
        ):
            raise guard.GuardError(
                "Copied RAM receiver guards differ from the saved interactive settings"
            )
    return runtime_plan(managed_profile(MANAGED_FASTEST), NATIVE, 19082)


def verify_artifact(plan):
    if declares_copied_ram(plan):
        original = restore_copied_recipe(plan)
        verify_artifact(original)
        if "rebar_memory_capability" in original:
            plan["rebar_memory_capability"] = copy.deepcopy(
                original["rebar_memory_capability"]
            )
        return
    if "allocation_policy" in plan:
        from allocation_adapters import restore_allocation_recipe

        # Validate the exact one-flag transformation AND the entire original
        # pinned recipe/runtime/assets. No arbitrary placement/settings exemption.
        try:
            original = restore_allocation_recipe(plan)
        except (ValueError, KeyError, TypeError) as error:
            raise guard.GuardError(
                "Unreviewed file-backed allocation transformation"
            ) from error
        if "benchmark_guard" in plan:
            raise guard.GuardError(
                "Interactive file-backed loading cannot alter a benchmark"
            )
        verify_artifact(original)
        if "rebar_memory_capability" in original:
            plan["rebar_memory_capability"] = copy.deepcopy(
                original["rebar_memory_capability"]
            )
        return
    regression_id = plan.get("regression_candidate_id")
    if regression_id is not None:
        expected = regression_candidate_plan(
            regression_id, port=plan.get("port", 19082)
        )
        for key, value in expected.items():
            if key != "purpose" and plan.get(key) != value:
                raise guard.GuardError(
                    "Regression candidate differs from its finite recipe: " + key
                )
        return
    managed_id = plan.get("managed_profile_id")
    if managed_id is not None:
        reviewed = managed_candidate_plan(managed_id)
        reviewed["argv"][reviewed["argv"].index("--port") + 1] = "19082"
        reviewed["port"] = 19082
        for key, value in reviewed.items():
            if key not in ("purpose",) and plan.get(key) != value:
                raise guard.GuardError(
                    "Managed CyberTiel differs from the qualified recipe: " + key
                )
    cpu_layers = plan.get("benchmark_u512_cpu_layers")
    u512_mtp = plan.get("benchmark_u512_mtp", 3)
    cpu_vision = plan.get("benchmark_u512_vision_cpu", False)
    if cpu_layers is not None and (
        type(cpu_layers) is not int
        or type(u512_mtp) is not int
        or type(cpu_vision) is not bool
        or (cpu_layers, u512_mtp, cpu_vision)
        not in (
            (20, 3, False),
            (21, 3, False),
            (22, 3, False),
            (20, 2, False),
            (17, 3, True),
            (16, 3, True),
            (16, 2, True),
        )
        or plan.get("requires_pageable_cpu_workspace") is not True
        or plan.get("requires_rebar_visible_memory") is not True
        or plan.get("benchmark_cpu_gate_up_layers") != cpu_layers
        or plan.get("benchmark_ubatch") != 512
        or plan.get("benchmark_candidate_id")
        != f"cpu{cpu_layers}-t16-b12-pageable-u512-rebar-mtp{u512_mtp}"
        + ("-cpuvision" if cpu_vision else "")
        + "-v1"
    ):
        raise guard.GuardError(
            "Ubatch512 GPU-placement candidate requires its exact private identity"
        )
    for ubatch, marker, identity in (
        (
            384,
            "benchmark_prefill_ubatch384",
            "cpu26-t16-b12-pageable-u384-rebar-mtp3-v1",
        ),
        (
            512,
            "benchmark_prefill_ubatch512",
            "cpu26-t16-b12-pageable-u512-rebar-mtp3-v1",
        ),
        (
            384,
            "benchmark_prefill_aligned384",
            "cpu26-t16-b12-pageable-b768-u384-rebar-mtp3-v1",
        ),
    ):
        if plan.get(marker) and (
            plan.get("requires_pageable_cpu_workspace") is not True
            or plan.get("requires_rebar_visible_memory") is not True
            or plan.get("benchmark_ubatch") != ubatch
            or plan.get("benchmark_candidate_id") != identity
        ):
            raise guard.GuardError(
                f"Prefill{ubatch} requires its exact private pageable/ReBAR identity"
            )
    if plan.get("benchmark_decode_full17") and (
        plan.get("requires_pageable_cpu_workspace") is not True
        or plan.get("requires_rebar_visible_memory") is not True
        or plan.get("benchmark_cpu_full_expert_layers") != 17
        or plan.get("benchmark_candidate_id")
        != "cpu17-full-t16-b12-pageable-u256-rebar-mtp3-v1"
    ):
        raise guard.GuardError(
            "Full17 decode candidate requires its exact private pageable/ReBAR identity"
        )
    raw = RUNTIME_MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest() != RUNTIME_MANIFEST_SHA256:
        raise guard.GuardError("Pinned CyberTiel loader manifest differs")
    runtime = json.loads(raw)
    for item in runtime["files"]:
        path = RUNTIME / item["name"]
        if (
            not path.resolve().is_relative_to(RUNTIME.resolve())
            or path.stat().st_size != item["bytes"]
            or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]
        ):
            raise guard.GuardError(
                "Pinned CyberTiel loader file differs: " + item["name"]
            )
    if plan.get("requires_mapped_expert_cache"):
        receipt_path = EXPERT_CACHE_ROOT / "build-receipt.json"
        if (
            hashlib.sha256(receipt_path.read_bytes()).hexdigest()
            != EXPERT_CACHE_RECEIPT_SHA256
        ):
            raise guard.GuardError("Mapped-expert CPU build receipt differs")
        candidate_runtime = EXPERT_CACHE_ROOT / "runtime"
        if (
            plan.get("exe") != str(candidate_runtime / "llama-server.exe")
            or plan.get("mapped_expert_cache_mib") != 4096
            or plan.get("environment_overrides", {}).get(EXPERT_CACHE_ENV) != "4096"
        ):
            raise guard.GuardError("Mapped-expert cache runtime or budget differs")
        cache_receipt = json.loads(receipt_path.read_text())
        if (
            cache_receipt.get("state") != "built"
            or cache_receipt.get("fixture_status") != "passed"
        ):
            raise guard.GuardError("Mapped-expert CPU build/fixture unqualified")
        for item in cache_receipt["files"]:
            path = candidate_runtime / item["name"]
            if (
                not path.resolve().is_relative_to(candidate_runtime.resolve())
                or path.stat().st_size != item["bytes"]
                or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]
            ):
                raise guard.GuardError(
                    "Mapped-expert CPU runtime file differs: " + item["name"]
                )
    if plan.get("requires_expert_stream_upload") or plan.get(
        "requires_pageable_cpu_workspace"
    ):
        path = EXPERT_STREAM_ROOT / "build-receipt.json"
        if (
            hashlib.sha256(path.read_bytes()).hexdigest()
            != EXPERT_STREAM_RECEIPT_SHA256
        ):
            raise guard.GuardError("Expert streaming build receipt differs")
        streamed = json.loads(path.read_text())
        runtime_path = EXPERT_STREAM_ROOT / "runtime"
        if (
            streamed.get("state") != "built"
            or streamed.get("fixture_status") != "passed"
            or streamed.get("pageable_cpu_workspace") is not True
            or plan["exe"] != str(runtime_path / "llama-server.exe")
            or plan.get("environment_overrides", {}).get(EXPERT_STREAM_ENV) != "1"
        ):
            raise guard.GuardError(
                "Expert streaming build, process scope or prefill size differs"
            )
        if plan.get("requires_pageable_cpu_workspace"):
            expected_plan = with_pageable_cpu_ubatch256(
                cpu26_t16_b12_min1024_rebar_none_load_benchmark_plan(
                    json.loads(
                        Path(
                            r"D:\Codex\strata\profiles\cybertiel35b-q4xl-mtp-guarded.json"
                        ).read_text(encoding="utf-8-sig")
                    )
                )
                if plan.get("requires_rebar_visible_memory")
                else cpu26_t16_b12_min1024_none_load_control_plan(
                    json.loads(
                        Path(
                            r"D:\Codex\strata\profiles\cybertiel35b-q4xl-mtp-guarded.json"
                        ).read_text(encoding="utf-8-sig")
                    )
                )
            )
            if plan.get("benchmark_decode_mtp6"):
                expected_plan = with_decode_mtp6(expected_plan)
            if plan.get("benchmark_decode_full17"):
                expected_plan = with_decode_full17(expected_plan)
            if plan.get("benchmark_decode_mtp2"):
                expected_plan = with_decode_mtp2(expected_plan)
            if plan.get("benchmark_decode_threads24"):
                expected_plan = with_decode_threads24(expected_plan)
            if plan.get("benchmark_decode_pmin50"):
                expected_plan = with_decode_pmin50(expected_plan)
            if plan.get("benchmark_prefill_ubatch384"):
                expected_plan = with_prefill_ubatch384(expected_plan)
            if plan.get("benchmark_prefill_ubatch512"):
                expected_plan = with_prefill_ubatch(expected_plan, 512)
            if plan.get("benchmark_prefill_aligned384"):
                expected_plan = with_prefill_ubatch(expected_plan, 384, batch=768)
            if plan.get("benchmark_u512_cpu_layers") is not None:
                expected_plan = with_u512_cpu_layers(
                    with_prefill_ubatch(expected_plan, 512),
                    plan["benchmark_u512_cpu_layers"],
                    mtp=plan.get("benchmark_u512_mtp", 3),
                    vision_cpu=plan.get("benchmark_u512_vision_cpu", False),
                )
            if managed_id is not None:
                expected_plan["argv"][expected_plan["argv"].index("--port") + 1] = (
                    "19082"
                )
            if (
                plan["argv"] != expected_plan["argv"]
                or plan.get("benchmark_ubatch") != expected_plan["benchmark_ubatch"]
                or plan.get("benchmark_moe_cache_mib") is not None
            ):
                # Managed plans were already compared field-for-field to their
                # exact managed recipe above; this legacy expected plan is CPU26.
                if managed_id is None:
                    raise guard.GuardError(
                        "Pageable CPU workspace requires its exact reviewed CPU26 t16/b12 none-load plan"
                    )
        elif plan.get("benchmark_ubatch") != 2048 or any(
            plan["argv"].count(flag) != 1
            or plan["argv"][plan["argv"].index(flag) + 1] != "2048"
            for flag in ("--batch-size", "--ubatch-size")
        ):
            raise guard.GuardError("Expert streaming prefill size differs")
        for item in streamed["files"]:
            file = runtime_path / item["name"]
            if (
                not file.resolve().is_relative_to(runtime_path.resolve())
                or file.stat().st_size != item["bytes"]
                or hashlib.sha256(file.read_bytes()).hexdigest() != item["sha256"]
            ):
                raise guard.GuardError(
                    "Expert streaming runtime file differs: " + item["name"]
                )
    expected = build_plan()
    if (
        plan.get("artifact_kind") != expected["artifact_kind"]
        or plan.get("model") != expected["model"]
        or plan.get("verified_head") != expected["verified_head"]
    ):
        raise guard.GuardError("Unreviewed CyberTiel artifact/head")
    receipt = json.loads(RECEIPT.read_text())
    identity = {
        "repository": REPO,
        "revision": REVISION,
        "file": FILE,
        "bytes": BYTES,
        "sha256": SHA256,
        "path": str(MODEL),
    }
    if receipt.get("state") != "verified" or any(
        (owned_model_path(receipt.get(k)) if k == "path" else receipt.get(k)) != v
        for k, v in identity.items()
    ):
        raise guard.GuardError(
            "Full CyberTiel artifact verification receipt unavailable"
        )
    st = MODEL.stat()
    if (
        st.st_size != BYTES
        or st.st_mtime
        > datetime.datetime.fromisoformat(receipt["verified_utc"]).timestamp()
    ):
        raise guard.GuardError("CyberTiel artifact changed after verification")
    if plan.get("requires_rebar_visible_memory"):
        expected_overrides = (
            {EXPERT_CACHE_ENV: "4096"}
            if plan.get("requires_mapped_expert_cache")
            else {}
        )
        if plan.get("requires_expert_stream_upload") or plan.get(
            "requires_pageable_cpu_workspace"
        ):
            expected_overrides[EXPERT_STREAM_ENV] = "1"
        if (
            plan.get("benchmark_rebar_visible_memory") is not True
            or plan.get("environment_overrides") != expected_overrides
            or plan.get("environment_remove") != [DISABLE_HOST_VISIBLE]
            or plan["argv"].count("--image-min-tokens") != 1
            or plan["argv"][plan["argv"].index("--image-min-tokens") + 1] != "1024"
        ):
            raise guard.GuardError(
                "ReBAR candidate process scope or image-floor settings differ"
            )
        load_mode_indices = [
            i for i, value in enumerate(plan["argv"]) if value == "--load-mode"
        ]
        if (
            len(load_mode_indices) != 1
            or load_mode_indices[0] + 1 >= len(plan["argv"])
            or plan["argv"][load_mode_indices[0] + 1]
            != ("none" if plan.get("requires_rebar_none_load_mode") else "mmap")
        ):
            raise guard.GuardError(
                "ReBAR candidate load mode differs from its reviewed identity"
            )
        if plan.get("requires_rebar_none_load_mode") is not None and (
            plan.get("requires_rebar_none_load_mode") is not True
            or plan.get("benchmark_rebar_none_load_mode") is not True
        ):
            raise guard.GuardError("Unreviewed ReBAR none-load candidate marker")
        if (
            plan.get("requires_rebar_none_load_mode")
            and not plan.get("benchmark_decode_full17")
            and managed_id is None
        ):
            cpu_layers = plan.get("benchmark_cpu_gate_up_layers")
            thread_count = plan.get("benchmark_cpu_thread_count", 8)
            batch_thread_count = plan.get(
                "benchmark_cpu_batch_thread_count", thread_count
            )
            candidate_ids = {
                (24, 8, 8): "cpu24-v2-vision-min1024-rebar-none-load-v1",
                (25, 8, 8): "cpu25-v2-vision-min1024-rebar-none-load-v1",
                (26, 8, 8): "cpu26-v2-vision-min1024-rebar-none-load-v1",
                (26, 12, 12): "cpu26-t12-v2-vision-min1024-rebar-none-load-v1",
                (26, 16, 12): (
                    "cpu26-t16-b12-pageable-u256-rebar-mtp2-v1"
                    if plan.get("benchmark_decode_mtp2")
                    else "cpu26-t16-b12-pageable-u256-rebar-mtp3-pmin50-v1"
                    if plan.get("benchmark_decode_pmin50")
                    else "cpu26-t16-b12-pageable-u384-rebar-mtp3-v1"
                    if plan.get("benchmark_prefill_ubatch384")
                    else "cpu26-t16-b12-pageable-u512-rebar-mtp3-v1"
                    if plan.get("benchmark_prefill_ubatch512")
                    else "cpu26-t16-b12-pageable-b768-u384-rebar-mtp3-v1"
                    if plan.get("benchmark_prefill_aligned384")
                    else "cpu26-t16-b12-v2-vision-min1024-rebar-none-load-v1"
                ),
                (26, 16, 16): "cpu26-t16-b16-v2-vision-min1024-rebar-none-load-v1",
                (26, 24, 12): (
                    "cpu26-t24-b12-pageable-u256-rebar-mtp2-v1"
                    if plan.get("benchmark_decode_threads24")
                    else "cpu26-t24-b12-v2-vision-min1024-rebar-none-load-v1"
                ),
                (27, 16, 12): (
                    "cpu27-t16-b12-pageable-u256-rebar-mtp6-v1"
                    if plan.get("benchmark_decode_mtp6")
                    else "cpu27-t16-b12-v2-vision-min1024-rebar-none-load-v1"
                ),
                (27, 16, 16): "cpu27-t16-b16-v2-vision-min1024-rebar-none-load-v1",
            }
            if plan.get("benchmark_u512_cpu_layers") in (16, 17, 20, 21, 22):
                n = plan["benchmark_u512_cpu_layers"]
                candidate_ids[(n, 16, 12)] = (
                    f"cpu{n}-t16-b12-pageable-u512-rebar-mtp{u512_mtp}"
                    + ("-cpuvision" if cpu_vision else "")
                    + "-v1"
                )
            if (
                type(cpu_layers) is not int
                or type(thread_count) is not int
                or type(batch_thread_count) is not int
                or (cpu_layers, thread_count, batch_thread_count) not in candidate_ids
            ):
                raise guard.GuardError(
                    "ReBAR none-load CPU expert placement is unreviewed"
                )
            layers = "|".join(map(str, range(cpu_layers)))
            expected_override = rf"^blk\.({layers})\.ffn_(gate|up)_exps\.weight$=CPU"
            if (
                plan.get("benchmark_candidate_id")
                != candidate_ids[(cpu_layers, thread_count, batch_thread_count)]
                or plan["argv"].count("--override-tensor") != 1
                or plan["argv"][plan["argv"].index("--override-tensor") + 1]
                != expected_override
                or plan["argv"].count("--threads") != 1
                or plan["argv"][plan["argv"].index("--threads") + 1]
                != str(thread_count)
                or plan["argv"].count("--threads-batch") != 1
                or plan["argv"][plan["argv"].index("--threads-batch") + 1]
                != str(batch_thread_count)
            ):
                raise guard.GuardError(
                    "ReBAR none-load candidate identity or expert placement differs"
                )
        elif (
            plan.get("benchmark_candidate_id")
            == "cpu27-t16-b12-v2-vision-min1024-rebar-mmap-v1"
        ):
            reviewed = {
                "--threads": "16",
                "--threads-batch": "12",
                "--load-mode": "mmap",
                "--override-tensor": rf"^blk\.({'|'.join(map(str, range(27)))})\.ffn_(gate|up)_exps\.weight$=CPU",
            }
            if (
                plan.get("benchmark_cpu_gate_up_layers"),
                plan.get("benchmark_cpu_thread_count"),
                plan.get("benchmark_cpu_batch_thread_count"),
            ) != (27, 16, 12) or any(
                plan["argv"].count(flag) != 1
                or plan["argv"][plan["argv"].index(flag) + 1] != value
                for flag, value in reviewed.items()
            ):
                raise guard.GuardError(
                    "CPU27 mmap ReBAR placement or thread identity differs"
                )
        elif plan.get("benchmark_candidate_id") in (
            "native-moe-cache10240-v2-vision-min1024-rebar-v1",
            "native-moe-cache6144-v2-vision-min1024-rebar-v1",
            "native-moe-cache5120-v2-vision-min1024-rebar-v1",
        ):
            cache_mib = plan.get("benchmark_moe_cache_mib")
            required = {
                "--moe-cache-mib": str(cache_mib),
                "--threads": "16",
                "--threads-batch": "12",
                "--load-mode": "mmap",
            }
            required["--n-cpu-moe"] = "40"
            if (
                "--cpu-moe" in plan["argv"]
                or "--override-tensor" in plan["argv"]
                or "--no-op-offload" in plan["argv"]
                or cache_mib not in (5120, 6144, 10240)
                or plan["benchmark_candidate_id"]
                != f"native-moe-cache{cache_mib}-v2-vision-min1024-rebar-v1"
                or any(
                    plan["argv"].count(k) != 1
                    or plan["argv"][plan["argv"].index(k) + 1] != v
                    for k, v in required.items()
                )
            ):
                raise guard.GuardError(
                    "Native MoE-cache candidate differs from its reviewed allocation"
                )
        plan["rebar_memory_capability"] = verify_rebar_memory_capability()
    elif "environment_remove" in plan:
        raise guard.GuardError(
            "Process environment removal requires the ReBAR candidate"
        )


def profile():
    p = build_plan()
    args = list(p["argv"])
    for flag in ("--host", "--port", "--alias"):
        i = args.index(flag)
        del args[i : i + 2]
    return {
        "engine": "llamacpp",
        "exe": EXE,
        "exe_sha256": EXE_SHA256,
        "model_name": NATIVE,
        "max_context": 131072,
        "qwen_guard": "cybertiel-conservative-v1",
        "args": args,
        "qualification": "Setup only; inherited35B allocation choices, no CyberTiel performance or quality benchmark",
    }


def runtime_plan(config, model, port):
    config = owned_profile(config)
    if "regression_candidate_id" in config:
        identity = config["regression_candidate_id"]
        if (
            model != NATIVE
            or port not in (19082, 19083)
            or config != regression_profile(identity, port=port)
        ):
            raise guard.GuardError(
                "Regression candidate profile/binding differs from its finite recipe"
            )
        return regression_candidate_plan(identity, port=port)
    if "cybertiel_managed_profile" in config:
        identity = config["cybertiel_managed_profile"]
        declared = config.get("copied_working_set_adapter")
        if declared is not None and (
            identity != MANAGED_FASTEST
            or declared
            != copied_allocation_capabilities()["physical_residency_adapter"]
        ):
            raise guard.GuardError("Unreviewed copied working-set declaration")
        if (
            model != NATIVE
            or port != 19082
            or config
            != managed_profile(identity, copied_working_set=declared is not None)
        ):
            raise guard.GuardError(
                "Managed CyberTiel profile/binding differs from its qualified recipe"
            )
        plan = managed_candidate_plan(identity, copied_working_set=declared is not None)
        plan["argv"][plan["argv"].index("--port") + 1] = str(port)
        plan.update(
            port=port,
            managed_profile_id=identity,
            purpose="Managed CyberTiel interactive profile; matched host-screen result, not universal74TPS",
        )
        if identity == MANAGED_ADAPTIVE:
            plan["purpose"] = (
                "Managed CyberTiel file-backed allocation and owned physical residency; acceptance recorded separately"
            )
        elif identity == MANAGED_COPIED:
            plan["purpose"] = (
                "Managed CyberTiel copied weights with ready-only physical RAM control; live qualification separate"
            )
        return plan
    # Optional publisher-matched vision projector; preserve every existing
    # allocation, identity and resource guard on the language/MTP model.
    import copy

    normalized = copy.deepcopy(config)
    argv = normalized.get("args", [])
    vision = argv.count("--mmproj") == 1
    if vision:
        i = argv.index("--mmproj")
        projector = Path(PROJECTOR)
        if i + 1 >= len(argv) or argv[i + 1] != str(projector):
            raise guard.GuardError("Unreviewed CyberTiel vision projector")
        import hashlib

        with projector.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != "d9ce31026d1cb1f3f8d5152e2e2a014d9d2b302b6c93a7dc07bb0a0487f52837":
            raise guard.GuardError("CyberTiel projector hash differs")
        del argv[i : i + 2]
    if normalized != profile() or model != NATIVE or port != 19082:
        raise guard.GuardError(
            "CyberTiel runtime differs from the pinned setup profile"
        )
    p = build_plan()
    p.update(
        argv=config["args"]
        + ["--host", "127.0.0.1", "--port", str(port), "--alias", model],
        port=port,
        purpose="Managed CyberTiel interactive lifecycle; not a benchmark",
    )
    return p


def legacy_vision_profile():
    """Deterministic setup reference; never rewrite the preserved installed profile."""
    cfg = profile()
    cfg["args"] = ["--mmproj", PROJECTOR] + cfg["args"]
    return cfg


def copied_allocation_capabilities():
    """The reviewed copied-weights capability triple shared by every opt-in."""
    from allocation_adapters import COPIED_RESIDENCY_ADAPTER, CopiedWeights

    return {
        "adapter": CopiedWeights.id,
        "interactive_default": CopiedWeights.interactive_default,
        "physical_residency_adapter": COPIED_RESIDENCY_ADAPTER,
    }


def managed_candidate_plan(identity, *, copied_working_set=False):
    """Matched74TPS winner, GPU-vision fallback, and cache-enabled 74TPS variant."""
    if copied_working_set and identity != MANAGED_FASTEST:
        raise guard.GuardError(
            "Copied working-set control is declared only for the public fast identity"
        )
    if identity == MANAGED_COPIED:
        plan = managed_candidate_plan(MANAGED_FASTEST)
        plan["allocation_capabilities"] = copied_allocation_capabilities()
        return plan
    if identity == MANAGED_ADAPTIVE:
        # Version the allocation treatment; never rewrite the retained speed
        # recipe or make unsupported runtimes opt into working-set control.
        plan = managed_candidate_plan(MANAGED_FASTEST)
        plan["allocation_capabilities"] = {
            "adapter": "llamacpp-file-backed-v1",
            "interactive_default": "file-backed",
            "physical_residency_adapter": "windows-pageable-working-set-v1",
        }
        return plan
    if identity not in (
        MANAGED_FAST,
        MANAGED_FALLBACK,
        MANAGED_CACHE,
        MANAGED_CACHE_NONE,
        MANAGED_CACHE_NONE_NOCKPT,
        MANAGED_CACHE_OFF,
        MANAGED_FASTEST,
    ):
        raise guard.GuardError("Unreviewed managed CyberTiel profile identity")
    plan = with_prefill_ubatch(
        with_pageable_cpu_ubatch256(
            cpu26_t16_b12_min1024_rebar_none_load_benchmark_plan(
                legacy_vision_profile()
            )
        ),
        512,
    )
    if identity in (
        MANAGED_FAST,
        MANAGED_CACHE,
        MANAGED_CACHE_NONE,
        MANAGED_CACHE_NONE_NOCKPT,
        MANAGED_CACHE_OFF,
        MANAGED_FASTEST,
    ):
        plan = with_u512_cpu_layers(plan, 16, mtp=2, vision_cpu=True)
    if identity in (
        MANAGED_CACHE,
        MANAGED_CACHE_NONE,
        MANAGED_CACHE_NONE_NOCKPT,
        MANAGED_CACHE_OFF,
        MANAGED_FASTEST,
    ):
        # Scoped to new identities; historical managed plans stay byte-identical.
        checkpoints = (
            "0" if identity in (MANAGED_CACHE_NONE_NOCKPT, MANAGED_CACHE_OFF) else "8"
        )
        for flag, value in (
            ("--cache-ram", "0" if identity == MANAGED_CACHE_OFF else "4096"),
            ("--ctx-checkpoints", checkpoints),
        ):
            if plan["argv"].count(flag) != 1:
                raise guard.GuardError("Managed CyberTiel cache flag ownership differs")
            plan["argv"][plan["argv"].index(flag) + 1] = value
        plan["cache_tradeoff"] = (
            "4GiB host prompt cache and8 hybrid/recurrent checkpoints reuse conversation prefixes; costs host RAM when cached states accumulate; weights/context/KV/placement unchanged"
        )
        if identity == MANAGED_CACHE_NONE:
            plan["argv"][plan["argv"].index("--ubatch-size") + 1] = "512"
            plan["argv"][plan["argv"].index("--batch-size") + 1] = "512"
            plan["argv"][plan["argv"].index("--override-tensor") + 1] = (
                "^blk\\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16)\\.ffn_(gate|up)_exps\\.weight$=CPU"
            )
        if identity == MANAGED_FASTEST:
            plan["argv"][plan["argv"].index("--ubatch-size") + 1] = "256"
            plan["argv"][plan["argv"].index("--threads") + 1] = "10"
            plan["argv"][plan["argv"].index("--threads-batch") + 1] = "10"
            plan["argv"][plan["argv"].index("--spec-draft-n-max") + 1] = "3"
            plan["argv"][plan["argv"].index("--override-tensor") + 1] = (
                "^blk\\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\\.ffn_(gate|up)_exps\\.weight$=CPU"
            )
    if identity in (MANAGED_FAST, MANAGED_FALLBACK, MANAGED_CACHE):
        plan["allocation_capabilities"] = {
            "adapter": "llamacpp-file-backed-v1",
            "interactive_default": "file-backed",
            "physical_residency_adapter": "windows-pageable-working-set-v1",
        }
    if identity == MANAGED_FASTEST and copied_working_set:
        plan["allocation_capabilities"] = copied_allocation_capabilities()
    return plan


REGRESSION_CANDIDATES = {
    "historical-8k": (MANAGED_CACHE_OFF, {}),
    "current-8k": (MANAGED_CACHE_NONE, {}),
    "current-12k": (MANAGED_CACHE_NONE, {}),
    "current-cache-8k": (MANAGED_CACHE_NONE, {}),
    "current-cache-15k": (MANAGED_CACHE_NONE, {}),
    "t12-b12": (MANAGED_CACHE_NONE, {"--threads": "12", "--threads-batch": "12"}),
    "t8-b12": (MANAGED_CACHE_NONE, {"--threads": "8", "--threads-batch": "12"}),
    "t8-b8": (MANAGED_CACHE_NONE, {"--threads": "8", "--threads-batch": "8"}),
    "u256": (MANAGED_CACHE_NONE, {"--ubatch-size": "256"}),
    "cpu16": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU"
        },
    ),
    "cpu18": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17)\.ffn_(gate|up)_exps\.weight$=CPU"
        },
    ),
    "step2048": (MANAGED_CACHE_NONE, {"--checkpoint-min-step": "2048"}),
    "cache8192": (MANAGED_CACHE_NONE, {"--cache-ram": "8192"}),
    "cpu18-t12": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--threads": "12",
            "--threads-batch": "12",
        },
    ),
    "cpu18-t8": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--threads": "8",
            "--threads-batch": "8",
        },
    ),
    "cpu18-u256": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
        },
    ),
    "cpu18-nomtp": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--spec-type": "none",
        },
    ),
    "cpu12": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11)\.ffn_(gate|up)_exps\.weight$=CPU"
        },
    ),
    "cpu14": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13)\.ffn_(gate|up)_exps\.weight$=CPU"
        },
    ),
    "cpu18-repack": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--no-repack": None,
        },
    ),
    "cpu18-mtp4": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--spec-draft-n-max": "4",
        },
    ),
    "cpu18-mtp3": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--spec-draft-n-max": "3",
        },
    ),
    "cpu18-t8-mtp3": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--threads": "8",
            "--threads-batch": "8",
            "--spec-draft-n-max": "3",
        },
    ),
    "cpu18-t6": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--threads": "6",
            "--threads-batch": "6",
        },
    ),
    "cpu18-t4": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--threads": "4",
            "--threads-batch": "4",
        },
    ),
    "cpu17-u256": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
        },
    ),
    "cpu17-t8": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--threads": "8",
            "--threads-batch": "8",
        },
    ),
    "cpu16-u256": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
        },
    ),
    "cpu17-u256-t6": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
            "--threads": "6",
            "--threads-batch": "6",
        },
    ),
    "cpu17-u256-mtp3": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
            "--spec-draft-n-max": "3",
        },
    ),
    "cpu15-u256": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
        },
    ),
    "cpu16-u256-t6": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
            "--threads": "6",
            "--threads-batch": "6",
        },
    ),
    "cpu16-u256-mtp3": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
            "--spec-draft-n-max": "3",
        },
    ),
    "cpu16-u128-mtp3": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "128",
            "--spec-draft-n-max": "3",
        },
    ),
    "cpu16-u128": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "128",
        },
    ),
    "cpu16-u256-b256": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
            "--batch-size": "256",
        },
    ),
    "cpu16-u256-b256-t6": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
            "--batch-size": "256",
            "--threads": "6",
            "--threads-batch": "6",
        },
    ),
    "cpu14-u256": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
        },
    ),
    "cpu12-u256": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
        },
    ),
    "cpu16-u256-mtp3-t6": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
            "--spec-draft-n-max": "3",
            "--threads": "6",
            "--threads-batch": "6",
        },
    ),
    "cpu16-u256-mtp3-t8": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
            "--spec-draft-n-max": "3",
            "--threads": "8",
            "--threads-batch": "8",
        },
    ),
    "cpu16-u128-mtp3-t8": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "128",
            "--spec-draft-n-max": "3",
            "--threads": "8",
            "--threads-batch": "8",
        },
    ),
    "cpu16-u64-mtp3-t8": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "64",
            "--batch-size": "256",
            "--spec-draft-n-max": "3",
            "--threads": "8",
            "--threads-batch": "8",
        },
    ),
    "cpu17-u128-mtp3-t8": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "128",
            "--spec-draft-n-max": "3",
            "--threads": "8",
            "--threads-batch": "8",
        },
    ),
    "cpu16-u256-mtp3-t8-d16": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
            "--spec-draft-n-max": "3",
            "--spec-draft-n-ubatch": "16",
            "--threads": "8",
            "--threads-batch": "8",
        },
    ),
    "cpu16-u256-mtp3-t10": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
            "--spec-draft-n-max": "3",
            "--threads": "10",
            "--threads-batch": "10",
        },
    ),
    "cpu16-u256-mtp3-t12": (
        MANAGED_CACHE_NONE,
        {
            "--override-tensor": r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\.ffn_(gate|up)_exps\.weight$=CPU",
            "--ubatch-size": "256",
            "--spec-draft-n-max": "3",
            "--threads": "12",
            "--threads-batch": "12",
        },
    ),
}


def regression_candidate_plan(candidate_id, port=19082):
    """Finite single-parameter child of a reviewed managed parent; never admits arbitrary argv."""
    if candidate_id not in REGRESSION_CANDIDATES:
        raise guard.GuardError("Unreviewed CyberTiel regression candidate")
    base_identity, changes = REGRESSION_CANDIDATES[candidate_id]
    plan = managed_candidate_plan(base_identity)
    args = plan["argv"]
    for flag, value in changes.items():
        if value is None:
            if args.count(flag) != 1:
                raise guard.GuardError(
                    "Regression candidate flag removal differs: " + flag
                )
            index = args.index(flag)
            del args[
                index : index
                + (
                    1
                    if index + 1 >= len(args) or args[index + 1].startswith("--")
                    else 2
                )
            ]
        elif flag in ("--override-tensor", "--checkpoint-min-step"):
            if args.count(flag) == 0:
                args.extend([flag, value])
            elif args.count(flag) == 1:
                args[args.index(flag) + 1] = value
            else:
                raise guard.GuardError(
                    "Regression candidate flag ownership differs: " + flag
                )
        else:
            if args.count(flag) != 1:
                raise guard.GuardError(
                    "Regression candidate flag ownership differs: " + flag
                )
            args[args.index(flag) + 1] = value
    if port not in (19082, 19083) or args.count("--port") != 1:
        raise guard.GuardError(
            "Regression candidate port must be the owned 19082 or private 19083"
        )
    args[args.index("--port") + 1] = str(port)
    plan.update(
        port=port,
        regression_candidate_id=candidate_id,
        regression_base_identity=base_identity,
        managed_profile_id=base_identity,
        purpose="Finite CyberTiel regression candidate; not a production qualification",
    )
    return plan


def regression_profile(candidate_id, port=19082):
    plan = regression_candidate_plan(candidate_id, port=port)
    args = list(plan["argv"])
    for flag in ("--host", "--port", "--alias"):
        index = args.index(flag)
        del args[index : index + 2]
    return {
        "engine": "llamacpp",
        "exe": plan["exe"],
        "exe_sha256": EXE_SHA256,
        "model_name": NATIVE,
        "max_context": 131072,
        "qwen_guard": "cybertiel-conservative-v1",
        "regression_candidate_id": candidate_id,
        "args": args,
        "qualification": "Finite regression candidate; requires paired qualification before activation",
        "tradeoff": "Single declared change from the current cache-enabled CPU17 profile; guards unchanged",
    }


def managed_profile(identity=MANAGED_FAST, *, copied_working_set=False):
    if copied_working_set and identity != MANAGED_FASTEST:
        raise guard.GuardError(
            "Copied working-set control is declared only for the public fast identity"
        )
    if identity == MANAGED_COPIED:
        cfg = managed_profile(MANAGED_FASTEST)
        cfg.update(
            cybertiel_managed_profile=identity,
            qualification="Source-only copied RAM candidate; live correctness, pressure response and speed unqualified",
            tradeoff="Same copied CPU16/u256/MTP3/threads10/cache4096 recipe; ready-only working-set limits may increase pagefile traffic",
        )
        return cfg
    if identity == MANAGED_ADAPTIVE:
        cfg = managed_profile(MANAGED_FASTEST)
        cfg.update(
            cybertiel_managed_profile=identity,
            qualification="Versioned interactive allocation treatment; correctness, residency and performance evidence recorded separately; occupied128K unqualified",
            tradeoff="Same CPU16/u256/MTP3/threads10/cache4096 recipe; effective read-only mmap and owned adaptive working set; page faults may increase latency",
        )
        return cfg
    plan = managed_candidate_plan(identity, copied_working_set=copied_working_set)
    args = list(plan["argv"])
    for flag in ("--host", "--port", "--alias"):
        i = args.index(flag)
        del args[i : i + 2]
    profile = {
        "engine": "llamacpp",
        "exe": plan["exe"],
        "exe_sha256": EXE_SHA256,
        "model_name": NATIVE,
        "max_context": 131072,
        "qwen_guard": "cybertiel-conservative-v1",
        "cybertiel_managed_profile": identity,
        "args": args,
        "qualification": "Matched host screen; native OpenCode acceptance recorded separately; occupied128K unqualified",
        "tradeoff": (
            "BF16 image encoder on CPU; tight VRAM headroom;74.03TPS measured on8538-token coding prompts"
            if identity
            in (
                MANAGED_FAST,
                MANAGED_CACHE,
                MANAGED_CACHE_NONE,
                MANAGED_CACHE_NONE_NOCKPT,
                MANAGED_CACHE_OFF,
            )
            else "CPU16/u256/MTP3/threads10;70.45TPS coding,664tok/s prefill;15K cache0.109s warm"
            if identity == MANAGED_FASTEST
            else "GPU vision; lower text speed;59.85TPS matched host-screen fallback"
        ),
    }
    if copied_working_set:
        profile["copied_working_set_adapter"] = copied_allocation_capabilities()[
            "physical_residency_adapter"
        ]
    return profile


def ubatch_benchmark_plan(config, ubatch):
    """Private host screen: change only physical microbatch and owned port."""
    if type(ubatch) is not int or ubatch not in (64, 128, 256):
        raise guard.GuardError("CyberTiel benchmark ubatch must be 64, 128 or 256")
    # Validate the entire unmodified installed control first, including projector.
    # This does not make candidate settings valid interactive profiles.
    if config.get("args", []).count("--mmproj") != 1:
        raise guard.GuardError(
            "Ubatch comparison requires the matched vision projector"
        )
    plan = runtime_plan(config, NATIVE, 19082)
    args = list(plan["argv"])
    index = args.index("--ubatch-size") + 1
    if args[index] != "128":
        raise guard.GuardError("Expected ubatch128 control")
    args[index] = str(ubatch)
    args[args.index("--port") + 1] = str(guard.PORT)
    plan.update(
        argv=args,
        port=guard.PORT,
        text_only=False,
        purpose="Bounded host-only ubatch screen; not native-provider or Doom acceptance",
        benchmark_ubatch=ubatch,
        placement_source=f"Pinned CPUgate/up22 placement; only target ubatch128 -> {ubatch}",
    )
    return plan


def gate_up23_benchmark_plan(config):
    """One new placement only: move layer22 gate/up to CPU; retain ubatch128."""
    plan = ubatch_benchmark_plan(config, 128)
    args = list(plan["argv"])
    index = args.index("--override-tensor") + 1
    layers = "|".join(map(str, range(23)))
    args[index] = rf"^blk\.({layers})\.ffn_(gate|up)_exps\.weight$=CPU"
    plan.update(
        argv=args,
        benchmark_cpu_gate_up_layers=23,
        benchmark_label="cpu-gate-up23-ubatch128",
        purpose="Bounded host-only CPUgate/up23 placement screen; unpaired, no promotion",
        placement_source="Only layer22 gate/up expert weights move GPU -> CPU; down projections stay GPU",
    )
    return plan


def no_op_offload_benchmark_plan(config, ubatch=128):
    """Pinned CPUgate/up22; only reviewed no-op-offload microbatches64/128."""
    if type(ubatch) is not int or ubatch not in (64, 128):
        raise guard.GuardError("No-op-offload benchmark permits only ubatch64/128")
    plan = ubatch_benchmark_plan(config, ubatch)
    args = list(plan["argv"])
    args.insert(args.index("--host"), "--no-op-offload")
    plan.update(
        argv=args,
        benchmark_op_offload=False,
        benchmark_label=f"cpu-gate-up22-ubatch{ubatch}-no-op-offload",
        purpose="Bounded host-only no-op-offload workspace screen; unpaired, no promotion",
        placement_source=f"Pinned CPUgate/up22, ubatch{ubatch}; scheduler host-operation offload disabled",
    )
    return plan


def gate_up24_noop_benchmark_plan(config):
    """Single distinct vision candidate: CPUgate/up24 + no-op-offload, ubatch128."""
    plan = no_op_offload_benchmark_plan(config, 128)
    args = list(plan["argv"])
    layers = "|".join(map(str, range(24)))
    args[args.index("--override-tensor") + 1] = (
        rf"^blk\.({layers})\.ffn_(gate|up)_exps\.weight$=CPU"
    )
    plan.update(
        argv=args,
        benchmark_cpu_gate_up_layers=24,
        benchmark_label="cpu-gate-up24-ubatch128-no-op-offload",
        purpose="One bounded correctness-and-vision CPU24/noop screen; not native or sustained acceptance",
        placement_source="CPU layers0-23 gate/up only; vs CPU23/noop move layer23 gate/up GPU -> CPU; down stays GPU",
    )
    return plan


def cpu24_min1024_rebar_benchmark_plan(config):
    """Qualified CPU24/no-op/min1024 candidate; enable ReBAR only in its process."""
    plan = gate_up24_noop_benchmark_plan(config)
    args = list(plan["argv"])
    args[args.index("--host") : args.index("--host")] = ["--image-min-tokens", "1024"]
    plan.update(
        argv=args,
        environment_overrides={},
        environment_remove=[DISABLE_HOST_VISIBLE],
        requires_rebar_visible_memory=True,
        benchmark_rebar_visible_memory=True,
        benchmark_label="cpu24-v2-vision-min1024-rebar-visible-memory",
        purpose="One bounded host-only CPU24/min1024 screen with capability-gated ReBAR memory; all guards unchanged",
        placement_source=plan["placement_source"]
        + "; enable coherent host-visible device-local Vulkan memory after exact-GPU capability verification",
    )
    return plan


def cpu24_min1024_rebar_none_load_benchmark_plan(config):
    """Test the pinned loader's mmap/CPU-override performance warning, guard-first."""
    plan = cpu24_min1024_rebar_benchmark_plan(config)
    args = list(plan["argv"])
    indices = [i for i, value in enumerate(args) if value == "--load-mode"]
    if len(indices) != 1 or args[indices[0] + 1] != "mmap":
        raise guard.GuardError(
            "ReBAR none-load candidate requires the exact mmap control"
        )
    args[indices[0] + 1] = "none"
    plan.update(
        argv=args,
        requires_rebar_none_load_mode=True,
        benchmark_rebar_none_load_mode=True,
        benchmark_candidate_id="cpu24-v2-vision-min1024-rebar-none-load-v1",
        benchmark_label="cpu24-v2-vision-min1024-rebar-none-load",
        purpose="One bounded host-only candidate testing pinned loader CPU-override mmap warning; unchanged resource guards",
        load_mode_requested="none (candidate-only allocated weight buffers; guarded RAM/commit admission)",
        placement_source=plan["placement_source"]
        + "; test load-mode none after pinned mmap warning for CPU tensor overrides",
    )
    return plan


def cpu25_min1024_base_benchmark_plan(config):
    """Move one additional gate/up expert layer to CPU to restore GPU reserve."""
    plan = gate_up24_noop_benchmark_plan(config)
    args = list(plan["argv"])
    index = args.index("--override-tensor") + 1
    expected = (
        rf"^blk\.({'|'.join(map(str, range(24)))})\.ffn_(gate|up)_exps\.weight$=CPU"
    )
    if args[index] != expected:
        raise guard.GuardError(
            "CPU25 candidate requires the reviewed CPU24 gate/up base"
        )
    layers = "|".join(map(str, range(25)))
    args[index] = rf"^blk\.({layers})\.ffn_(gate|up)_exps\.weight$=CPU"
    args[args.index("--host") : args.index("--host")] = ["--image-min-tokens", "1024"]
    plan.update(
        argv=args,
        benchmark_cpu_gate_up_layers=25,
        benchmark_label="cpu25-v2-vision-min1024-baseguard-v1",
        purpose="Bounded host-only CPU25/min1024 base-guard candidate; one extra gate/up layer on CPU",
        placement_source="CPU layers0-24 gate/up only; vs CPU24 move layer24 gate/up GPU -> CPU; down stays GPU",
    )
    return plan


def cpu25_min1024_rebar_none_load_benchmark_plan(config):
    """Combine one-layer GPU relief with the loader's CPU-override mmap hypothesis."""
    plan = cpu25_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    load_index = args.index("--load-mode")
    if args[load_index + 1] != "mmap":
        raise guard.GuardError(
            "CPU25 ReBAR none-load candidate requires the pinned mmap control"
        )
    if plan.get("environment_overrides") != {DISABLE_HOST_VISIBLE: "1"}:
        raise guard.GuardError(
            "CPU25 ReBAR candidate requires the pinned memory-disable control"
        )
    args[load_index + 1] = "none"
    plan.update(
        argv=args,
        environment_overrides={},
        environment_remove=[DISABLE_HOST_VISIBLE],
        requires_rebar_visible_memory=True,
        benchmark_rebar_visible_memory=True,
        requires_rebar_none_load_mode=True,
        benchmark_rebar_none_load_mode=True,
        benchmark_candidate_id="cpu25-v2-vision-min1024-rebar-none-load-v1",
        benchmark_label="cpu25-v2-vision-min1024-rebar-none-load",
        purpose="Bounded CPU25/min1024 ReBAR/none-load candidate; unchanged RAM/commit/GPU guards",
        load_mode_requested="none (candidate-only allocated weight buffers; guarded RAM/commit admission)",
        placement_source=plan["placement_source"]
        + "; ReBAR plus load-mode none after pinned mmap warning for CPU tensor overrides",
    )
    return plan


def cpu26_min1024_base_benchmark_plan(config):
    """Move one more gate/up expert layer to CPU using measured CPU25 buffer relief."""
    plan = cpu25_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    index = args.index("--override-tensor") + 1
    expected = (
        rf"^blk\.({'|'.join(map(str, range(25)))})\.ffn_(gate|up)_exps\.weight$=CPU"
    )
    if args[index] != expected:
        raise guard.GuardError(
            "CPU26 candidate requires the reviewed CPU25 gate/up base"
        )
    layers = "|".join(map(str, range(26)))
    args[index] = rf"^blk\.({layers})\.ffn_(gate|up)_exps\.weight$=CPU"
    plan.update(
        argv=args,
        benchmark_cpu_gate_up_layers=26,
        benchmark_label="cpu26-v2-vision-min1024-baseguard-v1",
        purpose="Bounded host-only CPU26/min1024 base-guard candidate; one extra gate/up layer on CPU",
        placement_source="CPU layers0-25 gate/up only; vs CPU25 move layer25 gate/up GPU -> CPU; down stays GPU",
    )
    return plan


def cpu26_min1024_rebar_none_load_benchmark_plan(config):
    """Add scoped ReBAR/none-load to the measured CPU26 headroom candidate."""
    plan = cpu26_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    load_index = args.index("--load-mode")
    if args[load_index + 1] != "mmap":
        raise guard.GuardError(
            "CPU26 ReBAR none-load candidate requires the pinned mmap control"
        )
    if plan.get("environment_overrides") != {DISABLE_HOST_VISIBLE: "1"}:
        raise guard.GuardError(
            "CPU26 ReBAR candidate requires the pinned memory-disable control"
        )
    args[load_index + 1] = "none"
    plan.update(
        argv=args,
        environment_overrides={},
        environment_remove=[DISABLE_HOST_VISIBLE],
        requires_rebar_visible_memory=True,
        benchmark_rebar_visible_memory=True,
        requires_rebar_none_load_mode=True,
        benchmark_rebar_none_load_mode=True,
        benchmark_candidate_id="cpu26-v2-vision-min1024-rebar-none-load-v1",
        benchmark_label="cpu26-v2-vision-min1024-rebar-none-load",
        purpose="Bounded CPU26/min1024 ReBAR/none-load candidate; all resource guards unchanged",
        load_mode_requested="none (candidate-only allocated weight buffers; guarded RAM/commit admission)",
        placement_source=plan["placement_source"]
        + "; ReBAR plus load-mode none after pinned mmap warning for CPU tensor overrides",
    )
    return plan


def cpu26_t12_min1024_base_benchmark_plan(config):
    """Test physical-core CPU scheduling on the measured GPU-safe CPU26 plan."""
    plan = cpu26_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    for flag in ("--threads", "--threads-batch"):
        index = args.index(flag) + 1
        if args.count(flag) != 1 or args[index] != "8":
            raise guard.GuardError(
                "CPU26 thread candidate requires the pinned eight-thread control"
            )
        args[index] = "12"
    plan.update(
        argv=args,
        benchmark_cpu_thread_count=12,
        benchmark_label="cpu26-t12-v2-vision-min1024-baseguard-v1",
        purpose="Bounded CPU26/min1024 host-only candidate using twelve physical CPU cores",
        placement_source=plan["placement_source"]
        + "; increase threads and threads-batch from8 to12 on the12-core host",
    )
    return plan


def cpu26_t12_min1024_none_load_control_plan(config):
    """Use the pinned loader recommendation for CPU overrides in the ReBAR control."""
    plan = cpu26_t12_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    index = args.index("--load-mode")
    if args[index + 1] != "mmap":
        raise guard.GuardError("CPU26 none-load control requires the pinned mmap base")
    args[index + 1] = "none"
    plan.update(
        argv=args,
        benchmark_none_load_control=True,
        benchmark_label="cpu26-t12-v2-vision-min1024-none-load-control",
        purpose="Bounded CPU26/t12 control testing the pinned loader recommendation; ReBAR remains disabled",
        load_mode_requested="none (control-only allocated weight buffers; existing host-visible disable retained)",
    )
    return plan


def cpu26_t12_min1024_rebar_none_load_benchmark_plan(config):
    """Isolate scoped ReBAR against the same CPU26/t12/none-load control."""
    plan = cpu26_t12_min1024_none_load_control_plan(config)
    if plan.get("environment_overrides") != {DISABLE_HOST_VISIBLE: "1"}:
        raise guard.GuardError(
            "CPU26/t12 ReBAR candidate requires the pinned memory-disable control"
        )
    plan.update(
        environment_overrides={},
        environment_remove=[DISABLE_HOST_VISIBLE],
        requires_rebar_visible_memory=True,
        benchmark_rebar_visible_memory=True,
        requires_rebar_none_load_mode=True,
        benchmark_rebar_none_load_mode=True,
        benchmark_candidate_id="cpu26-t12-v2-vision-min1024-rebar-none-load-v1",
        benchmark_label="cpu26-t12-v2-vision-min1024-rebar-none-load",
        purpose="Bounded CPU26/t12/none-load ReBAR candidate; only scoped Vulkan memory policy differs from control",
        load_mode_requested="none (candidate-only allocated weight buffers; guarded RAM/commit admission)",
        placement_source=plan["placement_source"]
        + "; enable coherent host-visible device-local Vulkan memory after exact-GPU verification",
    )
    return plan


def cpu26_t24_b12_min1024_base_benchmark_plan(config):
    """Use SMT for decode-side CPU experts while retaining 12-thread prefill."""
    plan = cpu26_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    decode_index = args.index("--threads") + 1
    batch_index = args.index("--threads-batch") + 1
    if args[decode_index] != "8" or args[batch_index] != "8":
        raise guard.GuardError(
            "CPU26 t24/b12 candidate requires the pinned eight-thread base"
        )
    args[decode_index] = "24"
    args[batch_index] = "12"
    plan.update(
        argv=args,
        benchmark_cpu_thread_count=24,
        benchmark_cpu_batch_thread_count=12,
        benchmark_label="cpu26-t24-b12-v2-vision-min1024-baseguard-v1",
        purpose="Bounded CPU26 host candidate: 24 decode threads, 12 batch threads",
        placement_source=plan["placement_source"]
        + "; decode threads8->24 logical CPUs; batch threads8->12 physical cores",
    )
    return plan


def cpu26_t24_b12_min1024_none_load_control_plan(config):
    """Apply the pinned loader recommendation without enabling host-visible Vulkan memory."""
    plan = cpu26_t24_b12_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    index = args.index("--load-mode")
    if args[index + 1] != "mmap":
        raise guard.GuardError(
            "CPU26 t24/b12 none-load control requires the pinned mmap base"
        )
    args[index + 1] = "none"
    plan.update(
        argv=args,
        benchmark_none_load_control=True,
        benchmark_label="cpu26-t24-b12-v2-vision-min1024-none-load-control",
        purpose="Bounded CPU26 t24/b12 control using none-load; ReBAR remains disabled",
        load_mode_requested="none (control-only allocated weight buffers; host-visible disable retained)",
    )
    return plan


def cpu26_t24_b12_min1024_rebar_none_load_benchmark_plan(config):
    """Isolate scoped ReBAR against the CPU26 t24/b12 none-load control."""
    plan = cpu26_t24_b12_min1024_none_load_control_plan(config)
    if plan.get("environment_overrides") != {DISABLE_HOST_VISIBLE: "1"}:
        raise guard.GuardError(
            "CPU26 t24/b12 ReBAR candidate requires the pinned memory-disable control"
        )
    plan.update(
        environment_overrides={},
        environment_remove=[DISABLE_HOST_VISIBLE],
        requires_rebar_visible_memory=True,
        benchmark_rebar_visible_memory=True,
        requires_rebar_none_load_mode=True,
        benchmark_rebar_none_load_mode=True,
        benchmark_candidate_id="cpu26-t24-b12-v2-vision-min1024-rebar-none-load-v1",
        benchmark_label="cpu26-t24-b12-v2-vision-min1024-rebar-none-load",
        purpose="Bounded CPU26 t24/b12 ReBAR candidate; only scoped Vulkan memory policy differs from control",
        load_mode_requested="none (candidate-only allocated weight buffers; guarded RAM/commit admission)",
        placement_source=plan["placement_source"]
        + "; enable coherent host-visible device-local Vulkan memory after exact-GPU verification",
    )
    return plan


def cpu26_t16_b12_min1024_base_benchmark_plan(config):
    """Test an intermediate CPU decode thread count with physical-core batch work."""
    plan = cpu26_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    decode_index = args.index("--threads") + 1
    batch_index = args.index("--threads-batch") + 1
    if args[decode_index] != "8" or args[batch_index] != "8":
        raise guard.GuardError(
            "CPU26 t16/b12 candidate requires the pinned eight-thread base"
        )
    args[decode_index] = "16"
    args[batch_index] = "12"
    plan.update(
        argv=args,
        benchmark_cpu_thread_count=16,
        benchmark_cpu_batch_thread_count=12,
        benchmark_label="cpu26-t16-b12-v2-vision-min1024-baseguard-v1",
        purpose="Bounded CPU26 host candidate: 16 decode threads, 12 batch threads",
        placement_source=plan["placement_source"]
        + "; decode threads8->16; batch threads8->12 physical cores",
    )
    return plan


def cpu26_t16_b12_min1024_none_load_control_plan(config):
    """Apply the pinned CPU-override loader recommendation without enabling ReBAR."""
    plan = cpu26_t16_b12_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    index = args.index("--load-mode")
    if args[index + 1] != "mmap":
        raise guard.GuardError(
            "CPU26 t16/b12 none-load control requires the pinned mmap base"
        )
    args[index + 1] = "none"
    plan.update(
        argv=args,
        benchmark_none_load_control=True,
        benchmark_label="cpu26-t16-b12-v2-vision-min1024-none-load-control",
        purpose="Bounded CPU26 t16/b12 control using none-load; ReBAR remains disabled",
        load_mode_requested="none (control-only allocated weight buffers; host-visible disable retained)",
    )
    return plan


def cpu26_t16_b12_min1024_rebar_none_load_benchmark_plan(config):
    """Isolate scoped ReBAR against the CPU26 t16/b12 none-load control."""
    plan = cpu26_t16_b12_min1024_none_load_control_plan(config)
    if plan.get("environment_overrides") != {DISABLE_HOST_VISIBLE: "1"}:
        raise guard.GuardError(
            "CPU26 t16/b12 ReBAR candidate requires the pinned memory-disable control"
        )
    plan.update(
        environment_overrides={},
        environment_remove=[DISABLE_HOST_VISIBLE],
        requires_rebar_visible_memory=True,
        benchmark_rebar_visible_memory=True,
        requires_rebar_none_load_mode=True,
        benchmark_rebar_none_load_mode=True,
        benchmark_candidate_id="cpu26-t16-b12-v2-vision-min1024-rebar-none-load-v1",
        benchmark_label="cpu26-t16-b12-v2-vision-min1024-rebar-none-load",
        purpose="Bounded CPU26 t16/b12 ReBAR candidate; only scoped Vulkan memory policy differs from control",
        load_mode_requested="none (candidate-only allocated weight buffers; guarded RAM/commit admission)",
        placement_source=plan["placement_source"]
        + "; enable coherent host-visible device-local Vulkan memory after exact-GPU verification",
    )
    return plan


def cpu26_t16_b16_min1024_base_benchmark_plan(config):
    """Use the 16-thread prompt pool as well as the decode pool for a fresh screen."""
    plan = cpu26_t16_b12_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    batch_index = args.index("--threads-batch") + 1
    if args[batch_index] != "12":
        raise guard.GuardError(
            "CPU26 t16/b16 candidate requires the reviewed t16/b12 base"
        )
    args[batch_index] = "16"
    plan.update(
        argv=args,
        benchmark_cpu_batch_thread_count=16,
        benchmark_label="cpu26-t16-b16-v2-vision-min1024-baseguard-v1",
        purpose="Bounded CPU26 host candidate: 16 decode and 16 batch threads",
        placement_source=plan["placement_source"] + "; batch threads12->16",
    )
    return plan


def cpu26_t16_b16_min1024_none_load_control_plan(config):
    """Apply none-load to the distinct t16/b16 control without enabling ReBAR."""
    plan = cpu26_t16_b16_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    index = args.index("--load-mode")
    if args[index + 1] != "mmap":
        raise guard.GuardError(
            "CPU26 t16/b16 none-load control requires the pinned mmap base"
        )
    args[index + 1] = "none"
    plan.update(
        argv=args,
        benchmark_none_load_control=True,
        benchmark_label="cpu26-t16-b16-v2-vision-min1024-none-load-control",
        purpose="Bounded CPU26 t16/b16 control using none-load; ReBAR remains disabled",
        load_mode_requested="none (control-only allocated weight buffers; host-visible disable retained)",
    )
    return plan


def cpu26_t16_b16_min1024_rebar_none_load_benchmark_plan(config):
    """Isolate scoped ReBAR against the CPU26 t16/b16 none-load control."""
    plan = cpu26_t16_b16_min1024_none_load_control_plan(config)
    if plan.get("environment_overrides") != {DISABLE_HOST_VISIBLE: "1"}:
        raise guard.GuardError(
            "CPU26 t16/b16 ReBAR candidate requires the pinned memory-disable control"
        )
    plan.update(
        environment_overrides={},
        environment_remove=[DISABLE_HOST_VISIBLE],
        requires_rebar_visible_memory=True,
        benchmark_rebar_visible_memory=True,
        requires_rebar_none_load_mode=True,
        benchmark_rebar_none_load_mode=True,
        benchmark_candidate_id="cpu26-t16-b16-v2-vision-min1024-rebar-none-load-v1",
        benchmark_label="cpu26-t16-b16-v2-vision-min1024-rebar-none-load",
        purpose="Bounded CPU26 t16/b16 ReBAR candidate; only scoped Vulkan memory policy differs from control",
        load_mode_requested="none (candidate-only allocated weight buffers; guarded RAM/commit admission)",
        placement_source=plan["placement_source"]
        + "; enable coherent host-visible device-local Vulkan memory after exact-GPU verification",
    )
    return plan


def cpu27_t16_b16_min1024_base_benchmark_plan(config):
    """Move one more gate/up expert layer to CPU to restore measured VRAM reserve."""
    plan = cpu26_t16_b16_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    index = args.index("--override-tensor") + 1
    expected = (
        rf"^blk\.({'|'.join(map(str, range(26)))})\.ffn_(gate|up)_exps\.weight$=CPU"
    )
    if args[index] != expected:
        raise guard.GuardError(
            "CPU27 candidate requires the reviewed CPU26 t16/b16 base"
        )
    layers = "|".join(map(str, range(27)))
    args[index] = rf"^blk\.({layers})\.ffn_(gate|up)_exps\.weight$=CPU"
    plan.update(
        argv=args,
        benchmark_cpu_gate_up_layers=27,
        benchmark_label="cpu27-t16-b16-v2-vision-min1024-baseguard-v1",
        purpose="Bounded CPU27 host candidate: add gate/up layer26 on CPU to restore GPU reserve",
        placement_source="CPU layers0-26 gate/up only; vs CPU26 move layer26 gate/up GPU -> CPU; down stays GPU",
    )
    return plan


def cpu27_t16_b16_min1024_none_load_control_plan(config):
    """Use allocated weight buffers for the distinct CPU27 control."""
    plan = cpu27_t16_b16_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    index = args.index("--load-mode")
    if args[index + 1] != "mmap":
        raise guard.GuardError(
            "CPU27 t16/b16 none-load control requires the pinned mmap base"
        )
    args[index + 1] = "none"
    plan.update(
        argv=args,
        benchmark_none_load_control=True,
        benchmark_label="cpu27-t16-b16-v2-vision-min1024-none-load-control",
        purpose="Bounded CPU27 t16/b16 control using none-load; ReBAR remains disabled",
        load_mode_requested="none (control-only allocated weight buffers; host-visible disable retained)",
    )
    return plan


def cpu27_t16_b16_min1024_rebar_none_load_benchmark_plan(config):
    """Isolate scoped ReBAR against the CPU27 t16/b16 none-load control."""
    plan = cpu27_t16_b16_min1024_none_load_control_plan(config)
    if plan.get("environment_overrides") != {DISABLE_HOST_VISIBLE: "1"}:
        raise guard.GuardError(
            "CPU27 t16/b16 ReBAR candidate requires the pinned memory-disable control"
        )
    plan.update(
        environment_overrides={},
        environment_remove=[DISABLE_HOST_VISIBLE],
        requires_rebar_visible_memory=True,
        benchmark_rebar_visible_memory=True,
        requires_rebar_none_load_mode=True,
        benchmark_rebar_none_load_mode=True,
        benchmark_candidate_id="cpu27-t16-b16-v2-vision-min1024-rebar-none-load-v1",
        benchmark_label="cpu27-t16-b16-v2-vision-min1024-rebar-none-load",
        purpose="Bounded CPU27 t16/b16 ReBAR candidate; only scoped Vulkan memory policy differs from control",
        load_mode_requested="none (candidate-only allocated weight buffers; guarded RAM/commit admission)",
        placement_source=plan["placement_source"]
        + "; enable coherent host-visible device-local Vulkan memory after exact-GPU verification",
    )
    return plan


def cpu27_t16_b12_min1024_mmap_control_plan(config):
    """Keep reclaimable mapped CPU weights and the measured faster 12-thread prefill pool."""
    plan = cpu27_t16_b16_min1024_base_benchmark_plan(config)
    args = list(plan["argv"])
    index = args.index("--threads-batch") + 1
    if args[index] != "16" or args[args.index("--load-mode") + 1] != "mmap":
        raise guard.GuardError(
            "CPU27 mmap control requires the reviewed t16/b16 mmap base"
        )
    args[index] = "12"
    plan.update(
        argv=args,
        benchmark_cpu_batch_thread_count=12,
        benchmark_label="cpu27-t16-b12-v2-vision-min1024-mmap-control",
        purpose="Bounded CPU27 t16/b12 mmap control: avoid eager allocated CPU weight residency",
        placement_source=plan["placement_source"]
        + "; decode16/batch12; reclaimable mapped CPU weights",
    )
    return plan


def cpu27_t16_b12_min1024_rebar_mmap_benchmark_plan(config):
    """Isolate scoped ReBAR with the same reclaimable mappings in both arms."""
    plan = cpu27_t16_b12_min1024_mmap_control_plan(config)
    if plan.get("environment_overrides") != {DISABLE_HOST_VISIBLE: "1"}:
        raise guard.GuardError(
            "CPU27 mmap ReBAR candidate requires the pinned memory-disable control"
        )
    plan.update(
        environment_overrides={},
        environment_remove=[DISABLE_HOST_VISIBLE],
        requires_rebar_visible_memory=True,
        benchmark_rebar_visible_memory=True,
        benchmark_candidate_id="cpu27-t16-b12-v2-vision-min1024-rebar-mmap-v1",
        benchmark_label="cpu27-t16-b12-v2-vision-min1024-rebar-mmap",
        purpose="Bounded CPU27 t16/b12 mmap ReBAR candidate; only scoped Vulkan memory policy differs",
        placement_source=plan["placement_source"]
        + "; enable coherent host-visible device-local memory after exact-GPU verification",
    )
    return plan


def with_mapped_expert_cache(plan):
    """Stage only the reviewed CPU27 mmap schedule on the private CPU-cache runtime."""
    if (
        (
            plan.get("benchmark_cpu_gate_up_layers"),
            plan.get("benchmark_cpu_thread_count"),
            plan.get("benchmark_cpu_batch_thread_count"),
        )
        != (27, 16, 12)
        or plan["argv"].count("--load-mode") != 1
        or plan["argv"][plan["argv"].index("--load-mode") + 1] != "mmap"
        or plan.get("exe") != EXE
    ):
        raise guard.GuardError(
            "Mapped expert cache requires the reviewed CPU27 t16/b12 mmap base"
        )
    out = copy.deepcopy(plan)
    out.update(
        exe=str(EXPERT_CACHE_ROOT / "runtime/llama-server.exe"),
        requires_mapped_expert_cache=True,
        mapped_expert_cache_mib=4096,
        mapped_expert_cache_receipt_sha256=EXPERT_CACHE_RECEIPT_SHA256,
        benchmark_label=plan["benchmark_label"] + "-cache4096-clang-omp",
        loader_patch=plan["loader_patch"]
        + "; completed mapped CPU expert LRU4096MiB; Clang/LLVM OpenMP CPU build",
    )
    out["environment_overrides"][EXPERT_CACHE_ENV] = "4096"
    return out


def native_moe_cache10240_control_plan(config, cache_mib=10240):
    """Use the pinned native GPU expert cache; all three expert projections must be host-backed."""
    if type(cache_mib) is not int or cache_mib not in (5120, 6144, 10240):
        raise guard.GuardError("Unreviewed native MoE cache bank size")
    plan = cpu27_t16_b12_min1024_mmap_control_plan(config)
    args = list(plan["argv"])
    index = args.index("--override-tensor")
    del args[index : index + 2]
    args.remove("--no-op-offload")
    index = args.index("--host")
    args[index:index] = ["--n-cpu-moe", "40", "--moe-cache-mib", str(cache_mib)]
    plan.update(
        argv=args,
        benchmark_label=f"native-moe-cache{cache_mib}-v2-vision-min1024-control",
        benchmark_cpu_gate_up_layers=40,
        benchmark_op_offload=True,
        benchmark_moe_cache_mib=cache_mib,
        purpose="Native Strata-style GPU expert cache, original numerical/runtime binaries",
        placement_source=f"Main layers0-39 gate/up/down experts mapped on host; MTP layer40 stays GPU; native SLRU GPU cache{cache_mib}MiB; op offload enabled",
    )
    return plan


def native_moe_cache10240_rebar_plan(config, cache_mib=10240):
    plan = native_moe_cache10240_control_plan(config, cache_mib)
    plan.update(
        environment_overrides={},
        environment_remove=[DISABLE_HOST_VISIBLE],
        requires_rebar_visible_memory=True,
        benchmark_rebar_visible_memory=True,
        benchmark_candidate_id=f"native-moe-cache{cache_mib}-v2-vision-min1024-rebar-v1",
        benchmark_label=f"native-moe-cache{cache_mib}-v2-vision-min1024-rebar",
    )
    return plan


def with_expert_stream_upload(plan):
    if plan.get("benchmark_moe_cache_mib") != 5120 or plan.get("exe") != EXE:
        raise guard.GuardError(
            "Expert streaming requires the reviewed native5120MiB cache"
        )
    out = copy.deepcopy(plan)
    args = list(out["argv"])
    for flag, old in (("--batch-size", "512"), ("--ubatch-size", "128")):
        if args.count(flag) != 1 or args[args.index(flag) + 1] != old:
            raise guard.GuardError("Expert streaming prefill base differs")
        args[args.index(flag) + 1] = "2048"
    out.update(
        argv=args,
        exe=str(EXPERT_STREAM_ROOT / "runtime/llama-server.exe"),
        requires_expert_stream_upload=True,
        benchmark_ubatch=2048,
        expert_stream_receipt_sha256=EXPERT_STREAM_RECEIPT_SHA256,
        benchmark_label=plan["benchmark_label"] + "-stream16m-u2048-pageable",
        loader_patch=plan["loader_patch"]
        + "; runtime expert uploads16MiB synchronized mapped-page release; prefill2048; pageable CPU workspace",
    )
    out["environment_overrides"][EXPERT_STREAM_ENV] = "1"
    return out


def with_pageable_cpu_ubatch256(plan):
    """Reuse the qualified loader DLL for pageable intermediates, not disk-streamed experts."""
    if (
        (
            plan.get("benchmark_cpu_gate_up_layers"),
            plan.get("benchmark_cpu_thread_count"),
            plan.get("benchmark_cpu_batch_thread_count"),
        )
        != (26, 16, 12)
        or plan.get("exe") != EXE
        or plan["argv"][plan["argv"].index("--load-mode") + 1] != "none"
        or plan["argv"][plan["argv"].index("--ubatch-size") + 1] != "128"
    ):
        raise guard.GuardError(
            "Pageable CPU ubatch256 requires the reviewed CPU26 t16/b12 none-load base"
        )
    out = copy.deepcopy(plan)
    out["argv"][out["argv"].index("--ubatch-size") + 1] = "256"
    out.update(
        exe=str(EXPERT_STREAM_ROOT / "runtime/llama-server.exe"),
        requires_pageable_cpu_workspace=True,
        benchmark_ubatch=256,
        expert_stream_receipt_sha256=EXPERT_STREAM_RECEIPT_SHA256,
        benchmark_label=plan["benchmark_label"] + "-pageable-u256",
        loader_patch=plan["loader_patch"]
        + "; pageable CPU workspace; target ubatch256; allocated expert weights, no mapped expert release",
    )
    out["environment_overrides"][EXPERT_STREAM_ENV] = "1"
    return out


def with_decode_mtp6(plan):
    """Decode-first treatment; one extra CPU layer offsets deeper recurrent state."""
    if (
        plan.get("requires_pageable_cpu_workspace") is not True
        or plan.get("requires_rebar_visible_memory") is not True
        or plan.get("benchmark_cpu_gate_up_layers") != 26
        or plan.get("benchmark_ubatch") != 256
        or plan["argv"][plan["argv"].index("--spec-draft-n-max") + 1] != "3"
    ):
        raise guard.GuardError(
            "MTP6 requires the qualified CPU26/pageable256/ReBAR base"
        )
    out = copy.deepcopy(plan)
    layers = "|".join(map(str, range(27)))
    out["argv"][out["argv"].index("--override-tensor") + 1] = (
        rf"^blk\.({layers})\.ffn_(gate|up)_exps\.weight$=CPU"
    )
    out["argv"][out["argv"].index("--spec-draft-n-max") + 1] = "6"
    out.update(
        benchmark_decode_mtp6=True,
        benchmark_cpu_gate_up_layers=27,
        benchmark_candidate_id="cpu27-t16-b12-pageable-u256-rebar-mtp6-v1",
        benchmark_label="cpu27-t16-b12-none-pageable-u256-rebar-mtp6",
        purpose="TPS-first: MTP max3->6; CPU gate/up layer26 offsets extra recurrent VRAM; no quant/cache/context reduction",
        placement_source="CPU layers0-26 gate/up, down GPU; MTP6, pageable256, ReBAR; otherwise qualified CPU26/MTP3 settings",
    )
    return out


def with_prefill_ubatch384(plan):
    return with_prefill_ubatch(plan, 384)


def with_prefill_ubatch(plan, ubatch, *, batch=512):
    """Prefill-only treatment of the qualified winner; admission remains measured and guarded."""
    if (
        type(ubatch) is not int
        or type(batch) is not int
        or (ubatch, batch) not in ((384, 512), (512, 512), (384, 768))
        or plan.get("requires_pageable_cpu_workspace") is not True
        or plan.get("requires_rebar_visible_memory") is not True
        or plan.get("benchmark_candidate_id")
        != "cpu26-t16-b12-v2-vision-min1024-rebar-none-load-v1"
        or plan.get("benchmark_ubatch") != 256
        or any(
            plan["argv"].count(flag) != 1
            or plan["argv"][plan["argv"].index(flag) + 1] != value
            for flag, value in (
                ("--ubatch-size", "256"),
                ("--batch-size", "512"),
                ("--spec-draft-n-max", "3"),
                ("--spec-draft-p-min", "0.0"),
                ("--threads", "16"),
                ("--threads-batch", "12"),
            )
        )
    ):
        raise guard.GuardError(
            "Prefill384/512 requires the qualified CPU26/t16-b12/MTP3/ReBAR/pageable256 base"
        )
    out = copy.deepcopy(plan)
    out["argv"][out["argv"].index("--ubatch-size") + 1] = str(ubatch)
    out["argv"][out["argv"].index("--batch-size") + 1] = str(batch)
    tag = f"b{batch}-u{ubatch}" if batch != 512 else f"u{ubatch}"
    out.update(
        benchmark_ubatch=ubatch,
        benchmark_candidate_id=f"cpu26-t16-b12-pageable-{tag}-rebar-mtp3-v1",
        benchmark_label=f"cpu26-t16-b12-none-pageable-{tag}-rebar-mtp3",
        purpose=f"Prefill phase: target ubatch{ubatch}/batch{batch}; preserve the qualified decode configuration and every guard",
        placement_source=plan["placement_source"]
        + f"; target ubatch{ubatch} instead of256, batch{batch}",
        loader_patch=plan["loader_patch"]
        + f"; separately guarded target ubatch{ubatch}/batch{batch} treatment",
    )
    out[
        "benchmark_prefill_aligned384"
        if batch == 768
        else f"benchmark_prefill_ubatch{ubatch}"
    ] = True
    return out


def with_decode_full17(plan):
    """Reduce CPU/GPU boundaries without changing any expert or weight precision."""
    if (
        plan.get("requires_pageable_cpu_workspace") is not True
        or plan.get("requires_rebar_visible_memory") is not True
        or plan.get("benchmark_cpu_gate_up_layers") != 26
        or plan.get("benchmark_ubatch") != 256
        or plan["argv"][plan["argv"].index("--spec-draft-n-max") + 1] != "3"
    ):
        raise guard.GuardError(
            "Full17 requires the qualified CPU26/pageable256/ReBAR/MTP3 base"
        )
    out = copy.deepcopy(plan)
    layers = "|".join(map(str, range(17)))
    out["argv"][out["argv"].index("--override-tensor") + 1] = (
        rf"^blk\.({layers})\.ffn_(gate|up|down)_exps\.weight$=CPU"
    )
    out.update(
        benchmark_decode_full17=True,
        benchmark_cpu_gate_up_layers=17,
        benchmark_cpu_full_expert_layers=17,
        benchmark_candidate_id="cpu17-full-t16-b12-pageable-u256-rebar-mtp3-v1",
        benchmark_label="cpu17-full-t16-b12-none-pageable-u256-rebar-mtp3",
        purpose="TPS-first: reduce CPU/GPU boundaries by colocating gate/up/down experts in17 CPU layers; no expert/quant reduction",
        placement_source="CPU layers0-16 gate/up/down; remaining main experts and MTP40 GPU; MTP3/ReBAR/pageable256 unchanged",
    )
    return out


def with_u512_cpu_layers(plan, cpu_layers, *, mtp=3, vision_cpu=False):
    """Use restored GPU headroom for more exact experts, preserving the latest512 winner."""
    if (
        type(cpu_layers) is not int
        or type(mtp) is not int
        or type(vision_cpu) is not bool
        or (cpu_layers, mtp, vision_cpu)
        not in (
            (20, 3, False),
            (21, 3, False),
            (22, 3, False),
            (20, 2, False),
            (17, 3, True),
            (16, 3, True),
            (16, 2, True),
        )
        or plan.get("benchmark_prefill_ubatch512") is not True
        or plan.get("benchmark_candidate_id")
        != "cpu26-t16-b12-pageable-u512-rebar-mtp3-v1"
        or plan.get("requires_pageable_cpu_workspace") is not True
        or plan.get("requires_rebar_visible_memory") is not True
        or plan.get("benchmark_cpu_gate_up_layers") != 26
        or any(
            plan["argv"].count(flag) != 1
            or plan["argv"][plan["argv"].index(flag) + 1] != value
            for flag, value in (
                ("--ubatch-size", "512"),
                ("--batch-size", "512"),
                ("--spec-draft-n-max", "3"),
                ("--spec-draft-p-min", "0.0"),
                ("--threads", "16"),
                ("--threads-batch", "12"),
            )
        )
    ):
        raise guard.GuardError(
            "GPU placement requires the exact qualified CPU26/ubatch512 winner"
        )
    out = copy.deepcopy(plan)
    layers = "|".join(map(str, range(cpu_layers)))
    out["argv"][out["argv"].index("--override-tensor") + 1] = (
        rf"^blk\.({layers})\.ffn_(gate|up)_exps\.weight$=CPU"
    )
    out["argv"][out["argv"].index("--spec-draft-n-max") + 1] = str(mtp)
    if vision_cpu:
        out["argv"].insert(out["argv"].index("--host"), "--no-mmproj-offload")
    out.pop("benchmark_prefill_ubatch512")
    out.update(
        benchmark_u512_cpu_layers=cpu_layers,
        benchmark_u512_mtp=mtp,
        benchmark_u512_vision_cpu=vision_cpu,
        benchmark_cpu_gate_up_layers=cpu_layers,
        benchmark_candidate_id=f"cpu{cpu_layers}-t16-b12-pageable-u512-rebar-mtp{mtp}"
        + ("-cpuvision" if vision_cpu else "")
        + "-v1",
        benchmark_label=f"cpu{cpu_layers}-t16-b12-none-pageable-u512-rebar-mtp{mtp}"
        + ("-cpuvision" if vision_cpu else ""),
        purpose=f"70TPS target: move layers{cpu_layers}-25 gate/up CPU->GPU with MTP max{mtp}; unchanged quantization, experts, caches and guards",
        placement_source=f"CPU layers0-{cpu_layers - 1} gate/up; all down GPU; MTP max{mtp}; qualified CPU26/ubatch512 otherwise unchanged",
    )
    if vision_cpu:
        out["placement_source"] += (
            "; same BF16 vision encoder on CPU by explicit owner approval; actual image validation required"
        )
    return out


def with_decode_mtp2(plan):
    """Reduce wasted draft work while retaining real integrated MTP and Q8 caches."""
    if (
        plan.get("requires_pageable_cpu_workspace") is not True
        or plan.get("requires_rebar_visible_memory") is not True
        or plan.get("benchmark_cpu_gate_up_layers") != 26
        or plan.get("benchmark_ubatch") != 256
        or plan["argv"][plan["argv"].index("--spec-draft-n-max") + 1] != "3"
    ):
        raise guard.GuardError(
            "MTP2 requires the qualified CPU26/pageable256/ReBAR/MTP3 base"
        )
    out = copy.deepcopy(plan)
    out["argv"][out["argv"].index("--spec-draft-n-max") + 1] = "2"
    out.update(
        benchmark_decode_mtp2=True,
        benchmark_candidate_id="cpu26-t16-b12-pageable-u256-rebar-mtp2-v1",
        benchmark_label="cpu26-t16-b12-none-pageable-u256-rebar-mtp2",
        purpose="TPS-first: max draft depth3->2 to reduce unaccepted draft/verification work; real MTP remains enabled",
        placement_source=plan["placement_source"]
        + "; only maximum MTP draft length3->2",
    )
    return out


def with_decode_threads24(plan):
    """Use all logical decode workers on the promising MTP2 candidate; batch pool fixed."""
    if (
        plan.get("benchmark_decode_mtp2") is not True
        or plan.get("benchmark_cpu_thread_count") != 16
        or plan.get("benchmark_cpu_batch_thread_count") != 12
        or plan["argv"][plan["argv"].index("--threads") + 1] != "16"
    ):
        raise guard.GuardError(
            "Decode threads24 requires the exact MTP2/t16-b12 candidate"
        )
    out = copy.deepcopy(plan)
    out["argv"][out["argv"].index("--threads") + 1] = "24"
    out.update(
        benchmark_decode_threads24=True,
        benchmark_cpu_thread_count=24,
        benchmark_candidate_id="cpu26-t24-b12-pageable-u256-rebar-mtp2-v1",
        benchmark_label="cpu26-t24-b12-none-pageable-u256-rebar-mtp2",
        purpose="TPS-first: MTP2 plus24 decode workers;12-thread prefill and all model/guard settings retained",
        placement_source=plan["placement_source"]
        + "; decode threads16->24, batch threads12 unchanged",
    )
    return out


def with_decode_pmin50(plan):
    """Native confidence-adaptive drafting; target sampler and output cap unchanged."""
    if (
        plan.get("requires_pageable_cpu_workspace") is not True
        or plan.get("requires_rebar_visible_memory") is not True
        or plan.get("benchmark_cpu_gate_up_layers") != 26
        or plan.get("benchmark_ubatch") != 256
        or any(
            plan["argv"][plan["argv"].index(flag) + 1] != value
            for flag, value in (
                ("--spec-draft-n-max", "3"),
                ("--spec-draft-p-min", "0.0"),
            )
        )
    ):
        raise guard.GuardError(
            "Draft confidence requires the qualified CPU26/MTP3/pageable256/ReBAR base"
        )
    out = copy.deepcopy(plan)
    out["argv"][out["argv"].index("--spec-draft-p-min") + 1] = "0.5"
    out.update(
        benchmark_decode_pmin50=True,
        benchmark_candidate_id="cpu26-t16-b12-pageable-u256-rebar-mtp3-pmin50-v1",
        benchmark_label="cpu26-t16-b12-none-pageable-u256-rebar-mtp3-pmin50",
        purpose="TPS-first: native MTP confidence cutoff0->0.5 avoids low-confidence extra drafts; target sampler unchanged",
        placement_source=plan["placement_source"]
        + "; only draft confidence floor0.0->0.5, max MTP3 retained",
    )
    return out
