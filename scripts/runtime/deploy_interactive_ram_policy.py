"""Deploy the owner-selected 200 MB interactive RAM/commit policy; never load a model."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path

import guarded_qwen_backend as managed
import qwen36_allocation_guard as guard

ROOT = Path(r'D:\Codex\strata')
DESCRIPTOR = ROOT / 'runtime/controller-source.json'
DESTINATION = ROOT / 'runtime/interactive-memory-200mb-2026-11-10'
CHANGED = {'guarded_qwen_backend.py', 'qwen36_allocation_guard.py', 'model_controller.py', 'routing_backend.py'}
ADDED = {'interactive_guard_settings.py'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value):
    return (json.dumps(value, indent=2) + '\n').encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Requires the owned controller stopped')
    parser.add_argument('--deployment-name',default=DESTINATION.name,
                        help='New version directory under the owned runtime; existing directories are preserved')
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,79}',args.deployment_name):
        parser.error('Deployment name must be a simple lowercase runtime directory name')
    destination=DESTINATION.with_name(args.deployment_name)
    original = DESCRIPTOR.read_bytes()
    previous = json.loads(original)
    if previous.get('owner') != 'CyberTiel managed OpenCode integration':
        raise RuntimeError('Unknown controller source ownership; preserved')
    old_directory = Path(previous['directory']).resolve()
    if not old_directory.is_relative_to((ROOT / 'runtime').resolve()):
        raise RuntimeError('Previous controller source is outside its owned runtime')
    source = Path(__file__).resolve().parent
    files = {}
    changed = set()
    for name, digest in previous['files'].items():
        if Path(name).name != name or Path(name).suffix != '.py':
            raise RuntimeError('Unexpected source descriptor path; preserved')
        if sha((old_directory / name).read_bytes()) != digest:
            raise RuntimeError('Existing runtime source differs; preserved: ' + name)
        raw = (source / name).read_bytes()
        files[name] = raw
        if sha(raw) != digest:
            changed.add(name)
    if changed != CHANGED:
        raise RuntimeError('Deployment must change only the reviewed interactive guard/controller modules')
    for name in ADDED:
        if name in previous['files']:
            raise RuntimeError('New guard settings module is already deployed; inspect before replacing')
        files[name] = (source / name).read_bytes()
    catalog_bytes = (ROOT / 'models.json').read_bytes()
    catalog = json.loads(catalog_bytes)
    from cybertiel_model import NATIVE
    entry = catalog['models'][NATIVE]
    profile_bytes = Path(entry['profile']).read_bytes()
    if sha(profile_bytes) != entry['profile_sha256']:
        raise RuntimeError('Selected profile changed; preserved')
    session = managed.GuardedQwen(json.loads(profile_bytes), NATIVE, 19082, None, 'public-no-load-fixture')
    snapshot = session.snapshot()
    if snapshot['early_stop_bytes'] != 200_000_000 or snapshot['hard_ram_floor_bytes'] != 200_000_000:
        raise RuntimeError('Interactive cutoff was not configured exactly')
    if any(snapshot[key] != 200_000_000 for key in
           ('hard_commit_floor_bytes', 'commit_early_stop_bytes', 'startup_commit_admission_bytes')):
        raise RuntimeError('Interactive commit cutoff was not configured exactly')
    result = {'mode': 'verified_no_load', 'physical_ram_cutoff_bytes': 200_000_000,
              'commit_headroom_cutoff_bytes': 200_000_000,
              'source': str(source), 'destination': str(destination),
              'changed_modules': sorted(changed), 'stage_estimate_bytes': 2**20,
              'added_modules': sorted(ADDED),
              'selected_profile_sha256': sha(profile_bytes), 'catalog_sha256': sha(catalog_bytes),
              'configured_guard': snapshot, 'model_loaded': False}
    if not args.apply:
        print(json.dumps(result, indent=2))
        return
    guard.preflight_host()  # Refuses resident models, controllers and unknown listeners.
    if destination.exists():
        raise RuntimeError('Existing policy deployment preserved')
    destination.mkdir()
    try:
        # Durable rollback source/descriptor, not disposable scratch. Old source
        # stays intact, including original profile/catalog and failure witnesses.
        (destination / 'controller-source.before.json').write_bytes(original)
        for name, raw in files.items():
            (destination / name).write_bytes(raw)
            if (destination / name).read_bytes() != raw:
                raise RuntimeError('Staged source verification failed')
        replacement = {**previous, 'directory': str(destination),
                       'files': {name: sha(raw) for name, raw in files.items()}}
        if DESCRIPTOR.read_bytes() != original or (ROOT / 'models.json').read_bytes() != catalog_bytes:
            raise RuntimeError('Runtime changed during staging; preserved')
        temporary = destination / 'controller-source.next.json'
        with temporary.open('xb') as stream:
            stream.write(encode(replacement)); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, DESCRIPTOR)
        result.update(mode='deployed_unloaded', descriptor_before_sha256=sha(original),
                      descriptor_after_sha256=sha(DESCRIPTOR.read_bytes()),
                      rollback_descriptor=str(destination / 'controller-source.before.json'))
        if (ROOT / 'models.json').read_bytes() != catalog_bytes or Path(entry['profile']).read_bytes() != profile_bytes:
            raise RuntimeError('Catalog/profile changed during deployment; inspect before starting')
        (destination / 'deployment.json').write_bytes(encode(result))
    finally:
        # Preserve a partial deployment on failure; never erase rollback evidence.
        pass
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
