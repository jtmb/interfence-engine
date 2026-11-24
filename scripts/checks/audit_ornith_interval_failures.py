"""Offline CPU audit of preserved Ornith answers. Never imports runtime or sends requests."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

REPO = Path(__file__).resolve().parents[2]
BENCHMARKS = REPO / 'scripts/benchmarks'
PROMPT_SHA256 = 'ec4047cb2042feb1bdea216f07e4b9dadd208ae26ac950d9e908ee68f3fc7d85'
RUNS = (
    ('subset-gpu', '2026-11-09_232801_ornith9b-q8-mtp3-gpu-sampling-b12177-vsub-budget-above120tps-093ea4', '00-mtp3-gpu-sampling'),
    ('full-head-gpu', '2026-11-09_233108_ornith9b-q8-mtp3-gpu-sampling-b12177-vsub-budget-above120tps-b50e35', '00-mtp3-gpu-sampling'),
    ('subset-cpu', '2026-11-09_233459_ornith9b-q8-mtp3-b12177-vsub-budget-above120tps-3840a7', '00-mtp3'),
)
# New mathematical counterexamples, not copied from the randomized oracle's cases.
CASES = (
    ('no-cuts', [(0, 4)], [], [(0, 4)]),
    ('internal-cut', [(0, 4)], [(1, 2)], [(0, 1), (2, 4)]),
    ('covering-cut', [(0, 4)], [(-1, 5)], []),
    ('left-overlap', [(0, 4)], [(-1, 1)], [(1, 4)]),
    ('right-overlap', [(0, 4)], [(3, 5)], [(0, 3)]),
    ('two-cuts', [(0, 6)], [(1, 2), (4, 5)], [(0, 1), (2, 4), (5, 6)]),
    ('outside-left', [(0, 4)], [(-2, -1)], [(0, 4)]),
    ('outside-right', [(0, 4)], [(5, 6)], [(0, 4)]),
    ('empty-base', [], [(1, 2)], []),
    ('degenerate-base', [(2, 2)], [], []),
    ('empty-cut', [(0, 4)], [(2, 2)], [(0, 4)]),
    ('unsorted-base', [(4, 6), (0, 2)], [], [(0, 2), (4, 6)]),
)

# Handwritten positive control, NOT a repaired/model-produced answer or acceptance result.
REFERENCE = '''def merge_intervals(intervals):
    out = []
    for lo, hi in sorted(intervals):
        if out and lo <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out

def subtract_intervals(base, cuts):
    result = [(lo, hi) for lo, hi in merge_intervals(base) if lo < hi]
    for cs, ce in merge_intervals(cuts):
        if cs == ce:
            continue
        next_result = []
        for lo, hi in result:
            if ce <= lo or cs >= hi:
                next_result.append((lo, hi))
            else:
                if lo < cs:
                    next_result.append((lo, cs))
                if ce < hi:
                    next_result.append((ce, hi))
        result = next_result
    return result
'''

PROBE = r'''
import ast, json, pathlib, sys
source = pathlib.Path(sys.argv[1]).read_text()
tree = ast.parse(source)
for node in ast.walk(tree):
    if isinstance(node, (ast.Import, ast.ImportFrom, ast.With, ast.AsyncWith, ast.Global, ast.Nonlocal)):
        raise ValueError('Probe permits no imports or external state')
    if isinstance(node, ast.Name) and node.id.startswith('__'):
        raise ValueError('Dunder name rejected')
    if isinstance(node, ast.Attribute) and node.attr.startswith('__'):
        raise ValueError('Dunder attribute rejected')
builtins = {name: value for name, value in (
    ('sorted', sorted), ('list', list), ('tuple', tuple), ('min', min), ('max', max),
    ('len', len), ('range', range), ('enumerate', enumerate), ('zip', zip),
    ('reversed', reversed), ('bool', bool), ('int', int), ('float', float), ('set', set),
    ('isinstance', isinstance), ('any', any))}
scope = {'__builtins__': builtins}
exec(compile(tree, '<saved-answer>', 'exec'), scope)
def cells(xs):
    return {x for lo, hi in xs for x in range(lo, hi)}
out = []
for name, base, cuts, expected in json.loads(sys.argv[2]):
    base = [tuple(pair) for pair in base]; cuts = [tuple(pair) for pair in cuts]
    expected = [tuple(pair) for pair in expected]
    before = (base[:], cuts[:])
    actual = scope['subtract_intervals'](base, cuts)
    semantic = cells(actual) == cells(expected)
    normalized = all(lo < hi for lo, hi in actual) and all(actual[j][1] <= actual[j+1][0] for j in range(len(actual)-1))
    unchanged = before == (base, cuts)
    out.append(dict(case=name, base=base, cuts=cuts, expected=expected, actual=actual,
                    semantic_correct=semantic, normalized=normalized, inputs_unchanged=unchanged,
                    passed=semantic and normalized and unchanged))
print(json.dumps(out))
'''


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def literal(path, name):
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError('Missing frozen literal: '+name)


def child(program, *args):
    result = subprocess.run([sys.executable, '-I', '-B', '-c', program, *map(str, args)],
                            capture_output=True, text=True, timeout=5)
    return {'exit': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr}


def probe(answer):
    result = child(PROBE, answer, json.dumps(CASES))
    if result['exit']:
        raise RuntimeError('CPU counterexample execution failed: '+result['stderr'][-1200:])
    return json.loads(result['stdout'])


def frozen_oracle(answer):
    source = (BENCHMARKS/'verifiers/verify_intervals_v2.py').read_text()
    anchor = "'isinstance':isinstance"
    if source.count(anchor) != 1:
        raise ValueError('Frozen any() compatibility anchor changed')
    return child(source.replace(anchor, anchor+",'any':any"), answer)


def audit(evidence_root, output):
    prompt_files = (BENCHMARKS/'experiment.py', BENCHMARKS/'qwen36_performance_screen.py',
                    BENCHMARKS/'verifiers/verify_intervals_v2.py')
    paths = list(prompt_files)
    for _, run, arm in RUNS:
        paths.extend(evidence_root/run/arm/name for name in ('answer-1.py', 'request-1.json', 'arm.json'))
    protected = {path: sha(path.read_bytes()) for path in paths}
    prompt = literal(prompt_files[0], 'SHORT_PROMPT')+literal(prompt_files[1], 'EXPLICIT_CONTRACT')
    if sha(prompt.encode()) != PROMPT_SHA256:
        raise ValueError('Frozen coding prompt changed')
    rows = []
    for label, run, arm in RUNS:
        folder = evidence_root/run/arm
        request = json.loads((folder/'request-1.json').read_bytes())
        receipt = json.loads((folder/'arm.json').read_bytes())['rows'][0]
        if request['messages'] != [{'role': 'user', 'content': prompt}]:
            raise ValueError('Preserved request differs from frozen prompt')
        expected = dict(temperature=.6, top_k=20, top_p=.95, min_p=0, seed=42,
                        repeat_penalty=1, presence_penalty=0, frequency_penalty=0,
                        max_tokens=8192, reasoning_budget_tokens=6144,
                        chat_template_kwargs={'enable_thinking': True}, cache_prompt=False)
        if any(request.get(key) != value for key, value in expected.items()):
            raise ValueError('Preserved sampling/thinking/budget differs from the declared request')
        if receipt['prompt_sha256'] != PROMPT_SHA256 or receipt['finish'] != 'stop' or receipt['correct'] is not False:
            raise ValueError('Preserved arm is not the expected complete incorrect answer')
        cleaned = re.sub(r'^```(?:python)?\s*|\s*```$', '', receipt['text'].strip())
        if cleaned.strip() != (folder/'answer-1.py').read_text().strip():
            raise ValueError('Saved code differs from preserved final answer')
        oracle = frozen_oracle(folder/'answer-1.py')
        matches = oracle['stderr'].splitlines()[-1:] == receipt['oracle']['stderr'].splitlines()[-1:]
        rows.append(dict(label=label, run=run, prompt_sha256=sha(prompt.encode()),
            code_sha256=sha((folder/'answer-1.py').read_bytes()),
            final_text_sha256=sha(receipt['text'].encode()), reasoning_sha256=sha(receipt['reasoning_text'].encode()),
            preserved_raw_tps=receipt['timings']['predicted_per_second'],
            frozen_oracle=oracle, original_failure_assertion_matches=matches,
            counterexamples=probe(folder/'answer-1.py')))
    reference = output/'handwritten-control.py'
    with reference.open('x') as stream:
        stream.write(REFERENCE)
    try:
        control = dict(kind='Handwritten oracle/probe positive control; NOT model-quality acceptance',
                       source_sha256=sha(REFERENCE.encode()), frozen_oracle=frozen_oracle(reference),
                       counterexamples=probe(reference))
    finally:
        if reference.read_text() != REFERENCE:
            raise RuntimeError('Owned positive-control file changed; retained')
        reference.unlink()  # Both isolated child consumers have already exited.
    unchanged = all(sha(path.read_bytes()) == digest for path, digest in protected.items())
    return dict(scope='Offline CPU analysis only; no inference, controller calls or runtime imports',
        auditor_sha256=sha(Path(__file__).read_bytes()),
        prompt_sha256=PROMPT_SHA256, frozen_sources={str(p): protected[p] for p in prompt_files},
        preserved_inputs_verified=len(protected), preserved_inputs_unchanged=unchanged,
        all_three_original_failures_reproduced=all(row['frozen_oracle']['exit'] != 0 and
            row['original_failure_assertion_matches'] for row in rows),
        subset_cpu_gpu_identical=all(rows[0][key] == rows[2][key] for key in ('code_sha256', 'final_text_sha256', 'reasoning_sha256')),
        handwritten_control=control, answers=rows,
        generation_root_cause='Unknown: algorithm errors proven, backend/template/budget causality not established',
        qualified_120tps=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    owned = Path(r'D:\Codex\strata\model-setup').resolve()
    if os.name != 'nt' or not args.output.resolve().is_relative_to(owned):
        parser.error('Audit output must be a fresh private directory under D:\\Codex\\strata\\model-setup')
    args.output.mkdir(exist_ok=False)
    try:
        (args.output/'declaration.json').write_text(json.dumps(dict(owner='Owner-requested correctness research',
            peak_generated_estimate_bytes=2*2**20, generated_paths=[str(args.output)],
            regeneration='audit_ornith_interval_failures.py against the three immutable saved arms',
            protected_inputs='Frozen prompts/oracle, original answers/requests/arm receipts, all runtimes/models/workloads',
            inference=False), indent=2)+'\n')
        report = audit(args.evidence_root, args.output)
        (args.output/'audit.json').write_text(json.dumps(report, indent=2)+'\n')
        if not (report['preserved_inputs_unchanged'] and report['all_three_original_failures_reproduced'] and
                report['subset_cpu_gpu_identical'] and report['handwritten_control']['frozen_oracle']['exit'] == 0 and
                all(case['passed'] for case in report['handwritten_control']['counterexamples'])):
            raise RuntimeError('Offline audit integrity/control gate failed; evidence preserved')
        print(json.dumps(dict(output=str(args.output/'audit.json'),
            prompt_sha256=report['prompt_sha256'], preserved_inputs_unchanged=report['preserved_inputs_unchanged'],
            original_failures_reproduced=3, handwritten_frozen_control=json.loads(report['handwritten_control']['frozen_oracle']['stdout']),
            answers=[dict(label=row['label'], frozen_exit=row['frozen_oracle']['exit'],
                failed_counterexamples=[case for case in row['counterexamples'] if not case['passed']]) for row in report['answers']],
            no_model_quality_or_speed_acceptance=True), indent=2))
    finally:
        # Durable research receipts are retained; no original artifacts or runtime files are modified.
        pass


if __name__ == '__main__':
    main()
