"""Bounded CPU-only proof for the default-off native host-RAM pacing gate.

Extracts ``ggml_vk_admit_host_commit`` verbatim from the native Vulkan buffer
source, compiles the retained synthetic probe and a real-telemetry probe with
MSVC, and checks the gate's decisions against real Windows physical-RAM
readings. It allocates no GPU memory, loads no model and creates no memory
pressure. Windows only.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/runtime"))
from artifact_root import ensure_owned_root, require_owned

NATIVE = REPO / "native/llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp"
INCLUDE = NATIVE.parent
HEADER = INCLUDE / "host-commit-admission.hpp"
SYNTHETIC_PROBE = Path(__file__).with_name("host_resource_admission_probe.cpp")
REAL_PROBE = Path(__file__).with_name("host_ram_pacing_real_probe.cpp")

# SHA-256 of the verbatim function text; the same pin the 2026-12-06 CPU log recorded.
GATE_SHA256 = "c6221c8faeced074e7a6811399f1104207cc292a4b30ca94eaf45b9c8058063d"
# SHA-256 of the policy/parse header both probes include.
HEADER_SHA256 = "a6983837c98db419ed56334931673e7b2f526da6e030883a2bc3692c9bdcecc5"
GATE_START = "static std::unique_lock<std::mutex> ggml_vk_admit_host_commit(uint64_t charge_bytes) {"
GATE_CALL = "commit_admission = ggml_vk_admit_host_commit(mem_req.size);"
GIB = 2**30
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def assert_header_pin():
    digest = hashlib.sha256(HEADER.read_bytes()).hexdigest()
    if digest != HEADER_SHA256:
        raise RuntimeError(
            f"host-commit-admission.hpp changed (sha256 {digest}); re-review the fixture"
        )
    return digest


def assert_preallocation_order():
    lines = NATIVE.read_text(encoding="utf-8").splitlines()
    gate = [index for index, line in enumerate(lines) if GATE_CALL in line]
    allocations = [
        index for index, line in enumerate(lines) if ".allocateMemory(" in line
    ]
    if len(gate) != 1 or len(allocations) != 2:
        raise RuntimeError(
            "Expected one host-RAM gate call and two vkAllocateMemory calls, found "
            f"gate={gate} allocations={allocations}"
        )
    if not all(gate[0] < index for index in allocations):
        raise RuntimeError(
            f"Host-RAM gate (line {gate[0] + 1}) is not before every allocation "
            f"{[index + 1 for index in allocations]}"
        )
    return gate[0], allocations


def extract_gate():
    lines = NATIVE.read_text(encoding="utf-8").splitlines(keepends=True)
    start = next(
        (index for index, line in enumerate(lines) if line.startswith(GATE_START)), None
    )
    if start is None:
        raise RuntimeError("Native host-RAM gate function not found")
    depth = 0
    for index in range(start, len(lines)):
        depth += lines[index].count("{") - lines[index].count("}")
        if depth == 0:
            text = "".join(lines[start : index + 1])
            digest = hashlib.sha256(text.encode()).hexdigest()
            if digest != GATE_SHA256:
                raise RuntimeError(
                    "Native host-RAM gate source changed (sha256 "
                    f"{digest}); re-review the fixture before running it"
                )
            return text
    raise RuntimeError("Native host-RAM gate function is unterminated")


def synthetic_cases():
    text = SYNTHETIC_PROBE.read_text(encoding="utf-8")
    names = list(dict.fromkeys(re.findall(r'name == "([a-z-]+)"', text)))
    if len(names) != 12:
        raise RuntimeError(f"Expected 12 distinct synthetic cases, found {names}")
    return names


def msvc_environment(scratch):
    program_files = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    editions = ("BuildTools", "Community", "Professional", "Enterprise")
    setup = next(
        (
            candidate
            for edition in editions
            for candidate in [
                program_files
                / f"Microsoft Visual Studio/2022/{edition}/VC/Auxiliary/Build/vcvars64.bat"
            ]
            if candidate.is_file()
        ),
        None,
    )
    if setup is None:
        raise RuntimeError(
            "MSVC vcvars64.bat not found; this Windows fixture needs Visual Studio 2022"
        )
    system_root = os.environ["SystemRoot"]
    cmd = str(Path(system_root) / "System32/cmd.exe")
    base = {
        "SystemRoot": system_root,
        "WINDIR": system_root,
        "PATH": str(Path(system_root) / "System32"),
        "TEMP": str(scratch),
        "TMP": str(scratch),
        "VSCMD_SKIP_SENDTELEMETRY": "1",
    }
    prepared = subprocess.run(
        f'"{cmd}" /d /c call "{setup}" -vcvars_ver=14.44 >nul && set',
        executable=cmd,
        cwd=scratch,
        env=base,
        capture_output=True,
        text=True,
        timeout=60,
        creationflags=CREATE_NO_WINDOW,
    )
    if prepared.returncode:
        raise RuntimeError("MSVC environment setup failed")
    environment = dict(base)
    for line in prepared.stdout.splitlines():
        key, separator, value = line.partition("=")
        if separator and key.upper() in {"INCLUDE", "LIB", "LIBPATH", "PATH"}:
            environment[key.upper()] = value
    if not all(environment.get(key) for key in ("INCLUDE", "LIB", "LIBPATH")):
        raise RuntimeError("Incomplete MSVC environment")
    return environment


def compile_probe(compiler, source, scratch, name, environment):
    executable = scratch / f"{name}.exe"
    command = [
        str(compiler),
        "/nologo",
        "/std:c++17",
        "/EHsc",
        "/W4",
        "/I" + str(scratch),
        "/I" + str(INCLUDE),
        str(source),
        "/Fe:" + str(executable),
    ]
    completed = subprocess.run(
        command,
        cwd=scratch,
        env=environment,
        capture_output=True,
        text=True,
        timeout=180,
        creationflags=CREATE_NO_WINDOW,
    )
    if completed.returncode:
        raise RuntimeError(
            f"MSVC compile failed for {source.name} (exit {completed.returncode}):\n"
            + completed.stdout
            + completed.stderr
        )
    return executable


def run_probe(executable, arguments, environment, timeout=30):
    completed = subprocess.run(
        [str(executable), *map(str, arguments)],
        cwd=executable.parent,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )
    rows = [
        json.loads(line)
        for line in completed.stdout.splitlines()
        if line.startswith("{")
    ]
    return completed, rows


class Recorder:
    def __init__(self, log):
        self.log = log
        self.passed = 0
        self.failed = 0

    def emit(self, text):
        print(text, flush=True)
        if self.log is not None:
            with self.log.open("a", encoding="utf-8") as stream:
                stream.write(text + "\n")

    def check(self, name, condition, detail=""):
        if condition:
            self.passed += 1
            self.emit(f"{name}: passed{' ' + detail if detail else ''}")
        else:
            self.failed += 1
            self.emit(f"{name}: FAILED{' ' + detail if detail else ''}")


def sanitized_environment(scratch):
    environment = {key: value for key, value in os.environ.items()}
    for key in ("STRATA_VK_HOST_COMMIT_ADMISSION", "STRATA_VK_HOST_RAM_ADMISSION"):
        environment.pop(key, None)
    for key in ("TEMP", "TMP", "TMPDIR"):
        environment[key] = str(scratch)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return environment


def run_synthetic(recorder, executable, environment):
    for name in synthetic_cases():
        completed, rows = run_probe(executable, [name], environment)
        row = rows[-1] if rows else {}
        recorder.check(
            f"synthetic-{name}",
            completed.returncode == 0
            and row.get("passed") is True
            and row.get("gpu_used") is False
            and row.get("model_loaded") is False,
            f"exit={completed.returncode} {json.dumps(row, sort_keys=True)}",
        )


def run_real(recorder, executable, environment):
    completed, rows = run_probe(executable, ["measure"], environment)
    if completed.returncode or not rows:
        raise RuntimeError("Real telemetry measurement failed")
    recorder.emit(
        f"real measured available physical RAM: {rows[-1]['measured_available_phys_bytes']} "
        f"bytes of {rows[-1]['measured_total_phys_bytes']} (informational; each case re-samples)"
    )

    disabled, rows = run_probe(executable, ["disabled"], environment)
    row = rows[-1] if rows else {}
    recorder.check(
        "real-disabled",
        disabled.returncode == 0
        and row.get("admitted") is True
        and row.get("elapsed_ms", 999) < 100,
        json.dumps(row, sort_keys=True),
    )

    # Proceed cases: the probe samples immediately before the gate, and the
    # asserted >=1 GiB cushion means free-RAM drift cannot flip the decision.
    for name, floor, margin in (
        ("real-proceed-production-floor", 200_000_000, 200_000_000),
        ("real-proceed-nonzero-floor", GIB, GIB),
    ):
        completed, rows = run_probe(executable, [64, floor, margin, 0], environment)
        row = rows[-1] if rows else {}
        cushion = row.get("measured_before", 0) - (floor + margin + 64)
        recorder.check(
            name,
            completed.returncode == 0
            and row.get("admitted") is True
            and not row.get("error")
            and row.get("elapsed_ms", 999) < 100
            and cushion >= GIB,
            f"cushion={cushion} {json.dumps(row, sort_keys=True)}",
        )

    # Pace cases: the probe derives floor = total physical RAM + 1 GiB from a
    # fresh sample. ullAvailPhys can never exceed ullTotalPhys, so the charge is
    # unobtainable no matter how free RAM drifts during the wait.
    for name, max_wait in (("real-would-pace", 150), ("real-would-pace-zero-wait", 0)):
        completed, rows = run_probe(executable, ["pace", GIB, max_wait], environment)
        row = rows[-1] if rows else {}
        total = row.get("total_physical", 0)
        floor = row.get("floor_bytes", 0)
        waited = re.search(
            r"host_ram_admission: waiting allocation_bytes=(\d+) available_bytes=(\d+) "
            r"floor_bytes=(\d+) margin_bytes=(\d+) max_wait_ms=(\d+)",
            completed.stderr,
        )
        ok = (
            completed.returncode == 0
            and row.get("admitted") is False
            and row.get("error")
            == "Host RAM allocation admission wait expired before native allocation"
            and total > 0
            and floor == total + GIB
            and row.get("measured_before", total + 1) <= total
            and waited is not None
            and int(waited.group(2)) <= total
            and int(waited.group(3)) == floor
            and int(waited.group(4)) == 0
            and int(waited.group(5)) == max_wait
        )
        if max_wait:
            ok = ok and row.get("elapsed_ms", 0) >= 100
        else:
            ok = ok and row.get("elapsed_ms", 999) < 500
        recorder.check(name, ok, json.dumps(row, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--log",
        type=Path,
        help="also append every result line to this file (artifact root only)",
    )
    arguments = parser.parse_args()
    if os.name != "nt":
        raise SystemExit("This fixture exercises a Windows-only native gate")
    gate = extract_gate()
    log = None
    if arguments.log is not None:
        root = ensure_owned_root()
        log = require_owned(arguments.log)
        if log.parent != root / "checks":
            raise SystemExit("Log must stay under the artifact root checks directory")
        if log.exists():
            raise SystemExit(f"Refusing to overwrite existing evidence: {log}")
        log.parent.mkdir(parents=True, exist_ok=True)
    recorder = Recorder(log)
    recorder.emit(f"gate_function_sha256={hashlib.sha256(gate.encode()).hexdigest()}")
    recorder.emit(f"policy_header_sha256={assert_header_pin()}")
    gate_line, allocation_lines = assert_preallocation_order()
    recorder.emit(
        "preallocation_order=gate line "
        f"{gate_line + 1} before allocations lines "
        + ", ".join(str(index + 1) for index in allocation_lines)
    )
    recorder.emit(f"gate_cases=synthetic {len(synthetic_cases())}, real 5")
    scratch_root = ensure_owned_root() / "temp"
    scratch_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="physical-ram-pacing-", dir=scratch_root
    ) as temporary:
        scratch = require_owned(temporary)
        (scratch / "host-resource-admission-under-test.hpp").write_text(
            gate, encoding="utf-8"
        )
        environment = msvc_environment(scratch)
        compiler = environment["PATH"].split(os.pathsep)
        cl = next(
            Path(entry) / "cl.exe"
            for entry in compiler
            if (Path(entry) / "cl.exe").is_file()
        )
        recorder.emit(f"compiler={cl}")
        synthetic = compile_probe(
            cl, SYNTHETIC_PROBE, scratch, "synthetic-probe", environment
        )
        real = compile_probe(cl, REAL_PROBE, scratch, "real-probe", environment)
        child_environment = sanitized_environment(scratch)
        run_synthetic(recorder, synthetic, child_environment)
        run_real(recorder, real, child_environment)
    recorder.emit(
        json.dumps(
            {
                "checked": recorder.passed + recorder.failed,
                "passed": recorder.passed,
                "failed": recorder.failed,
            }
        )
    )
    return 0 if recorder.failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
