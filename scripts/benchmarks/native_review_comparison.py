"""Read-only evaluation of a declared B/A,A/B native workflow comparison.

These protocols place the same generic review instruction differently. This is
task latency/prefill-work evidence, never a matched native-kernel TPS claim.
"""
import argparse
import json
import math
from pathlib import Path


def metrics(result):
    if (result.get('status')!='passed' or not result.get('retired') or
            not result.get('independent_passed') or not result.get('assessment',{}).get('final_marker') or
            result.get('assessment',{}).get('tool_errors') or not result.get('guard_settings_unchanged') or
            not result.get('protected_runtime_unchanged') or not result.get('fixture_protected_unchanged') or
            not result.get('wire_parameters_verified') or not result.get('context_isolation_verified')):
        raise ValueError('A failed/partial/uncorrected native arm cannot qualify any improvement')
    rows=result['final_native_timings']
    return {'workflow_seconds':result['workflow_seconds'],
        'new_prompt_tokens':sum(x['timings']['prompt_n'] for x in rows),
        'cached_prompt_tokens':sum(x['timings'].get('cache_n',0) for x in rows),
        'prompt_seconds':sum(x['timings']['prompt_ms'] for x in rows)/1000,
        'output_tokens':sum(x['usage']['completion_tokens'] for x in rows),
        'decode_seconds':sum(x['timings']['predicted_ms'] for x in rows)/1000,
        'requests':len(rows)}


def evaluate(results):
    if len(results)!=4:raise ValueError('Exactly the four declared B/A,A/B positions are required')
    placements=['initial-system','post-test-system','post-test-system','initial-system']
    reference=results[0]['declaration'];rows=[]
    for index,(result,placement) in enumerate(zip(results,placements),1):
        declaration=result['declaration']
        for field in ('model','marker','fixture_prompt_sha256','independent_verifier_sha256','protected_runtime','reference_fixture_sha256'):
            if declaration.get(field)!=reference.get(field):raise ValueError('Matched native fixture/runtime differs: '+field)
        for name in ('README.md','test_events.py','read-marker.txt'):
            if declaration['protected_fixture'][name]!=reference['protected_fixture'][name]:
                raise ValueError('Frozen visible input differs: '+name)
        if (declaration.get('review_placement')!=placement or declaration.get('maximum_completion_requests')!=10 or
                declaration.get('maximum_output_tokens_each')!=8192 or declaration.get('maximum_final_self_corrections')!=1 or
                declaration.get('maximum_contract_review_reminders')!=1):raise ValueError('Declared placement/budget differs')
        rows.append({'position':index,'placement':placement,**metrics(result)})
    pairs=[]
    for candidate,control in ((rows[0],rows[1]),(rows[3],rows[2])):
        pairs.append({key:candidate[key]/control[key] for key in ('workflow_seconds','new_prompt_tokens','prompt_seconds')})
    totals={}
    for name,selected in (('candidate',[rows[0],rows[3]]),('control',[rows[1],rows[2]])):
        totals[name]={key:sum(r[key] for r in selected) for key in rows[0] if key not in ('position','placement')}
    ratio=totals['candidate']['workflow_seconds']/totals['control']['workflow_seconds']
    geometric=math.sqrt(pairs[0]['workflow_seconds']*pairs[1]['workflow_seconds'])
    prefill=all(p['new_prompt_tokens']<1 and p['prompt_seconds']<=.85 for p in pairs)
    latency=prefill and ratio<=.95 and geometric<=.95 and all(p['workflow_seconds']<1 for p in pairs)
    return {'scope':'Fresh B/A,A/B native workflow protocol comparison, not engine TPS qualification',
        'all_four_correct_and_retired':True,'rows':rows,'candidate_over_control_pairs':pairs,'totals':totals,
        'pooled_workflow_ratio':ratio,'paired_geometric_workflow_ratio':geometric,
        'prefill_work_reduction_qualified':prefill,'workflow_latency_improvement_qualified':latency,
        'native_kernel_tps_improvement_claimed':False,
        'tradeoffs':'Same review text delivered earlier may change tool count, generated tokens and model self-corrections. Report every position; do not compare raw per-token decode rates as a kernel gain.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',nargs=4,type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    result=evaluate([json.loads(p.read_text(encoding='utf-8')) for p in args.results])
    with args.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
