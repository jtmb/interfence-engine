"""Load-time CPU expert placement fitted to measured GPU headroom.

A profile opts in with ``placement_capabilities``. At each load the adapter
extends the saved contiguous CPU gate/up expert prefix (never shrinks it) to the
fewest layers whose remaining GPU footprint leaves the existing dedicated-VRAM
reserve free, bounded by a declared maximum and by available physical RAM. The
saved CPU experts count against RAM too, so a fit that cannot meet both reserves
within those bounds is refused and the saved recipe stays untouched; ``choose``
alone still returns the diagnostic decision.

Model-agnostic: per-layer bytes come from the model's own GGUF tensor table; the
static GPU footprint at the saved placement comes from declared calibration
metadata. Weights, precision, context, KV, MTP, threads and sampling are
unchanged; only which pre-existing expert tensors live on CPU changes. The
transformation is recorded and exactly reversible for artifact verification.
"""

import copy
from functools import lru_cache
import hashlib
import json
import os
import re
import struct

ADAPTER_ID = "cpu-expert-prefix-fit-v1"
FLAG = "--override-tensor"
_OVERRIDE = re.compile(
    r"\^blk\\\.\(((?:\d+\|)*\d+)\)\\\.ffn_\(gate\|up\)_exps\\\.weight\$=CPU"
)
_TENSOR = re.compile(r"blk\.(\d+)\.ffn_(gate|up)_exps\.weight")
_HEADER_LIMIT = 64 * 2**20


def override_for(layers):
    if type(layers) is not int or layers < 1:
        raise ValueError("CPU expert prefix must be a positive layer count")
    return (
        r"^blk\.("
        + "|".join(map(str, range(layers)))
        + r")\.ffn_(gate|up)_exps\.weight$=CPU"
    )


def prefix_layers(value):
    """Return N for an exact ``0..N-1`` gate/up prefix override, else raise."""
    match = _OVERRIDE.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise ValueError("Placement is not a reviewed contiguous gate/up expert prefix")
    layers = [int(x) for x in match.group(1).split("|")]
    if layers != list(range(len(layers))):
        raise ValueError("CPU expert prefix is not contiguous from layer 0")
    return len(layers)


def _argv_hash(argv):
    return hashlib.sha256(json.dumps(argv, separators=(",", ":")).encode()).hexdigest()


def gguf_tensor_bytes(path, limit=_HEADER_LIMIT):
    """Exact on-disk byte extent of every tensor, from a bounded GGUFv3 header read."""
    size = os.path.getsize(path)
    with open(path, "rb") as source:
        data = source.read(min(limit, size))
    cursor = 0

    def take(n):
        nonlocal cursor
        if n < 0 or cursor + n > len(data):
            raise ValueError("GGUF header exceeds bounded read")
        cursor += n
        return data[cursor - n : cursor]

    def number(fmt):
        return struct.unpack("<" + fmt, take(struct.calcsize("<" + fmt)))[0]

    formats = {
        0: "B",
        1: "b",
        2: "H",
        3: "h",
        4: "I",
        5: "i",
        6: "f",
        7: "?",
        10: "Q",
        11: "q",
        12: "d",
    }

    def value(kind):
        if kind in formats:
            return number(formats[kind])
        if kind == 8:
            return take(number("Q")).decode("utf-8")
        if kind == 9:
            subtype, count = number("I"), number("Q")
            if count > 10_000_000:
                raise ValueError("Unbounded GGUF metadata array")
            if subtype in formats:
                take(count * struct.calcsize("<" + formats[subtype]))
                return None
            for _ in range(count):
                value(subtype)
            return None
        raise ValueError("Unknown GGUF metadata type " + str(kind))

    if take(4) != b"GGUF" or number("I") != 3:
        raise ValueError("Expected GGUFv3")
    tensor_count, fields = number("Q"), number("Q")
    alignment = 32
    for _ in range(fields):
        key = take(number("Q")).decode("utf-8")
        result = value(number("I"))
        if key == "general.alignment":
            alignment = result
    if type(alignment) is not int or alignment < 1 or alignment & (alignment - 1):
        raise ValueError("Invalid GGUF alignment")
    rows = []
    for _ in range(tensor_count):
        name = take(number("Q")).decode("utf-8")
        dims = number("I")
        if dims > 8:
            raise ValueError("Invalid tensor dimensions")
        take(8 * dims)
        number("I")
        rows.append((number("Q"), name))
    start = (cursor + alignment - 1) // alignment * alignment
    rows.sort()
    extents = {}
    for index, (offset, name) in enumerate(rows):
        end = rows[index + 1][0] if index + 1 < len(rows) else size - start
        if not 0 <= offset < end <= size - start:
            raise ValueError("Invalid GGUF tensor extent: " + name)
        if name in extents:
            raise ValueError("Duplicate GGUF tensor name: " + name)
        extents[name] = end - offset
    return extents


@lru_cache(maxsize=8)
def _cached_layer_bytes(path, size, mtime_ns):
    layers = {}
    for name, nbytes in gguf_tensor_bytes(path).items():
        match = _TENSOR.fullmatch(name)
        if match:
            layer, kind = int(match.group(1)), match.group(2)
            layers.setdefault(layer, {})[kind] = nbytes
    if not layers:
        raise ValueError("Model has no gate/up expert tensors to place")
    incomplete = sorted(
        layer for layer, kinds in layers.items() if set(kinds) != {"gate", "up"}
    )
    if incomplete:
        raise ValueError(
            "Model has an incomplete gate/up expert pair for layers "
            + str(incomplete[:4])
        )
    return tuple(
        sorted((layer, sum(kinds.values())) for layer, kinds in layers.items())
    )


def layer_bytes(path):
    stat = os.stat(path)
    return dict(_cached_layer_bytes(str(path), stat.st_size, stat.st_mtime_ns))


def choose(
    saved,
    per_layer,
    static_gpu_bytes,
    free_gpu_bytes,
    reserve_bytes,
    maximum_layers,
    free_ram_bytes=None,
    ram_reserve_bytes=0,
):
    """Pure decision: fewest CPU layers >= saved that leaves the GPU reserve free.

    Never fewer than the saved (reviewed) placement. RAM bounds the extension so
    moving weights cannot itself exhaust physical memory: ``free_ram_bytes`` is
    what remains after the saved CPU experts, so the saved placement must leave
    ``ram_reserve_bytes`` untouched as well. The result stays diagnostic;
    :func:`prepare` is what refuses to apply a plan that misses a reserve.
    """
    for name, value in (("saved", saved), ("maximum_layers", maximum_layers)):
        if type(value) is not int or value < 1:
            raise ValueError("Invalid placement bound: " + name)
    if maximum_layers < saved:
        raise ValueError("Maximum CPU layers is below the saved placement")
    missing = [n for n in range(maximum_layers) if n not in per_layer]
    if missing:
        raise ValueError("Expert tensors absent for layers " + str(missing[:4]))
    moved = lambda n: sum(per_layer[i] for i in range(saved, n))
    ram_cap = maximum_layers
    if free_ram_bytes is not None:
        ram_cap = saved
        while (
            ram_cap < maximum_layers
            and moved(ram_cap + 1) <= free_ram_bytes - ram_reserve_bytes
        ):
            ram_cap += 1
    need = lambda n: static_gpu_bytes - moved(n) + reserve_bytes
    chosen = next(
        (n for n in range(saved, ram_cap + 1) if need(n) <= free_gpu_bytes), ram_cap
    )
    fits = need(chosen) <= free_gpu_bytes
    fits_ram = (
        free_ram_bytes is None or moved(chosen) <= free_ram_bytes - ram_reserve_bytes
    )
    reason = (
        "saved CPU experts exceed the available RAM reserve"
        if not fits_ram
        else "saved placement fits"
        if chosen == saved and fits
        else "extended to fit the GPU reserve"
        if fits
        else "RAM bound limits extension; GPU reserve not met"
        if ram_cap < maximum_layers
        else "maximum reviewed extension; GPU reserve not met"
    )
    return {
        "saved_cpu_layers": saved,
        "cpu_layers": chosen,
        "fits_gpu_reserve": fits,
        "fits_ram_reserve": fits_ram,
        "reason": reason,
        "moved_bytes": moved(chosen),
        "projected_gpu_bytes": static_gpu_bytes - moved(chosen),
        "projected_free_gpu_bytes": free_gpu_bytes - (static_gpu_bytes - moved(chosen)),
        "free_gpu_bytes": free_gpu_bytes,
        "reserve_bytes": reserve_bytes,
        "static_gpu_bytes_at_saved": static_gpu_bytes,
        "maximum_layers": maximum_layers,
        "ram_bound_layers": ram_cap,
        "free_ram_bytes": free_ram_bytes,
        "ram_reserve_bytes": ram_reserve_bytes,
    }


def capabilities(plan):
    value = plan.get("placement_capabilities")
    if value is None:
        return None
    if (
        not isinstance(value, dict)
        or value.get("adapter") != ADAPTER_ID
        or type(value.get("maximum_cpu_layers")) is not int
        or type(value.get("static_gpu_bytes_at_saved")) is not int
        or value["static_gpu_bytes_at_saved"] <= 0
    ):
        raise ValueError("Unsupported placement capability declaration")
    return value


def prepare(plan, decision):
    caps = capabilities(plan)
    if caps is None:
        raise ValueError("Plan does not declare placement capabilities")
    if "placement_policy" in plan:
        raise ValueError("Placement is already transformed")
    # Validate the whole decision against the saved recipe before any copy or change:
    # an unmet reserve must leave the input untouched, not merely be reported.
    if decision.get("fits_gpu_reserve") is not True:
        raise ValueError(
            "Placement decision does not leave the required GPU reserve free"
        )
    free_gpu, reserve, moved = (
        decision.get("free_gpu_bytes"),
        decision.get("reserve_bytes"),
        decision.get("moved_bytes"),
    )
    if type(free_gpu) is not int or type(reserve) is not int or type(moved) is not int:
        raise ValueError("Placement decision lacks exact GPU reserve figures")
    if free_gpu - (caps["static_gpu_bytes_at_saved"] - moved) < reserve:
        raise ValueError(
            "Placement decision does not leave the required GPU reserve free"
        )
    free_ram = decision.get("free_ram_bytes")
    if free_ram is not None:
        ram_reserve = decision.get("ram_reserve_bytes")
        if (
            type(free_ram) is not int
            or type(ram_reserve) is not int
            or moved > free_ram - ram_reserve
            or decision.get("fits_ram_reserve", True) is not True
        ):
            raise ValueError(
                "Placement decision does not leave the required RAM reserve free"
            )
    args = plan["argv"]
    if args.count(FLAG) != 1:
        raise ValueError("Placement fit requires exactly one tensor override")
    index = args.index(FLAG) + 1
    saved = prefix_layers(args[index])
    if (
        decision["saved_cpu_layers"] != saved
        or decision["maximum_layers"] != caps["maximum_cpu_layers"]
    ):
        raise ValueError("Placement decision was made for a different saved recipe")
    if not saved <= decision["cpu_layers"] <= caps["maximum_cpu_layers"]:
        raise ValueError("Placement decision outside reviewed bounds")
    result = copy.deepcopy(plan)
    args = result["argv"]
    result["placement_policy"] = dict(
        adapter=ADAPTER_ID,
        version=1,
        original_argv_sha256=_argv_hash(args),
        original_override=args[index],
        effective_cpu_layers=decision["cpu_layers"],
        decision=dict(decision),
        preserves="Same weights, precision, context, KV, MTP, threads and sampling; only additional pre-existing gate/up expert tensors run on CPU.",
        tradeoff="More CPU expert work and mapped RAM per moved layer; avoids GPU oversubscription and driver paging.",
    )
    args[index] = override_for(decision["cpu_layers"])
    return result


def restore(plan):
    result = copy.deepcopy(plan)
    record = result.pop("placement_policy")
    if record.get("adapter") != ADAPTER_ID:
        raise ValueError("Unreviewed placement adapter")
    args = result["argv"]
    if args.count(FLAG) != 1:
        raise ValueError("Effective placement override count differs")
    index = args.index(FLAG) + 1
    if prefix_layers(args[index]) != record["effective_cpu_layers"]:
        raise ValueError("Effective placement differs from its record")
    args[index] = record["original_override"]
    if (
        _argv_hash(args) != record["original_argv_sha256"]
        or prepare(result, record["decision"]) != plan
    ):
        raise ValueError(
            "Placement change differs from the exact reviewed transformation"
        )
    return result


def fit_plan(plan, sample, reserve_bytes, ram_reserve_bytes):
    """Apply the decision for one fresh host sample (keys: gpu_total, gpu_dedicated, available_ram)."""
    caps = capabilities(plan)
    if caps is None:
        return plan
    args = plan["argv"]
    saved = prefix_layers(args[args.index(FLAG) + 1])
    per_layer = layer_bytes(args[args.index("-m") + 1])
    # Pre-load free RAM must also hold the saved placement's own CPU experts.
    saved_cpu = sum(per_layer[i] for i in range(saved))
    decision = choose(
        saved,
        per_layer,
        caps["static_gpu_bytes_at_saved"],
        int(sample["gpu_total"] - sample["gpu_dedicated"]),
        reserve_bytes,
        caps["maximum_cpu_layers"],
        int(sample["available_ram"]) - saved_cpu,
        ram_reserve_bytes,
    )
    decision["saved_cpu_expert_bytes"] = saved_cpu
    return prepare(plan, decision)
