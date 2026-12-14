"""Typed installation/GPU capability records and a pure backend compatibility resolver.

Importing this module does no I/O. Executable discovery and hardware probes stay
outside it: callers pass observed facts in. The resolver keeps the existing
Vulkan/AMD selection unchanged and only adds explicit, capability-based reasons
for every other combination - no model-name, family or inventory-count branches.
"""
from dataclasses import dataclass
import json

SCHEMA = 1

VENDORS = ('amd', 'nvidia', 'unknown')
BACKENDS = ('vulkan', 'hip', 'cuda')
ENGINES = ('llamacpp', 'strata')
FEATURES = ('vulkan', 'hip', 'cuda', 'mmq', 'tensor_cores')
# A backend runs only on the vendor whose driver stack it belongs to.
BACKEND_VENDOR = {'vulkan': 'amd', 'hip': 'amd', 'cuda': 'nvidia'}
MINIMUM_CUDA_COMPUTE_CAPABILITY = (5, 0)
# A credential reference may only name a supported store, never inline a secret.
REFERENCE_SCHEMES = ('windows-dpapi', 'dpapi', 'env', 'file')


class CapabilityError(ValueError):
    """A record is malformed; callers must refuse rather than guess."""


def _require(condition, message):
    if not condition:
        raise CapabilityError(message)


def _optional_int(value, name, minimum=0):
    if value is None:
        return None
    _require(type(value) is int and value >= minimum, name + ' must be an integer >= ' + str(minimum))
    return value


def _compute_capability(value):
    if value is None:
        return None
    _require(isinstance(value, (list, tuple)) and len(value) == 2, 'compute_capability must be [major, minor]')
    major, minor = value
    _require(type(major) is int and type(minor) is int and major >= 0 and minor >= 0,
             'compute_capability must be non-negative integers')
    return (major, minor)


@dataclass(frozen=True)
class GpuRecord:
    """Facts about one adapter. Unknown facts stay None instead of being inferred."""
    vendor: str
    name: str
    backend_device: str
    dedicated_memory_bytes: int | None = None
    compute_capability: tuple[int, int] | None = None
    adapter_luid: str | None = None
    features: frozenset[str] = frozenset()

    def __post_init__(self):
        _require(self.vendor in VENDORS, 'vendor must be one of ' + repr(VENDORS))
        _require(isinstance(self.name, str) and self.name.strip(), 'name must be non-empty')
        _require(isinstance(self.backend_device, str), 'backend_device must be a string')
        _optional_int(self.dedicated_memory_bytes, 'dedicated_memory_bytes')
        _compute_capability(self.compute_capability)
        _require(isinstance(self.features, frozenset), 'features must be a frozenset')
        unknown = sorted(self.features - set(FEATURES))
        _require(not unknown, 'unknown features declared: ' + repr(unknown))

    def to_json(self):
        return {'vendor': self.vendor, 'name': self.name,
                'backend_device': self.backend_device,
                'dedicated_memory_bytes': self.dedicated_memory_bytes,
                'compute_capability': list(self.compute_capability) if self.compute_capability else None,
                'adapter_luid': self.adapter_luid,
                'features': sorted(self.features)}

    @classmethod
    def from_json(cls, document):
        _require(isinstance(document, dict), 'GPU record must be an object')
        allowed = {'vendor', 'name', 'backend_device', 'dedicated_memory_bytes',
                   'compute_capability', 'adapter_luid', 'features'}
        extra = sorted(set(document) - allowed)
        _require(not extra, 'unknown GPU record fields: ' + repr(extra))
        return cls(vendor=document['vendor'], name=document['name'],
                   backend_device=document['backend_device'],
                   dedicated_memory_bytes=document.get('dedicated_memory_bytes'),
                   compute_capability=_compute_capability(document.get('compute_capability')),
                   adapter_luid=document.get('adapter_luid'),
                   features=frozenset(document.get('features') or ()))


def _is_reference(value):
    """A credential reference names where the secret lives; it is never the secret."""
    _require(isinstance(value, str) and value.strip(), 'credential_reference must be non-empty')
    _require(not any(character.isspace() for character in value),
             'credential_reference must be a reference, not a pasted credential')
    _require(len(value) <= 200, 'credential_reference is too long to be a reference')
    scheme, _, rest = value.partition(':')
    _require(scheme in REFERENCE_SCHEMES and bool(rest),
             'credential_reference must use a supported reference scheme: ' +
             ', '.join(REFERENCE_SCHEMES))
    return value


@dataclass(frozen=True)
class InstallationDescriptor:
    """Where an installation lives and which external pieces it references.

    Every path and credential field is a reference recorded for the target
    machine; no secret is stored here.
    """
    runtime_root: str
    model_root: str
    controller_origin: str
    official_origin: str
    component_registry: str
    credential_reference: str
    package_manifest_references: tuple[str, ...] = ()
    schema: int = SCHEMA

    def __post_init__(self):
        _require(self.schema == SCHEMA, 'unsupported installation descriptor schema ' + repr(self.schema))
        for name in ('runtime_root', 'model_root', 'controller_origin', 'official_origin', 'component_registry'):
            value = getattr(self, name)
            _require(isinstance(value, str) and value.strip(), name + ' must be non-empty')
        for name in ('controller_origin', 'official_origin'):
            value = getattr(self, name)
            _require(value.startswith(('http://', 'https://')), name + ' must be an origin URL')
        _is_reference(self.credential_reference)
        _require(isinstance(self.package_manifest_references, tuple),
                 'package_manifest_references must be a tuple')

    def to_json(self):
        return {'schema': self.schema, 'runtime_root': self.runtime_root,
                'model_root': self.model_root, 'controller_origin': self.controller_origin,
                'official_origin': self.official_origin, 'component_registry': self.component_registry,
                'credential_reference': self.credential_reference,
                'package_manifest_references': list(self.package_manifest_references)}

    @classmethod
    def from_json(cls, document):
        _require(isinstance(document, dict), 'installation descriptor must be an object')
        allowed = {'schema', 'runtime_root', 'model_root', 'controller_origin', 'official_origin',
                   'component_registry', 'credential_reference', 'package_manifest_references'}
        extra = sorted(set(document) - allowed)
        _require(not extra, 'unknown installation descriptor fields: ' + repr(extra))
        _require('schema' in document, 'installation descriptor needs a schema')
        return cls(runtime_root=document['runtime_root'], model_root=document['model_root'],
                   controller_origin=document['controller_origin'],
                   official_origin=document['official_origin'],
                   component_registry=document['component_registry'],
                   credential_reference=document['credential_reference'],
                   package_manifest_references=tuple(document.get('package_manifest_references') or ()),
                   schema=document['schema'])


@dataclass(frozen=True)
class CapabilityRequest:
    """What a profile asks of a backend. Text-only 4K is the qualification default."""
    engine: str
    backend: str
    context_tokens: int
    required_gpu_bytes: int | None = None
    required_features: frozenset[str] = frozenset()

    def __post_init__(self):
        _require(self.engine in ENGINES, 'engine must be one of ' + repr(ENGINES))
        _require(self.backend in BACKENDS, 'backend must be one of ' + repr(BACKENDS))
        _require(type(self.context_tokens) is int and self.context_tokens > 0,
                 'context_tokens must be a positive integer')
        _optional_int(self.required_gpu_bytes, 'required_gpu_bytes')
        _require(isinstance(self.required_features, frozenset), 'required_features must be a frozenset')
        unknown = sorted(self.required_features - set(FEATURES))
        _require(not unknown, 'unknown required features: ' + repr(unknown))


def qualification_request(engine, backend, context_tokens=4096, required_gpu_bytes=None,
                          required_features=frozenset()):
    """The bounded starting request: text only, one model, explicit context."""
    return CapabilityRequest(engine=engine, backend=backend, context_tokens=context_tokens,
                             required_gpu_bytes=required_gpu_bytes,
                             required_features=frozenset(required_features))


@dataclass(frozen=True)
class Decision:
    supported: bool
    backend_device: str | None
    reasons: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_json(self):
        return {'supported': self.supported, 'backend_device': self.backend_device,
                'reasons': list(self.reasons), 'warnings': list(self.warnings)}


def resolve(request, gpu, installation=None):
    """Pure compatibility decision. Never raises for an unsupported combination."""
    reasons = []
    warnings = []
    expected_vendor = BACKEND_VENDOR[request.backend]
    if gpu.vendor != expected_vendor:
        reasons.append('the ' + request.backend + ' backend requires a ' + expected_vendor +
                       " adapter; the observed vendor is '" + gpu.vendor + "'")
    for feature in sorted(request.required_features - gpu.features):
        reasons.append("the adapter does not declare the required feature '" + feature + "'")
    if request.backend == 'cuda':
        capability = gpu.compute_capability
        if capability is None:
            reasons.append('CUDA compute capability is unknown; refusing to guess')
        elif capability < MINIMUM_CUDA_COMPUTE_CAPABILITY:
            reasons.append('compute capability %d.%d is below the supported minimum %d.%d' % (
                capability[0], capability[1],
                MINIMUM_CUDA_COMPUTE_CAPABILITY[0], MINIMUM_CUDA_COMPUTE_CAPABILITY[1]))
        elif 'tensor_cores' not in gpu.features:
            if 'mmq' in gpu.features:
                warnings.append('the adapter has no tensor cores; MMQ kernels are used and '
                                'throughput is expected to be lower than on Tensor-Core GPUs')
            else:
                warnings.append('the adapter has no tensor cores and does not declare MMQ '
                                'support; this CUDA path is unqualified')
    if request.required_gpu_bytes is not None:
        if gpu.dedicated_memory_bytes is None:
            reasons.append('dedicated GPU memory is unknown; cannot admit the requested working set')
        elif gpu.dedicated_memory_bytes < request.required_gpu_bytes:
            reasons.append('the requested working set of %d bytes exceeds the %d bytes of '
                           'dedicated GPU memory' % (request.required_gpu_bytes,
                                                     gpu.dedicated_memory_bytes))
    if installation is not None and not isinstance(installation, InstallationDescriptor):
        raise CapabilityError('installation must be an InstallationDescriptor')
    return Decision(supported=not reasons,
                    backend_device=gpu.backend_device if not reasons else None,
                    reasons=tuple(reasons), warnings=tuple(warnings))


def dump_record(record):
    """Stable JSON text for a descriptor or GPU record."""
    return json.dumps(record.to_json(), indent=2, sort_keys=True) + '\n'
