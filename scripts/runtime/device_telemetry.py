"""Adapter-neutral device telemetry for guarded admission.

The reviewed guard ``Policy`` in ``qwen36_allocation_guard`` is unchanged. This
module adds the one missing piece for an NVIDIA route: an identity-checked
reader that produces the same sample shape the Policy already validates, so a
CUDA admission cannot silently read an AMD adapter (or no adapter at all).

Rules:

* The selected identity says which vendor, exact adapter name and backend
  device a profile is bound to. A mismatch refuses; it is never resolved by
  renaming a device string.
* Missing, non-finite, stale, future, negative or inconsistent samples refuse.
* Importing the module does no I/O and initializes no GPU.
"""
import ctypes
from dataclasses import dataclass
import math
import time

from amd_windows import _AmdWindows, luid_instance

SCHEMA = 1
MAX_AGE = 1.0
BACKEND_DEVICES = {'amd': ('Vulkan0', 'HIP0'), 'nvidia': ('CUDA0',)}
SAMPLE_FIELDS = (
    'available_ram', 'committed', 'commit_limit', 'gpu_dedicated',
    'gpu_shared', 'gpu_total', 'pages_input', 'pages_output', 'at',
)


class AdapterError(RuntimeError):
    """The declared adapter cannot be measured; the caller must refuse."""


@dataclass(frozen=True)
class AdapterIdentity:
    """Which exact adapter a profile is bound to, by declared capability."""
    vendor: str
    name: str
    backend_device: str
    index: int = 0

    def __post_init__(self):
        if self.vendor not in BACKEND_DEVICES:
            raise AdapterError('vendor must be one of ' + repr(tuple(BACKEND_DEVICES)))
        if not isinstance(self.name, str) or not self.name.strip():
            raise AdapterError('adapter name must be non-empty')
        if self.backend_device not in BACKEND_DEVICES[self.vendor]:
            raise AdapterError('backend device ' + repr(self.backend_device) +
                               ' does not belong to vendor ' + repr(self.vendor))
        if type(self.index) is not int or self.index < 0:
            raise AdapterError('adapter index must be a non-negative integer')

    def to_json(self):
        return {'schema': SCHEMA, 'vendor': self.vendor, 'name': self.name,
                'backend_device': self.backend_device, 'index': self.index}

    @classmethod
    def from_json(cls, document):
        if not isinstance(document, dict) or document.get('schema') != SCHEMA:
            raise AdapterError('unsupported adapter identity document')
        allowed = {'schema', 'vendor', 'name', 'backend_device', 'index'}
        extra = sorted(set(document) - allowed)
        if extra:
            raise AdapterError('unknown adapter identity fields: ' + repr(extra))
        return cls(vendor=document['vendor'], name=document['name'],
                   backend_device=document['backend_device'], index=document.get('index', 0))


def bind_adapter(identity, adapter):
    """Validate an already-open adapter against the declared identity.

    Pure with respect to hardware: callers (and tests) pass any object with the
    reviewed reader interface. Returns the adapter LUID string used by the
    Windows GPU counters.
    """
    try:
        ok = adapter.ok()
        total = adapter.total
        name = adapter.name()
        bus = adapter.bus
    except (AttributeError, OSError, ValueError) as error:
        raise AdapterError('adapter telemetry unavailable: ' + str(error)) from error
    if not ok or not total:
        raise AdapterError('declared adapter is not readable')
    if name != identity.name:
        raise AdapterError("selected adapter identity differs: expected '" + identity.name +
                           "', observed '" + str(name) + "'")
    luid = adapter._luid_of_bus(bus)
    if luid is None:
        raise AdapterError('cannot match the adapter LUID to a Windows GPU counter')
    return dict(name=name, total=int(total), bus=bus, luid=luid_instance(*luid))


def open_adapter(identity, factory=None):
    """Open the declared adapter through its vendor reader and validate it."""
    if factory is None:
        def factory(vendor, index):
            if vendor == 'amd':
                return _AmdWindows(index)
            from nvidia_windows import _NvidiaWindows
            return _NvidiaWindows(index)
    adapter = factory(identity.vendor, identity.index)
    try:
        bound = bind_adapter(identity, adapter)
    except BaseException:
        adapter.close()
        raise
    return adapter, bound


def validate_sample(sample, identity, now):
    """Validate a guard sample against the declared adapter. Returns the sample."""
    if not isinstance(sample, dict):
        raise AdapterError('telemetry sample must be an object')
    for key in SAMPLE_FIELDS:
        value = sample.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise AdapterError('required telemetry invalid/missing: ' + key)
    if sample.get('gpu_adapter') != identity.name:
        raise AdapterError("telemetry came from '" + str(sample.get('gpu_adapter')) +
                           "'; the profile is bound to '" + identity.name + "'")
    if now - sample['at'] > MAX_AGE or sample['at'] > now + 0.01:
        raise AdapterError('stale/future telemetry')
    if sample['committed'] > sample['commit_limit'] or sample['gpu_dedicated'] > sample['gpu_total']:
        raise AdapterError('inconsistent telemetry')
    if not sample['gpu_total']:
        raise AdapterError('gpu_total must be positive')
    if not isinstance(sample.get('new_errors'), list) or sample.get('events_ok') is not True:
        raise AdapterError('system event telemetry unavailable')
    return sample


class GuardedTelemetry:
    """Read guard samples from exactly the declared AMD or NVIDIA adapter."""

    class Value(ctypes.Structure):
        _fields_ = [('status', ctypes.c_ulong), ('value', ctypes.c_double)]

    def __init__(self, identity, adapter_factory=None, events_factory=None):
        import qwen36_allocation_guard as guard
        self.identity = identity
        self.adapter, self.bound = open_adapter(identity, adapter_factory)
        self.pdh = None
        self.query = ctypes.c_void_p()
        self.counters = {}
        self.events = (events_factory or guard.WindowsEvents)()
        try:
            self.pdh = ctypes.WinDLL('pdh')
            if self.pdh.PdhOpenQueryW(None, None, ctypes.byref(self.query)):
                raise AdapterError('PDH unavailable')
            instance = self.bound['luid']
            paths = {
                'available_ram': r'\Memory\Available Bytes',
                'committed': r'\Memory\Committed Bytes',
                'commit_limit': r'\Memory\Commit Limit',
                'pages_input': r'\Memory\Pages Input/sec',
                'pages_output': r'\Memory\Pages Output/sec',
                'gpu_dedicated': '\\GPU Adapter Memory(' + instance + ')\\Dedicated Usage',
                'gpu_shared': '\\GPU Adapter Memory(' + instance + ')\\Shared Usage',
            }
            for key, path in paths.items():
                counter = ctypes.c_void_p()
                if self.pdh.PdhAddEnglishCounterW(self.query, path, None, ctypes.byref(counter)):
                    raise AdapterError('Required PDH counter unavailable: ' + key)
                self.counters[key] = counter
            if self.pdh.PdhCollectQueryData(self.query):
                raise AdapterError('PDH warmup failed')
            time.sleep(0.3)
        except BaseException:
            self.close()
            raise
        self.stage = 'idle'

    def sample(self):
        # The guard's watchdog reads the stage while the Windows call is in flight.
        self.stage = 'System events'
        new_errors = self.events.read()
        sampled_at = time.monotonic()
        self.stage = 'PDH collect'
        if self.pdh.PdhCollectQueryData(self.query):
            raise AdapterError('PDH collection failed')
        out = {'gpu_total': float(self.bound['total']),
               'gpu_adapter': self.bound['name'],
               'gpu_name': self.bound['name'],
               'gpu_backend_device': self.identity.backend_device}
        for key, counter in self.counters.items():
            self.stage = 'PDH format ' + key
            value = self.Value()
            if self.pdh.PdhGetFormattedCounterValue(counter, 0x200, None, ctypes.byref(value)) \
                    or value.status not in (0, 1):
                raise AdapterError('Required PDH sample invalid: ' + key)
            out[key] = value.value
        out.update(new_errors=new_errors, events_ok=True, at=sampled_at)
        checked = validate_sample(out, self.identity, sampled_at)
        self.stage = 'idle'
        return checked

    def close(self):
        if self.query and self.query.value:
            self.pdh.PdhCloseQuery(self.query)
            self.query = None
        if getattr(self, 'adapter', None) is not None:
            self.adapter.close()
            self.adapter = None
