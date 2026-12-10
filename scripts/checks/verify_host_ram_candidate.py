"""Declare or run four one-shot synthetic allocations against one pinned candidate.

The default and --check-compile never initialize Vulkan or run the probe.
Only --execute with an explicitly approved, current adapter LUID can run it.
"""

import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time


REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/runtime"))
from artifact_root import owned_root, require_owned

PIN = "f3af25cd45c13cf3417587375f01da0b76e398ce290adf14945612f6062daa10"
CANDIDATE = "UNQUALIFIED-not-installed-sdk357-cold-ses_db4c98056ffeb5wPsV50e7Fpn0"
OUTPUT = "host-ram-candidate-" + PIN + ".jsonl"
LOADER_RETRY_OUTPUT = "host-ram-candidate-" + PIN + "-retry-c9b3dc86edfa.jsonl"
LOADER_FAILURE_SHA256 = (
    "98e2f9360298aeaaff05a398e910f6bbd5dd150930e95371fb9c3dfac5bcdc0e"
)
LOADER_FAILURE_EXIT = 0xC0000135  # STATUS_DLL_NOT_FOUND: libomp.dll was absent.
# Source-level one-shot declaration, never file presence: the single loader
# retry has been issued and is permanently spent. Deleting, renaming or
# copying either receipt cannot re-open it; only a reviewed edit here can.
LOADER_RETRY_CONSUMED = True
CONSUMED_MESSAGE = "The one-shot GPU fixture and its loader retry are already consumed"
INSTALL = Path(r"D:\Codex\strata")
IMPORTS = INSTALL / "model-console/expert-stream-pageable-build/build/ggml/src/Release"
SDK = INSTALL / "model-setup/2026-11-10-native-workspace-v1/portable"
PROBE = Path(__file__).with_name("host_ram_candidate_probe.cpp")
GPU = "AMD Radeon RX 7900 XT"
PORTS = {8082, 8083, 19082, 19083}
LOCKS = (r"Local\HeyDummyQwenManaged19082", r"Local\HeyDummyQwenAllocation19083")
VALID = "1;200000000;200000000;0"
REFUSE = "1;1099511627776;0;50"
POSITIONS = (
    ("default", "preserve", VALID, None, None),
    ("ram-enabled", "preserve", VALID, VALID, None),
    ("ram-refuse", "refuse", VALID, REFUSE, "RAM"),
    ("commit-refuse", "refuse", REFUSE, None, "commit"),
)
REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024)
CAP = 1024 * 1024
FIXTURE_SECONDS = 20
TELEMETRY_SECONDS = 3
DEPENDENCY_PINS = {
    "ggml.lib": "ccefa1977f46202e66580ffe1845db3b0c284b75e09402992fe5d8976227b41d",
    "ggml-base.lib": "768cf32f8da0b9c048c0cede73bd88b04291f6d9e3c318950644fbcc51fbd29c",
    "vulkan-1.lib": "02caa31b8665a79f327cbfe97286fd7d0017c0b1f9b39eb78687b7a509de52b3",
    "vulkan.h": "2d1a6f00bfdcddbe1c68bf5f574a0fc4cf95c4be9eae683123b6db8af9d1a1de",
    "cl.exe": "7a154e5136cc538b42e6944997fc5e3bb49112894e41dd88a70940aaff9aa831",
    "link.exe": "359b5861060b8b8899a1ef87385a37b32d8ecb8a81d092866907e7249ab962be",
}


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def plain(path, directory=False):
    meta = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    require(
        expected(meta.st_mode) and not getattr(meta, "st_file_attributes", 0) & REPARSE,
        f"Expected a regular {'directory' if directory else 'file'}: {path.name}",
    )
    return meta


def candidate_files(root):
    folder = root / "checks" / CANDIDATE
    for directory in (root, folder.parent, folder):
        plain(directory, directory=True)
    require(require_owned(folder) == folder, "Candidate path escaped its evidence root")
    receipt = folder / "UNQUALIFIED-evidence.json"
    require(
        plain(receipt).st_size <= 65536 and digest(receipt) == PIN,
        "Candidate receipt does not match the approved SHA-256",
    )
    data = json.loads(receipt.read_text(encoding="utf-8"))
    require(
        data["status"] == "UNQUALIFIED_NOT_INSTALLED"
        and data["not_an_install_manifest"] is True,
        "Candidate must remain explicitly unqualified",
    )
    rows = {row["name"]: row for row in data["files"]}
    require(
        len(rows) == len(data["files"]) == 11
        and {path.name for path in folder.iterdir()} == {receipt.name, *rows},
        "Candidate tree contains unlisted or missing files",
    )
    verify_members(folder, rows)
    return folder, rows


def verify_members(folder, rows):
    for name, row in rows.items():
        require(
            re.fullmatch(r"[A-Za-z0-9_.-]+\.(dll|exe)", name),
            "Invalid candidate member",
        )
        path = folder / name
        require(
            plain(path).st_size == row["bytes"] <= 128 * 2**20
            and digest(path) == row["sha256"],
            f"Candidate member pin differs: {name}",
        )


def tools():
    vs = (
        Path(os.environ["ProgramFiles(x86)"])
        / "Microsoft Visual Studio/2022/BuildTools/VC"
    )
    bin_dir = vs / "Tools/MSVC/14.44.35207/bin/Hostx64/x64"
    paths = (
        bin_dir / "cl.exe",
        bin_dir / "link.exe",
        IMPORTS / "ggml.lib",
        IMPORTS / "ggml-base.lib",
        SDK / "Lib/vulkan-1.lib",
        SDK / "Include/vulkan/vulkan.h",
    )
    for path in paths:
        plain(path)
        require(
            digest(path) == DEPENDENCY_PINS[path.name],
            f"Build dependency changed: {path.name}",
        )
    return vs / "Auxiliary/Build/vcvars64.bat", paths


def system_env(scratch):
    system_root = os.environ["SystemRoot"]
    return {
        "SystemRoot": system_root,
        "WINDIR": system_root,
        "PATH": str(Path(system_root) / "System32"),
        "TEMP": str(scratch),
        "TMP": str(scratch),
        "VSCMD_SKIP_SENDTELEMETRY": "1",
    }


def compile_probe(scratch, emit):
    setup, (compiler, linker, ggml, base, vulkan, _) = tools()
    plain(setup)
    env = system_env(scratch)
    cmd = str(Path(env["SystemRoot"]) / "System32/cmd.exe")
    prepared = subprocess.run(
        f'"{cmd}" /d /c call "{setup}" -vcvars_ver=14.44 >nul && set',
        executable=cmd,
        cwd=scratch,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    emit({"step": "vcvars64 -vcvars_ver=14.44", "exit": prepared.returncode})
    prepared.check_returncode()
    for line in prepared.stdout.splitlines():
        key, sep, value = line.partition("=")
        if sep and key.upper() in {"INCLUDE", "LIB", "LIBPATH", "PATH"}:
            env[key.upper()] = value
    require(
        all(env.get(key) for key in ("INCLUDE", "LIB", "LIBPATH")),
        "Incomplete MSVC environment",
    )
    obj, exe = scratch / "probe.obj", scratch / "probe.exe"
    commands = (
        (
            "compile",
            [
                compiler,
                "/nologo",
                "/c",
                "/std:c++17",
                "/EHsc",
                "/O2",
                "/MD",
                "/DGGML_SHARED",
                "/I" + str(REPO / "native/llama.cpp/ggml/include"),
                "/I" + str(SDK / "Include"),
                PROBE,
                "/Fo" + str(obj),
            ],
        ),
        (
            "link",
            [
                linker,
                "/nologo",
                "/MACHINE:X64",
                "/OUT:" + str(exe),
                obj,
                ggml,
                base,
                vulkan,
            ],
        ),
    )
    for step, command in commands:
        command = list(map(str, command))
        completed = subprocess.run(
            command,
            cwd=scratch,
            env=env,
            capture_output=True,
            timeout=45,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        display = (
            subprocess.list2cmdline(command)
            .replace(str(scratch), "<scratch>")
            .replace(str(REPO), "<repo>")
        )
        emit({"step": step, "command": display, "exit": completed.returncode})
        require(
            completed.returncode == 0,
            f"MSVC {step} failed (exit {completed.returncode})",
        )
    emit({"probe_sha256": digest(exe)})
    return exe


def live_admission(marker, psutil):
    """Refuse while one admission record still represents a live model process.

    The record is a fail-closed ledger entry, not a lock: its file existing
    after the recorded process is gone is evidence of a past load, not a live
    admission. Refuse while the record is not positively retired or while the
    process it names still exists. Corrupt or unverifiable records stay
    refusals. The ports/process scan in idle() independently covers any engine
    that is actually running.
    """
    try:
        meta = marker.lstat()
        if (
            not stat.S_ISREG(meta.st_mode)
            or getattr(meta, "st_file_attributes", 0) & REPARSE
            or meta.st_size > 65536
        ):
            return f"Unverifiable guard admission record: {marker.name}"
        record = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return f"Unreadable guard admission record: {marker.name}"
    if not isinstance(record, dict) or record.get("retired") is not True:
        return f"Unretired guard admission record: {marker.name}"
    process = record.get("process")
    identity = process if isinstance(process, dict) else {}
    pid, created = identity.get("pid"), identity.get("created")
    if type(pid) is not int or pid <= 0 or type(created) not in (int, float):
        return (
            f"Guard admission record has no verifiable process identity: {marker.name}"
        )
    try:
        live = psutil.Process(pid)
        if live.create_time() == created:
            return f"Live guard admission process: {marker.name}"
    except psutil.NoSuchProcess:
        pass
    except psutil.Error:
        return f"Guard admission process state is unknown: {marker.name}"
    return None


def idle(guard, psutil, owned_pid=None):
    hold = INSTALL / "gpu-hold.json"
    require(
        plain(hold).st_size <= 65536
        and json.loads(hold.read_text(encoding="utf-8-sig"))["active"] is False,
        "GPU hold is active or invalid",
    )
    for marker in guard.ROOT.glob("*-managed-admission.json"):
        reason = live_admission(marker, psutil)
        if reason:
            raise RuntimeError(reason)
    for connection in psutil.net_connections(kind="tcp"):
        if (
            connection.laddr
            and connection.laddr.port in PORTS
            and connection.status != psutil.CONN_TIME_WAIT
        ):
            raise RuntimeError(f"Protected port {connection.laddr.port} is active")
    for process in psutil.process_iter(["name"], ad_value=None):
        if process.pid == owned_pid:
            continue
        name = (process.info["name"] or "").lower()
        if re.search(
            r"llama-server|llama-bench|strata-(vision|engine|q4-lite)|^strata\.exe$|probe\.exe$",
            name,
        ):
            raise RuntimeError(f"Existing engine or probe: {name}")
        if (
            name in {"python.exe", "pythonw.exe", "py.exe"}
            and process.pid != os.getpid()
        ):
            try:
                args = process.cmdline()
            except psutil.NoSuchProcess:
                continue
            if any(
                Path(arg).name
                in {
                    "model_controller.py",
                    "qwen36_allocation_guard.py",
                    "verify_host_commit_admission.py",
                    Path(__file__).name,
                }
                for arg in args
            ):
                raise RuntimeError(
                    "Another controller, guard or allocation verifier exists"
                )


class Telemetry:
    """Keep the fixture deadline enforceable even if a driver query stalls."""

    def __init__(self, guard, approved):
        self.requests = queue.Queue()
        self.responses = queue.Queue()
        self.thread = threading.Thread(
            target=self.collect, args=(guard, approved), daemon=True
        )
        self.thread.start()

    def collect(self, guard, approved):
        try:
            reader = guard.NativeTelemetry()
            try:
                while self.requests.get():
                    require(
                        reader.gpu._luid_of_bus(reader.gpu.bus) == approved,
                        "Fresh Windows adapter LUID differs from the approved LUID",
                    )
                    self.responses.put(reader.sample())
            finally:
                reader.close()
        except Exception as error:
            self.responses.put(error)

    def sample(self):
        self.requests.put(True)
        try:
            result = self.responses.get(timeout=TELEMETRY_SECONDS)
        except queue.Empty:
            raise RuntimeError("Required telemetry exceeded its deadline") from None
        if isinstance(result, Exception):
            raise result
        return result

    def close(self):
        self.requests.put(False)
        self.thread.join(timeout=TELEMETRY_SECONDS)
        require(
            not self.thread.is_alive(), "Telemetry did not retire within its deadline"
        )


def check_result(stdout, stderr, reason):
    require(
        all(plain(path).st_size <= CAP for path in (stdout, stderr)),
        "Fixture output exceeded its cap",
    )
    rows = [
        json.loads(line)
        for line in stdout.read_text(encoding="utf-8").splitlines()
        if line.startswith("{")
    ]
    require(
        len(rows) == 2 and rows[0] == {"approved_vulkan_luid_matched": True},
        "Exact native adapter proof or fixture result missing",
    )
    expected = {"passed": True, "model_loaded": False}
    expected.update(
        {"expected_allocation_refusal": True} if reason else {"preserved_bytes": 262144}
    )
    require(rows[1] == expected, "Unexpected allocation or byte-transfer result")
    text = stderr.read_text(encoding="utf-8", errors="replace")
    for resource in ("RAM", "commit"):
        refused = (
            f"Host {resource} allocation admission wait expired before native allocation"
            in text
        )
        waited = f"host_{resource.lower()}_admission: waiting allocation_bytes=" in text
        require(
            refused == waited == (reason == resource),
            f"Unexpected {resource} refusal provenance",
        )
    return expected


def run_position(
    case, scratch, exe, runtime, owner, approved, check, guard, psutil, emit
):
    name, mode, commit, ram, reason = case
    env = system_env(scratch)
    env.update(GGML_VK_VISIBLE_DEVICES="0", STRATA_VK_HOST_COMMIT_ADMISSION=commit)
    env["VK_LOADER_LAYERS_DISABLE"] = "~implicit~"
    if ram is not None:
        env["STRATA_VK_HOST_RAM_ADMISSION"] = ram
    stdout, stderr = scratch / (name + ".out"), scratch / (name + ".err")
    argv = [str(exe), str(runtime), mode, *map(str, approved)]
    idle(guard, psutil)
    check(admission=True)
    process = None
    attached = False
    started = time.monotonic()
    emit({"position": name, "state": "spawn_pending", "commit": commit, "ram": ram})
    try:
        with stdout.open("xb") as out, stderr.open("xb") as err:
            process = subprocess.Popen(
                argv,
                cwd=scratch,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                creationflags=0x4 | subprocess.CREATE_NO_WINDOW,
            )
            owner.attach(process)
            attached = True
            require(
                owner.contains(process), "Suspended fixture escaped its Windows Job"
            )
            identity = guard.identity(process, argv[0], argv[1:])
            guard.verify_identity(identity, process, argv[0], argv[1:])
            idle(guard, psutil, owned_pid=process.pid)
            check(admission=True)
            require(
                time.monotonic() - started < FIXTURE_SECONDS,
                "Fixture deadline exceeded before resume",
            )
            psutil.Process(process.pid).resume()
            while process.poll() is None:
                require(
                    time.monotonic() - started < FIXTURE_SECONDS,
                    "Fixture deadline exceeded",
                )
                require(
                    max(stdout.stat().st_size, stderr.stat().st_size) <= CAP,
                    "Fixture output cap exceeded",
                )
                check()
                time.sleep(0.05)
            require(
                time.monotonic() - started < FIXTURE_SECONDS,
                "Fixture deadline exceeded",
            )
            require(
                process.returncode == 0, f"Native fixture exited {process.returncode}"
            )
        result = check_result(stdout, stderr, reason)
    finally:
        if attached:
            owner.retire(process)
        elif process is not None and process.poll() is None:
            process.kill()  # Exact suspended child; attachment failed before resume.
            process.wait(timeout=5)
        require(owner.active() == 0, "Fixture Job did not retire")
        emit(
            {
                "position": name,
                "exit": None if process is None else process.returncode,
                "retired": True,
            }
        )
    idle(guard, psutil)
    check()
    emit({"position": name, "result": result, "refusal": reason})


def stage_probe_imports(scratch, folder, rows):
    """Stage the candidate's pinned direct and transitive loader dependencies."""
    staged = {}
    for name in ("ggml.dll", "ggml-base.dll", "libomp.dll"):
        target = scratch / name
        with (folder / name).open("rb") as source, target.open("xb") as output:
            shutil.copyfileobj(source, output)
        actual = digest(target)
        require(actual == rows[name]["sha256"], f"Probe dependency pin changed: {name}")
        staged[name] = actual
    return staged


def require_unspent_execution():
    require(LOADER_RETRY_CONSUMED is False, CONSUMED_MESSAGE)


def retry_receipt(root):
    """Resolve the single authorized loader retry, never a source-derived slot."""
    require_unspent_execution()
    base = root / "checks" / OUTPUT
    require(
        plain(base).st_size <= 65536 and digest(base) == LOADER_FAILURE_SHA256,
        "Original spent loader failure does not match its pin",
    )
    require(
        not os.path.lexists(root / "checks" / LOADER_RETRY_OUTPUT),
        "This retry receipt is already spent",
    )
    return LOADER_RETRY_OUTPUT


def execute(
    root, scratch, exe, folder, rows, approved, declaration, result_name=OUTPUT
):
    require_unspent_execution()
    import psutil
    import interactive_guard_settings as settings
    import qwen36_allocation_guard as guard
    from model_controller import WindowsOwnership

    output = require_owned(root / "checks" / result_name)
    require(
        output.parent == root / "checks" and not output.exists(),
        "This candidate's four-position fixture is already spent",
    )
    idle(guard, psutil)
    runtime = scratch / "runtime"
    runtime.mkdir()
    for name in rows:
        shutil.copyfile(folder / name, runtime / name)
    verify_members(runtime, rows)
    with ExitStack() as stack:
        controller = WindowsOwnership()
        stack.callback(controller.close_handle, controller.mutex)
        stack.callback(controller.close_handle, controller.job)
        for name in LOCKS:
            owner = guard.DiagnosticOwnership(name)
            stack.callback(owner.close)
        idle(guard, psutil)
        require_unspent_execution()
        if result_name == LOADER_RETRY_OUTPUT:
            retry_receipt(root)
        saved = settings.load()
        telemetry = Telemetry(guard, approved)
        stack.callback(telemetry.close)
        first = telemetry.sample()
        now = time.monotonic()
        strict = guard.Policy(first, now)
        interactive = guard.Policy(first, now, interactive_policy=saved["values"])

        def check(admission=False):
            sample = telemetry.sample()
            require(sample["gpu_name"] == GPU, "Adapter name changed")
            now = time.monotonic()
            for policy in (strict, interactive):
                reason = policy.check(sample, now, admission=admission)
                require(
                    not reason,
                    "Unchanged host/GPU guard stopped fixture: " + str(reason),
                )

        check(admission=True)
        # Acquire the durable one-shot record only after idle, resources and adapter
        # are verified. Any interrupted or failed execution remains spent.
        with output.open("x", encoding="utf-8") as stream:

            def emit(row):
                print(json.dumps(row, sort_keys=True), file=stream, flush=True)
                os.fsync(stream.fileno())

            emit(
                {
                    **declaration,
                    "state": "started_spent",
                    "approved_luid_high_low": approved,
                    "probe_sha256": digest(exe),
                    "saved_guard_revision": saved["revision"],
                }
            )
            try:
                for case in POSITIONS:
                    require(settings.load() == saved, "Saved guard settings changed")
                    candidate_files(root)
                    verify_members(runtime, rows)
                    run_position(
                        case,
                        scratch,
                        exe,
                        runtime,
                        owner,
                        approved,
                        check,
                        guard,
                        psutil,
                        emit,
                    )
                require(settings.load() == saved, "Saved guard settings changed")
                candidate_files(root)
                telemetry.close()
                emit({"state": "passed_synthetic_only", "positions": 4})
            except BaseException as error:
                reason = (
                    str(error)
                    if isinstance(error, RuntimeError)
                    else type(error).__name__
                )
                emit({"state": "failed_spent", "reason": reason})
                raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check-compile",
        action="store_true",
        help="compile, link and verify staged dependencies, then delete the unrun probe",
    )
    mode.add_argument(
        "--execute",
        action="store_true",
        help="run the one-shot four-position GPU fixture",
    )
    parser.add_argument("--luid", nargs=2, type=int, metavar=("HIGH", "LOW"))
    parser.add_argument(
        "--retry",
        action="store_true",
        help="use the fixed one-shot receipt for the pinned loader failure",
    )
    args = parser.parse_args()
    if args.retry and not args.execute:
        parser.error("--retry requires --execute")
    if args.execute != (args.luid is not None):
        parser.error(
            "--execute requires an approved --luid HIGH LOW; other modes do not accept it"
        )
    if args.luid:
        high, low = args.luid
        if (
            not -(2**31) <= high < 2**31
            or not 0 <= low < 2**32
            or (high, low) == (0, 0)
        ):
            parser.error("invalid Windows adapter LUID")
    if args.execute:
        require_unspent_execution()
    root = owned_root()
    folder, rows = candidate_files(root)
    tools()
    result_name = retry_receipt(root) if args.retry else OUTPUT
    declaration = {
        "candidate_receipt_sha256": PIN,
        "candidate_files_verified": len(rows),
        "gpu": GPU,
        "vulkan_device_index": 0,
        "positions": [
            {
                "name": name,
                "mode": mode,
                "commit": commit,
                "ram": ram,
                "expected_refusal": reason,
            }
            for name, mode, commit, ram, reason in POSITIONS
        ],
        "maximum_native_seconds_per_position": FIXTURE_SECONDS,
        "maximum_tensor_bytes": 262144,
        "maximum_output_bytes_per_stream": CAP,
        "models_loaded": False,
        "saved_settings_change": False,
        "source_sha256": {
            path.name: digest(path)
            for path in (
                Path(__file__),
                PROBE,
                PROBE.with_name("host_commit_native_probe.cpp"),
            )
        },
        "tool_and_import_sha256": DEPENDENCY_PINS,
        "result_filename": result_name,
    }
    print(json.dumps(declaration, indent=2))
    if not (args.check_compile or args.execute):
        return
    scratch_parent = root / "temp"
    plain(scratch_parent, directory=True)
    require(
        require_owned(scratch_parent) == scratch_parent
        and shutil.disk_usage(root).free >= 50_000_000_000 + 128 * 2**20,
        "Insufficient owned scratch or disk reserve",
    )
    if args.execute:
        require(
            not (root / "checks" / result_name).exists(),
            "This candidate's fixture is already spent",
        )
    with tempfile.TemporaryDirectory(
        prefix="host-ram-", dir=scratch_parent
    ) as temporary:
        scratch = require_owned(temporary)
        exe = compile_probe(scratch, lambda row: print(json.dumps(row, sort_keys=True)))
        staged = stage_probe_imports(exe.parent, folder, rows)
        declaration["staged_probe_imports_sha256"] = staged
        print(json.dumps({"staged_probe_imports_sha256": staged}, sort_keys=True))
        if args.execute:
            execute(
                root,
                scratch,
                exe,
                folder,
                rows,
                tuple(args.luid),
                declaration,
                result_name,
            )
    print("Owned temporary probe and fixture files removed")


if __name__ == "__main__":
    main()
