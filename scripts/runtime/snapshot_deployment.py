"""Verify or refresh the tracked deployment snapshot; never loads a model.

The snapshot under ``deploy/`` is the repository's source of truth for the
control layer: the active runtime modules, the controller descriptor, profiles,
catalog and launch configuration. This tool keeps that snapshot honest against a
live install and writes the hash manifest the restore tool verifies.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

REPO = Path(__file__).resolve().parents[2]
DEPLOY = REPO / "deploy"
WINDOWS_LIVE = Path(r"D:\Codex\strata")
WSL_LIVE = Path("/mnt/d/Codex/strata")
RUNTIME_DIR = Path("runtime/cybertiel-native-allocation-d-2026-12-05")
LAUNCH_FILES = ("strata-coder-uncensored-latest.json", "gpu-hold.json")
MANIFEST = DEPLOY / "manifest.json"
ENGINE_MANIFEST = DEPLOY / "engine-source.json"
ENGINE_TREES = {
    "runtime": (REPO / "native/llama.cpp", "Active CyberTiel expert-stream loader tree"),
    "workspace": (REPO / "native/workspace", "Native workspace/telemetry build tree"),
}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tree_digest(root, skip=()):
    lines = []
    total = 0
    paths = [p for p in Path(root).rglob("*") if p.is_file()]
    for path in sorted(paths, key=lambda p: p.relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix()
        if relative in skip:
            continue
        total += path.stat().st_size
        lines.append(digest(path) + "  " + relative)
    return {
        "files": len(lines),
        "bytes": total,
        "tree_sha256": hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest(),
    }


def resolve_live(explicit):
    if explicit:
        return Path(explicit)
    if WINDOWS_LIVE.is_dir():
        return WINDOWS_LIVE
    if WSL_LIVE.is_dir():
        return WSL_LIVE
    raise SystemExit("Live Strata root not found; pass --live explicitly.")


def deploy_files():
    """Every tracked deployment file the manifest pins."""
    files = {}
    runtime = DEPLOY / RUNTIME_DIR
    for path in sorted(runtime.glob("*.py")):
        files[path.relative_to(DEPLOY).as_posix()] = digest(path)
    descriptor = DEPLOY / "runtime/controller-source.json"
    if descriptor.is_file():
        files[descriptor.relative_to(DEPLOY).as_posix()] = digest(descriptor)
    for path in sorted((DEPLOY / "profiles").rglob("*")):
        if path.is_file():
            files[path.relative_to(DEPLOY).as_posix()] = digest(path)
    # Catalog entries may reference profiles outside profiles/, e.g. model-setup.
    for path in sorted((DEPLOY / "model-setup").rglob("*.json")):
        files[path.relative_to(DEPLOY).as_posix()] = digest(path)
    for name in ("models.json",):
        path = DEPLOY / name
        if path.is_file():
            files[name] = digest(path)
    for name in LAUNCH_FILES:
        path = DEPLOY / "launch" / name
        if path.is_file():
            files["launch/" + name] = digest(path)
    return files


def write_manifest():
    document = {
        "schema": 1,
        "source_root": r"D:\Codex\strata",
        "runtime_directory": RUNTIME_DIR.as_posix(),
        "files": deploy_files(),
    }
    MANIFEST.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8", newline="\n")
    trees = {}
    for name, (path, description) in ENGINE_TREES.items():
        if not path.is_dir():
            continue
        tree = tree_digest(path)
        tree.update({
            "path": path.relative_to(REPO).as_posix(),
            "description": description,
            "base_commit": "abb76ab380c7f3f731e365a859fb4cc64e939bb8",
            "note": "Vendored patched build tree. Excludes weights, binaries, builds and caches.",
        })
        trees[name] = tree
    if trees:
        document = {"schema": 2, "patches": "scripts/runtime/patches/*.hpp", "trees": trees}
        ENGINE_MANIFEST.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8", newline="\n")
    return document


def source_relative(value):
    """Relative path for a D:\\Codex\\strata path recorded in the catalog."""
    source = r"D:\Codex\strata"
    text = str(value)
    if not text.lower().startswith(source.lower()):
        return None
    return Path(text[len(source):].lstrip("\\/").replace("\\", "/"))


def copy_catalog_profiles(live):
    """Snapshot catalog-referenced profiles that sit outside profiles/."""
    catalog = json.loads((live / "models.json").read_text("utf-8-sig"))
    copied = []
    for entry in catalog.get("models", {}).values():
        relative = source_relative(entry.get("profile", ""))
        if relative is None or relative.parts[:1] == ("profiles",):
            continue
        source = live / relative
        if not source.is_file():
            continue
        destination = DEPLOY / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        copied.append(relative.as_posix())
    return copied


def snapshot(live):
    """Copy the control layer from a live install into deploy/."""
    previous=json.loads(MANIFEST.read_text())["files"] if MANIFEST.is_file() else {}
    for relative,want in previous.items():
        path=DEPLOY/relative
        if not path.is_file() or digest(path)!=want:
            raise SystemExit("Preserve edited/missing snapshot input before refresh: "+str(path))
    runtime = live / "runtime" / RUNTIME_DIR.name
    if not runtime.is_dir():
        raise SystemExit("Live runtime directory missing: " + str(runtime))
    profiles = []
    if (live / "profiles").is_dir():
        for source in sorted((live / "profiles").rglob("*")):
            if not source.is_file():
                continue
            relative = Path("profiles") / source.relative_to(live / "profiles")
            destination = DEPLOY / relative
            if destination.exists() and relative.as_posix() not in previous and digest(destination) != digest(source):
                raise SystemExit("Preserve unregistered snapshot source: " + str(destination))
            profiles.append((source, destination))
    target = DEPLOY / RUNTIME_DIR
    target.mkdir(parents=True, exist_ok=True)
    for path in sorted(runtime.glob("*.py")):
        shutil.copy2(path, target / path.name)
    descriptor = live / "runtime/controller-source.json"
    if descriptor.is_file():
        (DEPLOY / "runtime").mkdir(parents=True, exist_ok=True)
        shutil.copy2(descriptor, DEPLOY / "runtime/controller-source.json")
    for source, destination in profiles:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.is_file() or digest(destination) != digest(source):
            shutil.copy2(source, destination)
    shutil.copy2(live / "models.json", DEPLOY / "models.json")
    copy_catalog_profiles(live)
    launch = DEPLOY / "launch"
    launch.mkdir(exist_ok=True)
    for name in LAUNCH_FILES:
        source = live / name
        if source.is_file():
            shutil.copy2(source, launch / name)


def check(live):
    expected = deploy_files()
    problems = []
    for relative, want in expected.items():
        if relative.startswith("runtime/"):
            name = Path(relative).name
            have_path = live / "runtime" / RUNTIME_DIR.name / name
            if relative.endswith("controller-source.json"):
                have_path = live / "runtime/controller-source.json"
        elif relative.startswith("launch/"):
            have_path = live / Path(relative).name
        elif relative.startswith(("profiles/", "model-setup/")):
            have_path = live / relative
        else:
            have_path = live / relative
        if not have_path.is_file():
            problems.append({"file": relative, "problem": "missing in live install"})
        elif digest(have_path) != want:
            problems.append({"file": relative, "problem": "content differs from snapshot",
                             "snapshot": want, "live": digest(have_path)})
    live_runtime = {p.name for p in (live / "runtime" / RUNTIME_DIR.name).glob("*.py")}
    snap_runtime = {Path(r).name for r in expected if r.startswith("runtime/") and r.endswith(".py")}
    for name in sorted(live_runtime - snap_runtime):
        problems.append({"file": "runtime/" + name, "problem": "live module not in snapshot"})
    return expected, problems


def check_manifest(expected):
    """Compare the recorded deployment to the repository without rewriting it."""
    manifest_path = MANIFEST.relative_to(DEPLOY).as_posix()
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [
            {
                "file": manifest_path,
                "problem": "missing or unreadable deployment manifest",
            }
        ]
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema") != 1
        or manifest.get("source_root") != str(WINDOWS_LIVE)
        or manifest.get("runtime_directory") != RUNTIME_DIR.as_posix()
        or not isinstance(manifest.get("files"), dict)
    ):
        return [
            {"file": manifest_path, "problem": "deployment manifest format differs"}
        ]
    recorded = manifest["files"]
    missing = object()
    return [
        {
            "file": path,
            "problem": "repository snapshot differs from deployment manifest",
        }
        for path in sorted(expected.keys() | recorded.keys())
        if expected.get(path, missing) != recorded.get(path, missing)
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", help="Live Strata root; defaults to D:\\Codex\\strata")
    parser.add_argument("--write", action="store_true", help="Refresh deploy/ from the live install")
    parser.add_argument("--json", action="store_true", help="Emit a JSON report")
    args = parser.parse_args()

    live = resolve_live(args.live)
    if args.write:
        snapshot(live)
    expected, problems = check(live)
    if args.write:
        write_manifest()
    else:
        problems.extend(check_manifest(expected))
    report = {
        "live": str(live),
        "deploy_files": len(expected),
        "engine": json.loads(ENGINE_MANIFEST.read_text()) if ENGINE_MANIFEST.is_file() else None,
        "manifest": str(MANIFEST),
        "problems": problems,
        "status": "match" if not problems else "drift",
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(json.dumps({k: v for k, v in report.items() if k != "problems"}, indent=1))
        if problems:
            print(json.dumps(problems[:20], indent=1))
    raise SystemExit(0 if not problems else 1)


if __name__ == "__main__":
    main()
