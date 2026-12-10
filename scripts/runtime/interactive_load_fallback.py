"""Choose one pinned interactive load recipe from fresh Windows host counters."""

import hashlib
import json
from pathlib import Path
import re
import time

from allocation_adapters import prepare_interactive_allocation
from guarded_qwen_backend import runtime_plan
from model_controller import file_hash
from qwen36_allocation_guard import HOST_HEADROOM_FIELDS, fresh_host_headroom
from windows_memory_census import host_memory_sample


CATALOG_KEY = "interactive_load_fallback"
# Only reviewed allocation/loader metadata may differ. Compare all other plan
# fields, including those added by a future runtime, by default.
VARIANT_FIELDS = {
    "argv",
    "exe",
    "native_allocation_adapter",
    "allocation_capabilities",
    "allocation_policy",
    "load_mode_requested",
    "managed_profile_id",
    "purpose",
}


def _read_profile(path, digest):
    with path.open("rb") as stream:
        raw = stream.read(256 * 1024 + 1)
    if len(raw) > 256 * 1024 or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Load recipe profile hash differs: " + path.name)
    return json.loads(raw.decode("utf-8-sig"))


def _effective_plan(config, model, port):
    if (
        config.get("engine") != "llamacpp"
        or not config.get("qwen_guard")
        or config.get("model_name") != model
    ):
        raise ValueError(
            "Load recipe is not a guarded llama.cpp profile for this public model"
        )
    plan = prepare_interactive_allocation(runtime_plan(config, model, port))
    if (
        not plan.get("managed_profile_id")
        or not plan.get("verified_head")
        or {"placement_capabilities", "native_workspace_adapter", "benchmark_guard"}
        & plan.keys()
    ):
        raise ValueError(
            "Load recipe must have fixed, managed placement and a verified head"
        )
    if file_hash(plan["exe"]) != config["exe_sha256"]:
        raise ValueError("Pinned load recipe executable changed")
    return plan


def _load_index(args, mode):
    flags = [arg for arg in args if arg.split("=", 1)[0] in ("--load-mode", "-lm")]
    if flags != ["--load-mode"]:
        raise ValueError("Load recipe must have exactly one explicit load mode")
    index = args.index("--load-mode") + 1
    if args[index : index + 1] != [mode]:
        raise ValueError(
            "Load recipe has the wrong effective load mode: expected " + mode
        )
    return index


def _same_recipe(copied, mapped):
    args = copied["argv"]
    index = _load_index(args, "none")
    _load_index(mapped["argv"], "mmap")
    return args[:index] + ["mmap"] + args[index + 1 :] == mapped["argv"] and {
        k: v for k, v in copied.items() if k not in VARIANT_FIELDS
    } == {k: v for k, v in mapped.items() if k not in VARIANT_FIELDS}


def _capacity(declaration):
    requirements = {}
    for name in ("copied", "mapped"):
        limits = declaration[name]
        if (
            not isinstance(limits, dict)
            or limits.keys() != set(HOST_HEADROOM_FIELDS)
            or any(type(value) is not int or value <= 0 for value in limits.values())
        ):
            raise ValueError(
                "Load recipe needs positive measured RAM and commit cutoffs: " + name
            )
        requirements[name] = tuple(limits[field] for field in HOST_HEADROOM_FIELDS)
    if (
        any(
            low > high
            for low, high in zip(requirements["mapped"], requirements["copied"])
        )
        or requirements["mapped"] == requirements["copied"]
    ):
        raise ValueError("Mapped load cutoffs must fit below the copied load cutoffs")
    return requirements


def select_load_config(entry, model, port):
    """Verify both exact recipes, then take one host sample and choose once."""
    declaration = entry[CATALOG_KEY]
    fields = {
        "version",
        "copied_profile_sha256",
        "mapped_profile",
        "mapped_profile_sha256",
        "copied",
        "mapped",
    }
    if (
        not isinstance(declaration, dict)
        or declaration.keys() != fields
        or type(declaration["version"]) is not int
        or declaration["version"] != 1
    ):
        raise ValueError("Unsupported interactive load fallback capability")
    copied_sha, mapped_sha = (
        declaration[key] for key in ("copied_profile_sha256", "mapped_profile_sha256")
    )
    if (
        any(
            not isinstance(pin, str) or not re.fullmatch("[0-9a-f]{64}", pin)
            for pin in (copied_sha, mapped_sha)
        )
        or copied_sha != entry["profile_sha256"]
        or copied_sha == mapped_sha
    ):
        raise ValueError("Load fallback requires two distinct, exact profile hash pins")
    limits = _capacity(declaration)

    primary = Path(entry["profile"]).resolve(strict=True)
    alternate = declaration["mapped_profile"]
    if not isinstance(alternate, str) or not re.fullmatch(
        r"[a-zA-Z0-9_.-]+\.json", alternate
    ):
        raise ValueError("Mapped load profile must be a sibling JSON filename")
    mapped_path = primary.with_name(alternate).resolve(strict=True)
    if mapped_path.parent != primary.parent or mapped_path == primary:
        raise ValueError(
            "Mapped load profile escapes the primary profile directory or is the primary profile"
        )

    copied = _read_profile(primary, copied_sha)
    mapped = _read_profile(mapped_path, mapped_sha)
    if any(
        copied.get(key) != mapped.get(key)
        for key in ("qwen_guard", "max_context", "exe", "exe_sha256")
    ):
        raise ValueError(
            "Load recipes differ in their guard, context or base executable identity"
        )
    if not _same_recipe(
        _effective_plan(copied, model, port), _effective_plan(mapped, model, port)
    ):
        raise ValueError(
            "Load recipes differ beyond the reviewed load mode and loader metadata"
        )

    headroom = fresh_host_headroom(host_memory_sample(), time.monotonic())
    for name, config in (("copied", copied), ("mapped", mapped)):
        if all(
            available >= required for available, required in zip(headroom, limits[name])
        ):
            return config, dict(zip(HOST_HEADROOM_FIELDS, limits[name]))
    raise ValueError(
        "Available RAM or Windows commit is below both qualified load cutoffs"
    )
