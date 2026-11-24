"""Read-only correlation of four retained CyberTiel guard witnesses; no inference."""
import argparse
import hashlib
import json
from pathlib import Path
import re

WITNESSES = (
    ('cpu22-ub128', '2026-11-07_221054_746039_cybertiel-ubatch128-64-256-host-screen/01-ubatch128'),
    ('cpu22-ub64', '2026-11-07_221054_746039_cybertiel-ubatch128-64-256-host-screen/02-ubatch64'),
    ('cpu22-ub256', '2026-11-07_221557_601118_cybertiel-ubatch256-unpaired-host-screen/01-ubatch256'),
    ('cpu23-ub128', '2026-11-07_222137_576021_cybertiel-cpu-gate-up23-ubatch128-unpaired-host-screen/01-cpu-gate-up23-ubatch128'),
)
MIB = 2**20


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def log_seconds(line):
    # common/log.cpp: minutes.seconds.milliseconds.microseconds, relative to t_start.
    match = re.match(r'^(\d+)\.(\d{2})\.(\d{3})\.(\d{3}) ', line)
    if not match:
        return None
    minute, second, milli, micro = map(int, match.groups())
    return minute*60 + second + milli/1000 + micro/1000000


def correlate(directory, label):
    result = directory / 'result.json'; log = directory / 'stderr.log'
    report = json.loads(result.read_text())
    samples = report['samples']; lines = log.read_text(errors='replace').splitlines()
    if len(samples) < 2 or report.get('sample_history_truncated'):
        raise ValueError('Complete initial sample history required: '+str(result))
    if any(b['at'] < a['at'] for a, b in zip(samples, samples[1:])):
        raise ValueError('Telemetry timestamps out of order')
    origin = samples[1]['at']  # Last sample consumed before resume, not exact log epoch.
    initial = samples[0]['gpu_shared']
    def event(sample):
        return {'relative_to_pre_resume_sample_s': round(sample['at']-origin, 6),
                'shared_mib': sample['gpu_shared']/MIB,
                'growth_mib': (sample['gpu_shared']-initial)/MIB,
                'dedicated_mib': sample['gpu_dedicated']/MIB}
    first_over = next((sample for sample in samples if sample['gpu_shared']-initial > 128*MIB), None)
    peak = max(samples, key=lambda sample: sample['gpu_shared'])
    host_compute = [float(match.group(1)) for line in lines if
                    (match := re.search(r'Vulkan_Host compute buffer size =\s+([0-9.]+) MiB', line))]
    phases = {name: next((log_seconds(line) for line in lines if text in line), None)
              for name, text in (('model_buffer', 'Vulkan0 model buffer size ='),
                                 ('model_ready', 'server_run_i: model loaded'),
                                 ('first_prompt', 'new prompt, n_ctx_slot ='))}
    transitions = []
    previous = None
    for sample in samples:
        if sample['gpu_shared'] != previous:
            transitions.append(event(sample)); previous = sample['gpu_shared']
    model_buffer = next(float(match.group(1)) for line in lines if
                        (match := re.search(r'Vulkan0 model buffer size =\s+([0-9.]+) MiB', line)))
    return {'label': label, 'input_sha256': {'result.json': digest(result), 'stderr.log': digest(log)},
            'status': report['status'], 'reason': report.get('reason'),
            'sample_count': len(samples), 'initial_shared_mib': initial/MIB,
            'peak': event(peak), 'first_growth_over_128mib': event(first_over) if first_over else None,
            'target_host_compute_mib': host_compute[0], 'model_buffer_mib': model_buffer,
            'minimum_dedicated_headroom_mib': (samples[0]['gpu_total']-report['host_extrema']['peak_gpu_dedicated'])/MIB,
            'log_phase_seconds': phases, 'guard_ready_seconds': report.get('ready_seconds'),
            'shared_transitions': transitions,
            'per_allocation_logging_present': any('ggml_vulkan memory:' in line for line in lines),
            'retired': report['retired'], 'no_op_offload_selected': '--no-op-offload' in report['plan']['argv']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(r'D:\Codex\strata\benchmarks\2026-11-07'))
    args = parser.parse_args()
    rows = [correlate(args.root / relative, label) for label, relative in WITNESSES]
    prior = []
    for root in sorted(args.root.glob('*cybertiel*')):
        for path in sorted(root.glob('*/result.json')):
            data = json.loads(path.read_text())
            argv = data.get('plan', {}).get('argv', [])
            if argv:
                prior.append({'path': str(path), 'no_op_offload': '--no-op-offload' in argv})
    print(json.dumps({'mode': 'read_only_retained_evidence', 'source_sha256': digest(Path(__file__)),
        'clock_limit': 'Log elapsed and telemetry pre-resume anchors are different clocks; allow roughly one 0.25s sampling interval plus unrecorded resume/collection delay. No exact cross-clock attribution.',
        'coverage_limit': 'Adapter-wide PDH totals, no per-allocation events; host/staging mechanism is supported, not an exclusive byte-level attribution.',
        'witnesses': rows, 'prior_arms_inspected': len(prior),
        'prior_no_op_offload_arms': [item['path'] for item in prior if item['no_op_offload']],
        'selected_candidate': {'delta': ['--no-op-offload'], 'cpu_gate_up_layers': 22,
            'ubatch': 128, 'guard_changes': None,
            'executed': any(item['no_op_offload'] for item in prior)}}, indent=2))


if __name__ == '__main__':
    main()
