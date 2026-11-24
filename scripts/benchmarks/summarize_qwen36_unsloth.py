"""Summarize every completed Unsloth screen without publishing prompts or answers."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import qwen36_allocation_guard as guard


def summarize():
    cases = []
    request_ids = []
    for folder in sorted(guard.ROOT.iterdir()):
        if not folder.is_dir() or not (folder / 'plan.json').exists():
            continue
        plan = json.loads((folder / 'plan.json').read_text())
        if plan.get('weights') != 'unsloth' or 'screen_request' not in plan:
            continue
        if not (folder / 'result.json').exists():
            raise RuntimeError('An Unsloth screen has not reached a terminal receipt: ' + folder.name)
        result = json.loads((folder / 'result.json').read_text())
        raw_rows = json.loads((folder / 'measurements.json').read_text()) if (folder / 'measurements.json').exists() else []
        samples = result.get('samples', [])
        rows = []
        for raw in raw_rows:
            timing = raw['timings']
            request_ids.append(raw['request_id'])
            rows.append({k: raw.get(k) for k in ('repeat', 'request_id', 'correct', 'finish',
                'wall_seconds', 'ttft_seconds', 'ordered_retrieval_correct', 'prompt_sha256')} | {
                'input_tokens': raw.get('usage', {}).get('prompt_tokens'),
                'output_tokens': timing.get('predicted_n'),
                'decode_tokens': timing.get('predicted_n', 0) - 1,
                'decode_ms': timing.get('predicted_ms'),
                'engine_decode_tps': timing.get('predicted_per_second'),
                'prefill_tps': timing.get('prompt_per_second'),
                'cached_input_tokens': timing.get('cache_n'),
                'draft_tokens': timing.get('draft_n'),
                'accepted_draft_tokens': timing.get('draft_n_accepted'),
                'oracle_passed': raw.get('oracle', {}).get('exit') == 0 if 'oracle' in raw else None,
                'reasoning_output': bool(raw.get('reasoning_text')),
            })
        complete = (result.get('status') == 'bounded_inference_completed'
            and result.get('retired') is True and not result.get('retirement_error')
            and len(rows) == plan['screen_request']['repeats']
            and all(x['correct'] is True and x['finish'] == 'stop' for x in rows))
        duration = sum(x['decode_ms'] or 0 for x in rows)
        pooled = sum(x['decode_tokens'] for x in rows) / (duration / 1000) if complete and duration else None
        cases.append({'run': folder.name, 'request': plan['screen_request'],
            'status': result.get('status'), 'reason': result.get('reason'),
            'retired': result.get('retired'), 'retirement_error': result.get('retirement_error'),
            'ready_seconds': result.get('ready_seconds'), 'complete_correct_screen': complete,
            'pooled_engine_decode_tps': pooled,
            'pooled_correct_code_tps': pooled if complete and plan['screen_request']['task'].startswith('code')
                and plan['screen_request']['mode'] == 'greedy' else None,
            'settings': {k: plan.get(k) for k in ('threads', 'ubatch', 'draft_max', 'draft_kv',
                'draft_ubatch', 'draft_sampling', 'context_capacity', 'context_checkpoints',
                'prompt_cache_mib', 'cpu_gate_up_layers', 'partial_layer12_down_gpu', 'op_offload')},
            'backend_environment': plan.get('backend_environment', {}),
            'argv': plan['argv'], 'source_sha256': plan['source_sha256'],
            'model': plan['model'], 'rows': rows, 'allocations': result.get('allocations'),
            'minimum_available_ram_gib': min(x['available_ram'] for x in samples) / guard.GIB if samples else None,
            'minimum_commit_headroom_gib': min(x['commit_limit'] - x['committed'] for x in samples) / guard.GIB if samples else None,
            'baseline_dedicated_gpu_gib': samples[0]['gpu_dedicated'] / guard.GIB if samples else None,
            'peak_dedicated_gpu_gib': max(x['gpu_dedicated'] for x in samples) / guard.GIB if samples else None,
            'baseline_shared_gpu_mib': samples[0]['gpu_shared'] / 2**20 if samples else None,
            'peak_shared_gpu_mib': max(x['gpu_shared'] for x in samples) / 2**20 if samples else None,
            'receipt_sha256': hashlib.sha256((folder / 'result.json').read_bytes()).hexdigest(),
        })
    if len(request_ids) != len(set(request_ids)):
        raise RuntimeError('Duplicate request identity across screens')
    document = {'date': '2026-11-01', 'timezone': 'America/Toronto',
        'scope': 'Guarded exploratory screens; not an accepted performance upgrade',
        'model': guard.UNSLOTH_MODEL, 'context_capacity': 131072, 'kv_minimum': 'Q8_0',
        'decode_accounting': 'Native predicted_n minus first token charged to prefill, divided by predicted_ms; reasoning never qualifies correct-code throughput',
        'attempts': len(cases), 'responses': len(request_ids), 'unique_request_ids': True,
        'all_owned_processes_retired': all(x['retired'] is True and not x['retirement_error'] for x in cases),
        'cases': cases}
    output = Path(__file__).resolve().parents[2] / 'docs/benchmarks/results/2026-11-01_qwen36-unsloth-integrated-mtp-q4km.summary.json'
    output.write_text(json.dumps(document, indent=2) + '\n')
    print(json.dumps({'output': str(output), 'attempts': len(cases), 'responses': len(request_ids),
        'all_retired': document['all_owned_processes_retired'],
        'complete_coding_screens': [{'run': x['run'], 'pooled_tps': x['pooled_correct_code_tps']} for x in cases
            if x['pooled_correct_code_tps'] is not None]}, indent=2))


if __name__ == '__main__':
    summarize()
