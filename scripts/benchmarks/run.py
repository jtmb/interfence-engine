"""Run a named, dated, isolated near-128K benchmark against the installed profile."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import psutil

ROOT = Path(r'D:\Codex\strata')
SOURCE = Path(__file__).resolve().parent
ENGINE_SHA256 = '66a4cb9324bac4b7e332bf9d03d7cf31774f3cb1979ef0593c0ddec8f8557cc2'
VARIANTS = {'baseline': [], 'spec6': ['--spec', '6'], 'spec3': ['--spec', '3'],
            'adapt48': ['--arg=--adapt-swaps=48']}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2), encoding='utf-8')


def toronto_stamp():
    value = subprocess.check_output([
        'powershell.exe', '-NoProfile', '-Command',
        "[TimeZoneInfo]::ConvertTimeBySystemTimeZoneId([DateTime]::UtcNow,'Eastern Standard Time').ToString('yyyy-MM-dd_HHmmss')"
    ], text=True).strip()
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}_\d{6}', value):
        raise RuntimeError('Toronto timestamp unavailable')
    return value


def cleanup(run_dir, result, started):
    scratch = run_dir / 'scratch'
    receipt = {'removed': [], 'removed_bytes': 0, 'retained': [],
               'regeneration': 'Re-run the dated benchmark with a NEW run ID; HIP/Python recreate scratch.'}
    if not scratch.exists():
        return receipt
    try:
        if (not result.get('server_stopped') and result.get('no_spawn_attempted') is not True) or result.get('children_after_unload'):
            raise RuntimeError('Owned supervisor/descendant retirement is not proven')
        if scratch.resolve() != scratch or not scratch.is_relative_to(ROOT / 'benchmarks'):
            raise RuntimeError('Scratch containment/reparse check failed')
        entries = list(scratch.rglob('*'))
        if any(p.is_symlink() or p.resolve() != p for p in entries):
            raise RuntimeError('Scratch has a reparse entry')
        if any(p.is_file() and p.stat().st_mtime < started - 2 for p in entries):
            raise RuntimeError('Scratch contains an input predating this run')
        for proc in psutil.process_iter(['pid', 'cmdline', 'exe', 'cwd']):
            if proc.pid == os.getpid():
                continue
            values = [proc.info.get('exe') or '', proc.info.get('cwd') or '',
                      ' '.join(proc.info.get('cmdline') or [])]
            if any(str(scratch).casefold() in v.casefold() for v in values):
                raise RuntimeError(f'Active process {proc.pid} references scratch')
        if not all((SOURCE / f).is_file() for f in ('run.py', 'experiment.py')):
            raise RuntimeError('Regeneration source missing')
        size = sum(p.stat().st_size for p in entries if p.is_file())
        shutil.rmtree(scratch)
        receipt['removed'].append({'path': str(scratch), 'bytes': size})
        receipt['removed_bytes'] = size
    except (OSError, RuntimeError, psutil.Error) as exc:
        receipt['retained'].append({'path': str(scratch), 'failed_check': str(exc)})
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', required=True, help='Descriptive lower-case experiment name')
    parser.add_argument('--variant', choices=VARIANTS, default='baseline')
    parser.add_argument('--task', choices=['intervals', 'graph', 'cache'], default='intervals')
    parser.add_argument('--repeat', type=int, choices=range(1, 7), default=3)
    parser.add_argument('--lifecycle', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', args.name):
        parser.error('Use a descriptive lower-case hyphenated name')
    volume = subprocess.check_output([
        'powershell.exe', '-NoProfile', '-Command',
        "(Get-CimInstance Win32_LogicalDisk -Filter \"DeviceID='D:'\").VolumeSerialNumber"
    ], text=True).strip()
    if volume != 'BC35429A' or ROOT.resolve() != ROOT:
        raise RuntimeError('Owned D: volume or output-root identity changed')
    # Windows timezone conversion is explicit; the host timezone is not assumed.
    stamp = toronto_stamp()
    label = f'{stamp}_{args.name}-{args.task}-{args.variant}'
    run_dir = ROOT / 'benchmarks' / stamp[:10] / label
    profile = ROOT / 'strata-coder-uncensored-latest.json'
    original_hash = digest(profile)
    config = json.loads(profile.read_text(encoding='utf-8-sig'))
    engine = ROOT / 'candidate-0.1.52/engine/strata.exe'
    if digest(engine) != ENGINE_SHA256 or Path(config['exe']) != engine:
        raise RuntimeError('Pinned engine identity mismatch')
    for flag, value in {'--max-context': '131072', '--vram-reserve-mib': '0',
                        '--kv': 'int8', '--adapt-async': '1', '--spec': '4',
                        '--spec-min-p': '0.5', '--expert-cache': '4100',
                        '--prefill': 'auto', '--kv-resident': '0'}.items():
        if config['args'][config['args'].index(flag) + 1] != value:
            raise RuntimeError(f'Protected profile setting differs: {flag}')
    if config['env'].get('STRATA_SH_STREAM', '0') != '0':
        raise RuntimeError('Spent shared-stream diagnostic must remain off')
    if not 0 < float(config['args'][config['args'].index('--resident-budget-gib') + 1]) <= 4:
        raise RuntimeError('Copied expert allocation exceeds 4 GiB')
    if shutil.disk_usage('C:\\').free < 15 * 2**30 or shutil.disk_usage(ROOT).free < 15 * 2**30 + 200 * 2**20:
        raise RuntimeError('C:/D: stage storage floor failed')
    if any(p.info['name'].lower() in ('strata.exe', 'league of legends.exe')
           for p in psutil.process_iter(['name']) if p.info['name']):
        raise RuntimeError('Existing model or game process; preserve active work')
    hold_path = ROOT / 'gpu-hold.json'
    held = hold_path.exists() and json.loads(hold_path.read_text(encoding='utf-8-sig')).get('active', True)
    available = psutil.virtual_memory().available
    if held and not args.dry_run:
        raise RuntimeError('Explicit Strata GPU hold exists; do not run')
    if available < 23 * 2**30 and not args.dry_run:
        raise RuntimeError('Near-128K baseline requires 23 GiB available host RAM; preserve other workloads')
    fixture = ROOT / 'benchmarks/fixtures/intervals-v1.json'
    if not fixture.is_file():
        raise RuntimeError('Reviewed frozen fixture provenance missing')
    cli = ['--label', label, '--engine', 'new', '--base-config', str(profile),
           '--near', '--fixture-from', 'intervals-v1', '--repeat', str(args.repeat),
           '--task', args.task, '--host-floor-gib', '1', '--resident-gib',
           config['args'][config['args'].index('--resident-budget-gib') + 1]] + VARIANTS[args.variant]
    if args.lifecycle:
        cli += ['--lifecycle']
    manifest = {'schema': 1, 'run_id': label, 'name': args.name, 'date': stamp[:10],
                'timezone': 'America/Toronto', 'created_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                'variant': args.variant, 'task': args.task, 'repeat': args.repeat,
                'profile_sha256': original_hash, 'engine_sha256': ENGINE_SHA256,
                'fixture_sha256': digest(fixture), 'argv': cli,
                'source_sha256': {str(p.relative_to(SOURCE)): digest(p) for p in SOURCE.rglob('*.py')},
                'output_root': str(ROOT), 'physical_volume': 'D: NTFS BC35429A',
                'peak_budget_bytes': 200 * 2**20,
                'admission': {'benchmark_hold': held, 'available_host_gib': available / 2**30,
                              'minimum_host_gib': 23,
                              'eligible': not held and available >= 23 * 2**30},
                'regeneration': f'python -B scripts/benchmarks/run.py --name NEW-NAME --variant {args.variant} --task {args.task} --repeat {args.repeat}',
                'protected': ['Installed profile', 'Model files', 'Original F: evidence, chats and refused paths']}
    if args.dry_run:
        print(json.dumps(manifest, indent=2))
        return
    run_dir.parent.mkdir(parents=True, exist_ok=True)
    lock = ROOT / 'benchmarks/active.lock'
    with lock.open('x', encoding='utf-8') as handle:
        json.dump({'pid': os.getpid(), 'created': psutil.Process().create_time(), 'run_id': label}, handle)
    previous = os.environ.get('STRATA_BENCHMARK_DIR')
    started = time.time()
    result = {}
    created = False
    try:
        run_dir.mkdir()  # A timestamp collision never overwrites an earlier result.
        created = True
        save(run_dir / 'manifest.json', manifest)
        os.environ['STRATA_BENCHMARK_DIR'] = str(run_dir)
        import experiment
        sys.argv = ['experiment.py'] + cli
        print(json.dumps({'event': 'benchmark-start', 'run_id': label, 'directory': str(run_dir)}), flush=True)
        try:
            experiment.main()
        finally:
            receipt_path = run_dir / f'strata-{label}.json'
            if receipt_path.exists():
                result = json.loads(receipt_path.read_text(encoding='utf-8-sig'))
    finally:
        if created:
            reconciliation = cleanup(run_dir, result, started)
            reconciliation['installed_profile_unchanged'] = digest(profile) == original_hash
            save(run_dir / 'cleanup.json', reconciliation)
            print(json.dumps({'event': 'cleanup', **reconciliation}), flush=True)
        if previous is None:
            os.environ.pop('STRATA_BENCHMARK_DIR', None)
        else:
            os.environ['STRATA_BENCHMARK_DIR'] = previous
        identity = json.loads(lock.read_text())
        if identity['pid'] == os.getpid() and identity['run_id'] == label:
            lock_bytes = lock.stat().st_size
            lock.unlink()
            if created:
                reconciliation['removed'].append({'path': str(lock), 'bytes': lock_bytes})
                reconciliation['removed_bytes'] += lock_bytes
                save(run_dir / 'cleanup.json', reconciliation)
        if digest(profile) != original_hash:
            raise RuntimeError('Installed profile changed concurrently; preserve for review')


if __name__ == '__main__':
    main()
