"""Recreate a Strata root from tracked sources; never loads or downloads a model.

Two layers are recoverable from this repository:

1. Control layer (always): runtime modules, controller descriptor, profiles,
   catalog, launch configuration and launcher scripts.
2. Engine source (``--engine-source``): the vendored patched llama.cpp tree, plus
   a recorded cmake build plan. ``--build-engine`` runs that build on Windows.

Model weights, the installed control app, the DPAPI key and raw run evidence are
external prerequisites and are reported, never invented.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

REPO = Path(__file__).resolve().parents[2]
DEPLOY = REPO / "deploy"
MANIFEST = DEPLOY / "manifest.json"
ENGINE_MANIFEST = DEPLOY / "engine-source.json"
ENGINE_SOURCE = REPO / "native/llama.cpp"
LAUNCHER_SCRIPTS = ("start_runtime.py", "strata-latest.ps1", "restore-profile.ps1")
CMAKE_CANDIDATES = (
    Path(r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools"
         r"\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"),
    Path(r"C:\Program Files\Microsoft Visual Studio\2022\Community"
         r"\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"),
)
WINDOWS_PATH = re.compile(r"^[A-Za-z]:[\\/]")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def is_windows_path(value):
    return bool(WINDOWS_PATH.match(str(value)))


def separator(value):
    return "\\" if is_windows_path(value) else "/"


def rewrite_text(text, source_root, target_root):
    """Replace the old install root in both raw and JSON-escaped forms."""
    source = str(source_root).rstrip("\\/")
    target = str(target_root).rstrip("\\/")
    for old, new in (
        (source.replace("\\", "\\\\"), target.replace("\\", "\\\\")),
        (source.replace("\\", "/"), target.replace("\\", "/")),
        (source, target),
    ):
        text = text.replace(old, new)
    if not is_windows_path(target):
        # A POSIX rehearsal target must not keep Windows separators after the root.
        text = text.replace(target + "\\\\", target + "/").replace(target + "\\", target + "/")
    return text


def rebase(value, source_root, target_root):
    """Rewrite an absolute path prefix and normalise the separator for the target."""
    if isinstance(value, str):
        source = str(source_root).rstrip("\\/")
        if value.lower().startswith(source.lower()):
            rest = value[len(source):]
            sep = separator(target_root)
            rest = rest.replace("\\", sep).replace("/", sep)
            return str(target_root).rstrip("\\/") + rest
        return value
    if isinstance(value, dict):
        return {key: rebase(item, source_root, target_root) for key, item in value.items()}
    if isinstance(value, list):
        return [rebase(item, source_root, target_root) for item in value]
    return value


def rewrite_json(path, destination, source_root, target_root):
    document = json.loads(Path(path).read_text("utf-8-sig"))
    rebased = rebase(document, source_root, target_root)
    Path(destination).parent.mkdir(parents=True, exist_ok=True)
    Path(destination).write_text(json.dumps(rebased, indent=2, ensure_ascii=False) + "\n",
                                 encoding="utf-8", newline="\n")
    return rebased


def json_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from json_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from json_strings(item)


def load_manifest():
    if not MANIFEST.is_file():
        raise SystemExit("Missing deploy/manifest.json; run snapshot_deployment.py --write")
    return json.loads(MANIFEST.read_text())


def verify_repository(manifest):
    problems = []
    for relative, want in manifest["files"].items():
        path = DEPLOY / relative
        if not path.is_file():
            problems.append({"file": relative, "problem": "missing from repository snapshot"})
        elif digest(path) != want:
            problems.append({"file": relative, "problem": "repository snapshot hash differs from manifest"})
    if problems:
        raise SystemExit(json.dumps({"status": "repository drift", "problems": problems[:20]}, indent=2))


def prepare_target(target, allow_existing):
    if target.exists() and any(target.iterdir()) and not allow_existing:
        raise SystemExit(
            "Target is not empty: " + str(target) +
            "\nUse --allow-existing to merge, or choose a clean directory.")
    target.mkdir(parents=True, exist_ok=True)
    for relative in ("runtime", "profiles", "state", "benchmarks", "model-setup",
                     "model-console/expert-stream-pageable-build", "scripts"):
        (target / relative).mkdir(parents=True, exist_ok=True)
    state = target / "state"
    for name in ("tmp", "appdata", "localappdata", "cache", "config", "data", "state"):
        (state / name).mkdir(exist_ok=True)


def copy_control_layer(manifest, target, source_root):
    runtime_tag = Path(manifest["runtime_directory"]).name
    runtime_dir = target / "runtime" / runtime_tag
    runtime_dir.mkdir(parents=True, exist_ok=True)
    restored = 0
    rewritten = []
    for relative in manifest["files"]:
        if relative.startswith("runtime/") and relative.endswith(".py"):
            source = DEPLOY / relative
            shutil.copy2(source, runtime_dir / source.name)
            restored += 1
        elif relative.startswith(("profiles/", "model-setup/")):
            rewrite_json(DEPLOY / relative, target / relative, source_root, target)
            rewritten.append(relative)
            restored += 1
        elif relative == "models.json":
            rewrite_json(DEPLOY / relative, target / relative, source_root, target)
            rewritten.append(relative)
            restored += 1
        elif relative.startswith("launch/"):
            # Live launch configuration sits at the root and is also catalog-referenced.
            name = Path(relative).name
            for destination in (target / name, target / "launch" / name):
                rewrite_json(DEPLOY / relative, destination, source_root, target)
            rewritten.append(relative)
            restored += 1

    descriptor = json.loads((DEPLOY / "runtime/controller-source.json").read_text())
    descriptor["directory"] = str(runtime_dir)
    (target / "runtime/controller-source.json").write_text(json.dumps(descriptor, indent=2) + "\n")
    return runtime_dir, restored, rewritten


def copy_launchers(target, source_root):
    copied = []
    for name in LAUNCHER_SCRIPTS:
        source = REPO / "scripts/runtime" / name
        if not source.is_file():
            continue
        text = source.read_text("utf-8-sig")
        new = rewrite_text(text, source_root, target)
        (target / "scripts" / name).write_text(new, encoding="utf-8", newline="\n")
        copied.append(name)
    return copied


def verify_control_layer(target, runtime_dir):
    results = {"modules": 0, "profiles": 0, "descriptor_owner": None, "catalog_profiles": []}
    descriptor = json.loads((target / "runtime/controller-source.json").read_text())
    results["descriptor_owner"] = descriptor.get("owner")
    for name, want in descriptor["files"].items():
        path = runtime_dir / name
        if not path.is_file():
            raise SystemExit("Restored runtime module missing: " + name)
        if digest(path) != want:
            raise SystemExit("Restored runtime module hash differs: " + name)
        results["modules"] += 1
    for path in sorted((target / "profiles").rglob("*.json")):
        json.loads(path.read_text("utf-8-sig"))
        results["profiles"] += 1
    catalog = json.loads((target / "models.json").read_text("utf-8-sig"))
    for model, entry in catalog.get("models", {}).items():
        profile = Path(entry.get("profile", ""))
        if profile and not profile.is_file():
            raise SystemExit("Catalog model " + model + " points at a missing profile: " + str(profile))
        results["catalog_profiles"].append(model)
    return results


def tree_digest(root):
    paths = [p for p in Path(root).rglob("*") if p.is_file()]
    lines = [digest(p) + "  " + p.relative_to(root).as_posix()
             for p in sorted(paths, key=lambda p: p.relative_to(root).as_posix())]
    return len(lines), hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()


def stage_engine(manifest, target):
    """Stage both tracked trees at the paths the live builds used."""
    document = json.loads(ENGINE_MANIFEST.read_text())
    destinations = {
        "runtime": target / "model-console/expert-stream-pageable-build/source",
        "workspace": target / "model-console/native-workspace-v1/source",
    }
    staged = {}
    for name, expected in document["trees"].items():
        source = REPO / expected["path"]
        destination = destinations[name]
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(source, destination)
        count, tree = tree_digest(destination)
        if tree != expected["tree_sha256"]:
            raise SystemExit("Staged " + name + " engine source tree hash differs from the tracked manifest")
        staged[name] = {"source": str(destination), "files": count, "tree_sha256": tree}
    return staged


def build_plan(target, vulkan_sdk=None, build_dir=None):
    if os.name != "nt":
        raise SystemExit("--build-engine requires Windows/MSVC; use --engine-source to stage only")
    vulkan_sdk = vulkan_sdk or os.environ.get("VULKAN_SDK")
    if not vulkan_sdk or not Path(vulkan_sdk).is_dir():
        raise SystemExit("Vulkan SDK required: pass --vulkan-sdk or set VULKAN_SDK")
    source = target / "model-console/expert-stream-pageable-build/source"
    build = Path(build_dir) if build_dir else Path(target.anchor) / "strata-engine-build"
    cmake = next((str(path) for path in CMAKE_CANDIDATES if path.is_file()), None)
    if not cmake:
        cmake = shutil.which("cmake")
    if not cmake:
        raise SystemExit("cmake not found; install Visual Studio Build Tools with CMake")
    configure = [
        cmake, "-S", str(source), "-B", str(build), "-G", "Visual Studio 17 2022", "-A", "x64",
        "-DBUILD_SHARED_LIBS=ON", "-DGGML_BACKEND_DL=ON", "-DGGML_NATIVE=OFF",
        "-DGGML_VULKAN=ON", "-DGGML_RPC=OFF", "-DLLAMA_BUILD_TESTS=OFF",
        "-DLLAMA_BUILD_EXAMPLES=OFF", "-DLLAMA_BUILD_SERVER=ON", "-DLLAMA_BUILD_TOOLS=ON",
        "-DLLAMA_CURL=OFF", "-DLLAMA_BUILD_UI=OFF",
    ]
    spirv = Path(vulkan_sdk) / "Lib/cmake/SPIRV-Headers"
    if spirv.is_dir():
        configure.append("-DSPIRV-Headers_DIR=" + str(spirv))
    return configure, [cmake, "--build", str(build), "--config", "Release",
                      "--target", "llama-server", "-j", "2"]


def run_build(target, vulkan_sdk=None, build_dir=None):
    configure, build = build_plan(target, vulkan_sdk, build_dir)
    plan = {"configure": configure, "build": build, "vulkan_sdk": vulkan_sdk or os.environ.get("VULKAN_SDK"),
            "note": "Rebuilt server set; must be qualified before replacing the installed runtime.",
            "max_path": "A short --build-dir avoids the Windows 260-character limit."}
    (target / "model-console/build-plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    resolved_build = Path(build_dir) if build_dir else Path(target.anchor) / "strata-engine-build"
    if resolved_build.exists():
        shutil.rmtree(resolved_build)  # stale CMakeCache must not mask changed flags
    environment = dict(os.environ)
    environment["VULKAN_SDK"] = plan["vulkan_sdk"]
    for label, command in (("configure", configure), ("build", build)):
        log = target / "model-console" / (label + ".log")
        result = subprocess.run(command, capture_output=True, text=True, timeout=7200, env=environment)
        log.write_text(result.stdout + "\n" + result.stderr)
        if result.returncode:
            raise SystemExit(label + " failed; see " + str(log))
    output = resolved_build / "bin/Release"
    server = output / "llama-server.exe"
    if not server.is_file():
        raise SystemExit("Build finished without llama-server.exe: " + str(output))
    binaries = sorted(p.name for p in output.glob("*") if p.suffix.lower() in (".exe", ".dll"))
    return {"plan": str(target / "model-console/build-plan.json"),
            "server": str(server), "server_sha256": digest(server),
            "binaries": binaries,
            "note": "New build; not asserted byte-identical to the retired runtime."}


def external_paths(target, source_root):
    roots = set()
    for relative in ("models.json", "profiles"):
        paths = [target / relative] if relative.endswith(".json") else list((target / relative).rglob("*.json"))
        for path in paths:
            text = path.read_text("utf-8-sig")
            for value in json_strings(json.loads(text)):
                if not is_windows_path(value):
                    continue
                match = re.match(r"^([A-Za-z]:\\[^\\]+(?:\\[^\\]+)?)", value)
                if match:
                    roots.add(match.group(1))
    resolved = {str(target), str(source_root)}
    return sorted(root for root in roots if not any(root.lower().startswith(item.lower()) for item in resolved))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, help="Destination Strata root")
    parser.add_argument("--source-root", default=r"D:\Codex\strata",
                        help="Root recorded in tracked paths; rewritten to --target")
    parser.add_argument("--allow-existing", action="store_true", help="Merge into a non-empty target")
    parser.add_argument("--engine-source", action="store_true", help="Stage the vendored engine tree")
    parser.add_argument("--build-engine", action="store_true", help="Build the engine (Windows/MSVC)")
    parser.add_argument("--build-dir", help="Short build directory; MSBuild fails past MAX_PATH")
    parser.add_argument("--vulkan-sdk", help="Vulkan SDK root with glslc; defaults to VULKAN_SDK")
    parser.add_argument("--verify-only", action="store_true", help="Verify an existing restore")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    manifest = load_manifest()
    verify_repository(manifest)
    target = Path(args.target)
    runtime_tag = Path(manifest["runtime_directory"]).name
    runtime_dir = target / "runtime" / runtime_tag

    if not args.verify_only:
        prepare_target(target, args.allow_existing)
        runtime_dir, restored, rewritten = copy_control_layer(manifest, target, args.source_root)
        launchers = copy_launchers(target, args.source_root)
        engine = stage_engine(manifest, target) if (args.engine_source or args.build_engine) else None
        build = run_build(target, args.vulkan_sdk, args.build_dir) if args.build_engine else None
    else:
        restored = rewritten = 0
        launchers = []
        engine = None
        build = None

    verified = verify_control_layer(target, runtime_dir)
    report = {
        "status": "restored",
        "target": str(target),
        "source_manifest": str(MANIFEST),
        "control_layer": {
            "files_restored": restored,
            "runtime_modules": verified["modules"],
            "profiles": verified["profiles"],
            "catalog_models": verified["catalog_profiles"],
            "descriptor_owner": verified["descriptor_owner"],
            "paths_rewritten": rewritten,
            "launchers": launchers,
        },
        "engine_source": engine,
        "engine_build": build,
        "external_prerequisites": external_paths(target, args.source_root),
        "not_in_repository": [
            "Model weights (F:\\Strata-data\\models)",
            "Installed control app (candidate-0.1.52/control) and its Python runtime",
            "DPAPI API key (%LOCALAPPDATA%\\Strata\\uncensored-api-key.dpapi)",
            "Raw benchmark and model-setup evidence",
        ],
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(json.dumps(report, indent=1))
    raise SystemExit(0)


if __name__ == "__main__":
    main()
