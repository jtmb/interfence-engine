"""Compare complete, independently verified near-context runs without selecting repeats."""
import argparse,datetime,json,math,pathlib,statistics

ROOT=pathlib.Path(r'F:\Lean-AMD\evidence')
p=argparse.ArgumentParser()
p.add_argument('control');p.add_argument('candidate')
p.add_argument('--selection',choices=['pinned-overlap','adapt48','async-balanced'],default='pinned-overlap')
p.add_argument('--installed',action='store_true',help='Require the authenticated installed endpoint and permit its reviewed transport fields')
a=p.parse_args()
summary=json.loads((ROOT/'strata-tps2-summary.json').read_text())
rows={r['label']:r for r in summary['rows']}
left,right=(rows[label] for label in (a.control,a.candidate))
raw_left,raw_right=(json.loads((ROOT/f'strata-{label}.json').read_text('utf-8-sig')) for label in (a.control,a.candidate))
if not left['all_request_correct_decode_tps'] or not right['all_request_correct_decode_tps']:
    raise SystemExit('Comparison requires complete runs with every coding, recall, context and completion check passing')
if len(left['requests'])!=len(right['requests']):raise SystemExit('Request counts differ')
if raw_left['engineSHA256']!=raw_right['engineSHA256']:raise SystemExit('Engine digest differs')
for key in ('task','reasoning_effort','expected_keys','promptSHA256'):
    if raw_left.get(key)!=raw_right.get(key):raise SystemExit(f'Unmatched workload: {key}')
expected_args=raw_left['config']['args']+(['--adapt-swaps','48'] if a.selection=='adapt48' else [])
argument_delta=[] if a.selection=='pinned-overlap' else ['--adapt-swaps','48']
if a.selection=='async-balanced':
    expected_args=list(raw_left['config']['args'])
    budget_index=expected_args.index('--resident-budget-gib')+1
    if float(expected_args[budget_index])!=4.0:raise SystemExit('Async comparison requires original4GiB resident control')
    expected_args[budget_index]='3.5'
    expected_args+=['--adapt-async','1']
    argument_delta=[{'flag':'--resident-budget-gib','before':4.0,'after':3.5},{'flag':'--adapt-async','before':None,'after':1}]
if expected_args!=raw_right['config']['args']:raise SystemExit('Engine arguments differ from the reviewed selection')
ignored_config={'log','env','args'}
if a.installed:
    if not raw_right.get('installedAuthenticatedEndpoint') or not raw_right.get('health_before',{}).get('api_key'):raise SystemExit('Installed authenticated endpoint was not verified')
    ignored_config|={'host','port','open_browser','lazy_load'}
for key in raw_left['config'].keys()|raw_right['config'].keys():
    if key not in ignored_config and raw_left['config'].get(key)!=raw_right['config'].get(key):raise SystemExit(f'Unmatched configuration: {key}')
if [r.get('promptSHA256') for r in raw_left['requests']] != [r.get('promptSHA256') for r in raw_right['requests']]:raise SystemExit('Request prompt bytes differ')
env_diff={k:[raw_left['config']['env'].get(k),raw_right['config']['env'].get(k)] for k in raw_left['config']['env'].keys()|raw_right['config']['env'].keys() if raw_left['config']['env'].get(k)!=raw_right['config']['env'].get(k)}
allowed={'STRATA_RESIDENT_PIN':['0','1'],'STRATA_ADAPT_OVERLAP':[None,'1'],'STRATA_ADAPT_OVERLAP_RESIDENT':[None,'1']} if a.selection=='pinned-overlap' else {}
if env_diff!=allowed:raise SystemExit(f'Unexpected candidate environment delta: {env_diff}')
pairs=[]
for i,(l,r) in enumerate(zip(left['requests'],right['requests'])):
    if l['prompt']!=r['prompt']:raise SystemExit('Actual prompt sizes differ')
    # Use raw milliseconds rather than rounded engine rates for arithmetic.
    lt=l['output']*1000/l['decode_ms'];rt=r['output']*1000/r['decode_ms']
    pairs.append(dict(index=i,control_tps=lt,candidate_tps=rt,ratio=rt/lt,control_output=l['output'],candidate_output=r['output']))
result=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),control=a.control,candidate=a.candidate,
    reviewed_selection=a.selection,argument_delta=argument_delta,
    verified_requests_each=len(pairs),engineSHA256=raw_left['engineSHA256'],environment_delta=env_diff,
    ordered_pairs=pairs,pooled_tps=dict(control=left['all_request_correct_decode_tps'],candidate=right['all_request_correct_decode_tps']),
    paired_geometric_rate_ratio=math.exp(statistics.mean(math.log(x['ratio']) for x in pairs)),
    candidate_faster_positions=sum(x['ratio']>1 for x in pairs),
    fresh_ttft_s=dict(control=left['requests'][0]['ttft_s'],candidate=right['requests'][0]['ttft_s']),
    memory_gib={side:dict(working_set=r['engine_peak_ws_gib'],private=r['engine_peak_private_gib']) for side,r in [('control',left),('candidate',right)]},
    overlap_windows_cumulative=right['overlap_windows_cumulative'],
    interpretation='Natural output lengths can differ. Report all ordered positions and pooled rates together; no significance or promotion claim follows automatically.')
out=ROOT/f'strata-{a.candidate}-vs-control.json'
if out.exists():raise SystemExit('Unique comparison receipt exists; preserve it')
out.write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
