"""Summarize complete measurements and compare only explicitly matched candidates."""
import argparse
import json
import math
from pathlib import Path
import statistics


def summarize(directory):
    directory = Path(directory)
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8-sig'))
    data = json.loads((directory / f"strata-{manifest['run_id']}.json").read_text(encoding='utf-8-sig'))
    cleanup = json.loads((directory / 'cleanup.json').read_text(encoding='utf-8-sig'))
    failures, rows, seen = [], [], set()
    for i, request in enumerate(data['requests']):
        metric = request.get('engine_request', {})
        verification = request.get('verification', {})
        try:
            correct = verification['exit'] == 0 and json.loads(verification['stdout'])['passed'] is True
        except (KeyError, ValueError, TypeError):
            correct = False
        usage = request.get('usage', {})
        request_id = metric.get('id')
        eligible = (correct and request.get('ordered_retrieval_correct') is True
                    and request.get('recall') == [True, True, True]
                    and request.get('occupied_context_valid') is True
                    and 127900 <= usage.get('prompt_tokens', 0) <= 130000
                    and usage.get('total_tokens', 131073) <= 131072
                    and usage.get('total_tokens') == usage.get('prompt_tokens', 0) + usage.get('completion_tokens', 0)
                    and request.get('finish_reasons') == ['stop']
                    and not request.get('reasoning_text')
                    and data.get('reasoning_effort', 'none') == 'none'
                    and request.get('promptSHA256') == data.get('promptSHA256')
                    and bool(request_id) and request_id not in seen
                    and metric.get('prompt_tokens') == usage.get('prompt_tokens')
                    and metric.get('output_tokens') == usage.get('completion_tokens')
                    and metric.get('decode_ms', 0) > 0 and usage.get('completion_tokens', 0) > 0)
        seen.add(request_id)
        if not eligible:
            failures.append(f'Request {i}: correctness/context/recall/completion/unique timing gate failed')
        rows.append({'index': i, 'request_id': request_id, 'correct': correct, 'eligible': eligible,
                     'prompt_tokens': usage.get('prompt_tokens'), 'output_tokens': usage.get('completion_tokens'),
                     'decode_ms': metric.get('decode_ms'),
                     'decode_tps': usage['completion_tokens'] * 1000 / metric['decode_ms'] if eligible else None,
                     'ttft_s': request.get('ttft_s'), 'drafts_offered': metric.get('drafts_offered'),
                     'drafts_accepted': metric.get('drafts_accepted'), 'hit_rate': metric.get('hit_rate')})
    if len(rows) != manifest['repeat'] or not rows:
        failures.append('Incomplete request count')
    if data.get('status') != 'completed-measurement':
        failures.append('Run did not complete')
    if not data.get('server_stopped') or data.get('children_after_unload'):
        failures.append('Owned process retirement not proven')
    if not cleanup.get('installed_profile_unchanged'):
        failures.append('Installed profile preservation not proven')
    if data.get('engineSHA256') != manifest.get('engine_sha256'):
        failures.append('Engine identity differs from the run manifest')
    samples = [p for sample in data.get('samples', []) for p in sample['processes']
               if p['name'].lower() == 'strata.exe']
    if not samples:
        failures.append('Engine memory samples missing')
    aggregate = (sum(r['output_tokens'] for r in rows) * 1000 / sum(r['decode_ms'] for r in rows)
                 if not failures else None)
    return {'run_id': manifest['run_id'], 'date': manifest['date'], 'timezone': manifest['timezone'],
            'variant': manifest['variant'], 'task': manifest['task'], 'stage': 'screening',
            'requests': rows, 'failures': failures, 'correct_coding_tps': aggregate,
            'peak_working_set_gib': max((s['rss'] for s in samples), default=0) / 2**30,
            'peak_private_gib': max((s['private'] for s in samples), default=0) / 2**30,
            'minimum_available_gib': min((s['available'] for s in data.get('samples', [])), default=0) / 2**30,
            'load_seconds': data.get('load_wall_s'), 'loaded_engine_info': data.get('loaded_engine_info'),
            'lifecycle': data.get('lifecycle', 'untested'), 'cleanup': cleanup,
            'engine_sha256': data.get('engineSHA256'), 'profile_sha256': manifest['profile_sha256'],
            'prompt_sha256': data.get('promptSHA256'), 'fixture_sha256': manifest['fixture_sha256']}


def compare(control_directory, candidate_directory):
    left, right = map(summarize, (control_directory, candidate_directory))
    for result in (left, right):
        if result['correct_coding_tps'] is None:
            raise ValueError(f"Ineligible run {result['run_id']}: {result['failures']}")
    for key in ('task', 'engine_sha256', 'profile_sha256', 'prompt_sha256', 'fixture_sha256'):
        if left[key] != right[key]:
            raise ValueError(f'Unmatched {key}')
    if len(left['requests']) != len(right['requests']):
        raise ValueError('Unmatched repeat count')
    raw = []
    manifests = []
    for directory in map(Path, (control_directory, candidate_directory)):
        manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8-sig'))
        manifests.append(manifest)
        raw.append(json.loads((directory / f"strata-{manifest['run_id']}.json").read_text()))
    required = {'run.py', 'experiment.py', 'workloads.py',
                r'verifiers\verify_intervals.py', r'verifiers\verify_graph_independent.py',
                r'verifiers\verify_cache_independent.py', r'verifiers\check_context_keys.py'}
    if any(not manifests[0]['source_sha256'].get(k)
           or manifests[0]['source_sha256'].get(k) != manifests[1]['source_sha256'].get(k) for k in required):
        raise ValueError('Harness or verifier source changed between runs')
    if left['variant'] != 'baseline' or right['variant'] not in ('spec6', 'spec3', 'adapt48'):
        raise ValueError('Comparison requires a baseline and a registered candidate')
    expected = list(raw[0]['config']['args'])
    flag, value = {'spec6': ('--spec', '6'), 'spec3': ('--spec', '3'),
                   'adapt48': ('--adapt-swaps', '48')}[right['variant']]
    before = expected[expected.index(flag) + 1] if flag in expected else None
    if flag in expected:
        expected[expected.index(flag) + 1] = value
    else:
        expected += [flag, value]
    if expected != raw[1]['config']['args']:
        raise ValueError('Undeclared engine argument difference')
    for key in raw[0]['config'].keys() | raw[1]['config'].keys():
        if key not in ('log', 'args') and raw[0]['config'].get(key) != raw[1]['config'].get(key):
            raise ValueError(f'Unmatched configuration: {key}')
    ratios = []
    for a, b in zip(left['requests'], right['requests']):
        if a['prompt_tokens'] != b['prompt_tokens']:
            raise ValueError('Actual occupied contexts differ')
        ratios.append(b['decode_tps'] / a['decode_tps'])
    return {'date': right['date'], 'timezone': right['timezone'],
            'control': left['run_id'], 'candidate': right['run_id'],
            'argument_delta': {'flag': flag, 'before': before, 'after': value},
            'control_tps': left['correct_coding_tps'], 'candidate_tps': right['correct_coding_tps'],
            'pooled_gain_percent': 100 * (right['correct_coding_tps'] / left['correct_coding_tps'] - 1),
            'paired_geometric_gain_percent': 100 * (math.exp(statistics.mean(map(math.log, ratios))) - 1),
            'faster_positions': sum(r > 1 for r in ratios), 'positions': len(ratios), 'position_ratios': ratios,
            'tradeoffs': {key: {'control': left[key], 'candidate': right[key], 'delta': right[key] - left[key]}
                         for key in ('peak_private_gib', 'peak_working_set_gib', 'minimum_available_gib', 'load_seconds')},
            'first_token_seconds': {'control': left['requests'][0]['ttft_s'], 'candidate': right['requests'][0]['ttft_s']},
            'decision': 'screening only; fresh interleaved repeats, workload and lifecycle gates required',
            'natural_output_length_caveat': 'Complete output lengths may differ; every ordered position and pooled decode time is reported.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('run', type=Path)
    p.add_argument('--control', type=Path)
    args = p.parse_args()
    value = compare(args.control, args.run) if args.control else summarize(args.run)
    print(json.dumps(value, indent=2))


if __name__ == '__main__':
    main()
