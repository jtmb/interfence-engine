"""Exact model/profile contracts for the three selected GTX 1660 Ti models.

Nothing here downloads, loads or selects a model automatically. Each
declaration pins the upstream repository, immutable revision, exact byte count
and SHA-256 of every required file, and the profile that the qualification
target is allowed to run (text only, one model, 4,096 total context tokens).
Existing catalog identities are not referenced or modified.

Importing the module does no I/O.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path

SCHEMA = 1
QUALIFICATION_CONTEXT_TOKENS = 4096
QUANTIZATIONS = {
    'MOD-01': ('Q4', 'Q4_K_M'),   # Pack precision plus the required PLE Q4 table.
    'MOD-02': ('SQ-10',),
    'MOD-03': ('Q4_K_M',),
}
ENGINES = {'official_strata', 'custom_guarded_llamacpp'}
BACKEND_DEVICE = {'official_strata': 'CUDA0', 'custom_guarded_llamacpp': 'CUDA0'}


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
                'status': self.status}


MODELS = (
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
    ),    ModelDeclaration(
        id='MOD-02',
        name='Inkling 2 Mini SQ-10',
        repository='strata-engine/Inkling-2-Mini-Strata',
        revision='5623ceb47d7a01db827460ce1c23e7818a75661b',
        route='official_strata',
        quantization='SQ-10',
        artifacts=(
            Artifact('Inkling-2-Mini-SQ-10.strata', 10471526400,
                     'ac4d452ad03e4930abd9d46f9c5eec22b2f75a1da45a1e49bd24ccd58b065934'),
        ),
        # The only placement that serves on this SATA/16 GB host; the setup
        # default (--ssd-experts) never completes here (measured, WP-07).
        engine_args=('--ram-experts-gb', '9'),
    ),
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


def verify_artifact(model, artifact, path):
    """Verify one artifact by exact name, bytes and SHA-256."""
    path = Path(path)
    if path.name != artifact.filename:
        raise ContractError('artifact name differs: expected ' + artifact.filename + ', observed ' + path.name)
    if not path.is_file():
        raise ContractError('artifact is missing: ' + artifact.filename)
    if path.stat().st_size != artifact.bytes:
        raise ContractError('artifact bytes differ for ' + artifact.filename)
    if digest(path) != artifact.sha256:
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


def _canonical_profile(model, cpu_threads=None):
    threads = cpu_threads if cpu_threads is not None else _default_threads()
    if type(threads) is not int or threads <= 0:
        raise ContractError('cpu_threads must be a positive integer')
    if model.route == 'official_strata':
        return {
            'engine': 'strata',
            'backend': 'cuda',
            'device': BACKEND_DEVICE[model.route],
            'context_tokens': QUALIFICATION_CONTEXT_TOKENS,
            'text_only': True,
            'vision': False,
            'parallel_requests': 1,
            'mtp': 'engine_default_bounded',
            'model': model.id,
            'artifacts': [a.filename for a in model.artifacts],
            'engine_args': list(model.engine_args),
        }
    return {
        'engine': 'llamacpp',
        'backend': 'cuda',
        'device': BACKEND_DEVICE[model.route],
        'context_tokens': QUALIFICATION_CONTEXT_TOKENS,
        'text_only': True,
        'vision': False,
        'parallel_requests': 1,
        'model': model.id,
        'quantization': model.quantization,
        'context_shift': False,
        'args': ['--ctx-size', '4096', '--parallel', '1', '--device', 'CUDA0',
                 '-ngl', '99', '--load-mode', 'none',
                 '--threads', str(threads), '--threads-batch', str(threads),
                 '--flash-attn', 'on', '--batch-size', '512', '--ubatch-size', '256',
                 '--cache-type-k', 'q8_0', '--cache-type-v', 'q8_0'],
    }


def profile_document(model_id, cpu_threads=None):
    """The bounded text-only 4K qualification profile for one model."""
    model = declaration(model_id)
    return validate_profile(_canonical_profile(model, cpu_threads), model, cpu_threads)


def validate_profile(profile, model, cpu_threads=None):
    """Refuse a profile that changes the bounded qualification contract.

    The launch payload is re-derived and compared, so an edit to ``args`` or
    ``mtp`` is refused even when every top-level field still looks legal.
    """
    if not isinstance(profile, dict):
        raise ContractError('profile must be an object')
    if profile.get('model') != model.id:
        raise ContractError('profile names a different model')
    if profile.get('context_tokens') != QUALIFICATION_CONTEXT_TOKENS:
        raise ContractError('qualification context must be exactly 4096 tokens')
    if profile.get('text_only') is not True or profile.get('vision') is not False:
        raise ContractError('qualification profile must be text only')
    if profile.get('parallel_requests') != 1:
        raise ContractError('qualification profile allows exactly one request')
    if profile.get('backend') != 'cuda' or profile.get('device') != BACKEND_DEVICE[model.route]:
        raise ContractError('profile is not bound to the CUDA device')
    if profile.get('engine') != ('strata' if model.route == 'official_strata' else 'llamacpp'):
        raise ContractError('profile engine differs from the model route')
    canonical = _canonical_profile(model, cpu_threads)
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
