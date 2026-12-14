"""CPU-only MoE memory planner (IHM Phase 1).

Reads GGUF headers only (a bounded prefix of a local file or of a pinned public
file), never the weight body, and never loads a model or touches a GPU. From the
tensor table and metadata it derives, by tensor role rather than by model name:

- routed expert bytes per layer and per generated token,
- dense weights that stay on the GPU, host-resident tables and file-backed
  lookup tables (read a few rows per token),
- the optional MTP/NextN block,
- KV, sparse-attention indexer and recurrent state at a given context.

It then solves two placements against a VRAM and RAM budget:

- ``cache``: every routed expert stays in host RAM; the VRAM left after the
  dense weights, KV and workspace becomes an adaptive expert cache (llama.cpp
  ``--moe-cache-mib``). GPU copies duplicate host bytes.
- ``split``: whole expert layers move to the GPU exclusively (llama.cpp
  ``--n-cpu-moe``); the host holds only the rest.

Each placement reports whether it fits, the exact shortfall when it does not,
and the routed-expert host traffic per token at the target rate under a stated
uniform-routing assumption. Overheads that need a live load to measure are
explicit inputs with conservative defaults and are labelled as assumptions.
"""

import argparse
import datetime
import json
import math
import os
from pathlib import Path
import re
import struct
import sys
import urllib.parse
import urllib.request

MIB = 2**20
GIB = 2**30
HEADER_LIMIT = 48 * MIB
ARRAY_RETAIN_LIMIT = 4096
SCHEMA = 1

# bytes per element for cache types the planner accepts
CACHE_TYPE_BYTES = {
    "f32": 4.0,
    "f16": 2.0,
    "bf16": 2.0,
    "q8_0": 34 / 32,
    "q5_1": 24 / 32,
    "q5_0": 22 / 32,
    "q4_1": 20 / 32,
    "q4_0": 18 / 32,
}

EXPERT_TENSOR = re.compile(r"blk\.(\d+)\.ffn_(gate|up|down|gate_up)_exps\.[a-z_]+")
BLOCK_TENSOR = re.compile(r"blk\.(\d+)\.")
# tensors llama.cpp keeps on the host: the input embedding is read one row per token
HOST_TABLES = ("token_embd.weight",)
# tensors llama.cpp maps lazily from the file and gathers a few rows per token
FILE_LOOKUP_TABLES = ("per_layer_token_embd.weight",)

_SCALAR_FORMATS = {
    0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?",
    10: "Q", 11: "q", 12: "d",
}


class PlannerError(ValueError):
    pass


# ---------------------------------------------------------------------------
# GGUF header inventory


def parse_gguf_header(data, file_size):
    """Parse a GGUFv2/v3 header prefix into metadata and exact tensor extents."""
    if type(file_size) is not int or file_size <= 0:
        raise PlannerError("file size must be a positive integer")
    cursor = 0

    def take(n):
        nonlocal cursor
        if n < 0 or cursor + n > len(data):
            raise PlannerError("GGUF header exceeds the bounded prefix; do not infer absent tensors")
        cursor += n
        return data[cursor - n:cursor]

    def number(fmt):
        return struct.unpack("<" + fmt, take(struct.calcsize("<" + fmt)))[0]

    def string():
        return take(number("Q")).decode("utf-8")

    def value(kind, depth=0):
        if kind in _SCALAR_FORMATS:
            return number(_SCALAR_FORMATS[kind])
        if kind == 8:
            raw = take(number("Q"))
            return raw.decode("utf-8") if len(raw) <= 256 else {"string_bytes": len(raw)}
        if kind == 9:
            if depth:
                raise PlannerError("nested GGUF metadata arrays are not supported")
            subtype, count = number("I"), number("Q")
            if count > 10_000_000:
                raise PlannerError("unbounded GGUF metadata array")
            if subtype in _SCALAR_FORMATS:
                fmt = _SCALAR_FORMATS[subtype]
                raw = take(count * struct.calcsize("<" + fmt))
                if count <= ARRAY_RETAIN_LIMIT:
                    return list(struct.unpack("<" + str(count) + fmt, raw))
                return {"count": count, "subtype": subtype}
            for _ in range(count):
                value(subtype, depth + 1)
            return {"count": count, "subtype": subtype}
        raise PlannerError("unknown GGUF metadata type " + str(kind))

    if take(4) != b"GGUF":
        raise PlannerError("not a GGUF file")
    version = number("I")
    if version not in (2, 3):
        raise PlannerError("unsupported GGUF version " + str(version))
    tensor_count, fields = number("Q"), number("Q")
    metadata = {}
    for _ in range(fields):
        key = string()
        metadata[key] = value(number("I"))
    alignment = metadata.get("general.alignment", 32)
    if type(alignment) is not int or alignment < 1 or alignment & (alignment - 1):
        raise PlannerError("invalid GGUF alignment")
    rows = []
    for _ in range(tensor_count):
        name = string()
        dims = number("I")
        if dims > 8:
            raise PlannerError("invalid tensor dimensions")
        shape = [number("Q") for _ in range(dims)]
        ggml_type = number("I")
        rows.append((number("Q"), name, shape, ggml_type))
    data_start = (cursor + alignment - 1) // alignment * alignment
    body = file_size - data_start
    rows.sort(key=lambda row: row[0])
    tensors, seen = [], set()
    for index, (offset, name, shape, ggml_type) in enumerate(rows):
        end = rows[index + 1][0] if index + 1 < len(rows) else body
        if not 0 <= offset < end <= body:
            raise PlannerError("invalid GGUF tensor extent: " + name)
        if name in seen:
            raise PlannerError("duplicate GGUF tensor name: " + name)
        seen.add(name)
        tensors.append({"name": name, "shape": shape, "type": ggml_type, "bytes": end - offset})
    return {"version": version, "metadata": metadata, "tensors": tensors,
            "header_bytes": cursor, "data_start": data_start, "file_bytes": file_size}


def read_local_prefix(path, limit=HEADER_LIMIT):
    path = Path(os.path.expanduser(os.path.expandvars(str(path))))
    size = path.stat().st_size
    with path.open("rb") as source:
        return source.read(min(limit, size)), size, {"kind": "local", "path": str(path), "bytes": size}


def read_remote_prefix(repo, revision, name, size, limit=HEADER_LIMIT, opener=None):
    """Bounded range read of a pinned Hugging Face file; the full size must match."""
    if not re.fullmatch(r"[0-9a-f]{40}", revision or ""):
        raise PlannerError("remote revision must be a full 40-character commit")
    if type(size) is not int or size <= 0:
        raise PlannerError("remote file size must be declared")
    count = min(limit, size)
    url = ("https://huggingface.co/" + urllib.parse.quote(repo) + "/resolve/" + revision + "/"
           + urllib.parse.quote(name))
    request = urllib.request.Request(url, headers={"Range": "bytes=0-" + str(count - 1),
                                                   "User-Agent": "interfence-moe-planner"})
    with (opener or urllib.request.urlopen)(request, timeout=120) as response:
        expected = "bytes 0-" + str(count - 1) + "/" + str(size)
        if response.status != 206 or response.headers.get("Content-Range") != expected:
            raise PlannerError("pinned bounded prefix not confirmed for " + name)
        data = response.read(count + 1)
    if len(data) != count:
        raise PlannerError("bounded prefix length differs for " + name)
    return data, size, {"kind": "remote", "repo": repo, "revision": revision, "file": name, "bytes": size}


def read_remote_header(repo, revision, name, size, limit=HEADER_LIMIT, opener=None):
    """Smallest growing bounded prefix (2, 8, 32 MiB, then the limit) that holds the whole header."""
    for step in sorted({min(limit, s) for s in (2 * MIB, 8 * MIB, 32 * MIB, limit)}):
        data, size, source = read_remote_prefix(repo, revision, name, size, step, opener)
        try:
            parse_gguf_header(data, size)
        except PlannerError as exc:
            if "bounded prefix" in str(exc) and step < min(limit, size):
                continue
            raise
        return data, size, dict(source, prefix_bytes=len(data))
    raise PlannerError("GGUF header exceeds the bounded prefix limit")


def load_inventory(shards):
    """Merge parsed shards (list of (data, size, source)) into one tensor inventory.

    A split model must be supplied complete: the shard count and the total
    tensor count declared by the first shard are checked, so a missing shard
    (for example a separate lookup-table file) refuses instead of shrinking.
    """
    if not shards:
        raise PlannerError("at least one GGUF shard is required")
    metadata, tensors, sources, seen, numbers = {}, [], [], set(), []
    for index, (data, size, source) in enumerate(shards):
        parsed = parse_gguf_header(data, size)
        if index == 0:
            metadata = parsed["metadata"]
        numbers.append(parsed["metadata"].get("split.no"))
        for tensor in parsed["tensors"]:
            if tensor["name"] in seen:
                raise PlannerError("tensor appears in two shards: " + tensor["name"])
            seen.add(tensor["name"])
            tensors.append(tensor)
        sources.append(dict(source, header_bytes=parsed["header_bytes"]))
    if "general.architecture" not in metadata:
        raise PlannerError("first shard has no general.architecture")
    split_count = metadata.get("split.count")
    if split_count is not None:
        if (split_count != len(shards) or any(type(n) is not int for n in numbers)
                or sorted(numbers) != list(range(split_count))):
            raise PlannerError("split model needs all %d shards, got split numbers %s" % (split_count, numbers))
        declared = metadata.get("split.tensors.count")
        if declared is not None and declared != len(tensors):
            raise PlannerError("split model declares %d tensors, shards hold %d" % (declared, len(tensors)))
    elif len(shards) > 1:
        raise PlannerError("several shards given but the first shard declares no split.count")
    return {"metadata": metadata, "tensors": tensors, "sources": sources}


# ---------------------------------------------------------------------------
# model geometry


def _key(meta, arch, suffix, default=None):
    return meta.get(arch + "." + suffix, default)


def _per_layer(value, n, name):
    if value is None:
        return None
    if isinstance(value, list):
        if len(value) < n:
            raise PlannerError(name + " has fewer entries than layers")
        return value[:n]
    if isinstance(value, (int, float)):
        return [value] * n
    raise PlannerError(name + " has an unsupported form")


def classify(inventory):
    meta = inventory["metadata"]
    arch = meta["general.architecture"]
    blocks = _key(meta, arch, "block_count")
    if type(blocks) is not int or blocks < 1:
        raise PlannerError("block_count missing")
    nextn = _key(meta, arch, "nextn_predict_layers", 0) or 0
    main_layers = blocks - nextn
    groups = {"routed_experts": 0, "dense_gpu": 0, "host_tables": 0, "file_lookup": 0, "mtp": 0}
    expert_layers, lookup = {}, {}
    for tensor in inventory["tensors"]:
        name, nbytes = tensor["name"], tensor["bytes"]
        block = BLOCK_TENSOR.match(name)
        layer = int(block.group(1)) if block else None
        if layer is not None and layer >= main_layers:
            groups["mtp"] += nbytes
        elif EXPERT_TENSOR.fullmatch(name):
            groups["routed_experts"] += nbytes
            expert_layers[layer] = expert_layers.get(layer, 0) + nbytes
        elif name in FILE_LOOKUP_TABLES:
            groups["file_lookup"] += nbytes
            lookup[name] = tensor
        elif name in HOST_TABLES:
            groups["host_tables"] += nbytes
        else:
            groups["dense_gpu"] += nbytes
    n_expert = _key(meta, arch, "expert_count")
    n_used = _key(meta, arch, "expert_used_count")
    if expert_layers and (type(n_expert) is not int or type(n_used) is not int or not 0 < n_used <= n_expert):
        raise PlannerError("routed experts present but expert_count/expert_used_count missing")
    per_token = sum(expert_layers.values()) * n_used / n_expert if expert_layers else 0
    lookup_rows = []
    for name, tensor in lookup.items():
        rows = tensor["shape"][-1] if tensor["shape"] else 0
        row_bytes = tensor["bytes"] / rows if rows else 0
        heads = _key(meta, arch, "ple.head_vocab_sizes")
        ple_layers = _key(meta, arch, "ple.layers")
        reads = (len(heads) if isinstance(heads, list) else 1) * (len(ple_layers) if isinstance(ple_layers, list) else 1)
        lookup_rows.append({"tensor": name, "rows": rows, "row_bytes": row_bytes,
                            "rows_per_token": reads, "useful_bytes_per_token": reads * row_bytes})
    return {
        "architecture": arch, "block_count": blocks, "main_layers": main_layers, "nextn_layers": nextn,
        "expert_count": n_expert, "expert_used_count": n_used,
        "bytes": groups,
        "expert_layer_bytes": {str(k): v for k, v in sorted(expert_layers.items())},
        "routed_expert_bytes_per_token": per_token,
        "lookup_tables": lookup_rows,
        "total_weight_bytes": sum(groups.values()),
    }


def state_bytes(inventory, context, type_k="q8_0", type_v="q8_0", mtp=False, parallel=1,
                mtp_type_k="f16", mtp_type_v="f16", draft_n_max=3, indexer_row_values=None):
    """KV, indexer and recurrent-state bytes from metadata, with the assumptions used.

    With ``mtp`` the NextN layers get their own draft context: their KV and
    indexer use the draft cache types (llama.cpp default F16), and every
    recurrent layer keeps ``1 + draft_n_max`` rollback rows (``n_rs_seq``).
    ``indexer_row_values`` overrides the values stored per indexer row; by
    default it is 2 (raw | pooled key) when compress ratios pool, else 1.
    """
    for t in (type_k, type_v, mtp_type_k, mtp_type_v):
        if t not in CACHE_TYPE_BYTES:
            raise PlannerError("unsupported cache type " + t)
    if type(draft_n_max) is not int or draft_n_max < 0:
        raise PlannerError("draft_n_max must be a non-negative integer")
    if type(context) is not int or context < 1:
        raise PlannerError("context must be a positive integer")
    meta = inventory["metadata"]
    arch = meta["general.architecture"]
    blocks = _key(meta, arch, "block_count")
    nextn = _key(meta, arch, "nextn_predict_layers", 0) or 0
    main = blocks - nextn
    assumptions = []
    recurrent = _key(meta, arch, "attention.recurrent_layers")
    if isinstance(recurrent, list) and len(recurrent) >= main:
        flags = [bool(x) for x in recurrent[:main]]
    else:
        flags = [False] * main
        assumptions.append("no recurrent-layer map: every main layer counted as attention (upper bound)")
    attn = [i for i in range(main) if not flags[i]]
    rec = [i for i in range(main) if flags[i]]
    heads = _key(meta, arch, "attention.head_count")
    embd = _key(meta, arch, "embedding_length")
    kv_heads = _per_layer(_key(meta, arch, "attention.head_count_kv", heads), blocks, "head_count_kv")
    head_k = _key(meta, arch, "attention.key_length")
    head_v = _key(meta, arch, "attention.value_length", head_k)
    if head_k is None:
        if not heads or not embd:
            raise PlannerError("attention geometry missing")
        head_k = head_v = embd // _per_layer(heads, 1, "head_count")[0]
    mtp_layers = [main + i for i in range(nextn)] if mtp else []
    layers = attn + mtp_layers
    kb, vb = CACHE_TYPE_BYTES[type_k], CACHE_TYPE_BYTES[type_v]
    dkb, dvb = CACHE_TYPE_BYTES[mtp_type_k], CACHE_TYPE_BYTES[mtp_type_v]
    kv = sum(context * kv_heads[i] * (head_k * kb + head_v * vb) for i in attn)
    kv += sum(context * kv_heads[i] * (head_k * dkb + head_v * dvb) for i in mtp_layers)
    if mtp_layers:
        assumptions.append("MTP draft context KV/indexer use %s/%s (llama.cpp draft default F16)" % (mtp_type_k, mtp_type_v))
    indexer = 0
    idx_dim = _key(meta, arch, "attention.indexer.key_length")
    if idx_dim:
        ratios = _key(meta, arch, "attention.compress_ratios")
        ratio_list = ratios if isinstance(ratios, list) else [ratios] if isinstance(ratios, (int, float)) else []
        pooled = any(r > 1 for r in ratio_list)
        if indexer_row_values is None:
            row_values = 2 if pooled else 1
            if pooled:
                assumptions.append("indexer rows hold raw | pooled key (2 values, qwen4exp k-pool layout); "
                                   "other k-pool layouts store more, pass indexer_row_values")
        else:
            row_values = indexer_row_values
        row = idx_dim * row_values
        indexer = sum(context * row * kb for _ in attn) + sum(context * row * dkb for _ in mtp_layers)
    conv = _key(meta, arch, "ssm.conv_kernel")
    d_state = _key(meta, arch, "ssm.state_size")
    groups = _key(meta, arch, "ssm.group_count")
    inner = _key(meta, arch, "ssm.inner_size")
    v_heads = _key(meta, arch, "ssm.time_step_rank")
    recurrent_bytes = 0
    if rec:
        if None in (conv, d_state, groups, inner, v_heads):
            assumptions.append("recurrent layers present but ssm geometry incomplete: recurrent state not counted")
        else:
            head_v_dim = inner // v_heads
            conv_dim = inner + 2 * groups * d_state
            per_layer = 4 * ((conv - 1) * conv_dim + v_heads * head_v_dim * d_state)
            rows = 1 + (draft_n_max if mtp else 0)
            recurrent_bytes = per_layer * len(rec) * rows
            assumptions.append("recurrent state F32, gated-delta-net layout (conv + per-head state), "
                               "%d row(s) per layer" % rows)
    assumptions.append("not counted: PLE conv-history rows (small) and CPU repack buffers of host experts")
    total = (kv + indexer + recurrent_bytes) * parallel
    return {"context": context, "type_k": type_k, "type_v": type_v, "mtp": mtp, "parallel": parallel,
            "mtp_type_k": mtp_type_k if mtp_layers else None, "mtp_type_v": mtp_type_v if mtp_layers else None,
            "draft_n_max": draft_n_max if mtp else 0,
            "attention_layers": len(layers), "recurrent_layers": len(rec),
            "kv_bytes": kv * parallel, "indexer_bytes": indexer * parallel,
            "recurrent_bytes": recurrent_bytes * parallel, "total_bytes": total,
            "assumptions": assumptions}


# ---------------------------------------------------------------------------
# placement


# Planning defaults, not measurements. The bandwidth and compute-buffer figures
# describe the first target host (dual-channel DDR4-2133, 6 GB Turing card);
# override them for other hardware.
DEFAULTS = {
    "gpu_runtime_mib": 300,      # CUDA context and driver allocations
    "gpu_compute_mib": 600,      # compute graph buffers at ubatch <= 512
    "host_runtime_mib": 700,     # process, host compute buffer, tokenizer, server
    "lookup_cache_mib": 64,      # hot lookup-row cache
    "lookup_pages_mib": 256,     # file pages the lazy lookup gathers keep resident
    "ram_guard_mib": 200,        # saved interactive guard floor
    "ram_margin_mib": 512,       # planning margin above the guard
    "host_bandwidth_gbs": 34.1,  # target host: dual-channel DDR4-2133 theoretical
    "host_efficiency": 0.6,      # sustained fraction of theoretical for scattered expert reads
}
LOOKUP_MODES = ("lazy", "resident")


def _fits(need, have):
    return {"need_bytes": int(need), "budget_bytes": int(have), "fits": need <= have,
            "shortfall_bytes": int(max(0, need - have)), "headroom_bytes": int(max(0, have - need))}


def plan(inventory, budget, context=131072, type_k="q8_0", type_v="q8_0", mtp=False,
         target_tps=30.0, options=None, state_options=None):
    """Solve cache and split placements, each with lazy and with resident lookup tables.

    ``lazy`` charges only a hot-row cache and touched file pages for the
    file-backed lookup tables; whether lazy reads keep decode speed is
    unmeasured on this path (the 2026-12-06 measurement found lazy mmap PLE
    reads 2.8x slower than resident). ``resident`` holds the whole table in RAM.
    Verdict: ``go`` when a resident-lookup placement fits, ``conditional`` when
    only lazy-lookup placements fit, ``no-go`` when nothing fits.
    """
    opts = dict(DEFAULTS, **(options or {}))
    geometry = classify(inventory)
    state = state_bytes(inventory, context, type_k, type_v, mtp, **(state_options or {}))
    by = geometry["bytes"]
    vram_budget = budget["vram_total_bytes"] - budget["vram_used_bytes"] - budget.get("vram_reserve_bytes", 0)
    ram_budget = budget["ram_available_bytes"] - (opts["ram_guard_mib"] + opts["ram_margin_mib"]) * MIB
    gpu_fixed = (by["dense_gpu"] + (by["mtp"] if mtp else 0) + state["total_bytes"]
                 + (opts["gpu_runtime_mib"] + opts["gpu_compute_mib"]) * MIB)
    host_fixed_by_mode = {
        "lazy": by["host_tables"] + (opts["host_runtime_mib"] + opts["lookup_cache_mib"]
                                     + opts["lookup_pages_mib"]) * MIB,
        "resident": by["host_tables"] + by["file_lookup"] + opts["host_runtime_mib"] * MIB,
    }
    experts = by["routed_experts"]
    per_token = geometry["routed_expert_bytes_per_token"]
    host_gbs = opts["host_bandwidth_gbs"] * opts["host_efficiency"]
    lookup_per_token = sum(t["useful_bytes_per_token"] for t in geometry["lookup_tables"])
    spare_vram = vram_budget - gpu_fixed

    def traffic(host_fraction):
        host_bytes = per_token * host_fraction
        need_gbs = host_bytes * target_tps / 1e9
        return {"host_expert_bytes_per_token": int(host_bytes),
                "host_expert_gbs_at_target": round(need_gbs, 3),
                "host_read_ms_per_token": round(host_bytes / (host_gbs * 1e6), 3) if host_gbs else None,
                "host_bandwidth_share_at_target": round(need_gbs / host_gbs, 3) if host_gbs else None}

    def solve(lookup):
        host_fixed = host_fixed_by_mode[lookup]
        placements = [dict(p, lookup=lookup, ram=_fits(host_fixed + host_need, ram_budget))
                      for p, host_need in base]
        for p in placements:
            p["fits"] = p["gpu"]["fits"] and p["ram"]["fits"]
            p["additional_ram_needed_bytes"] = p["ram"]["shortfall_bytes"]
            p["additional_vram_needed_bytes"] = p["gpu"]["shortfall_bytes"]
            p["available_ram_required_bytes"] = p["ram"]["need_bytes"] + (opts["ram_guard_mib"] + opts["ram_margin_mib"]) * MIB
            t = p["traffic_uniform_routing"]
            p["bandwidth_within_budget"] = (t["host_bandwidth_share_at_target"] is not None
                                            and t["host_bandwidth_share_at_target"] <= 1.0)
        return placements

    cache_bytes = max(0, spare_vram)
    cache = {
        "mode": "cache",
        "gpu": _fits(gpu_fixed, vram_budget),
        "gpu_expert_cache_bytes": int(cache_bytes),
        "moe_cache_mib": int(cache_bytes // MIB),
        "cache_capacity_fraction": round(cache_bytes / experts, 4) if experts else 0,
        # hit rate depends on routing skew; the uniform case is the floor, not a prediction
        "traffic_uniform_routing": traffic(1 - min(1.0, cache_bytes / experts) if experts else 0),
        "traffic_all_misses": traffic(1.0),
    }
    layer_bytes = [(int(k), v) for k, v in geometry["expert_layer_bytes"].items()]
    gpu_layers, used = [], 0
    for layer, nbytes in sorted(layer_bytes, reverse=True):  # --n-cpu-moe keeps the first N on CPU
        if used + nbytes > max(0, spare_vram):
            break
        gpu_layers.append(layer)
        used += nbytes
    host_experts = experts - used
    split = {
        "mode": "split",
        "gpu": _fits(gpu_fixed + used, vram_budget),
        "gpu_expert_layers": sorted(gpu_layers),
        "n_cpu_moe": len(layer_bytes) - len(gpu_layers),
        "gpu_expert_bytes": int(used),
        "traffic_uniform_routing": traffic(host_experts / experts if experts else 0),
    }
    base = [(cache, experts), (split, host_experts)]
    placements = solve("lazy") + solve("resident") if by["file_lookup"] else solve("resident")
    fits = {lookup: [p["mode"] for p in placements if p["fits"] and p["lookup"] == lookup] for lookup in LOOKUP_MODES}
    verdict = "go" if fits["resident"] else "conditional" if fits["lazy"] else "no-go"
    return {
        "schema": SCHEMA,
        "model_loaded": False, "weights_read": False,
        "geometry": geometry, "state": state,
        "budget": {"vram_planning_bytes": int(vram_budget), "ram_planning_bytes": int(ram_budget), **budget},
        "options": opts, "target_tps": target_tps,
        "gpu_fixed_bytes": int(gpu_fixed),
        "host_fixed_bytes": {k: int(v) for k, v in host_fixed_by_mode.items()},
        "lookup_useful_bytes_per_token": lookup_per_token,
        "placements": placements,
        "feasible": fits,
        "verdict": verdict,
        "assumptions": state["assumptions"] + [
            "lazy lookup tables: decode speed with file-backed row reads is unmeasured on this path; "
            "a 2026-12-06 measurement found lazy mmap PLE 2.8x slower than resident",
            "GPU/host runtime overheads are planning defaults until a Phase 2 load measures them",
            "traffic assumes uniform expert routing; skewed routing lowers host traffic in cache mode",
            "host bandwidth is a theoretical figure times an efficiency factor, not a measurement",
        ],
    }


# ---------------------------------------------------------------------------
# live budget probe (read-only)


def probe_budget():
    """Read-only host RAM and NVIDIA VRAM sample; never initialises a compute context."""
    import shutil
    import subprocess
    try:
        import psutil
    except ImportError as exc:
        raise PlannerError("psutil is required for --probe") from exc
    smi = shutil.which("nvidia-smi")
    if not smi:
        raise PlannerError("nvidia-smi not found; pass --vram-total-mib and --vram-used-mib")
    out = subprocess.run([smi, "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, timeout=30, check=True).stdout.strip().splitlines()
    if not out:
        raise PlannerError("nvidia-smi reported no GPU")
    name, total, used = [x.strip() for x in out[0].split(",")]
    memory = psutil.virtual_memory()
    return {"gpu_name": name, "vram_total_bytes": int(total) * MIB, "vram_used_bytes": int(used) * MIB,
            "ram_total_bytes": memory.total, "ram_available_bytes": memory.available,
            "sampled_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}


# ---------------------------------------------------------------------------
# CLI


def _shard_arg(text):
    """local path, or repo@revision:file=size for a pinned remote file"""
    match = re.fullmatch(r"([^@\s]+)@([0-9a-f]{40}):(.+)=(\d+)", text)
    if match:
        return ("remote", match.group(1), match.group(2), match.group(3), int(match.group(4)))
    return ("local", text)


def _summary(result):
    g = result["geometry"]
    rows = []
    for p in result["placements"]:
        t = p["traffic_uniform_routing"]
        rows.append({"mode": p["mode"], "lookup": p["lookup"], "fits": p["fits"],
                     "available_ram_required_gib": round(p["available_ram_required_bytes"] / GIB, 2),
                     "ram_need_gib": round(p["ram"]["need_bytes"] / GIB, 2),
                     "ram_budget_gib": round(p["ram"]["budget_bytes"] / GIB, 2),
                     "ram_shortfall_gib": round(p["ram"]["shortfall_bytes"] / GIB, 2),
                     "vram_need_gib": round(p["gpu"]["need_bytes"] / GIB, 2),
                     "vram_shortfall_gib": round(p["gpu"]["shortfall_bytes"] / GIB, 2),
                     "host_gbs_at_target": t["host_expert_gbs_at_target"],
                     "host_bandwidth_share": t["host_bandwidth_share_at_target"]})
    return {"architecture": g["architecture"],
            "routed_experts_gib": round(g["bytes"]["routed_experts"] / GIB, 3),
            "dense_gpu_gib": round(g["bytes"]["dense_gpu"] / GIB, 3),
            "mtp_gib": round(g["bytes"]["mtp"] / GIB, 3),
            "file_lookup_gib": round(g["bytes"]["file_lookup"] / GIB, 3),
            "expert_mb_per_token": round(g["routed_expert_bytes_per_token"] / 1e6, 1),
            "state_gib": round(result["state"]["total_bytes"] / GIB, 3),
            "verdict": result["verdict"], "placements": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--shard", action="append", required=True, type=_shard_arg,
                        help="local GGUF path, or REPO@REVISION:FILE=BYTES for a pinned remote file (repeat per shard)")
    parser.add_argument("--context", type=int, default=131072)
    parser.add_argument("--type-k", default="q8_0", choices=sorted(CACHE_TYPE_BYTES))
    parser.add_argument("--type-v", default="q8_0", choices=sorted(CACHE_TYPE_BYTES))
    parser.add_argument("--mtp", action="store_true")
    parser.add_argument("--mtp-type-k", default="f16", choices=sorted(CACHE_TYPE_BYTES))
    parser.add_argument("--mtp-type-v", default="f16", choices=sorted(CACHE_TYPE_BYTES))
    parser.add_argument("--draft-n-max", type=int, default=3)
    parser.add_argument("--indexer-row-values", type=int)
    parser.add_argument("--target-tps", type=float, default=30.0)
    parser.add_argument("--probe", action="store_true", help="sample RAM/VRAM now (read-only)")
    parser.add_argument("--vram-total-mib", type=int)
    parser.add_argument("--vram-used-mib", type=int)
    parser.add_argument("--vram-reserve-mib", type=int, default=64)
    parser.add_argument("--ram-available-mib", type=int)
    for name, value in DEFAULTS.items():
        parser.add_argument("--" + name.replace("_", "-"), type=type(value), default=value)
    parser.add_argument("--output", type=Path, help="JSON plan path under the artifact root")
    args = parser.parse_args(argv)

    if args.probe:
        budget = probe_budget()
    else:
        if None in (args.vram_total_mib, args.vram_used_mib, args.ram_available_mib):
            parser.error("pass --probe or all of --vram-total-mib, --vram-used-mib, --ram-available-mib")
        budget = {"vram_total_bytes": args.vram_total_mib * MIB, "vram_used_bytes": args.vram_used_mib * MIB,
                  "ram_available_bytes": args.ram_available_mib * MIB, "sampled_at": None}
    budget["vram_reserve_bytes"] = args.vram_reserve_mib * MIB
    shards = []
    for spec in args.shard:
        if spec[0] == "remote":
            shards.append(read_remote_header(*spec[1:]))
        else:
            shards.append(read_local_prefix(spec[1]))
    inventory = load_inventory(shards)
    options = {name: getattr(args, name) for name in DEFAULTS}
    state_options = {"mtp_type_k": args.mtp_type_k, "mtp_type_v": args.mtp_type_v,
                     "draft_n_max": args.draft_n_max, "indexer_row_values": args.indexer_row_values}
    result = plan(inventory, budget, args.context, args.type_k, args.type_v, args.mtp, args.target_tps,
                  options, state_options)
    result["sources"] = inventory["sources"]
    if args.output:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from artifact_root import require_owned
        out = require_owned(args.output.resolve(), "planner output")
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(result, indent=2) + "\n")
    print(json.dumps(_summary(result), indent=2))
    return result


if __name__ == "__main__":
    main()
