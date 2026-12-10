"""Pure aggregation and a known-data Windows child; no model or GPU execution."""

import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import windows_memory_census as census
from measure_model_commit import admission_root
from verify_persistent_allocations import read_probe_frame, synthetic_budget


class CensusContractTests(unittest.TestCase):
    def test_host_commit_uses_page_scaled_system_counters_not_GPU_or_process_private(
        self,
    ):
        def fill(pointer, size):
            value = ctypes.cast(
                pointer, ctypes.POINTER(census.PerformanceInformation)
            ).contents
            self.assertEqual(size, ctypes.sizeof(value))
            value.PageSize = 4096
            value.CommitTotal = 10
            value.CommitLimit = 40
            value.PhysicalTotal = 30
            value.PhysicalAvailable = 12
            return 1

        kernel = SimpleNamespace(K32GetPerformanceInfo=Mock(side_effect=fill))
        sample = census.host_memory_sample(kernel)
        self.assertEqual(sample["committed_bytes"], 40960)
        self.assertEqual(sample["commit_headroom_bytes"], 30 * 4096)
        self.assertEqual(sample["available_ram_bytes"], 12 * 4096)
        self.assertEqual(ctypes.sizeof(census.PerformanceInformation), 104)

    def test_failed_or_inconsistent_host_commit_metadata_is_unknown_not_zero(self):
        kernel = SimpleNamespace(K32GetPerformanceInfo=Mock(return_value=0))
        with self.assertRaises(OSError):
            census.host_memory_sample(kernel)

        def invalid(pointer, size):
            value = ctypes.cast(
                pointer, ctypes.POINTER(census.PerformanceInformation)
            ).contents
            value.PageSize = 4096
            value.CommitTotal = 50
            value.CommitLimit = 40
            value.PhysicalTotal = 30
            return 1

        kernel.K32GetPerformanceInfo.side_effect = invalid
        with self.assertRaises(ValueError):
            census.host_memory_sample(kernel)

    def test_probe_eof_and_invalid_frames_report_the_native_failure_not_a_JSON_error(
        self,
    ):
        process = Mock()
        process.poll.return_value = 1
        process.stdout.readline.return_value = ""
        missing = Path("nonexistent-native-fixture-stderr")
        with self.assertRaisesRegex(RuntimeError, "EOF during verify; exit=1"):
            read_probe_frame(process, "verify", [], missing)
        for line in ("invalid\n", "[]\n", '{"phase":"unexpected"}\n'):
            process.stdout.readline.return_value = line
            with self.assertRaises(RuntimeError):
                read_probe_frame(process, "verify", [], missing)
        process.stdout.readline.return_value = '{"phase":"verify","live_buffers":2}\n'
        self.assertEqual(
            read_probe_frame(process, "verify", [], missing)["live_buffers"], 2
        )

    def test_smaller_synthetic_payload_keeps_the_full_admission_cushion(self):
        for unit in (64, 128, 256, 512):
            budget = synthetic_budget(unit)
            self.assertEqual(budget["total_bytes"], 2 * unit * 2**20)
            self.assertEqual(
                budget["minimum_ram_commit_bytes"] - budget["total_bytes"], 2 * 2**30
            )
            self.assertEqual(
                budget["minimum_free_gpu_bytes"] - budget["total_bytes"], 2**30
            )
        for invalid in (True, 0, 16, 1024):
            with self.assertRaises(ValueError):
                synthetic_budget(invalid)

    def test_admission_root_is_discovered_from_owned_guard_report_not_the_D_root(self):
        owner = Path.cwd().resolve()
        report = owner / "benchmarks/task/managed-run/result.json"
        status = {
            "load_memory_guard": {"model": "registered-model", "report": str(report)}
        }
        self.assertEqual(
            admission_root(status, "registered-model", owner), report.parent.parent
        )
        self.assertIsNone(admission_root(status, "another-model", owner))
        with self.assertRaises(ValueError):
            admission_root(
                {
                    "load_memory_guard": {
                        "model": "registered-model",
                        "report": str(owner.parent / "outside/result.json"),
                    }
                },
                "registered-model",
                owner,
            )

    def test_mapped_committed_extent_is_not_counted_as_private_commit_charge(self):
        rows = [
            {
                "regions": [
                    {"state": census.COMMIT, "type": census.MAPPED, "bytes": 16 * 2**20}
                ],
                "allocation_info": {
                    "supported": True,
                    "kinds": {"MappedDataFile": True},
                    "commit_charge_bytes": 0,
                },
            },
            {
                "regions": [
                    {
                        "state": census.COMMIT,
                        "type": census.PRIVATE,
                        "bytes": 8 * 2**20,
                    },
                    {
                        "state": census.RESERVE,
                        "type": census.PRIVATE,
                        "bytes": 24 * 2**20,
                    },
                ],
                "allocation_info": {
                    "supported": True,
                    "kinds": {"Private": True},
                    "commit_charge_bytes": 8 * 2**20,
                },
            },
        ]
        result = census.summarize(rows)
        self.assertEqual(result["committed_virtual_extent_bytes"]["mapped"], 16 * 2**20)
        self.assertEqual(result["allocation_charge_sum_bytes"], 8 * 2**20)
        self.assertEqual(result["allocations_with_unknown_charge"], 0)

    def test_unavailable_charge_remains_unknown_not_a_driver_or_zero_measurement(self):
        result = census.summarize(
            [
                {
                    "regions": [
                        {"state": census.COMMIT, "type": census.PRIVATE, "bytes": 1024}
                    ],
                    "allocation_info": {"supported": False},
                }
            ]
        )
        self.assertEqual(result["allocations_with_unknown_charge"], 1)
        self.assertEqual(result["allocation_commit_charge_bytes"], {})

    def test_windows_x64_structure_sizes_and_named_region_flags(self):
        if ctypes.sizeof(ctypes.c_void_p) != 8:
            self.skipTest("64-bit ABI")
        self.assertEqual(ctypes.sizeof(census.BasicInformation), 48)
        self.assertEqual(ctypes.sizeof(census.RegionInformation), 32)
        self.assertEqual(ctypes.sizeof(census.SystemInformation), 48)
        info = census.RegionInformation()
        info.MappedDataFile = 1
        self.assertFalse(info.Private)
        self.assertTrue(info.MappedDataFile)
        self.assertEqual(info.Flags, 2)

    def test_changed_process_identity_is_refused_before_opening_an_inspection_handle(
        self,
    ):
        with patch.object(census.psutil, "Process") as process:
            process.return_value.create_time.return_value = 101.0
            with self.assertRaisesRegex(RuntimeError, "identity changed"):
                census.verify_identity(
                    {"pid": 123, "created": 100.0, "exe": "not-used", "argv": []}
                )

    def test_driver_counter_error_or_other_pid_is_unknown_and_never_aggregated_as_zero(
        self,
    ):
        identity = {"pid": 123, "created": 100.0, "exe": "fixture", "argv": []}
        with (
            patch.object(census, "verify_identity"),
            patch.object(census.subprocess, "run") as run,
        ):
            run.return_value = Mock(returncode=1, stderr="Counter unavailable")
            self.assertFalse(census.gpu_process_memory(identity)["available"])
            run.return_value = Mock(
                returncode=0,
                stdout=json.dumps(
                    [
                        {
                            "instance": "pid_999_luid_0x1_phys_0",
                            "path": "fixture",
                            "value": 1,
                            "status": 0,
                        }
                    ]
                ),
            )
            self.assertFalse(census.gpu_process_memory(identity)["available"])

    def test_gpu_counter_query_is_hidden_scoped_to_the_exact_pid_and_reports_round_trip_time_only(
        self,
    ):
        identity = {"pid": 123, "created": 100.0, "exe": "fixture", "argv": []}
        rows = [
            {
                "instance": "pid_123_luid_0x1_phys_0",
                "path": "fixture",
                "value": 1024,
                "status": 0,
            }
        ]
        with (
            patch.object(census, "verify_identity") as verify,
            patch.object(
                census.subprocess,
                "run",
                return_value=Mock(returncode=0, stdout=json.dumps(rows)),
            ) as run,
            patch.object(census.time, "monotonic", side_effect=[10.0, 10.5]),
        ):
            result = census.gpu_process_memory(identity)
        self.assertTrue(result["available"])
        self.assertTrue(result["diagnostic_only"])
        self.assertEqual(result["query_timing"]["query_seconds"], 0.5)
        self.assertFalse(result["query_timing"]["proves_freshness"])
        self.assertIn(
            "not when the counter sample was acquired",
            result["query_timing"]["measures"],
        )
        argv = run.call_args.args[0]
        self.assertEqual(
            argv[:4], ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"]
        )
        self.assertIn("$target=123;", argv[4])
        self.assertIn("pid_${target}_*", argv[4])
        self.assertNotIn("$target=999", argv[4])
        self.assertEqual(
            run.call_args.kwargs["creationflags"],
            getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.assertEqual(run.call_args.kwargs["timeout"], 20)
        self.assertEqual(verify.call_count, 2)

    def test_identity_change_after_the_gpu_query_is_refused_instead_of_returning_gauges(
        self,
    ):
        identity = {"pid": 123, "created": 100.0, "exe": "fixture", "argv": []}
        with (
            patch.object(
                census,
                "verify_identity",
                side_effect=[
                    None,
                    RuntimeError("Memory census target identity changed"),
                ],
            ),
            patch.object(
                census.subprocess, "run", return_value=Mock(returncode=0, stdout="[]")
            ),
            patch.object(census.time, "monotonic", side_effect=[1.0, 1.1]),
        ):
            with self.assertRaisesRegex(RuntimeError, "identity changed"):
                census.gpu_process_memory(identity)

    def test_counter_timeout_and_launch_failure_are_unavailable_and_still_check_identity_afterwards(
        self,
    ):
        identity = {"pid": 123, "created": 100.0, "exe": "fixture", "argv": []}
        failures = (
            subprocess.TimeoutExpired(["powershell.exe"], 20),
            OSError("synthetic launch failure"),
        )
        for failure in failures:
            with (
                patch.object(census, "verify_identity") as verify,
                patch.object(census.subprocess, "run", side_effect=failure) as run,
                patch.object(census.time, "monotonic", side_effect=[5.0, 5.25]),
            ):
                result = census.gpu_process_memory(identity)
            self.assertFalse(result["available"])
            self.assertTrue(result["diagnostic_only"])
            self.assertNotIn("gauges", result)
            self.assertNotIn("raw", result)
            self.assertEqual(result["query_timing"]["query_seconds"], 0.25)
            self.assertFalse(result["query_timing"]["proves_freshness"])
            self.assertEqual(verify.call_count, 2)
            self.assertEqual(
                run.call_args.kwargs["creationflags"],
                getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertNotIn("synthetic launch failure", json.dumps(result))
            self.assertNotIn("Traceback", json.dumps(result))

    def test_post_query_identity_failure_is_not_swallowed_when_the_counter_query_fails(
        self,
    ):
        identity = {"pid": 123, "created": 100.0, "exe": "fixture", "argv": []}
        failures = (
            subprocess.TimeoutExpired(["powershell.exe"], 20),
            OSError("synthetic launch failure"),
        )
        for failure in failures:
            with (
                patch.object(
                    census,
                    "verify_identity",
                    side_effect=[
                        None,
                        RuntimeError("Memory census target identity changed"),
                    ],
                ),
                patch.object(census.subprocess, "run", side_effect=failure),
                patch.object(census.time, "monotonic", return_value=1.0),
            ):
                with self.assertRaisesRegex(RuntimeError, "identity changed"):
                    census.gpu_process_memory(identity)

    def test_empty_malformed_json_or_rows_are_unavailable_without_echoing_raw_output(
        self,
    ):
        identity = {"pid": 123, "created": 100.0, "exe": "fixture", "argv": []}
        responses = (
            "",
            "not-json",
            json.dumps({"instance": "pid_123_x"}),
            json.dumps([None]),
            json.dumps([{"instance": 123, "value": 1, "status": 0}]),
            json.dumps([{"instance": "pid_123_x", "value": "1", "status": 0}]),
            json.dumps([{"instance": "pid_123_x", "value": 1, "status": 9}]),
        )
        for stdout in responses:
            with (
                patch.object(census, "verify_identity") as verify,
                patch.object(
                    census.subprocess,
                    "run",
                    return_value=Mock(returncode=0, stdout=stdout),
                ),
                patch.object(census.time, "monotonic", return_value=1.0),
            ):
                result = census.gpu_process_memory(identity)
            self.assertFalse(result["available"])
            self.assertTrue(result["diagnostic_only"])
            self.assertNotIn("gauges", result)
            self.assertNotIn("raw", result)
            self.assertEqual(verify.call_count, 2)
            if stdout:
                self.assertNotIn(stdout, json.dumps(result))

    def test_empty_gauge_list_is_unavailable_not_a_zero_measurement(self):
        identity = {"pid": 123, "created": 100.0, "exe": "fixture", "argv": []}
        with (
            patch.object(census, "verify_identity"),
            patch.object(
                census.subprocess, "run", return_value=Mock(returncode=0, stdout="[]")
            ),
            patch.object(census.time, "monotonic", return_value=1.0),
        ):
            result = census.gpu_process_memory(identity)
        self.assertFalse(result["available"])
        self.assertEqual(result["gauges"], [])


CHILD = r"""
import ctypes,hashlib,json,mmap,psutil,sys
from pathlib import Path
kernel=ctypes.WinDLL('kernel32',use_last_error=True)
kernel.VirtualAlloc.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_uint32,ctypes.c_uint32]
kernel.VirtualAlloc.restype=ctypes.c_void_p
kernel.VirtualFree.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_uint32]
base=kernel.VirtualAlloc(None,32*2**20,0x2000,4)
if not base:raise ctypes.WinError(ctypes.get_last_error())
committed=kernel.VirtualAlloc(base+4*2**20,8*2**20,0x1000,4)
if not committed:raise ctypes.WinError(ctypes.get_last_error())
ctypes.memset(committed,0xA5,8*2**20)
path=Path(sys.argv[1])
with path.open('xb') as file:file.truncate(16*2**20)
with path.open('rb') as file,mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ) as mapped:
    def status():return {'allocation_base':base,'private_sha256':hashlib.sha256(ctypes.string_at(committed,8*2**20)).hexdigest(),
                         'mapped_sha256':hashlib.sha256(mapped).hexdigest(),'private_usage':psutil.Process().memory_info().private}
    print(json.dumps(status()),flush=True)
    for line in sys.stdin:
        if line.strip()=='quit':break
        print(json.dumps(status()),flush=True)
if not kernel.VirtualFree(base,0,0x8000):raise ctypes.WinError(ctypes.get_last_error())
"""


class NativeCensusTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows region/commit metadata API")
    def test_actual_reserved_private_and_read_only_mapping_are_distinguished_without_changing_data(
        self,
    ):
        with tempfile.TemporaryDirectory(
            prefix="memory-census-fixture-", dir=r"D:\Codex\strata\state\tmp"
        ) as directory:
            child = reader = None
            try:
                path = Path(directory) / "synthetic-region-map.bin"
                child = subprocess.Popen(
                    [sys.executable, "-B", "-c", CHILD, str(path)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    creationflags=0x08000000,
                )
                process = psutil.Process(child.pid)
                identity = {
                    "pid": child.pid,
                    "created": process.create_time(),
                    "exe": os.path.normcase(process.exe()),
                    "argv": process.cmdline(),
                }
                before = json.loads(child.stdout.readline())
                reader = census.WindowsMemoryCensus(identity)
                result = reader.snapshot()
                host = census.host_memory_sample()
                self.assertGreater(host["commit_limit_bytes"], 0)
                self.assertEqual(
                    host["commit_headroom_bytes"],
                    host["commit_limit_bytes"] - host["committed_bytes"],
                )
                self.assertEqual(host["committed_bytes"] % host["page_size_bytes"], 0)
                self.assertTrue(result["complete"])
                allocation = next(
                    g
                    for g in result["allocations"]
                    if g["allocation_base"] == before["allocation_base"]
                )
                self.assertEqual(
                    allocation["allocation_info"]["allocation_bytes"], 32 * 2**20
                )
                self.assertEqual(
                    allocation["allocation_info"]["commit_charge_bytes"], 8 * 2**20
                )
                mapped = next(
                    g
                    for g in result["allocations"]
                    if (g["mapped_file"] or {}).get("basename") == path.name
                )
                self.assertEqual(mapped["allocation_info"]["commit_charge_bytes"], 0)
                self.assertTrue(mapped["allocation_info"]["kinds"]["MappedDataFile"])
                self.assertGreaterEqual(
                    sum(
                        r["bytes"]
                        for r in mapped["regions"]
                        if r["state"] == census.COMMIT
                    ),
                    16 * 2**20,
                )
                child.stdin.write("hash\n")
                child.stdin.flush()
                after = json.loads(child.stdout.readline())
                for key in ("private_sha256", "mapped_sha256"):
                    self.assertEqual(before[key], after[key])
                self.assertFalse(result["reads_page_contents"])
                self.assertFalse(result["memory_or_process_mutations"])
                for bounds in (
                    {"maximum_regions": 0},
                    {"maximum_regions": True},
                    {"maximum_seconds": 0},
                ):
                    with self.assertRaises(ValueError):
                        reader.snapshot(**bounds)
                print(
                    json.dumps(
                        {
                            "reserved_allocation_bytes": 32 * 2**20,
                            "measured_private_commit_charge_bytes": 8 * 2**20,
                            "read_only_mapping_bytes": 16 * 2**20,
                            "mapped_private_commit_charge_bytes": 0,
                            "data_hashes_unchanged": True,
                            "regions_scanned": result["regions_scanned"],
                            "elapsed_seconds": result["elapsed_seconds"],
                        }
                    )
                )
                child.stdin.write("quit\n")
                child.stdin.flush()
                child.wait(timeout=15)
                self.assertEqual(child.returncode, 0, child.stderr.read())
                with self.assertRaises(psutil.NoSuchProcess):
                    reader.verify()
            finally:
                if reader:
                    reader.close()
                if child:
                    if child.poll() is None:
                        self.assertEqual(
                            psutil.Process(child.pid).create_time(), identity["created"]
                        )
                        child.terminate()
                        child.wait(timeout=15)
                    for stream in (child.stdin, child.stdout, child.stderr):
                        stream.close()


if __name__ == "__main__":
    unittest.main()
