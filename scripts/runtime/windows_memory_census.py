"""Read-only owned-process region/commit metadata. Never read pages or change memory."""

from collections import Counter
import ctypes
import datetime
import math
import os
from pathlib import PureWindowsPath
import subprocess
import json
import time

import psutil

COMMIT, RESERVE, FREE = 0x1000, 0x2000, 0x10000
PRIVATE, MAPPED, IMAGE = 0x20000, 0x40000, 0x1000000
TYPES = {PRIVATE: "private", MAPPED: "mapped", IMAGE: "image"}


class BasicInformation(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", ctypes.c_uint32),
        ("PartitionId", ctypes.c_uint16),
        ("RegionSize", ctypes.c_size_t),
        ("State", ctypes.c_uint32),
        ("Protect", ctypes.c_uint32),
        ("Type", ctypes.c_uint32),
    ]


class RegionKinds(ctypes.LittleEndianStructure):
    _fields_ = [
        (name, ctypes.c_uint32, 1)
        for name in (
            "Private",
            "MappedDataFile",
            "MappedImage",
            "MappedPageFile",
            "MappedPhysical",
            "DirectMapped",
        )
    ] + [("Reserved", ctypes.c_uint32, 26)]


class RegionKindUnion(ctypes.Union):
    _anonymous_ = ("bits",)
    _fields_ = [("Flags", ctypes.c_uint32), ("bits", RegionKinds)]


class RegionInformation(ctypes.Structure):
    _anonymous_ = ("kind",)
    _fields_ = [
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", ctypes.c_uint32),
        ("kind", RegionKindUnion),
        ("RegionSize", ctypes.c_size_t),
        ("CommitSize", ctypes.c_size_t),
    ]


class SystemInformation(ctypes.Structure):
    _fields_ = [
        ("architecture", ctypes.c_uint32),
        ("page_size", ctypes.c_uint32),
        ("minimum_address", ctypes.c_void_p),
        ("maximum_address", ctypes.c_void_p),
        ("active_processor_mask", ctypes.c_size_t),
        ("processor_count", ctypes.c_uint32),
        ("processor_type", ctypes.c_uint32),
        ("allocation_granularity", ctypes.c_uint32),
        ("processor_level", ctypes.c_uint16),
        ("processor_revision", ctypes.c_uint16),
    ]


class PerformanceInformation(ctypes.Structure):
    _fields_ = (
        [("cb", ctypes.c_uint32)]
        + [
            (name, ctypes.c_size_t)
            for name in (
                "CommitTotal",
                "CommitLimit",
                "CommitPeak",
                "PhysicalTotal",
                "PhysicalAvailable",
                "SystemCache",
                "KernelTotal",
                "KernelPaged",
                "KernelNonpaged",
                "PageSize",
            )
        ]
        + [
            (name, ctypes.c_uint32)
            for name in ("HandleCount", "ProcessCount", "ThreadCount")
        ]
    )


def host_memory_sample(kernel=None):
    """Read system-wide commitment, never substitute process-private/GPU usage."""
    if kernel is None:
        if os.name != "nt":
            raise OSError("Windows host memory metadata required")
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    query = kernel.K32GetPerformanceInfo
    query.argtypes = [ctypes.POINTER(PerformanceInformation), ctypes.c_uint32]
    query.restype = ctypes.c_int
    value = PerformanceInformation()
    value.cb = ctypes.sizeof(value)
    started = time.monotonic()
    if not query(ctypes.byref(value), value.cb):
        raise OSError("System-wide memory metadata unavailable")
    page = value.PageSize
    if (
        not page
        or page & (page - 1)
        or page > 2**30
        or not value.CommitLimit
        or not value.PhysicalTotal
        or (
            value.CommitTotal > value.CommitLimit
            or value.PhysicalAvailable > value.PhysicalTotal
        )
    ):
        raise ValueError("Invalid system-wide memory metadata; charge is unknown")
    return dict(
        at=time.monotonic(),
        query_seconds=time.monotonic() - started,
        page_size_bytes=page,
        committed_bytes=value.CommitTotal * page,
        commit_limit_bytes=value.CommitLimit * page,
        commit_headroom_bytes=(value.CommitLimit - value.CommitTotal) * page,
        physical_total_bytes=value.PhysicalTotal * page,
        available_ram_bytes=value.PhysicalAvailable * page,
        source="K32GetPerformanceInfo system-wide counters, not a sum of process/GPU charges",
    )


def verify_identity(identity):
    process = psutil.Process(identity["pid"])
    if (
        process.create_time() != identity["created"]
        or os.path.normcase(process.exe()) != os.path.normcase(identity["exe"])
        or process.cmdline() != identity["argv"]
    ):
        raise RuntimeError("Memory census target identity changed")
    return process


def summarize(groups):
    """Do not confuse mapped-view committed extent with process-private charge."""
    kinds = Counter()
    states = Counter()
    charges = Counter()
    unknown = 0
    for group in groups:
        for region in group["regions"]:
            states[str(region["state"])] += region["bytes"]
            if region["state"] == COMMIT:
                kinds[TYPES.get(region["type"], "unknown")] += region["bytes"]
        info = group["allocation_info"]
        if info.get("supported"):
            names = info["kinds"]
            category = next(
                (
                    name
                    for name in (
                        "Private",
                        "MappedDataFile",
                        "MappedImage",
                        "MappedPageFile",
                        "MappedPhysical",
                        "DirectMapped",
                    )
                    if names.get(name)
                ),
                "unknown",
            )
            charges[category] += info["commit_charge_bytes"]
        else:
            unknown += 1
    return dict(
        committed_virtual_extent_bytes=dict(kinds),
        virtual_state_extent_bytes=dict(states),
        allocation_commit_charge_bytes=dict(charges),
        allocation_charge_sum_bytes=sum(charges.values()),
        allocations_with_unknown_charge=unknown,
        caveat="Committed mapped-view extent is not private charge. Allocation CommitSize is private/COW charge, not residency. A non-atomic census does not attribute driver backing by itself.",
    )


class WindowsMemoryCensus:
    def __init__(self, identity):
        if os.name != "nt" or ctypes.sizeof(ctypes.c_void_p) != 8:
            raise OSError("A64-bit Windows metadata reader is required")
        self.identity = dict(identity)
        self.handle = None
        verify_identity(identity)
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        k = self.kernel
        handle = ctypes.c_void_p
        word = ctypes.c_uint32
        size = ctypes.c_size_t
        k.OpenProcess.argtypes = [word, ctypes.c_int, word]
        k.OpenProcess.restype = handle
        k.CloseHandle.argtypes = [handle]
        k.VirtualQueryEx.argtypes = [
            handle,
            handle,
            ctypes.POINTER(BasicInformation),
            size,
        ]
        k.VirtualQueryEx.restype = size
        k.GetNativeSystemInfo.argtypes = [ctypes.POINTER(SystemInformation)]
        system = SystemInformation()
        k.GetNativeSystemInfo(ctypes.byref(system))
        self.maximum_address = system.maximum_address
        if not self.maximum_address:
            raise OSError("Native user-address bound unavailable")
        k.GetProcessTimes.argtypes = [
            handle,
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.POINTER(ctypes.c_uint64),
        ]
        self.psapi = ctypes.WinDLL("psapi", use_last_error=True)
        self.psapi.GetMappedFileNameW.argtypes = [
            handle,
            handle,
            ctypes.c_wchar_p,
            word,
        ]
        self.psapi.GetMappedFileNameW.restype = word
        self.query_region = getattr(k, "QueryVirtualMemoryInformation", None)
        if self.query_region is None:
            self.memory = ctypes.WinDLL(
                "api-ms-win-core-memory-l1-1-4.dll", use_last_error=True
            )
            self.query_region = getattr(
                self.memory, "QueryVirtualMemoryInformation", None
            )
        if self.query_region:
            self.query_region.argtypes = [
                handle,
                handle,
                ctypes.c_int,
                ctypes.POINTER(RegionInformation),
                size,
                ctypes.POINTER(size),
            ]
        self.handle = k.OpenProcess(
            0x400 | 0x10, False, identity["pid"]
        )  # QUERY_INFORMATION | VM_READ only.
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            self.verify()
        except BaseException:
            self.close()
            raise

    def verify(self):
        process = verify_identity(self.identity)
        created = ctypes.c_uint64()
        exit_time = ctypes.c_uint64()
        kernel = ctypes.c_uint64()
        user = ctypes.c_uint64()
        if not self.kernel.GetProcessTimes(
            self.handle,
            ctypes.byref(created),
            ctypes.byref(exit_time),
            ctypes.byref(kernel),
            ctypes.byref(user),
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        actual = created.value / 10**7 - 11644473600
        if abs(actual - self.identity["created"]) > 0.001 or exit_time.value:
            raise RuntimeError(
                "Retained process handle no longer matches the live owned target"
            )
        return process

    def allocation_info(self, address):
        if not self.query_region:
            return dict(supported=False, reason="API unavailable")
        info = RegionInformation()
        returned = ctypes.c_size_t()
        if not self.query_region(
            self.handle,
            address,
            0,
            ctypes.byref(info),
            ctypes.sizeof(info),
            ctypes.byref(returned),
        ):
            return dict(
                supported=False,
                win32_error=ctypes.get_last_error(),
                reason="Allocation changed or query unavailable",
            )
        return dict(
            supported=True,
            allocation_base=info.AllocationBase,
            allocation_bytes=info.RegionSize,
            commit_charge_bytes=info.CommitSize,
            allocation_protect=info.AllocationProtect,
            kinds={
                n: bool(getattr(info, n))
                for n in (
                    "Private",
                    "MappedDataFile",
                    "MappedImage",
                    "MappedPageFile",
                    "MappedPhysical",
                    "DirectMapped",
                )
            },
        )

    def mapped_name(self, address):
        text = ctypes.create_unicode_buffer(2048)
        length = self.psapi.GetMappedFileNameW(self.handle, address, text, len(text))
        if not length:
            return dict(name=None, win32_error=ctypes.get_last_error())
        return dict(
            name=text.value,
            basename=PureWindowsPath(text.value).name,
            truncated=length >= len(text) - 1,
        )

    def snapshot(self, *, maximum_regions=100000, maximum_seconds=15):
        if type(maximum_regions) is not int or not 1 <= maximum_regions <= 200000:
            raise ValueError("Explicit bounded region count required")
        if (
            type(maximum_seconds) not in (float, int)
            or not math.isfinite(maximum_seconds)
            or not 0 < maximum_seconds <= 60
        ):
            raise ValueError("Explicit bounded scan duration required")
        started = time.monotonic()
        process = self.verify()
        before = process.memory_info()._asdict()
        groups = {}
        address = 0
        scanned = 0
        complete = False
        while scanned < maximum_regions:
            if time.monotonic() - started > maximum_seconds:
                break
            region = BasicInformation()
            got = self.kernel.VirtualQueryEx(
                self.handle, address, ctypes.byref(region), ctypes.sizeof(region)
            )
            if not got:
                error = ctypes.get_last_error()
                if error == 87 and address >= self.maximum_address:
                    complete = True
                    break
                raise OSError(
                    error, "VirtualQueryEx failed before the end of user address space"
                )
            scanned += 1
            base = region.BaseAddress or 0
            end = base + region.RegionSize
            if region.RegionSize == 0 or base > address or end <= address:
                raise RuntimeError(
                    "Non-progressing/inconsistent memory-region enumeration"
                )
            if region.State != FREE:
                allocation = region.AllocationBase or base
                group = groups.setdefault(
                    allocation,
                    dict(
                        allocation_base=allocation,
                        regions=[],
                        allocation_info=None,
                        mapped_file=None,
                    ),
                )
                group["regions"].append(
                    dict(
                        address=base,
                        bytes=region.RegionSize,
                        state=region.State,
                        protect=region.Protect,
                        type=region.Type,
                    )
                )
                if group["allocation_info"] is None:
                    group["allocation_info"] = self.allocation_info(base)
                if group["mapped_file"] is None and region.Type in (MAPPED, IMAGE):
                    group["mapped_file"] = self.mapped_name(base)
            address = end
            if address > self.maximum_address:
                complete = True
                break
        after = self.verify().memory_info()._asdict()
        rows = list(groups.values())
        summary = summarize(rows)
        return dict(
            observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            identity=self.identity,
            elapsed_seconds=time.monotonic() - started,
            complete=complete,
            regions_scanned=scanned,
            process_memory_before=before,
            process_memory_after=after,
            summary=summary,
            allocations=rows,
            query_access_mask=0x410,
            reads_page_contents=False,
            memory_or_process_mutations=False,
            private_usage_minus_queried_allocation_charge_before=before["private"]
            - summary["allocation_charge_sum_bytes"],
            limitations="Live non-atomic metadata only. No anonymous allocation is labeled driver/weights without independent evidence; unsupported charges remain unknown.",
        )

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def gpu_process_memory(identity):
    """Read PID-scoped Windows GPU gauges as diagnostics only; absence/error is unknown, never zero.

    The returned query timing is the PowerShell round trip, not when a counter
    sample was acquired, and it proves nothing about freshness. The gauges are
    never a guard input and never a live RAM/VRAM reading. Counter timeout,
    launch failure, empty/malformed JSON and malformed rows are unavailable
    diagnostics, but the post-query process identity check always runs and its
    failure is never swallowed.
    """
    verify_identity(identity)
    pid = identity["pid"]
    if type(pid) is not int or pid <= 0:
        raise ValueError("Positive exact PID required")
    script = f"""$ErrorActionPreference='Stop'; $target={pid};
    $paths=@("\\GPU Process Memory(pid_${{target}}_*)\\Dedicated Usage","\\GPU Process Memory(pid_${{target}}_*)\\Shared Usage","\\GPU Process Memory(pid_${{target}}_*)\\Total Committed");
    $samples=(Get-Counter -Counter $paths -MaxSamples 1).CounterSamples;
    $rows=@(); foreach($sample in $samples) {{ $rows+=@{{path=$sample.Path;instance=$sample.InstanceName;value=$sample.CookedValue;status=$sample.Status}} }};
    ConvertTo-Json -InputObject $rows -Depth 3 -Compress"""
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    started = time.monotonic()
    result = query_failure = None
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=creationflags,
        )
    except subprocess.TimeoutExpired:
        query_failure = "PowerShell counter query timed out"
    except OSError:
        query_failure = "PowerShell counter query could not be launched"
    query_timing = dict(
        query_seconds=time.monotonic() - started,
        proves_freshness=False,
        measures="PowerShell query round trip only, not when the counter sample was acquired",
    )
    verify_identity(identity)
    if query_failure:
        return dict(
            available=False,
            reason=query_failure,
            diagnostic_only=True,
            query_timing=query_timing,
        )
    if result.returncode:
        return dict(
            available=False,
            reason="PowerShell counter query failed",
            counter_process_exit=result.returncode,
            diagnostic_only=True,
            query_timing=query_timing,
        )
    try:
        rows = json.loads(result.stdout)
        if not isinstance(rows, list) or len(rows) > 128:
            raise ValueError("Unexpected GPU gauge response size")
        expected = "pid_" + str(pid) + "_"
        for row in rows:
            if (
                not isinstance(row, dict)
                or not isinstance(row.get("instance"), str)
                or not row["instance"].lower().startswith(expected)
                or row.get("status") not in (0, 1)
                or type(row.get("value")) not in (float, int)
                or not math.isfinite(row["value"])
                or row["value"] < 0
            ):
                raise ValueError("Invalid/incomplete PID-scoped GPU gauge")
    except (ValueError, TypeError, KeyError):
        return dict(
            available=False,
            reason="Unavailable or invalid PID-scoped GPU gauge response",
            diagnostic_only=True,
            query_timing=query_timing,
        )
    return dict(
        available=bool(rows),
        gauges=rows,
        diagnostic_only=True,
        query_timing=query_timing,
        caveat="GPU commitments and process PrivateUsage can overlap; do not sum them as separate charges or infer native allocation ownership from a gauge alone. Diagnostic only: never a guard input and never live RAM/VRAM.",
    )
