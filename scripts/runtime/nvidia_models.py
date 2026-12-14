"""Exact model/profile contract for the selected GTX 1660 Ti model.

Nothing here downloads, loads or selects a model automatically. The
declaration pins the upstream repository, immutable revision, exact byte count
and SHA-256 of the required file, and the profile the qualification target is
allowed to run (text only, one model, 4,096 total context tokens). Existing
catalog identities are not referenced or modified.

Importing the module does no I/O.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path

SCHEMA = 1
QUALIFICATION_CONTEXT_TOKENS = 4096
EXTENDED_CONTEXT_TOKENS = 131072
QUANTIZATIONS = {
    'MOD-01': ('Q4', 'Q4_K_M'),   # Pack precision plus the required PLE Q4 table.
    'MOD-03': ('Q4_K_M',),
    'MOD-04': ('Q4_K_M',),
    'MOD-05': ('UD-IQ1_S',),
}
ENGINES = {'official_strata', 'custom_guarded_llamacpp'}
BACKEND_DEVICE = {'official_strata': 'CUDA0', 'custom_guarded_llamacpp': 'CUDA0'}
GUARDED_KIND = 'nvidia-ornith10-v1'
GUARDED_KINDS = {'MOD-03': 'nvidia-ornith10-v1', 'MOD-04': 'nvidia-granite40-v1',
                 'MOD-05': 'nvidia-qwen4-moe-v1'}
GUARD_NAME = 'nvidia-cuda-v1'
# Only these reviewed CUDA llama.cpp packages may serve the guarded route.
LLAMACPP_VARIANTS = {
    'b13146-cuda12.4': {
        'exe_sha256': '122d8cb015bf735ab2e6b620209a3f1f154a123b52ba615ecfe4b20fa950c15b',
        'toolchain': 'CUDA 12.4',
        'dll_sha256': {
            'llama-server-impl.dll': '824f090d9788052feee6cc103a29a84d7e357c31f7c4658c8d3459633b183854',
            'ggml-cuda.dll': 'a12499bcf66134e4d6a71a0ab66ff59160d2033c929d77b59d762d837d83bf99',
            'llama-common.dll': '64f369d327f4917c243f9f46d2de19daeb09b775eb83442c9eac149ff0ce60e1',
        },
    },
    # Local MMQ build (GGML_CUDA_FORCE_MMQ=ON, 61-virtual;80-virtual) from the
    # vendored tree; prefill measured 598.85 vs 166.84 stock tok/s (pp2048).
    'b13146-cuda12.4-mmq': {
        'exe_sha256': '96353e93d77a9f943f17236f6488c18fe283715b02db54b8b967498d0e5b50a4',
        'toolchain': 'CUDA 12.4 MSVC (MMQ)',
        'dll_sha256': {
            'llama-server-impl.dll': '28d2444aec657302a267a04476cea16d0e5afc38e2744275c3d8518635f8a3d8',
            'ggml-cuda.dll': '83f696e743bcffbfe1d770dab52fc18a65a59e2f88f546e80922f1ca6ac7cbcc',
            'llama-common.dll': 'f941376165949aa4beb0b74746538f228ccddc4a6c8f8a2fc990e2b6b1ac1879',
        },
    },
    # Upstream b13171 (88405c1a) built with native sm_75 SASS and GGML_CUDA_FORCE_MMQ=ON
    # (scripts/runtime/build_ihm_llamacpp.ps1). The upstream release ships sm_75 as PTX only,
    # which JIT-compiles every kernel on first use. Carries the opt-in
    # llamacpp-b13171-lazy-release.patch (inactive unless LLAMA_LAZY_RELEASE=1).
    'b13171-cuda12.4-sm75': {
        'exe_sha256': 'e88a53c7fd8918710e64d28aedd8535408ff1e2d98ca0cc14ccd03c5f3236c6a',
        'toolchain': 'CUDA 12.4 MSVC (sm_75 SASS, MMQ)',
        'dll_sha256': {
            'llama-server-impl.dll': '93e444ef1862e45ff5954016742d9b8873cd9ce9319c41de94d790c8d88532ea',
            'ggml-cuda.dll': '531bbec77480aeefdf0d345052ce4f1c4cb7e9deb2d43443da5f32e636082561',
            'llama-common.dll': '63f3756b762a99fc575ac65256a668ef2467acb7531a27f06ae16934903df44e',
            'llama.dll': 'e3e7a9f0839cc6f617c4ded9c46bd22e85391253ed431e974d2dfdeec6ba1e0d',
        },
    },
    # The same build plus the opt-in llamacpp-b13171-dio-map-host.patch (LLAMA_DIO_MAP_HOST=1:
    # direct I/O for device weights, file-mapped host weights); only llama.dll differs.
    'b13171-cuda12.4-sm75-maphost': {
        'exe_sha256': 'e88a53c7fd8918710e64d28aedd8535408ff1e2d98ca0cc14ccd03c5f3236c6a',
        'toolchain': 'CUDA 12.4 MSVC (sm_75 SASS, MMQ, mapped host weights)',
        # host allocation adapters this package implements; a declaration that needs one
        # refuses every package that does not list it (the other b13171 packages ignore the flag)
        'host_allocations': ('llamacpp-dio-mapped-host-v1',),
        'dll_sha256': {
            'llama-server-impl.dll': '93e444ef1862e45ff5954016742d9b8873cd9ce9319c41de94d790c8d88532ea',
            'ggml-cuda.dll': '531bbec77480aeefdf0d345052ce4f1c4cb7e9deb2d43443da5f32e636082561',
            'llama-common.dll': '63f3756b762a99fc575ac65256a668ef2467acb7531a27f06ae16934903df44e',
            'llama.dll': '7999b8a8c506102489d9f00349a1ba1447f14ee428e26c905e2d880185ae4f50',
        },
    },
}


class ContractError(ValueError):
    """A declaration, artifact or profile does not match the reviewed contract."""


@dataclass(frozen=True)
class Artifact:
    filename: str
    bytes: int
    sha256: str
    required: bool = True

    def __post_init__(self):
        if not isinstance(self.filename, str) or not self.filename or Path(self.filename).name != self.filename:
            raise ContractError('artifact filename must be a plain file name')
        if type(self.bytes) is not int or self.bytes <= 0:
            raise ContractError('artifact bytes must be a positive integer')
        if not isinstance(self.sha256, str) or len(self.sha256) != 64 or \
                any(c not in '0123456789abcdef' for c in self.sha256):
            raise ContractError('artifact sha256 must be 64 lower-case hex characters')
        if not isinstance(self.required, bool):
            raise ContractError('artifact required must be a boolean')

    def to_json(self):
        return {'filename': self.filename, 'bytes': self.bytes, 'sha256': self.sha256,
                'required': self.required}


@dataclass(frozen=True)
class ModelDeclaration:
    id: str
    name: str
    repository: str
    revision: str
    route: str
    artifacts: tuple[Artifact, ...]
    quantization: str
    sidecars: tuple[str, ...] = ()
    engine_args: tuple[str, ...] = ()
    status: str = 'planned_unqualified'
    # reviewed interactive allocation adapter (allocation_adapters.py); None keeps the saved allocation
    host_allocation: str | None = None

    def __post_init__(self):
        if self.id not in QUANTIZATIONS:
            raise ContractError('unknown model id ' + repr(self.id))
        if not isinstance(self.repository, str) or self.repository.count('/') != 1:
            raise ContractError('repository must be owner/name')
        if not isinstance(self.revision, str) or len(self.revision) != 40 or \
                any(c not in '0123456789abcdef' for c in self.revision):
            raise ContractError('revision must be an immutable 40-character commit')
        if self.route not in ENGINES:
            raise ContractError('unsupported route ' + repr(self.route))
        if self.quantization not in QUANTIZATIONS[self.id]:
            raise ContractError('quantization ' + repr(self.quantization) + ' is not the reviewed selection')
        if not self.artifacts:
            raise ContractError('at least one artifact is required')
        names = [artifact.filename for artifact in self.artifacts]
        if len(names) != len(set(names)):
            raise ContractError('duplicate artifact filenames')
        if any(sidecar not in names for sidecar in self.sidecars):
            raise ContractError('mandatory sidecar is not a declared artifact')
        if self.status not in ('planned_unqualified', 'qualified', 'failed'):
            raise ContractError('unknown status ' + repr(self.status))

    @property
    def required_artifacts(self):
        return tuple(artifact for artifact in self.artifacts if artifact.required)

    @property
    def total_bytes(self):
        return sum(artifact.bytes for artifact in self.artifacts)

    def to_json(self):
        return {'id': self.id, 'name': self.name, 'repository': self.repository,
                'revision': self.revision, 'route': self.route,
                'quantization': self.quantization,
                'artifacts': [artifact.to_json() for artifact in self.artifacts],
                'sidecars': list(self.sidecars), 'engine_args': list(self.engine_args),
                'status': self.status, 'host_allocation': self.host_allocation}


MODELS = (
    ModelDeclaration(
        id='MOD-03',
        name='Ornith 1.0 9B Q4_K_M',
        repository='ornith-ai/Ornith-1.0-9B-GGUF',
        revision='3296bc7a404871a72ac3f1903f561459c09b5c17',
        route='custom_guarded_llamacpp',
        quantization='Q4_K_M',
        artifacts=(
            Artifact('ornith-1.0-9b-Q4_K_M.gguf', 5629108704,
                     '5720d1f671b4996481274fffe01868c3c36e87c135cc8538471cc7bd6087b106'),
        ),
        status='qualified',
    ),
    ModelDeclaration(
        id='MOD-04',
        name='Granite 4.0 H Tiny Q4_K_M',
        repository='ibm-granite/granite-4.0-h-tiny-GGUF',
        revision='240a43d5efe7bdcfa4205b0019bb95e4cc6e5315',
        route='custom_guarded_llamacpp',
        quantization='Q4_K_M',
        artifacts=(
            Artifact('granite-4.0-h-tiny-Q4_K_M.gguf', 4230976352,
                     '5a38b08c441ae1adbafb1d2b8a7167e0d48734d83af68b268cefea1eec553dcd'),
        ),
        status='qualified',
    ),
    ModelDeclaration(
        id='MOD-01',
        name='Qwen4-35B-A3B Compact + Q4 PLE',
        repository='strata-engine/Qwen4-35B-A3B-Strata',
        revision='7075570aadec5c33168c9295521d032bc2b83c48',
        route='official_strata',
        quantization='Q4',
        artifacts=(
            Artifact('Qwen4-35B-A3B-Compact.strata', 11489329152,
                     '57bd0ebba1813cbbc0677803fe63ea35a09bb6131273da765a8a2dde979a4829'),
            Artifact('Qwen4-35B-A3B-PLE-Q4.gguf', 11520226288,
                     '2d98fe1c307fa80497dfc5e10ac47afddee0154a210f420431fe51831cda2c60'),
        ),
        # The PLE lookup table is mandatory for this model; a pack alone refuses.
        sidecars=('Qwen4-35B-A3B-PLE-Q4.gguf',),
        # Measured on this 6 GB / 16 GB machine: starts and answers short
        # prompts (2.3-6.3 tok/s) but is not viable at the owner's threshold;
        # see the qualification record. Listed failed, never qualified.
        status='failed',
    ),
    ModelDeclaration(
        id='MOD-05',
        name='Qwen4-35B-A3B UD-IQ1_S (IHM hybrid MoE)',
        repository='unsloth/Qwen4-35B-A3B-GGUF',
        revision='3260a77d6f04ad2a5b227b1915b6a1d148140fad',
        route='custom_guarded_llamacpp',
        quantization='UD-IQ1_S',
        artifacts=(
            Artifact('Qwen4-35B-A3B-UD-IQ1_S-00001-of-00002.gguf', 9752076384,
                     '4356054864a5999aabbf931e13198f0c05bc3e9a65f95ab625caa412a2ce25ee'),
            Artifact('Qwen4-35B-A3B-UD-IQ1_S-00002-of-00002.gguf', 11520258240,
                     '419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4'),
        ),
        # Shard 2 holds the per-layer embedding table; llama.cpp reads it lazily from the file.
        sidecars=('Qwen4-35B-A3B-UD-IQ1_S-00002-of-00002.gguf',),
        # Placement measured on the 6 GB / 16 GB host (IHM Phase 2): the first 28 expert
        # layers on the host, the rest and the q4_0 128K KV on the GPU; direct-I/O load keeps
        # GPU-bound tensors out of the working set; ubatch 128 bounds prefill RAM. Host expert
        # weights are file-mapped (host_allocation) so residency adapts to free RAM; the model
        # files live on an SSD (owner exception, 2026-12-12) because pages are re-read on demand.
        engine_args=('--n-cpu-moe', '28', '--load-mode', 'dio', '--no-host', '--no-op-offload',
                     '--fit', 'off', '--flash-attn', 'on', '--batch-size', '512', '--ubatch-size', '128',
                     '--cache-type-k', 'q4_0', '--cache-type-v', 'q4_0'),
        status='planned_unqualified',
        host_allocation='llamacpp-dio-mapped-host-v1',
    ),
)
BY_ID = {model.id: model for model in MODELS}


def declaration(model_id):
    try:
        return BY_ID[model_id]
    except KeyError as error:
        raise ContractError('unknown model id ' + repr(model_id)) from error


def download_url(model, artifact):
    return ('https://huggingface.co/' + model.repository + '/resolve/' +
            model.revision + '/' + artifact.filename)


def digest(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def _hash_cache_file():
    override = os.environ.get('INTERFENCE_MODEL_HASH_CACHE')
    if override:
        return Path(override)
    local = os.environ.get('LOCALAPPDATA')
    base = Path(local) if local else Path.home() / '.cache'
    return base / 'interfence-engine' / 'model-hashes.json'


def _load_hash_cache():
    if os.environ.get('INTERFENCE_DISABLE_HASH_CACHE'):
        return {}
    try:
        data = json.loads(_hash_cache_file().read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _store_hash_cache(cache):
    if os.environ.get('INTERFENCE_DISABLE_HASH_CACHE'):
        return
    target = _hash_cache_file()
    try:
        cache = {key: entry for key, entry in cache.items() if Path(key).exists()}
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(cache, indent=1, sort_keys=True), encoding='utf-8')
        tmp.replace(target)
    except OSError:
        pass


HASH_CACHE_MIN_BYTES = 16 * 1024 * 1024


def verified_digest(path, expected_sha256):
    """SHA-256 of a file, reusing a prior verified hash when size+mtime match.

    Hashing a multi-GB weights file from cold disk dominates load latency
    (~96 s for 5.6 GB here), and loads verified the same file twice. A cache
    entry is reused only when the path's size and mtime_ns are unchanged and
    the cached digest equals the expected pin; any change re-hashes. Files
    below HASH_CACHE_MIN_BYTES are always hashed directly (cheap, and avoids
    any same-tick rewrite ambiguity for small artifacts). The cache file is
    a local optimization only - pins in code remain the truth.
    """
    path = Path(path)
    stat = path.stat()
    if stat.st_size < HASH_CACHE_MIN_BYTES:
        return digest(path)
    key = str(path.resolve())
    cache = _load_hash_cache()
    entry = cache.get(key)
    if isinstance(entry, dict) and entry.get('size') == stat.st_size \
            and entry.get('mtime_ns') == stat.st_mtime_ns \
            and entry.get('sha256') == expected_sha256:
        return expected_sha256
    actual = digest(path)
    if actual == expected_sha256:
        cache[key] = {'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns, 'sha256': actual}
        _store_hash_cache(cache)
    elif key in cache:
        del cache[key]
        _store_hash_cache(cache)
    return actual


def verify_artifact(model, artifact, path):
    """Verify one artifact by exact name, bytes and SHA-256."""
    path = Path(path)
    if path.name != artifact.filename:
        raise ContractError('artifact name differs: expected ' + artifact.filename + ', observed ' + path.name)
    if not path.is_file():
        raise ContractError('artifact is missing: ' + artifact.filename)
    if path.stat().st_size != artifact.bytes:
        raise ContractError('artifact bytes differ for ' + artifact.filename)
    if verified_digest(path, artifact.sha256) != artifact.sha256:
        raise ContractError('artifact SHA-256 differs for ' + artifact.filename)
    return path


def verify_selection(model, paths):
    """Verify every required artifact and mandatory sidecar of one selection."""
    paths = {Path(path).name: Path(path) for path in paths}
    for artifact in model.required_artifacts:
        if artifact.filename not in paths:
            raise ContractError('required artifact missing: ' + artifact.filename)
        verify_artifact(model, artifact, paths[artifact.filename])
    for sidecar in model.sidecars:
        if sidecar not in paths:
            raise ContractError('mandatory sidecar missing: ' + sidecar)
    unexpected = sorted(set(paths) - {artifact.filename for artifact in model.artifacts})
    if unexpected:
        raise ContractError('unexpected selection files: ' + repr(unexpected))
    return True


def stage_plan(model, free_bytes):
    """The exact staging need for one selection; never assumes optional space."""
    if type(free_bytes) is not int or free_bytes < 0:
        raise ContractError('free_bytes must be a non-negative integer')
    total = model.total_bytes
    if free_bytes < total:
        raise ContractError('insufficient staging space: need %d bytes, have %d' % (total, free_bytes))
    return {'model': model.id, 'bytes': total, 'files': [a.filename for a in model.artifacts]}


def _default_threads():
    """A portable default: one worker per available core, capped at 12."""
    return min(12, os.cpu_count() or 12)


def _canonical_profile(model, cpu_threads=None, context_tokens=QUALIFICATION_CONTEXT_TOKENS):
    threads = cpu_threads if cpu_threads is not None else _default_threads()
    if type(threads) is not int or threads <= 0:
        raise ContractError('cpu_threads must be a positive integer')
    if context_tokens not in (QUALIFICATION_CONTEXT_TOKENS, EXTENDED_CONTEXT_TOKENS):
        raise ContractError('context must be 4096 or 131072 tokens')
    if model.id == 'MOD-04' and context_tokens != EXTENDED_CONTEXT_TOKENS:
        raise ContractError('Granite profile must use the 131072-token context')
    if model.route == 'official_strata':
        return {
            'engine': 'strata',
            'backend': 'cuda',
            'device': BACKEND_DEVICE[model.route],
            'context_tokens': context_tokens,
            'text_only': True,
            'vision': False,
            'parallel_requests': 1,
            'mtp': 'engine_default_bounded',
            'model': model.id,
            'artifacts': [a.filename for a in model.artifacts],
            'engine_args': list(model.engine_args),
        }
    # a declaration's engine_args carry its reviewed placement; others keep the dense default
    placement = list(model.engine_args) if model.engine_args else [
        '--flash-attn', 'on', '--batch-size', '512', '--ubatch-size', '256',
        '--cache-type-k', 'q8_0', '--cache-type-v', 'q8_0']
    head = ['--ctx-size', str(context_tokens), '--parallel', '1', '--device', 'CUDA0', '-ngl', '99']
    if not model.engine_args:
        head += ['--load-mode', 'none']
    return {
        'engine': 'llamacpp',
        'backend': 'cuda',
        'device': BACKEND_DEVICE[model.route],
        'context_tokens': context_tokens,
        'text_only': True,
        'vision': False,
        'parallel_requests': 1,
        'model': model.id,
        'quantization': model.quantization,
        'context_shift': False,
        'args': head + ['--threads', str(threads), '--threads-batch', str(threads)] + placement,
    }


def profile_document(model_id, cpu_threads=None, context_tokens=QUALIFICATION_CONTEXT_TOKENS):
    """The bounded text-only profile for one model (4K by default)."""
    model = declaration(model_id)
    return validate_profile(_canonical_profile(model, cpu_threads, context_tokens),
                            model, cpu_threads)


def validate_profile(profile, model, cpu_threads=None):
    """Refuse a profile that changes the bounded qualification contract.

    The launch payload is re-derived and compared, so an edit to ``args`` or
    ``mtp`` is refused even when every top-level field still looks legal.
    """
    if not isinstance(profile, dict):
        raise ContractError('profile must be an object')
    if profile.get('model') != model.id:
        raise ContractError('profile names a different model')
    context_tokens = profile.get('context_tokens')
    if context_tokens not in (QUALIFICATION_CONTEXT_TOKENS, EXTENDED_CONTEXT_TOKENS):
        raise ContractError('qualification context must be 4096 or 131072 tokens')
    if profile.get('text_only') is not True or profile.get('vision') is not False:
        raise ContractError('qualification profile must be text only')
    if profile.get('parallel_requests') != 1:
        raise ContractError('qualification profile allows exactly one request')
    if profile.get('backend') != 'cuda' or profile.get('device') != BACKEND_DEVICE[model.route]:
        raise ContractError('profile is not bound to the CUDA device')
    if profile.get('engine') != ('strata' if model.route == 'official_strata' else 'llamacpp'):
        raise ContractError('profile engine differs from the model route')
    canonical = _canonical_profile(model, cpu_threads, context_tokens)
    if model.route == 'custom_guarded_llamacpp':
        if profile.get('quantization') != model.quantization:
            raise ContractError('profile quantization differs from the pinned selection')
        if profile.get('artifacts'):
            raise ContractError('a llama.cpp profile cannot claim Strata pack artifacts')
        if profile.get('args') != canonical['args']:
            raise ContractError('profile launch arguments differ from the reviewed contract')
        if profile.get('context_shift') is not False:
            raise ContractError('context shifting is not part of the qualification profile')
    else:
        if sorted(profile.get('artifacts') or ()) != sorted(a.filename for a in model.artifacts):
            raise ContractError('profile must name every required official artifact')
        if profile.get('mtp') != canonical['mtp']:
            raise ContractError('profile MTP policy differs from the reviewed contract')
        if profile.get('engine_args') != canonical['engine_args']:
            raise ContractError('profile engine placement arguments differ from the reviewed contract')
    return profile


def dump_catalog():
    """Stable JSON text for review; planned entries stay out of active defaults."""
    return json.dumps({'schema': SCHEMA, 'context_tokens': QUALIFICATION_CONTEXT_TOKENS,
                       'models': [model.to_json() for model in MODELS]}, indent=2, sort_keys=True) + '\n'

def _guarded_identity(config):
    """The declared NVIDIA adapter, validated before any hardware probe."""
    from device_telemetry import AdapterIdentity

    document = config.get('adapter_identity')
    try:
        identity = AdapterIdentity.from_json(document)
    except Exception as error:
        raise ContractError('guarded CUDA profile needs a valid adapter identity') from error
    if identity.vendor != 'nvidia' or identity.backend_device != 'CUDA0':
        raise ContractError('guarded CUDA profile must bind an NVIDIA CUDA0 adapter')
    return identity


def guarded_plan(config, model, port, variant_pins=None):
    """Build the guarded plan for the reviewed CUDA package and model.

    The saved profile is re-derived and compared, so a changed executable,
    package, model, thread count or launch flag refuses instead of running an
    unreviewed configuration.
    """
    if not isinstance(config, dict):
        raise ContractError('guarded profile must be an object')
    if config.get('engine') != 'llamacpp':
        raise ContractError('guarded profile engine must be llamacpp')
    if type(port) is not int or port <= 0:
        raise ContractError('guarded profile needs a positive port')
    pins = LLAMACPP_VARIANTS if variant_pins is None else variant_pins
    variant = config.get('runtime_package')
    pin = pins.get(variant) if isinstance(variant, str) else None
    if not pin:
        raise ContractError('unreviewed llama.cpp CUDA package')
    exe = Path(str(config.get('exe') or ''))
    if exe.name != 'llama-server.exe' or not exe.is_file():
        raise ContractError('guarded profile executable is not llama-server.exe')
    if config.get('exe_sha256') != pin['exe_sha256'] or verified_digest(exe, pin['exe_sha256']) != pin['exe_sha256']:
        raise ContractError('guarded profile executable differs from the reviewed package')
    for filename, expected in (pin.get('dll_sha256') or {}).items():
        component = exe.parent / filename
        if not component.is_file() or verified_digest(component, expected) != expected:
            raise ContractError('guarded profile component differs from the reviewed package: ' + filename)
    args = config.get('args')
    if not isinstance(args, list) or not args or any(not isinstance(a, str) for a in args):
        raise ContractError('guarded profile arguments must be a list of strings')
    if len(args) < 2 or args[0] != '-m':
        raise ContractError('guarded profile must name its model with -m')
    model_path = Path(args[1])
    declaration_by_file = [
        candidate for candidate in MODELS
        if candidate.id in GUARDED_KINDS
        and any(a.filename == model_path.name for a in candidate.artifacts)
    ]
    if len(declaration_by_file) != 1:
        raise ContractError('guarded profile names an unreviewed model file')
    model_declaration = declaration_by_file[0]
    if model_declaration.host_allocation and \
            model_declaration.host_allocation not in (pin.get('host_allocations') or ()):
        raise ContractError('guarded profile package does not implement the declared host allocation: '
                            + model_declaration.host_allocation)
    artifact = next(a for a in model_declaration.artifacts if a.filename == model_path.name)
    rest = list(args[2:])
    # a declared sidecar may live on another drive (e.g. a lazily read table on an SSD) via
    # --shard PATH; it is a file location, not tuning, so it is verified but not part of the
    # canonical argument comparison
    sidecar_names = {a.filename for a in model_declaration.required_artifacts if a.filename != artifact.filename}
    shard_paths = {}
    while '--shard' in rest:
        index = rest.index('--shard')
        if index + 1 >= len(rest):
            raise ContractError('guarded profile --shard needs a path')
        shard = Path(rest[index + 1])
        if shard.name not in sidecar_names or shard.name in shard_paths:
            raise ContractError('guarded profile names an unreviewed or repeated shard')
        shard_paths[shard.name] = shard
        del rest[index:index + 2]
    if '--threads' not in rest:
        raise ContractError('guarded profile must declare its thread count')
    try:
        threads = int(rest[rest.index('--threads') + 1])
    except (IndexError, ValueError) as error:
        raise ContractError('guarded profile thread count is invalid') from error
    context_tokens = QUALIFICATION_CONTEXT_TOKENS
    if '--ctx-size' in rest:
        try:
            context_tokens = int(rest[rest.index('--ctx-size') + 1])
        except (IndexError, ValueError) as error:
            raise ContractError('guarded profile context is invalid') from error
    canonical = profile_document(model_declaration.id, cpu_threads=threads,
                                 context_tokens=context_tokens)['args']
    if rest != canonical:
        raise ContractError('guarded profile launch arguments differ from the reviewed contract')
    identity = _guarded_identity(config)
    verify_artifact(None, artifact, model_path)
    # every other required artifact (split shards, lookup tables) sits beside the -m file
    # unless a --shard path names it
    sidecars, shard_argv = [], []
    for other in model_declaration.required_artifacts:
        if other.filename != artifact.filename:
            location = shard_paths.get(other.filename, model_path.parent / other.filename)
            sidecars.append(dict(path=str(verify_artifact(None, other, location)),
                                 bytes=other.bytes, sha256=other.sha256))
            if other.filename in shard_paths:
                shard_argv += ['--shard', str(location)]
    load_mode = rest[rest.index('--load-mode') + 1] if '--load-mode' in rest else 'auto'
    allocation = {}
    if model_declaration.host_allocation:
        # applied by allocation_adapters.prepare_interactive_allocation for interactive loads only
        allocation['allocation_capabilities'] = {
            'adapter': model_declaration.host_allocation, 'interactive_default': 'file-backed',
            'physical_residency_adapter': 'windows-pageable-working-set-v1'}
    return {
        **allocation,
        'artifact_kind': GUARDED_KINDS[model_declaration.id],
        'model_contract_id': model_declaration.id,
        'runtime_package': variant,
        'exe': str(exe),
        'exe_sha256': pin['exe_sha256'],
        'cwd': str(exe.parent),
        'argv': ['-m', str(model_path), *shard_argv, *rest, '--host', '127.0.0.1',
                 '--port', str(port), '--alias', model],
        'port': port,
        'context_tokens': context_tokens,
        'model': {'path': str(model_path), 'bytes': artifact.bytes,
                  'sha256': artifact.sha256, 'quantization': model_declaration.quantization,
                  'sidecars': sidecars},
        'text_only': True,
        'purpose': 'managed interactive lifecycle, not a performance benchmark',
        'load_mode_requested': load_mode,
        'profile_args_sha256': hashlib.sha256(json.dumps(rest).encode()).hexdigest(),
        'adapter_identity': identity.to_json(),
        'device': identity.backend_device,
    }


def verify_guarded_plan(plan):
    """Re-verify the model file of a guarded plan before launch."""
    path = Path((plan.get('model') or {}).get('path') or '')
    contract_id = plan.get('model_contract_id')
    if contract_id in GUARDED_KINDS:
        model_declaration = declaration(contract_id)
    else:
        matches = [candidate for candidate in MODELS
                   if candidate.id in GUARDED_KINDS
                   and any(a.filename == path.name for a in candidate.artifacts)]
        if len(matches) != 1:
            raise ContractError('guarded plan names an unreviewed model file')
        model_declaration = matches[0]
    artifact = next((a for a in model_declaration.artifacts if a.filename == path.name), None)
    if artifact is None:
        raise ContractError('guarded plan names an unreviewed model file')
    verified = verify_artifact(None, artifact, path)
    recorded = {Path(s.get('path') or '').name: Path(s['path'])
                for s in (plan.get('model') or {}).get('sidecars') or () if s.get('path')}
    for other in model_declaration.required_artifacts:
        if other.filename != artifact.filename:
            verify_artifact(None, other, recorded.get(other.filename, path.parent / other.filename))
    return verified
