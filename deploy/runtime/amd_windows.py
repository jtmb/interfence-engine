"""Windows AMD telemetry backport; no engine initialization or tuning.

Adapted from JordanDWalters/Strata PR 3682, f1a95ecc, telemetry blob
d9da83fd94a400268f3d95e594efbc65d57564f2. Original Strata MIT license applies.
Source: https://github.com/Niko1221/Strata/pull/3682
"""
# MIT License
# 
# Copyright (c) 2026 Niko1221 and the Strata contributors
# 
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
# 
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
# 
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

import ctypes
import os

# ------------------------------------------------------------------------------------------------ AMD (Windows)
WINDOWS = os.name == "nt"

# ADL's PMLog sensor ids (ADLSensorType in the ADL SDK's adl_defines.h), first supported one wins.  Checked on a
# Radeon 8060S (Strix Halo, driver 32.0.31041.1004) against a prompt: activity 6 -> 85-96 %, the graphics temperature
# 48 -> 53-81 C, ASIC power 45 -> 80-110 W (the whole APU; GFX power alone 4 -> 22-31 W).  Power is the board's where
# the card reports it (73: an RX 7900 XTX does, and has neither 23 nor 30 - #1434's review), else ASIC power, the
# counterpart of NVML's board power on an APU, whose CPU, GPU and memory share that package (the 8060S has no 73).
ADL_UTIL = (19,)                    # PMLOG_INFO_ACTIVITY_GFX
ADL_TEMP = (28, 8, 27, 29)          # PMLOG_TEMPERATURE_GFX, _EDGE, _HOTSPOT, _SOC
ADL_POWER = (73, 23, 30)            # PMLOG_BOARD_POWER, PMLOG_ASIC_POWER, PMLOG_GFX_POWER
ADL_BUS_SPEED, ADL_BUS_LANES = 40, 41       # PMLOG_BUS_SPEED / PMLOG_BUS_LANES

# Windows' own PCIe link values for a started PCI device: the DEVPKEY_PciDevice_* property set
# {3AB22E31-8264-4B4E-9AF5-A8D2D8E33E62}, pids current speed 9, current width 10, maximum speed 11 (verified on
# an R9700 against Get-PnpDeviceProperty).  #2614 (RX 7900 XTX) and our RDNA4 test PC have both seen ADL's PMLog
# BUS_SPEED sit a generation under the link Windows reports, so the OS values come first and the PMLog channels
# only back them up.
PCI_SET = (0x3AB22E31, 0x8264, 0x4B4E, (0x9A, 0xF5, 0xA8, 0xD2, 0xD8, 0xE3, 0x3E, 0x62))
PCI_SPEED, PCI_WIDTH, PCI_SPEED_MAX = 9, 10, 11


def _valid_gen(value):
    """A PCIe generation (1..6), or None for anything else."""
    return value if isinstance(value, int) and 1 <= value <= 6 else None


def _valid_lanes(value):
    """A PCIe link width (1..256 lanes), or None for anything else."""
    return value if isinstance(value, int) and 1 <= value <= 256 else None


def adl_pick(sensors: dict, ids):
    """The value of the first of `ids` the card supports (`sensors`: {sensor id: value} of the supported ones)."""
    return next((sensors[i] for i in ids if i in sensors), None)


def luid_instance(high: int, low: int) -> str:
    """The instance name Windows' GPU counters give an adapter LUID ("luid_0x00000000_0x000179e6_phys_0")."""
    return f"luid_0x{high & 0xFFFFFFFF:08x}_0x{low & 0xFFFFFFFF:08x}_phys_0"


class _AmdWindows:
    """An AMD card's readings on Windows, with _Nvml's interface: load, temperature and power from the PMLog sensors
    of the driver's ADL library (atiadlxx.dll, part of every Adrenalin install), the memory size from ADL, the
    memory in use from the OS counter "\\GPU Adapter Memory(<luid>)\\Dedicated Usage" (pdh.dll) - its adapter found
    by PCI bus through D3DKMT - and the PCIe link from the card's own device properties (cfgmgr32), with ADL's PMLog
    link channels as the fallback.  (ADL's own VRAM-usage call reads nonsense on a Strix Halo.)  `index`: the AMD
    cards in PCI bus order, as HIP numbers them."""

    class _AdapterInfo(ctypes.Structure):
        _fields_ = [("iSize", ctypes.c_int), ("iAdapterIndex", ctypes.c_int), ("strUDID", ctypes.c_char * 256),
                    ("iBusNumber", ctypes.c_int), ("iDeviceNumber", ctypes.c_int), ("iFunctionNumber", ctypes.c_int),
                    ("iVendorID", ctypes.c_int), ("strAdapterName", ctypes.c_char * 256),
                    ("strDisplayName", ctypes.c_char * 256), ("iPresent", ctypes.c_int), ("iExist", ctypes.c_int),
                    ("strDriverPath", ctypes.c_char * 256), ("strDriverPathExt", ctypes.c_char * 256),
                    ("strPNPString", ctypes.c_char * 256), ("iOSDisplayIndex", ctypes.c_int)]

    class _MemInfo2(ctypes.Structure):
        _fields_ = [("iMemorySize", ctypes.c_longlong), ("strMemoryType", ctypes.c_char * 256),
                    ("iMemoryBandwidth", ctypes.c_longlong), ("iHyperMemorySize", ctypes.c_longlong),
                    ("iInvisibleMemorySize", ctypes.c_longlong), ("iVisibleMemorySize", ctypes.c_longlong)]

    class _PdhValue(ctypes.Structure):
        _fields_ = [("CStatus", ctypes.c_ulong), ("largeValue", ctypes.c_longlong)]

    class _Key(ctypes.Structure):
        """DEVPROPKEY as cfgmgr32 takes it: the property-set GUID and the property id in one struct."""
        class _Guid(ctypes.Structure):
            _fields_ = [("d1", ctypes.c_ulong), ("d2", ctypes.c_ushort), ("d3", ctypes.c_ushort),
                        ("d4", ctypes.c_ubyte * 8)]
        _fields_ = [("fmtid", _Guid), ("pid", ctypes.c_ulong)]

    _MALLOC = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_int)
    _malloc = None                  # ADL allocates through this; kept alive with the class

    def __init__(self, index=0):
        self.adl = self.ctx = self.adapter = self._lib = None
        self.bus = self.label = self.total = self.pnp = None
        self.pdh = self.query = self.counter = None
        try:
            self._open_adl(index)
        except (AttributeError, OSError, ValueError):
            self.adl = None
        if self.adl is not None:
            try:
                self._open_counter()
            except (AttributeError, OSError, ValueError):
                self.pdh = None
        if not self.ok():
            self.close()            # a reader that reads nothing holds nothing (an ADL context made before it failed)

    def close(self):
        """Give back the ADL context and the PDH query (both are OS handles: #1434's review saw +2 per reader that
        was never closed).  Safe to call again; a closed reader reads nothing."""
        q, self.query, self.counter = self.query, None, None
        if q is not None and self.pdh is not None:
            try:
                self.pdh.PdhCloseQuery(q)
            except OSError:
                pass
        ctx, self.ctx = self.ctx, None
        if ctx is not None and self._lib is not None:
            try:
                self._lib.ADL2_Main_Control_Destroy(ctx)
            except (AttributeError, OSError):
                pass
        self.adl = self.adapter = None

    def __del__(self):
        try:
            self.close()
        except Exception:  # noqa: BLE001 - interpreter shutdown: the OS takes the handles back anyway
            pass

    def _open_adl(self, index):
        self.adl = self._lib = ctypes.CDLL("atiadlxx.dll")
        if _AmdWindows._malloc is None:
            crt_malloc = ctypes.CDLL("msvcrt").malloc
            crt_malloc.restype = ctypes.c_void_p
            _AmdWindows._malloc = self._MALLOC(lambda n: crt_malloc(ctypes.c_size_t(n)))
        ctx = ctypes.c_void_p()
        if self.adl.ADL2_Main_Control_Create(self._malloc, 1, ctypes.byref(ctx)) != 0:
            self.adl = None
            return
        self.ctx = ctx
        n = ctypes.c_int()
        if self.adl.ADL2_Adapter_NumberOfAdapters_Get(self.ctx, ctypes.byref(n)) != 0 or n.value <= 0:
            self.adl = None
            return
        infos = (self._AdapterInfo * n.value)()
        if self.adl.ADL2_Adapter_AdapterInfo_Get(self.ctx, infos, ctypes.sizeof(infos)) != 0:
            self.adl = None
            return
        cards = {}                  # ADL lists one entry per display output: one card per PCI bus
        for a in infos:
            if a.iVendorID == 1002 and a.iExist and a.iBusNumber not in cards:
                cards[a.iBusNumber] = a
        ordered = [cards[b] for b in sorted(cards)]
        if not 0 <= index < len(ordered):
            self.adl = None
            return
        a = ordered[index]
        self.adapter, self.bus = a.iAdapterIndex, a.iBusNumber
        self.label = a.strAdapterName.decode(errors="replace").strip() or "AMD Radeon"
        self.pnp = a.strPNPString.decode(errors="replace").strip() or None
        m = self._MemInfo2()
        if self.adl.ADL2_Adapter_MemoryInfo2_Get(self.ctx, self.adapter, ctypes.byref(m)) == 0 and m.iMemorySize > 0:
            self.total = m.iMemorySize

    def _luid_of_bus(self, bus):
        """The LUID of the display adapter on PCI bus `bus` (D3DKMTEnumAdapters2 + KMTQAITYPE_ADAPTERADDRESS)."""
        class AdapterInfo(ctypes.Structure):
            _fields_ = [("hAdapter", ctypes.c_uint), ("LowPart", ctypes.c_ulong), ("HighPart", ctypes.c_long),
                        ("NumOfSources", ctypes.c_ulong), ("bPrecisePresentRegionsPreferred", ctypes.c_int)]

        class Enum2(ctypes.Structure):
            _fields_ = [("NumAdapters", ctypes.c_ulong), ("pAdapters", ctypes.POINTER(AdapterInfo))]

        class Query(ctypes.Structure):
            _fields_ = [("hAdapter", ctypes.c_uint), ("Type", ctypes.c_int),
                        ("pPrivateDriverData", ctypes.c_void_p), ("PrivateDriverDataSize", ctypes.c_uint)]

        class Address(ctypes.Structure):
            _fields_ = [("BusNumber", ctypes.c_uint), ("DeviceNumber", ctypes.c_uint), ("FunctionNumber", ctypes.c_uint)]

        gdi = ctypes.WinDLL("gdi32")
        e = Enum2()
        if gdi.D3DKMTEnumAdapters2(ctypes.byref(e)) != 0 or not e.NumAdapters:
            return None
        arr = (AdapterInfo * e.NumAdapters)()
        e.pAdapters = arr
        if gdi.D3DKMTEnumAdapters2(ctypes.byref(e)) != 0:
            return None
        found = None
        for a in arr[:e.NumAdapters]:
            addr = Address()
            q = Query(a.hAdapter, 6, ctypes.cast(ctypes.pointer(addr), ctypes.c_void_p), ctypes.sizeof(addr))
            if found is None and gdi.D3DKMTQueryAdapterInfo(ctypes.byref(q)) == 0 and addr.BusNumber == bus:
                found = (a.HighPart, a.LowPart)
            gdi.D3DKMTCloseAdapter(ctypes.byref(ctypes.c_uint(a.hAdapter)))
        return found

    def _open_counter(self):
        luid = self._luid_of_bus(self.bus)
        if luid is None:
            return
        self.pdh = ctypes.WinDLL("pdh")
        q, c = ctypes.c_void_p(), ctypes.c_void_p()
        path = f"\\GPU Adapter Memory({luid_instance(*luid)})\\Dedicated Usage"
        if self.pdh.PdhOpenQueryW(None, None, ctypes.byref(q)) != 0:
            self.pdh = None
            return
        if self.pdh.PdhAddEnglishCounterW(q, ctypes.c_wchar_p(path), None, ctypes.byref(c)) != 0:
            self.pdh.PdhCloseQuery(q)
            self.pdh = None
            return
        self.query, self.counter = q, c

    def ok(self):
        return self.adl is not None and self.adapter is not None

    def name(self):
        return self.label

    def _sensors(self):
        buf = (ctypes.c_int * (1 + 2 * 256))()          # ADLPMLogDataOutput: int size; {int supported, value}[256]
        if self.adl.ADL2_New_QueryPMLogData_Get(self.ctx, self.adapter, buf) != 0:
            return {}
        return {i: buf[2 + 2 * i] for i in range(256) if buf[1 + 2 * i]}

    def _mem_used(self):
        if self.counter is None or self.pdh.PdhCollectQueryData(self.query) != 0:
            return None
        v = self._PdhValue()
        if self.pdh.PdhGetFormattedCounterValue(self.counter, 0x00000400, None, ctypes.byref(v)) != 0:  # PDH_FMT_LARGE
            return None
        return v.largeValue if v.CStatus in (0, 1) else None   # PDH_CSTATUS_VALID_DATA / _NEW_DATA

    def _pci_props(self) -> dict:
        """What Windows itself says about this card's PCIe link: the current speed and width and the maximum
        speed, from the device properties (cfgmgr32 CM_Get_DevNode_PropertyW, DEVPKEY_PciDevice_*).  The device
        is the one ADL names by its PnP instance string, so a disconnected phantom instance of the same card
        model cannot be picked (#2614 saw one carry an old link value).  {} off Windows or when nothing reads."""
        if not self.pnp:
            return {}
        try:
            cm = ctypes.WinDLL("cfgmgr32")
        except (AttributeError, OSError):
            return {}

        def prop(pid):
            key = self._Key()
            key.fmtid.d1, key.fmtid.d2, key.fmtid.d3 = PCI_SET[0], PCI_SET[1], PCI_SET[2]
            key.fmtid.d4 = PCI_SET[3]
            key.pid = pid
            kind, value = ctypes.c_ulong(), ctypes.c_uint()
            size = ctypes.c_ulong(ctypes.sizeof(value))
            if cm.CM_Get_DevNode_PropertyW(dev, ctypes.byref(key), ctypes.byref(kind),
                                           ctypes.cast(ctypes.byref(value), ctypes.c_void_p),
                                           ctypes.byref(size), ctypes.c_uint(0)) != 0 or size.value != 4:
                return None
            return value.value

        dev = ctypes.c_uint()
        if cm.CM_Locate_DevNodeW(ctypes.byref(dev), ctypes.c_wchar_p(self.pnp), ctypes.c_uint(0)) != 0:
            return {}
        return {"gen": prop(PCI_SPEED), "width": prop(PCI_WIDTH), "speed_max": prop(PCI_SPEED_MAX)}

    def _link(self, sensors: dict) -> dict:
        """The PCIe tile's readings, following the same conservative rule as the Linux reader (#1733): never
        claim a wider or faster link than is known.  The OS values come first, because #2614's RX 7900 XTX and
        our RDNA4 PC have both seen ADL's PMLog BUS_SPEED (40) sit generations under the link Windows reports;
        a current speed above its own capability is clamped to it, and PMLog's 40/41 fill in only where a
        property is missing.  For the width the **smaller** of the OS value and PMLog's lanes wins: #2614 saw a
        device property report the card's wiring (x16) over a narrower negotiated link (x4 in a slot), while
        PMLog's lane count agreed with the slot."""
        os_link = self._pci_props()
        gen = _valid_gen(os_link.get("gen"))
        gen_max = _valid_gen(os_link.get("speed_max"))
        width = _valid_lanes(os_link.get("width"))
        if gen is not None and gen_max is not None and gen > gen_max:
            gen = gen_max
        pm_gen, pm_lanes = _valid_gen(sensors.get(ADL_BUS_SPEED)), _valid_lanes(sensors.get(ADL_BUS_LANES))
        if gen is None and pm_gen is not None and (gen_max is None or pm_gen <= gen_max):
            gen = pm_gen
        if gen_max is None:
            gen_max = gen                        # as on Linux: only the negotiated link is known
        lanes = [w for w in (width, pm_lanes) if w is not None]
        return {"pcie_gen": gen, "pcie_gen_max": gen_max, "pcie_width": min(lanes) if lanes else None}

    def read(self):
        if not self.ok():
            return {}
        try:
            s = self._sensors()
            used = self._mem_used()
            link = self._link(s)
        except (AttributeError, OSError):
            return {}
        util, temp, power = adl_pick(s, ADL_UTIL), adl_pick(s, ADL_TEMP), adl_pick(s, ADL_POWER)
        return {"util": util, "mem_used": used, "mem_total": self.total if used is not None else None,
                "temp": float(temp) if temp is not None else None,
                "power": float(power) if power is not None else None, "power_limit": None, **link}



