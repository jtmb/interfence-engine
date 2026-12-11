"""NVIDIA adapter telemetry on Windows through the driver's NVML library.

Read-only: this module never initializes a CUDA context, loads a model or
changes driver settings. It reports the selected adapter's exact name, its
total VRAM and the PCI bus Windows uses for the matching GPU counters. The
adapter is identified by index in PCI bus order, the same order CUDA numbers
devices, and every value is refused rather than guessed when NVML is absent or
the call fails.

Only Windows is supported; importing the module does no I/O.
"""
import ctypes
import os

WINDOWS = os.name == 'nt'


class NvidiaTelemetryError(RuntimeError):
    """The selected NVIDIA adapter cannot be read; callers must refuse."""


class _PciInfo(ctypes.Structure):
    # nvmlPciInfo_t (library API v1): stable prefix, enough for the bus number.
    _fields_ = [
        ('busIdLegacy', ctypes.c_char * 16),
        ('domain', ctypes.c_uint),
        ('bus', ctypes.c_uint),
        ('device', ctypes.c_uint),
        ('pciDeviceId', ctypes.c_uint),
        ('pciSubSystemId', ctypes.c_uint),
        ('busId', ctypes.c_char * 32),
    ]


class _Memory(ctypes.Structure):
    _fields_ = [
        ('total', ctypes.c_ulonglong),
        ('free', ctypes.c_ulonglong),
        ('used', ctypes.c_ulonglong),
    ]


def parse_pci_bus_id(value):
    """Parse NVML's "domain:bus:device.function" bus id into (bus, device, function).

    Returns None for anything that is not that documented form. Callers refuse
    the adapter in that case; there is no weaker bus-only fallback, so a
    different function on the same bus can never supply the counters.
    """
    if not isinstance(value, str):
        return None
    value = value.strip()
    try:
        domain_text, bus_text, rest = value.split(':')
        device_text, function_text = rest.split('.')
        domain = int(domain_text, 16)
        bus = int(bus_text, 16)
        device = int(device_text, 16)
        function = int(function_text, 16)
    except (ValueError, AttributeError):
        return None
    if not (0 <= domain <= 0xFFFFFFFF and 0 <= bus <= 0xFF
            and 0 <= device <= 0x1F and 0 <= function <= 0x7):
        return None
    return bus, device, function


def address_matches(bus_number, device_number, function_number, bus, device=None, function=None):
    """The exact PCI match rule for GPU-counter binding.

    The bus number alone is never enough when device/function are known: a
    different function on the same bus must not supply another adapter's
    counters.
    """
    return (bus_number == bus
            and (device is None or device_number == device)
            and (function is None or function_number == function))


def luid_of_bus(bus, device=None, function=None):
    """The LUID of the display adapter at the exact PCI address.

    Uses D3DKMT's adapter address the same way the AMD reader does, so the
    Windows "GPU Adapter Memory(<luid>)" counters name this exact adapter. When
    the device and function are known they are compared too, so a different
    display adapter on the same bus number cannot supply the counters.
    """
    class AdapterInfo(ctypes.Structure):
        _fields_ = [('hAdapter', ctypes.c_uint), ('LowPart', ctypes.c_ulong),
                    ('HighPart', ctypes.c_long), ('NumOfSources', ctypes.c_ulong),
                    ('bPrecisePresentRegionsPreferred', ctypes.c_int)]

    class Enum2(ctypes.Structure):
        _fields_ = [('NumAdapters', ctypes.c_ulong), ('pAdapters', ctypes.POINTER(AdapterInfo))]

    class Query(ctypes.Structure):
        _fields_ = [('hAdapter', ctypes.c_uint), ('Type', ctypes.c_int),
                    ('pPrivateDriverData', ctypes.c_void_p), ('PrivateDriverDataSize', ctypes.c_uint)]

    class Address(ctypes.Structure):
        _fields_ = [('BusNumber', ctypes.c_uint), ('DeviceNumber', ctypes.c_uint),
                    ('FunctionNumber', ctypes.c_uint)]

    gdi = ctypes.WinDLL('gdi32')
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
        q = Query(a.hAdapter, 6, ctypes.cast(ctypes.pointer(addr), ctypes.c_void_p),
                  ctypes.sizeof(addr))
        if (found is None and gdi.D3DKMTQueryAdapterInfo(ctypes.byref(q)) == 0
                and address_matches(addr.BusNumber, addr.DeviceNumber, addr.FunctionNumber,
                                    bus, device, function)):
            found = (a.HighPart, a.LowPart)
        gdi.D3DKMTCloseAdapter(ctypes.byref(ctypes.c_uint(a.hAdapter)))
    return found



class _NvidiaWindows:
    """One NVIDIA card's identity, total VRAM and bus, with the AMD reader's interface."""

    def __init__(self, index=0):
        self.lib = self.handle = None
        self.bus = self.device = self.function = None
        self.label = self.total = None
        if not WINDOWS or type(index) is not int or index < 0:
            return
        try:
            self._open(index)
        except (AttributeError, OSError, ValueError):
            self.close()

    def _open(self, index):
        lib = ctypes.WinDLL('nvml.dll')
        lib.nvmlInit_v2.restype = ctypes.c_int
        lib.nvmlShutdown.restype = ctypes.c_int
        lib.nvmlDeviceGetCount_v2.argtypes = [ctypes.POINTER(ctypes.c_uint)]
        lib.nvmlDeviceGetCount_v2.restype = ctypes.c_int
        lib.nvmlDeviceGetHandleByIndex_v2.argtypes = [ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)]
        lib.nvmlDeviceGetHandleByIndex_v2.restype = ctypes.c_int
        lib.nvmlDeviceGetName.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint]
        lib.nvmlDeviceGetName.restype = ctypes.c_int
        lib.nvmlDeviceGetMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Memory)]
        lib.nvmlDeviceGetMemoryInfo.restype = ctypes.c_int
        lib.nvmlDeviceGetPciInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PciInfo)]
        lib.nvmlDeviceGetPciInfo.restype = ctypes.c_int
        self.lib = lib
        if lib.nvmlInit_v2() != 0:
            self.lib = None
            raise OSError('NVML initialization failed')
        count = ctypes.c_uint()
        if lib.nvmlDeviceGetCount_v2(ctypes.byref(count)) != 0 or count.value <= 0:
            raise OSError('No NVIDIA adapter reported by NVML')
        if index >= count.value:
            raise ValueError('NVIDIA adapter index out of range')
        handle = ctypes.c_void_p()
        if lib.nvmlDeviceGetHandleByIndex_v2(index, ctypes.byref(handle)) != 0 or not handle:
            raise ValueError('NVIDIA adapter handle unavailable')
        name = ctypes.create_string_buffer(96)
        if lib.nvmlDeviceGetName(handle, name, len(name)) != 0 or not name.value:
            raise ValueError('NVIDIA adapter name unavailable')
        memory = _Memory()
        if lib.nvmlDeviceGetMemoryInfo(handle, ctypes.byref(memory)) != 0 or memory.total <= 0:
            raise ValueError('NVIDIA adapter memory unavailable')
        pci = _PciInfo()
        if lib.nvmlDeviceGetPciInfo(handle, ctypes.byref(pci)) != 0:
            raise ValueError('NVIDIA adapter PCI information unavailable')
        self.handle = handle
        self.label = name.value.decode(errors='replace').strip()
        self.total = int(memory.total)
        raw_address = (pci.busId.decode(errors='replace').strip()
                       or pci.busIdLegacy.decode(errors='replace').strip())
        address = parse_pci_bus_id(raw_address)
        if address is None:
            # No bus-only fallback: an unreadable PCI address refuses the adapter
            # rather than matching a different function on the same bus.
            raise ValueError('NVIDIA adapter PCI bus id is unreadable')
        self.bus, self.device, self.function = address

    def close(self):
        handle, self.handle = self.handle, None
        lib, self.lib = self.lib, None
        if lib is not None:
            try:
                lib.nvmlShutdown()
            except (AttributeError, OSError):
                pass
        self.label = self.total = self.bus = None
        self.device = self.function = None

    def __del__(self):
        try:
            self.close()
        except Exception:  # noqa: BLE001 - interpreter shutdown returns handles to the OS
            pass

    def ok(self):
        return self.lib is not None and self.handle is not None

    def name(self):
        return self.label

    def _luid_of_bus(self, bus):
        return luid_of_bus(bus, self.device, self.function)
