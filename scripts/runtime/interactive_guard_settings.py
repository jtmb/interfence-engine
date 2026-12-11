"""Persistent controller-owned interactive limits. Never used by benchmarks."""
import hashlib
import json
import math
import os
from pathlib import Path
import uuid

PATH = Path(r'D:\Codex\strata\runtime\interactive-guard-settings.json')
MAX_BYTES = 1024**4
FIELDS = (
    ('ram_admission_bytes', 'Available physical RAM to load', 'bytes', 200_000_000, 0, MAX_BYTES),
    ('ram_stop_bytes', 'Available physical RAM before stopping', 'bytes', 200_000_000, 0, MAX_BYTES),
    ('commit_admission_bytes', 'Available Windows commit to load', 'bytes', 200_000_000, 0, MAX_BYTES),
    ('commit_stop_bytes', 'Available Windows commit before stopping', 'bytes', 200_000_000, 0, MAX_BYTES),
    ('dedicated_vram_reserve_bytes', 'Free dedicated GPU memory reserve', 'optional_bytes', None, 0, MAX_BYTES),
    ('shared_gpu_growth_enabled', 'Limit shared GPU memory growth', 'optional_bool', None, None, None),
    ('shared_gpu_hard_growth_bytes', 'Shared GPU growth: immediate stop', 'bytes', 256*2**20, 1, MAX_BYTES),
    ('shared_gpu_sustained_growth_bytes', 'Shared GPU growth: sustained stop', 'bytes', 128*2**20, 1, MAX_BYTES),
    ('shared_gpu_sustained_seconds', 'Shared GPU growth: duration', 'seconds', .5, .1, 120),
    ('paging_guard_enabled', 'Stop on sustained paging pressure', 'bool', True, None, None),
    ('adaptive_residency_enabled', 'Keep model loaded on noncritical GPU / paging pressure', 'bool', True, None, None),
    ('pressure_headroom_margin_bytes', 'Extra headroom before delaying new requests (not an unload limit)', 'bytes', 200_000_000, 0, MAX_BYTES),
    ('pressure_settle_seconds', 'Healthy memory settling / recovery duration', 'seconds', 2., .25, 30),
    ('pressure_wait_seconds', 'Maximum wait for new requests (model stays loaded)', 'seconds', 30., 0, 300),
    ('pressure_gpu_minimum_headroom_bytes', 'Minimum live GPU headroom before delaying requests (not an unload limit)', 'bytes', 64*2**20, 0, MAX_BYTES),
    ('physical_residency_headroom_bytes', 'RAM headroom target for owned model paging (not an unload limit; zero disables)', 'bytes', 2*2**30, 0, MAX_BYTES),
    ('physical_residency_minimum_working_set_bytes', 'Smallest model pageable-residency budget (not reserved RAM)', 'bytes', 2**30, 64*2**20, MAX_BYTES),
)
PHYSICAL_FIELDS = frozenset(('physical_residency_headroom_bytes','physical_residency_minimum_working_set_bytes'))
RESIDENCY_FIELDS = frozenset(('adaptive_residency_enabled','pressure_headroom_margin_bytes',
                              'pressure_settle_seconds','pressure_wait_seconds','pressure_gpu_minimum_headroom_bytes')) | PHYSICAL_FIELDS


class SettingsConflict(ValueError):
    pass


def defaults():
    return {name: default for name, _, _, default, _, _ in FIELDS}


def schema():
    labels = {'shared_gpu_hard_growth_bytes':'Shared GPU growth: high-pressure trigger',
              'shared_gpu_sustained_growth_bytes':'Shared GPU growth: sustained-pressure trigger',
              'shared_gpu_growth_enabled':'Monitor shared GPU growth',
              'paging_guard_enabled':'Monitor sustained paging pressure'}
    return [dict(key=name, label=labels.get(name,label), kind=kind, default=default, minimum=lo, maximum=hi)
            for name, label, kind, default, lo, hi in FIELDS]


def validate(value):
    if not isinstance(value, dict) or value.keys() != defaults().keys():
        raise ValueError('Guard settings must contain exactly the documented interactive fields')
    for name, _, kind, _, lo, hi in FIELDS:
        item = value[name]
        if kind.startswith('optional_') and item is None:
            continue
        if kind.endswith('bool'):
            valid = type(item) is bool
        elif kind.endswith('bytes'):
            valid = type(item) is int and lo <= item <= hi
        else:
            valid = type(item) in (int, float) and math.isfinite(item) and lo <= item <= hi
        if not valid:
            raise ValueError('Invalid interactive guard setting: '+name)
    for resource in ('ram', 'commit'):
        if value[resource+'_admission_bytes'] < value[resource+'_stop_bytes']:
            raise ValueError(resource+' load threshold must be at least its stop threshold')
    if value['shared_gpu_hard_growth_bytes'] < value['shared_gpu_sustained_growth_bytes']:
        raise ValueError('Immediate shared GPU growth limit must be at least the sustained limit')
    if 0 < value['pressure_wait_seconds'] < value['pressure_settle_seconds']:
        raise ValueError('Request wait must be zero or at least the settling duration')
    return dict(value)


def resolve(value, require_vram=True, limit_shared=True):
    value = validate(value)
    if value['dedicated_vram_reserve_bytes'] is None:
        value['dedicated_vram_reserve_bytes'] = 2**30 if require_vram else 0
    if value['shared_gpu_growth_enabled'] is None:
        value['shared_gpu_growth_enabled'] = limit_shared
    return value


def document():
    raw = PATH.read_bytes() if PATH.exists() else None
    revision = hashlib.sha256(raw).hexdigest() if raw is not None else 'defaults'
    error = None
    try:
        stored = json.loads(raw) if raw is not None else {'version': 1, 'values': defaults()}
        if (not isinstance(stored, dict) or type(stored.get('version')) is not int or
                stored.get('version') != 1 or set(stored) != {'version', 'values'}):
            raise ValueError('Unsupported interactive guard settings format')
        values = stored['values']
        legacy_missing = (RESIDENCY_FIELDS, PHYSICAL_FIELDS,
                          PHYSICAL_FIELDS | {'pressure_gpu_minimum_headroom_bytes'})
        if isinstance(values,dict) and any(set(values)==set(defaults())-missing for missing in legacy_missing):
            values = {**defaults(), **values}  # Read-only schema evolution; preserve original file/revision.
        values = validate(values)
    except (ValueError, TypeError) as exc:
        values, error = defaults(), str(exc)  # App can explicitly repair; model loading fails closed.
    return {'revision': revision, 'values': values, 'fields': schema(), 'validation_error': error,
            'storage': str(PATH), 'scope': 'Managed interactive llama.cpp only; benchmarks unchanged',
            'applies': 'Next model load; a loaded model keeps its captured limits',
            'fixed_checks': 'Telemetry validity, hardware errors, exact process ownership and retirement remain required. '
                            'Volsnap 25 shadow-copy storage errors are recorded as interactive warnings, not hardware failures. '
                            'The reviewed vgc service failure (SCM 7023, incorrect function) is also a warning. '
                            'Adaptive residency: noncritical shared-GPU/paging changes delay new requests, never kill the model. '
                            'Real RAM/commit exhaustion and native/hardware errors still stop safely. '
                            'Reviewed mapped backends also bound their own pageable working set proactively; file/page faults may increase. '
                            'This does not reserve host RAM, lower private commitment or change pagefiles. '
                            'GPU layers/context cannot be hot-resized by this backend. '
                            'Disable adaptive residency to restore strict GPU/paging stops. '
                            'Startup timeout: 240 seconds.'}


def load():
    value = document()
    if value['validation_error']:
        raise ValueError('Open Memory guards to repair settings: '+value['validation_error'])
    return value


def save(values, revision):
    values = validate(values)
    current = document()
    if not isinstance(revision, str) or revision != current['revision']:
        raise SettingsConflict('Guard settings changed in another window; reload before saving')
    PATH.parent.mkdir(parents=True, exist_ok=True)
    if PATH.is_symlink():
        raise ValueError('Guard settings path must not be a symbolic link')
    temporary = PATH.with_name(PATH.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with temporary.open('xb') as stream:
            stream.write((json.dumps({'version': 1, 'values': values}, indent=2)+'\n').encode())
            stream.flush(); os.fsync(stream.fileno())
        if document()['revision'] != revision:
            raise SettingsConflict('Guard settings changed during save; reload before saving')
        os.replace(temporary, PATH)
    finally:
        if temporary.exists():
            temporary.unlink()  # Only our exclusive, never-published atomic-write temporary.
    return document()
