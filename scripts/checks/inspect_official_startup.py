"""Read-only official Qwen4 startup inspection. Does not launch, import or install.

This tool exists for a separately authorized, non-executing installed pass: it
hashes the exact startup inputs the app's official path discovers and reports
the effective working directory and allow-listed configuration fields. It never
starts the engine, never imports installed Python code, never reads logs or
request text, and never echoes free-form arguments, environment or credentials.

Usage (run only with explicit owner authorization for the target machine):

    python -B scripts/checks/inspect_official_startup.py --root <owned-root>
        [--models-root <dir>] [--hash-models]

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
        try:
            max_ctx = int(args[ctx_index + 1])
        except ValueError as error:
            raise Refused("configuration --max-ctx is not an integer") from error
    known = {"exe", "port", "model_name", "args"}
    return {
        "model_name": model_name,
        "model": model,
        "max_ctx": max_ctx,
        "other_key_names": sorted(str(key) for key in data if key not in known),
    }


def inspect(root: Path, models_root: Path | None, hash_models: bool) -> dict:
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

    model = Path(settings["model"])
    model_items = {}
    if hash_models:
        if models_root is None or not models_root.is_absolute():
            raise Refused("--hash-models requires an absolute --models-root")
        if not contained(model, models_root):
            raise Refused("model is outside the declared models root")
        if not plain_file(model):
            raise Refused("model is not a plain regular file")
        model_items[str(model)] = {
            "size": model.stat().st_size,
            "sha256": sha256(model),
        }
    else:
        model_items[str(model)] = {"size": None, "sha256": None, "hashed": False}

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
            "other_key_names": settings["other_key_names"],
        },
        "items": items,
        "models": model_items,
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
        "--hash-models", action="store_true", help="hash the model asset (slow)"
    )
    arguments = parser.parse_args(argv)
    try:
        report = inspect(
            Path(arguments.root),
            Path(arguments.models_root) if arguments.models_root else None,
            arguments.hash_models,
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
