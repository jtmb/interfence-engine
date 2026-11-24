"""Matched multi-model screen/acceptance through the shared controller, with frozen oracles."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import shutil
import subprocess
import sys
import threading
import time

import psutil

SOURCE = Path(__file__).resolve().parent
sys.path.insert(0, str(SOURCE.parent / 'runtime'))
from monitor_bootstrap import protected_key, request_json
from prepare_models import UNCENSORED, QWEN36, ROOT, QUALIFIED_HASH
from run import toronto_stamp, digest


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def registry_prompt(records, keys, task):
    lines = ['Read this synthetic source registry; preserve its three CONTEXT_KEY constants.']
    for index in range(records):
        if index in (1, records // 2, records - 2):
            number = (1, records // 2, records - 2).index(index)
            lines.append(f'CONTEXT_KEY_{number+1} = "{keys[number]}"')
        lines.append(f'def registry_{index:06d}(x):\n    """Entry {index}: validate input and preserve ordinary request order."""\n    return (x + {index%997}) % {index%43+1}\n')
    return '\n'.join(lines) + '\n\n' + task + '\nAlso include CONTEXT_KEYS = (CONTEXT_KEY_1_value, CONTEXT_KEY_2_value, CONTEXT_KEY_3_value), replacing the placeholders with the exact strings found in the source registry.'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', choices=('screen', 'acceptance'), default='screen')
    parser.add_argument('--name', required=True)
    parser.add_argument('--contexts', nargs='+', type=int, choices=(4096, 32768, 128000), default=[4096, 32768, 128000])
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--system-load', action='store_true', help='User-authorized current-load trial; keep the 1 GiB sustained floor')
    parser.add_argument('--models', nargs='+', choices=('coder', 'qwen36-q4'), default=['coder', 'qwen36-q4'])
    args = parser.parse_args()
    if not all(c.islower() or c.isdigit() or c == '-' for c in args.name):
        parser.error('Use a lower-case descriptive name')
    stamp = toronto_stamp()
    label = f'{stamp}_{args.name}-intervals-{args.stage}'
    directory = ROOT / 'benchmarks' / stamp[:10] / label
    directory.mkdir(parents=True, exist_ok=False)
    os.environ['STRATA_BENCHMARK_DIR'] = str(directory)
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    import experiment as experiment
    from verifiers.check_context_keys import extract_keys
    profile = ROOT / 'strata-coder-uncensored-latest.json'
    report = {'run_id': label, 'date': stamp[:10], 'timezone': 'America/Toronto', 'stage': args.stage,
        'status': 'preflight', 'contexts': args.contexts, 'repeat': 3, 'batches': [], 'samples': [],
        'profile_before': digest(profile), 'source_hashes': {str(p.relative_to(SOURCE)): digest(p)
             for p in [Path(__file__), SOURCE / 'experiment.py', *list((SOURCE / 'verifiers').glob('*.py'))]},
        'decision': 'No upgrade accepted', 'cleanup': {'removed': [], 'retained': []}}
    report['current_system_load_authorized'] = args.system_load
    # Explicit on both models: family-card presence penalties otherwise silently
    # select a non-speculative path even at temperature0 in Qwen3.6.
    sampling = {'temperature': 0, 'top_k': 1, 'top_p': 1, 'seed': 42, 'min_p': 0,
                'repetition_penalty': 1, 'frequency_penalty': 0, 'presence_penalty': 0}
    report['matched_sampling'] = sampling
    report['token_count_policy'] = 'Anthropic count_tokens with thinking disabled, matching non-thinking chat generation'
    result_path = directory / 'result.json'
    save(result_path, report)
    stopping = threading.Event()
    thread = None
    original_key = None
    seen_ids = set()
    try:
        catalog = json.loads((ROOT / 'models.json').read_text())
        origin = f'http://{catalog["host"]}:{catalog["port"]}'
        report['admission_available_bytes'] = psutil.virtual_memory().available
        report['admission_free_bytes'] = {drive: shutil.disk_usage(drive).free for drive in ('C:\\', 'D:\\')}
        if report['admission_free_bytes']['C:\\'] < 15 * 2**30 or report['admission_free_bytes']['D:\\'] < 16 * 2**30:
            raise RuntimeError('Storage guard: retain15GiB on C: and D: after the bounded1GiB output estimate')
        if report['profile_before'] != QUALIFIED_HASH:
            raise RuntimeError('Qualified control profile changed')
        held = ROOT / 'gpu-hold.json'
        if held.is_file() and json.loads(held.read_text('utf-8-sig')).get('active', True):
            raise RuntimeError('Benchmark hold is active')
        original_key = protected_key()
        status = request_json(origin, '/v1/status', original_key)
        active = subprocess.run(['wsl.exe', '-d', 'kali-linux', '--', '/root/.opencode/bin/opencode',
            'api', 'GET', '/api/session/active'], capture_output=True, text=True, check=True, timeout=30)
        if json.loads(active.stdout)['data'] or status['activity']['in_flight']:
            raise RuntimeError('Pre-existing OpenCode/Strata work is active; preserved')
        if not status.get('controller'):
            raise RuntimeError('Shared controller is not installed')
        if report['admission_available_bytes'] < (1 if args.system_load else 23) * 2**30 and not status['loaded']:
            raise RuntimeError('23 GiB available RAM admission guard failed')
        report['model_profiles'] = catalog['models']
        report['engine_sha256'] = digest(ROOT / 'candidate-0.1.52/engine/strata.exe')
        if args.dry_run:
            report['status'] = 'admitted-dry-run'
            return
        experiment.BASE = origin
        experiment.AUTH_HEADERS['Authorization'] = 'Bearer ' + original_key

        def monitor():
            low = 0
            while not stopping.wait(1):
                sample = {'at': time.time(), 'available': psutil.virtual_memory().available, 'processes': []}
                sample['free_bytes'] = {drive: shutil.disk_usage(drive).free for drive in ('C:\\', 'D:\\')}
                for process in psutil.process_iter(['name', 'pid']):
                    if (process.info['name'] or '').lower() != 'strata.exe':
                        continue
                    try:
                        memory = process.memory_info()
                        sample['processes'].append({'pid': process.pid, 'rss': memory.rss, 'private': memory.private})
                    except psutil.Error:
                        pass
                try:
                    metrics = experiment.api('/metrics', timeout=5)
                    hardware = metrics.get('hardware') or {}
                    sample['hardware'] = {k: hardware.get(k) for k in ('gpu_util', 'gpu_mem_used', 'gpu_mem_total', 'gpu_temp', 'gpu_power')}
                except Exception:
                    pass
                report['samples'].append(sample)
                low = low + 1 if sample['available'] < 2**30 else 0
                disk_low = min(sample['free_bytes'].values()) < 15 * 2**30
                if low >= 3 or disk_low:
                    report['storage_guard' if disk_low else 'memory_guard'] = sample
                    experiment.ABORT_DETAILS['reason'] = '15 GiB storage floor reached' if disk_low else '1 GiB sustained RAM floor reached'
                    experiment.ABORT.set()
                    for response in list(experiment.ACTIVE):
                        try: response.fp.raw._sock.shutdown(socket.SHUT_RDWR)
                        except (AttributeError, OSError): pass
                    return
        thread = threading.Thread(target=monitor, daemon=True); thread.start()
        report['status'] = 'running'
        fixture_path = ROOT / 'benchmarks/fixtures/intervals-v1.json'
        fixture = json.loads(fixture_path.read_text())
        report['fixture_sha256'] = digest(fixture_path)
        prompts = {}
        order = [{'coder': UNCENSORED, 'qwen36-q4': QWEN36}[model] for model in args.models]
        if args.stage == 'acceptance':
            if args.models != ['coder', 'qwen36-q4']:
                raise RuntimeError('Acceptance requires both matched models')
            order = [UNCENSORED, QWEN36, QWEN36, UNCENSORED]
        for context in args.contexts:
            for batch_index, model in enumerate(order):
                if experiment.ABORT.is_set():
                    raise RuntimeError('RAM guard aborted this qualification')
                experiment.api('/v1/unload', {}, timeout=120)
                if psutil.virtual_memory().available < (1 if args.system_load else 23) * 2**30:
                    raise RuntimeError('Next batch did not satisfy the declared RAM admission guard')
                start = time.perf_counter()
                started_at = time.time()
                batch = {'model': model, 'context_target': context, 'position': batch_index,
                         'started_at': started_at, 'requests': []}
                report['batches'].append(batch)
                save(result_path, report)
                try:
                    loaded = experiment.api('/v1/load', {'model': model}, timeout=600)
                finally:
                    batch['load_s'] = time.perf_counter() - start
                if not loaded.get('loaded') or loaded.get('model') != model:
                    raise RuntimeError('Wrong model loaded')
                if experiment.ABORT.is_set():
                    raise RuntimeError('Benchmark memory floor reached during load; no generation sent')
                batch['loaded_engine_info'] = experiment.api('/metrics').get('engine')
                if context not in prompts:
                    if context == 128000:
                        prompt = registry_prompt(fixture['registry_records'], fixture['expected_keys'], experiment.SHORT_PROMPT)
                        if hashlib.sha256(prompt.encode()).hexdigest() != fixture['promptSHA256']:
                            raise RuntimeError('Frozen near-128K prompt changed')
                    else:
                        low, high, prompt = 8, 2000, None
                        while low <= high:
                            mid = (low + high) // 2
                            candidate = registry_prompt(mid, fixture['expected_keys'], experiment.SHORT_PROMPT)
                            count = experiment.api('/v1/messages/count_tokens', {'model': model,
                                'messages': [{'role': 'user', 'content': candidate}],
                                'thinking': {'type': 'disabled'}})['input_tokens']
                            if count <= context: prompt = candidate; low = mid + 1
                            else: high = mid - 1
                    prompts[context] = prompt
                prompt = prompts[context]
                count = experiment.api('/v1/messages/count_tokens', {'model': model,
                    'messages': [{'role': 'user', 'content': prompt}],
                    'thinking': {'type': 'disabled'}})['input_tokens']
                if not context - 100 <= count <= context:
                    raise RuntimeError('Actual prompt occupancy differs from matched target')
                batch.update(prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(), input_tokens=count)
                for repeat in range(3):
                    item = {'repeat': repeat}
                    batch['requests'].append(item)
                    previous = {r['id'] for r in experiment.api('/metrics')['requests']}
                    experiment.streaming({'model': model, 'messages': [{'role': 'user', 'content': prompt}],
                        'max_tokens': 2400, 'reasoning_effort': 'none', 'chat_template_kwargs': {'enable_thinking': False},
                        **sampling}, item)
                    try:
                        code = experiment.validate(item['text'])
                        generated = directory / f'answer-{context}-{batch_index}-{repeat}.py'
                        generated.write_text(code, encoding='utf-8')
                        check = subprocess.run([sys.executable, '-B', str(SOURCE / 'verifiers/verify_intervals.py'),
                            str(generated)], capture_output=True, text=True, timeout=15)
                        item['verification'] = {'exit': check.returncode, 'stdout': check.stdout, 'stderr': check.stderr}
                        item['ordered_retrieval_correct'] = extract_keys(code) == tuple(fixture['expected_keys'])
                    except Exception as error:
                        item['verification'] = {'error': type(error).__name__}
                    new = [r for r in experiment.api('/metrics')['requests'] if r['id'] not in previous]
                    if len(new) != 1:
                        raise RuntimeError('Unique request timing could not be attributed')
                    metric = item['engine_request'] = new[0]
                    usage = item.get('usage') or {}
                    try:
                        independently_correct = item.get('verification', {}).get('exit') == 0 and json.loads(item['verification']['stdout']).get('passed') is True
                    except (KeyError, ValueError, TypeError):
                        independently_correct = False
                    item['eligible'] = (item.get('verification', {}).get('exit') == 0
                        and independently_correct and metric.get('id') not in seen_ids
                        and item.get('ordered_retrieval_correct') is True and item.get('finish_reasons') == ['stop']
                        and not item.get('reasoning_text') and usage.get('prompt_tokens') == count
                        and 0 < usage.get('completion_tokens', 0) and usage.get('total_tokens', 131073) <= 131072
                        and usage.get('total_tokens') == count + usage.get('completion_tokens', 0) and metric.get('prompt_tokens') == count
                        and metric.get('output_tokens') == usage.get('completion_tokens') and metric.get('decode_ms', 0) > 0)
                    seen_ids.add(metric['id'])
                    save(result_path, report)
                    print(json.dumps({'run': label, 'model': model, 'context': count, 'repeat': repeat,
                        'eligible': item['eligible'], 'raw_decode_tps': metric.get('decode_tok_s'), 'ttft_s': item.get('ttft_s')}), flush=True)
                if all(item.get('eligible') for item in batch['requests']):
                    batch['correct_code_tps'] = sum(r['usage']['completion_tokens'] for r in batch['requests']) * 1000 / sum(r['engine_request']['decode_ms'] for r in batch['requests'])
                else:
                    batch['correct_code_tps'] = None
                batch['ended_at'] = time.time()
        report['status'] = 'completed-measurement'
    except Exception as error:
        report.update(status='incomplete', error=str(error))
        if original_key:
            try: report['failure_status'] = experiment.api('/v1/status')
            except Exception: pass
        print(json.dumps({'run': label, 'status': 'incomplete', 'reason': str(error)}), flush=True)
        raise
    finally:
        stopping.set()
        if thread: thread.join(timeout=7)
        if original_key and not args.dry_run and report['batches']:
            try:
                report['final_unload'] = experiment.api('/v1/unload', {}, timeout=120)
                report['final_status'] = experiment.api('/v1/status')
                report['remaining_engine_pids'] = [p.pid for p in psutil.process_iter(['name'])
                    if (p.info['name'] or '').lower() in ('strata.exe', 'strata-vision.exe', 'strata-vision-hip.exe')]
            except Exception as error: report['unload_error'] = type(error).__name__
        report['profile_unchanged'] = digest(profile) == report['profile_before']
        report['cleanup']['retained'] = [{'path': str(directory), 'reason': 'Unique qualification manifests, responses, verifier failures and measured timing; no dependency/build copies'}]
        save(result_path, report)
        experiment.AUTH_HEADERS.pop('Authorization', None)
        original_key = None


if __name__ == '__main__':
    main()
