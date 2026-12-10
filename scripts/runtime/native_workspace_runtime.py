"""Explicit side-by-side native workspace adapters; no implicit engine promotion."""

import copy
import hashlib
import json
import os
import stat
from pathlib import Path

from allocation_adapters import argv_hash

MODE_ENV = "STRATA_VK_WORKSPACE_MODE"
ADAPTER = "vulkan-workspace-v1"
OWNED_STAGE_ROOT = Path(r"D:\Codex\strata\model-console")
REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
MANIFEST_LIMIT = 256 * 1024
DEVICE_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def plain_root(root):
    """Reject a symlink, junction or any reparse point on the trusted root and every ancestor.

    This runs BEFORE the root is resolved: resolving first would silently
    follow a redirected anchor and move the trust boundary with it.
    """
    root = Path(root)
    if not root.is_absolute():
        raise ValueError("Native workspace trusted root is not absolute")
    current = Path(root.anchor)
    chain = [current]
    for part in root.parts[1:]:
        current = current / part
        chain.append(current)
    for path in chain:
        try:
            meta = path.lstat()
        except OSError as error:
            raise ValueError(
                "Native workspace trusted root is missing or unreadable"
            ) from error
        if (
            not stat.S_ISDIR(meta.st_mode)
            or getattr(meta, "st_file_attributes", 0) & REPARSE_POINT
        ):
            raise ValueError("Native workspace trusted root is not a plain directory")


def digest(path):
    """Stream one already-contained file through SHA-256 without holding it in memory."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def contained_path(value, root, directory=False):
    """Prove one exact path is plain and stays under a trusted root before use.

    `root` is always resolved from a code-owned constant, never from manifest
    data. lstat refuses a final symlink, junction or other reparse point, and
    the resolved path refuses an intermediate reparse redirection outside the
    root. The caller still reads the returned exact path; this is not an
    atomic promise against a concurrent writer in the owned root.
    """
    if not isinstance(value, str):
        raise ValueError("Native workspace path is not text")
    path = Path(value)
    try:
        meta = path.lstat()
        resolved = path.resolve(strict=True)
    except OSError as error:
        raise ValueError("Native workspace path is missing or unreadable") from error
    regular = stat.S_ISDIR(meta.st_mode) if directory else stat.S_ISREG(meta.st_mode)
    if not regular or getattr(meta, "st_file_attributes", 0) & REPARSE_POINT:
        raise ValueError(
            "Native workspace path is not a plain "
            + ("directory" if directory else "file")
        )
    if not resolved.is_relative_to(root):
        raise ValueError("Native workspace path is outside its trusted root")
    return resolved


def member_name(value):
    """One plain Windows file name: no separator, drive, stream, device or trailing-dot alias."""
    if not isinstance(value, str) or not 0 < len(value) <= 255:
        raise ValueError("Invalid native bundle member name")
    if (
        Path(value).name != value
        or ":" in value
        or value != value.rstrip(" .")
        or value.split(".")[0].upper() in DEVICE_NAMES
        or any(ord(c) < 32 for c in value)
    ):
        raise ValueError("Invalid native bundle member name")
    return value


def verified_bundle(descriptor, original_exe):
    if set(descriptor) != {"adapter", "manifest", "manifest_sha256", "mode"}:
        raise ValueError("Native workspace descriptor fields differ")
    if descriptor["adapter"] != ADAPTER or descriptor["mode"] not in (
        "measure",
        "adaptive",
    ):
        raise ValueError("Unsupported native workspace adapter/mode")
    plain_root(OWNED_STAGE_ROOT)
    trusted = OWNED_STAGE_ROOT.resolve()
    manifest = contained_path(descriptor["manifest"], trusted)
    with manifest.open("rb") as stream:
        raw = stream.read(MANIFEST_LIMIT + 1)
    if (
        len(raw) > MANIFEST_LIMIT
        or hashlib.sha256(raw).hexdigest() != descriptor["manifest_sha256"]
    ):
        raise ValueError("Native workspace build manifest changed")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Native workspace build manifest is not an object")
    if (
        data.get("state") != "built_not_model_qualified"
        or data.get("native_policy_cpu_tests") is not True
    ):
        raise ValueError("Native workspace build lacks its CPU gate")
    owner_root = contained_path(data.get("output_owner_root"), trusted, directory=True)
    runtime = contained_path(data.get("runtime_directory"), owner_root, directory=True)
    files = data.get("files")
    if not isinstance(files, list):
        raise ValueError("Native workspace bundle members differ")
    baseline = Path(original_exe).parent.resolve()
    names = {}
    identities = set()
    changed = set()
    for item in files:
        if not isinstance(item, dict) or set(item) != {"name", "bytes", "sha256"}:
            raise ValueError("Native workspace bundle member fields differ")
        name = member_name(item["name"])
        if name.casefold() in names:
            raise ValueError("Invalid/duplicate native bundle member")
        names[name.casefold()] = name
        if (
            type(item["bytes"]) is not int
            or item["bytes"] < 0
            or not isinstance(item["sha256"], str)
            or len(item["sha256"]) != 64
            or any(c not in "0123456789abcdef" for c in item["sha256"])
        ):
            raise ValueError("Native workspace bundle member pin differs")
        candidate = contained_path(str(runtime / name), runtime)
        identity = os.path.normcase(str(candidate))
        if identity in identities:
            raise ValueError("Duplicate native bundle member alias")
        identities.add(identity)
        if (
            candidate.stat().st_size != item["bytes"]
            or digest(candidate) != item["sha256"]
        ):
            raise ValueError("Native workspace bundle changed: " + name)
        if name == "native-workspace-probe.exe":
            continue
        try:
            original = contained_path(str(baseline / name), baseline)
        except ValueError as error:
            raise ValueError("Unexpected native bundle dependency: " + name) from error
        if digest(original) != item["sha256"]:
            changed.add(name)
    if (
        changed != {"ggml-vulkan.dll"}
        or Path(original_exe).name.casefold() not in names
    ):
        raise ValueError("Workspace adapter may replace only its Vulkan backend")
    on_disk = {}
    for entry in runtime.iterdir():
        if entry.name.casefold() in on_disk:
            raise ValueError("Duplicate native runtime entry alias")
        on_disk[entry.name.casefold()] = entry.name
    if on_disk != names:
        raise ValueError("Unreviewed extra native runtime files")
    return runtime / Path(original_exe).name


def prepare_plan(plan, descriptor, requested_alias):
    if "benchmark_guard" in plan or "native_workspace_adapter" in plan:
        raise ValueError(
            "Native workspace diagnostics cannot replace a benchmark/nested adapter"
        )
    args = plan["argv"]
    if args.count("--alias") != 1 or args.index("--alias") + 1 >= len(args):
        raise ValueError("One explicit original native alias required")
    if MODE_ENV in plan.get("environment_overrides", {}):
        raise ValueError("Native workspace environment already set")
    executable = verified_bundle(descriptor, plan["exe"])
    result = copy.deepcopy(plan)
    index = args.index("--alias") + 1
    marker = dict(
        descriptor=copy.deepcopy(descriptor),
        original_exe=plan["exe"],
        original_alias=args[index],
        original_argv_sha256=argv_hash(args),
        effective_alias=requested_alias,
    )
    result["exe"] = str(executable)
    result["argv"][index] = requested_alias
    result.setdefault("environment_overrides", {})[MODE_ENV] = descriptor["mode"]
    result["native_workspace_adapter"] = marker
    return result


def restore_plan(plan):
    """Validate the exact native-only transformation before original recipe checks."""
    result = copy.deepcopy(plan)
    marker = result.pop("native_workspace_adapter")
    if set(marker) != {
        "descriptor",
        "original_exe",
        "original_alias",
        "original_argv_sha256",
        "effective_alias",
    }:
        raise ValueError("Native workspace transformation metadata differs")
    if "benchmark_guard" in result:
        raise ValueError("Native workspace cannot override benchmark admission")
    expected = verified_bundle(marker["descriptor"], marker["original_exe"])
    if result["exe"] != str(expected):
        raise ValueError("Native workspace executable differs")
    args = result["argv"]
    if (
        args.count("--alias") != 1
        or args[args.index("--alias") + 1] != marker["effective_alias"]
    ):
        raise ValueError("Native workspace effective alias differs")
    args[args.index("--alias") + 1] = marker["original_alias"]
    if argv_hash(args) != marker["original_argv_sha256"]:
        raise ValueError("Native workspace changed protected recipe arguments")
    result["exe"] = marker["original_exe"]
    if result["environment_overrides"].pop(MODE_ENV) != marker["descriptor"]["mode"]:
        raise ValueError("Native workspace mode differs")
    return result
