"""Read-only official Qwen4 startup inspection. Does not launch, import or install.

This tool exists for a separately authorized, non-executing installed pass: it
hashes the exact startup inputs the app's official path discovers and reports
the effective working directory and allow-listed configuration fields. It never
starts the engine, never imports installed Python code, never reads logs or
request text, and never echoes free-form arguments, environment or credentials.

Usage (run only with explicit owner authorization for the target machine):

    python -B scripts/checks/inspect_official_startup.py --root <owned-root>
        [--models-root <dir>] [--hash-models] [--component-root <dir>]

Model and tokenizer contents are hashed only when --hash-models is passed with
an absolute --models-root. --component-root fingerprints the installed engine
component directory (top-level files and rocm\\bin DLLs; other directories are
counted only).

Exit codes: 0 inspected, 1 a required input is unresolved, 2 refused
(unsafe or invalid input). Output is one JSON object on stdout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

METACHARACTERS = set("&|<>^%()!")
DRIVE = re.compile(r"^[A-Za-z]:\\")
UNC = re.compile(r"^\\\\[^\\]+\\[^\\]+\\")
CONFIG_EXE = "component:strata-q4-lite/strata-q4-lite"
PORT = 8083


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def plain_prefixes(path: Path) -> list[Path] | None:
    """Every prefix from the drive/share anchor down, or None if not plain."""
    text = str(path)
    match = DRIVE.match(text)
    anchor = text[:3] if match else None
    if anchor is None:
        match = UNC.match(text)
        anchor = match.group(0) if match else None
    if anchor is None:
        return None
    rest = text[len(anchor) :].replace("/", "\\").strip("\\")
    prefixes = [Path(anchor)]
    current = Path(anchor)
    for part in [p for p in rest.split("\\") if p]:
        if part in (".", ".."):
            return None
        current = current / part
        prefixes.append(current)
    return prefixes


def plain_ancestry(path: Path) -> bool:
    prefixes = plain_prefixes(path)
    if prefixes is None:
        return False
    for prefix in prefixes:
        try:
            info = os.lstat(prefix)
        except OSError:
            return False
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            return False
        if getattr(info, "st_file_attributes", 0) & 0x400:  # reparse point
            return False
    return True


def contained(path: Path, root: Path) -> bool:
    try:
        return path.resolve().is_relative_to(root.resolve())
    except (OSError, ValueError):
        return False


def plain_file(path: Path) -> bool:
    prefixes = plain_prefixes(path)
    if prefixes is None:
        return False
    for prefix in prefixes[:-1]:
        try:
            info = os.lstat(prefix)
        except OSError:
            return False
        if (
            not stat.S_ISDIR(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & 0x400
        ):
            return False
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return (
        stat.S_ISREG(info.st_mode)
        and not stat.S_ISLNK(info.st_mode)
        and not (getattr(info, "st_file_attributes", 0) & 0x400)
    )


def tokenize(line: str) -> list[str] | None:
    tokens: list[str] = []
    current: list[str] = []
    quoted = False
    for character in line:
        if character == '"':
            quoted = not quoted
            continue
        if character.isspace() and not quoted:
            if current:
                tokens.append("".join(current))
                current = []
            continue
        current.append(character)
    if quoted:
        return None
    if current:
        tokens.append("".join(current))
    return tokens


class Refused(ValueError):
    pass


def parse_launcher(path: Path, root: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="strict")
    launch = None
    redirects: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        tokens = tokenize(line)
        if tokens is None:
            raise Refused("launcher line has an unbalanced quote")
        if not tokens:
            continue
        if any(METACHARACTERS & set(token) for token in tokens):
            raise Refused("launcher contains batch metacharacters")
        lower = line.lower()
        if (
            lower == "rem"
            or lower.startswith("rem ")
            or lower.startswith("::")
            or lower == "@rem"
            or lower.startswith("@rem ")
        ):
            continue
        first = tokens[0].lower()
        if (
            (first == "@echo" and len(tokens) == 2 and tokens[1].lower() == "off")
            or first == "title"
            or (first == "cd" and len(tokens) == 3 and tokens[1].lower() == "/d")
            or (
                first == "if"
                and len(tokens) == 4
                and tokens[1].lower() == "errorlevel"
                and tokens[2] == "1"
                and tokens[3].lower() == "pause"
            )
        ):
            if first == "cd":
                redirects.append(tokens[2])
            continue
        if launch is not None:
            raise Refused("more than one server launch command")
        launch = tokens
    if launch is None:
        raise Refused("no supported server launch command")

    # Reconstruct the launch exactly as the app's parser does: absolute python
    # and serve script, exactly one --config, --engine strata, --port 8083.
    if len(launch) < 3:
        raise Refused("launch line is incomplete")
    python_raw, serve_raw = launch[0], launch[1]
    options: dict[str, str] = {}
    index = 2
    while index < len(launch):
        option = launch[index].lower()
        if option not in ("--engine", "--config", "--port"):
            raise Refused("unsupported launch option")
        if index + 1 >= len(launch):
            raise Refused(f"launch option {option} has no value")
        if option in options:
            raise Refused(f"repeated launch option {option}")
        options[option] = launch[index + 1]
        index += 2
    if set(options) != {"--engine", "--config", "--port"}:
        raise Refused("launch options must be exactly --engine, --config and --port")
    if options["--engine"] != "strata":
        raise Refused("launch engine is not strata")
    if not re.fullmatch(r"[0-9]+", options["--port"]):
        raise Refused("launch port is not a plain integer")
    port = int(options["--port"])
    if port != PORT:
        raise Refused("launch port is not 8083")
    python = Path(python_raw)
    serve = Path(serve_raw)
    config = Path(options["--config"])
    if python.name.lower() != "python.exe":
        raise Refused("launch interpreter is not python.exe")
    if serve.name.lower() != "server.py" or serve.parent.name.lower() != "serve":
        raise Refused("launch entrypoint is not serve\\server.py")
    for label, value in (("python", python), ("serve", serve), ("config", config)):
        if not value.is_absolute():
            raise Refused(f"{label} path is not absolute")
    for label, value in (("python", python), ("serve", serve)):
        if not contained(value, root):
            raise Refused(f"{label} path is outside the owned root")
    return {
        "python": python,
        "serve": serve,
        "config": config,
        "redirects": redirects,
    }


def parse_config(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise Refused("configuration is not an object")
    if data.get("exe") != CONFIG_EXE:
        raise Refused("configuration exe is not the reviewed component")
    if data.get("port") != PORT:
        raise Refused("configuration port is not 8083")
    model_name = data.get("model_name")
    if not isinstance(model_name, str) or not model_name:
        raise Refused("configuration model_name is empty")
    args = data.get("args")
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise Refused("configuration args are not a string list")
    if "--model" not in args:
        raise Refused("configuration args lack --model")
    index = args.index("--model")
    if index + 1 >= len(args) or not args[index + 1]:
        raise Refused("configuration --model has no value")
    model = args[index + 1]
    max_ctx = None
    if "--max-ctx" in args:
        ctx_index = args.index("--max-ctx")
        if ctx_index + 1 >= len(args):
            raise Refused("configuration --max-ctx has no value")
        if not re.fullmatch(r"[0-9]+", args[ctx_index + 1]):
            raise Refused("configuration --max-ctx is not a plain integer")
        max_ctx = int(args[ctx_index + 1])
    assets = {}
    for option in ("--model", "--ple-gguf", "--vision"):
        if option in args:
            position = args.index(option)
            if position + 1 < len(args) and args[position + 1]:
                assets[option] = args[position + 1]
    reviewed = {
        "cwd": str,
        "log": str,
        "tokenizer": str,
        "lib_dirs": list,
        "drafting": str,
        "effort": str,
        "thinking": str,
        "backend": str,
        "arch": str,
        "qwen4_mtp": str,
        "qwen4_mtp_mode": str,
        "open_browser": bool,
        "shape_title": str,
        "state_epoch": int,
    }
    fields = {}
    for key, kind in reviewed.items():
        if key not in data:
            continue
        value = data[key]
        if kind is int:
            if isinstance(value, bool) or not isinstance(value, int):
                raise Refused(f"configuration {key} is not an integer")
        elif kind is bool:
            if not isinstance(value, bool):
                raise Refused(f"configuration {key} is not a boolean")
        elif kind is str:
            if not isinstance(value, str):
                raise Refused(f"configuration {key} is not a string")
        else:
            if not isinstance(value, list) or not all(
                isinstance(item, str) for item in value
            ):
                raise Refused(f"configuration {key} is not a string list")
        fields[key] = value
    known = {"exe", "port", "model_name", "args"} | set(reviewed)
    return {
        "model_name": model_name,
        "model": model,
        "max_ctx": max_ctx,
        "assets": assets,
        "fields": fields,
        "other_key_names": sorted(str(key) for key in data if key not in known),
    }


def component_report(component_root: Path | None) -> dict | None:
    if component_root is None:
        return None
    if not component_root.is_absolute() or not component_root.is_dir():
        raise Refused("component root must be an absolute existing directory")
    if not plain_ancestry(component_root):
        raise Refused("component root or an ancestor is not plain")

    def walk(path: Path, budget: list[int]) -> tuple[int, int]:
        count = 0
        size = 0
        for entry in sorted(path.iterdir(), key=lambda item: item.name):
            budget[0] -= 1
            if budget[0] < 0:
                raise Refused("component directory is too large to count")
            try:
                info = os.lstat(entry)
            except OSError as error:
                raise Refused(
                    "component directory entry cannot be inspected"
                ) from error
            if (
                stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & 0x400
            ):
                raise Refused("component directory contains a link or reparse point")
            if stat.S_ISDIR(info.st_mode):
                nested_count, nested_size = walk(entry, budget)
                count += nested_count
                size += nested_size
            elif stat.S_ISREG(info.st_mode):
                count += 1
                size += info.st_size
        return count, size

    hashed = []
    aggregate = {}
    for item in sorted(component_root.iterdir(), key=lambda entry: entry.name):
        info = os.lstat(item)
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise Refused("component root contains a link or reparse point")
        if stat.S_ISREG(info.st_mode):
            if not plain_file(item) or info.st_size > 512 * 2**20:
                raise Refused("component top-level file is not a bounded plain file")
            hashed.append(
                {"path": item.name, "size": info.st_size, "sha256": sha256(item)}
            )
        elif stat.S_ISDIR(info.st_mode):
            count, size = walk(item, [8192])
            aggregate[item.name] = {"files": count, "total_size": size}
    rocm_bin = component_root / "rocm" / "bin"
    if rocm_bin.is_dir() and plain_ancestry(rocm_bin):
        for item in sorted(rocm_bin.iterdir()):
            if item.is_file() and item.suffix.lower() == ".dll":
                if not plain_file(item) or item.stat().st_size > 512 * 2**20:
                    raise Refused("component DLL is not a bounded plain file")
                hashed.append(
                    {
                        "path": item.relative_to(component_root).as_posix(),
                        "size": item.stat().st_size,
                        "sha256": sha256(item),
                    }
                )
    return {
        "root": str(component_root.resolve()),
        "hashed": hashed,
        "directory_aggregates": aggregate,
        "limits": "directories other than rocm\\bin are counted, not hashed; no dependency graph or loaded-set claim",
    }


def inspect(
    root: Path,
    models_root: Path | None,
    hash_models: bool,
    component_root: Path | None = None,
) -> dict:
    if not root.is_absolute() or not root.is_dir():
        raise Refused("root must be an absolute existing directory")
    if not plain_ancestry(root):
        raise Refused("root or an ancestor is not a plain directory")
    candidates = sorted(
        entry
        for entry in root.iterdir()
        if entry.is_dir() and entry.name.startswith("candidate-")
    )
    bat = None
    for candidate in reversed(candidates):
        control = candidate / "control"
        if not control.is_dir():
            continue
        matches = sorted(
            file
            for file in control.iterdir()
            if file.name.startswith("run-qwen4") and file.name.endswith(".bat")
        )
        if matches:
            bat = matches[-1]
            break
    if bat is None:
        raise Refused("no run-qwen4*.bat launcher found")
    if not plain_file(bat):
        raise Refused("launcher is not a plain regular file")
    parsed = parse_launcher(bat, root)
    config = parsed["config"]
    if not plain_file(config):
        raise Refused("bound configuration is missing or not a plain file")
    if not contained(config, root):
        raise Refused("bound configuration is outside the owned root")
    settings = parse_config(config)
    initial = bat.parent
    if not plain_ancestry(initial) or not contained(initial, root):
        raise Refused("initial working directory is not a plain owned directory")
    effective = initial
    redirect_report = []
    for target in parsed["redirects"]:
        value = Path(target)
        if not value.is_absolute():
            raise Refused("cd /d target is not absolute")
        if not plain_ancestry(value):
            raise Refused("cd /d target is not a plain directory")
        if not contained(value, root):
            raise Refused("cd /d target is outside the owned root")
        redirect_report.append(
            {
                "path": str(value),
                "contained_in_root": True,
                "plain": True,
            }
        )
        effective = value
    if not plain_ancestry(effective) or not contained(effective, root):
        raise Refused("effective working directory is not a plain owned directory")

    items = {}

    def record(label: str, path: Path, must_contained: bool = True) -> None:
        if must_contained and not contained(path, root):
            raise Refused(f"{label} is outside the owned root")
        if not plain_file(path):
            raise Refused(f"{label} is not a plain regular file")
        items[label] = {
            "path": str(path.resolve()),
            "size": path.stat().st_size,
            "sha256": sha256(path),
        }

    record("launcher", bat)
    record("configuration", config)
    record("python", parsed["python"])
    record("serve", parsed["serve"])

    if settings["fields"].get("cwd"):
        declared_cwd = Path(settings["fields"]["cwd"])
        if not declared_cwd.is_absolute() or not plain_ancestry(declared_cwd):
            raise Refused("configuration cwd is not an absolute plain directory")
        if declared_cwd.resolve() != effective.resolve():
            raise Refused(
                "configuration cwd differs from the effective working directory"
            )
    asset_items = {}
    for option, raw in settings["assets"].items():
        asset = Path(raw)
        if not asset.is_absolute():
            raise Refused(f"{option} asset path is not absolute")
        if hash_models:
            if models_root is None or not models_root.is_absolute():
                raise Refused("--hash-models requires an absolute --models-root")
            if not contained(asset, models_root):
                raise Refused(f"{option} asset is outside the declared models root")
            if not plain_file(asset):
                raise Refused(f"{option} asset is not a plain regular file")
            asset_items[str(asset)] = {
                "option": option,
                "size": asset.stat().st_size,
                "sha256": sha256(asset),
            }
        else:
            asset_items[str(asset)] = {
                "option": option,
                "size": None,
                "sha256": None,
                "hashed": False,
            }
    extra_assets = {}
    for label in ("qwen4_mtp", "tokenizer"):
        raw = settings["fields"].get(label)
        if not raw or not Path(raw).is_absolute():
            continue
        candidate = Path(raw)
        if label == "tokenizer" and candidate.is_dir():
            if not plain_ancestry(candidate):
                raise Refused("tokenizer directory is not plain")
            in_owned = contained(candidate, root) or (
                models_root is not None and contained(candidate, models_root)
            )
            if not in_owned:
                raise Refused(
                    "tokenizer directory is outside the owned and models roots"
                )
            files = sorted(item for item in candidate.rglob("*") if item.is_file())
            if len(files) > 64:
                raise Refused("tokenizer directory has too many files to fingerprint")
            if hash_models:
                rows = []
                for item in files:
                    if not plain_file(item) or item.stat().st_size > 64 * 2**20:
                        raise Refused("tokenizer file is not a bounded plain file")
                    rows.append(
                        {
                            "name": item.relative_to(candidate).as_posix(),
                            "size": item.stat().st_size,
                            "sha256": sha256(item),
                        }
                    )
                extra_assets[label] = {
                    "path": str(candidate),
                    "kind": "directory",
                    "hashed": True,
                    "files": rows,
                    "count": len(rows),
                    "total_size": sum(row["size"] for row in rows),
                }
            else:
                rows = [
                    {
                        "name": item.relative_to(candidate).as_posix(),
                        "size": item.stat().st_size,
                        "sha256": None,
                    }
                    for item in files
                ]
                extra_assets[label] = {
                    "path": str(candidate),
                    "kind": "directory",
                    "hashed": False,
                    "files": rows,
                    "count": len(rows),
                    "total_size": sum(row["size"] for row in rows),
                }
            continue
        if (
            hash_models
            and models_root is not None
            and contained(candidate, models_root)
            and plain_file(candidate)
        ):
            extra_assets[label] = {
                "path": str(candidate),
                "size": candidate.stat().st_size,
                "sha256": sha256(candidate),
            }
        else:
            extra_assets[label] = {
                "path": str(candidate),
                "size": candidate.stat().st_size if candidate.exists() else None,
                "sha256": None,
            }
    log_meta = None
    if settings["fields"].get("log"):
        log_path = Path(settings["fields"]["log"])
        log_meta = {
            "path": str(log_path),
            "exists": log_path.exists(),
            "size": log_path.stat().st_size if log_path.exists() else None,
            "content_read": False,
        }

    return {
        "status": "inspected",
        "root": str(root.resolve()),
        "launcher": str(bat.resolve()),
        "candidate": bat.parent.parent.name,
        "initial_working_directory": str(initial.resolve()),
        "effective_working_directory": str(effective.resolve()),
        "redirects": redirect_report,
        "configuration": {
            "model_name": settings["model_name"],
            "max_ctx": settings["max_ctx"],
            "fields": settings["fields"],
            "other_key_names": settings["other_key_names"],
        },
        "items": items,
        "assets": asset_items,
        "extra_assets": extra_assets,
        "log_metadata": log_meta,
        "engine_component": component_report(component_root),
        "limits": [
            "read-only metadata and hashes; nothing launched, imported or executed",
            "static expected paths only; loaded DLLs, model members and PLE data are not observed",
            "process identity and listener ownership are not observed",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root", required=True, help="owned root containing candidate-* folders"
    )
    parser.add_argument(
        "--models-root", default=None, help="declared models root for --hash-models"
    )
    parser.add_argument(
        "--hash-models", action="store_true", help="hash the model assets (slow)"
    )
    parser.add_argument(
        "--component-root",
        default=None,
        help="optional installed engine component directory to fingerprint",
    )
    arguments = parser.parse_args(argv)
    try:
        report = inspect(
            Path(arguments.root),
            Path(arguments.models_root) if arguments.models_root else None,
            arguments.hash_models,
            Path(arguments.component_root) if arguments.component_root else None,
        )
    except Refused as error:
        print(json.dumps({"status": "refused", "reason": str(error)}, indent=1))
        return 2
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(
            json.dumps(
                {"status": "unresolved", "reason": f"{type(error).__name__}: {error}"},
                indent=1,
            )
        )
        return 1
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
