"""Explicit shared-controller Ornith Q8 MTP qualification toward the owner's100TPS target."""
import argparse
import json
import math
from pathlib import Path
import re
import secrets
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import agentic9b_models as assets
import agentic9b_runtime as runtime
from agentic9b_screen import ControllerAPI,sha,guard_report
from cybertiel_mtp_screen import verify_code
from qwen36_performance_screen import perform
from run import toronto_stamp


def eligible_rate(row):
    timing=row.get('timings',{});usage=row.get('usage',{})
    tokens=timing.get('predicted_n');milliseconds=timing.get('predicted_ms')
    if (not row.get('correct') or row.get('finish')!='stop' or not row.get('request_id') or
            type(tokens) is not int or tokens<=1 or usage.get('completion_tokens')!=tokens or
            not isinstance(milliseconds,(float,int)) or not math.isfinite(milliseconds) or milliseconds<=0):
        raise ValueError('Incomplete/incorrect/truncated or mismatched native timing evidence')
    # llama.cpp excludes the first generated token from its measured decode span.
    rate=(tokens-1)*1000/milliseconds
    advertised=timing.get('predicted_per_second')
    if not isinstance(advertised,(int,float)) or not math.isclose(rate,advertised,rel_tol=.002):
        raise ValueError('Engine rate differs from raw native decode counters')
    return rate


def target_sampler_evidence(text):
    initialized='setting backend sampler for seq_id' in text
    disabled=[line.strip() for line in text.splitlines() if 'backend sampling' in line and
        ('disabling' in line or 'not compatible' in line)]
    return {'native_backend_sampler_initialized':initialized,'native_disable_messages':disabled,
        'backend_sampling_not_disabled':initialized and not disabled}


def draft_vocab_evidence(text):
    rows=[{'draft_rows':int(a),'full_vocab':int(b),'copied_heads':int(c)} for a,b,c in
        re.findall(r'vsub_init: vocab_subset: (\d+) of (\d+) ids [^\n]*?, (\d+) LM head\(s\)',text)]
    fallbacks=[line.strip() for line in text.splitlines() if 'vocab_subset:' in line and
        any(word in line for word in ('full LM head','not supported','failed','outside'))]
    return {'native_copied_heads':rows,'fallback_messages':fallbacks,'draft_subset_confirmed':bool(rows) and not fallbacks and
        all(row['draft_rows']==65536 and row['full_vocab']==248320 and row['copied_heads']>0 for row in rows)}


def summarize(arms,mtp,target_tps=100):
    if type(target_tps) is not int or target_tps not in (100,120):raise ValueError('Unreviewed TPS floor')
    variant=lambda arm:arm.get('variant',str(arm['mtp']))
    control_key=variant(arms[0]) if arms else None
    candidate_key=variant(arms[1]) if len(arms)>1 else None
    if (len(arms)!=4 or control_key==candidate_key or arms[1]['mtp']!=mtp or
            [variant(arm) for arm in arms]!=[control_key,candidate_key,candidate_key,control_key]):
        raise ValueError('Two fresh matched A/B then B/A pairs required')
    seen=set();by_depth={};ratios=[]
    for arm in arms:
        if arm.get('gpu_kernel')=='profile' or arm.get('profile',{}).get('agentic9b_gpu_kernel')=='profile':
            raise ValueError('Instrumented GPU diagnostics cannot qualify a speed upgrade')
        if not arm.get('retired') or not arm.get('guard_clean') or len(arm['rows'])!=2:
            raise ValueError('Missing retirement, native guard or scheduled request')
        if arm.get('backend_sampling') and not arm.get('target_sampler_evidence',{}).get('backend_sampling_not_disabled'):
            raise ValueError('Requested target GPU sampling was not confirmed in native evidence')
        if (arm.get('engine') in runtime.DRAFT_VOCAB_ENGINES and not arm.get('profile',{}).get('agentic9b_full_draft_head') and
                not arm.get('draft_vocab_evidence',{}).get('draft_subset_confirmed')):
            raise ValueError('Requested smaller draft head was not confirmed in native evidence')
        for row in arm['rows']:
            eligible_rate(row)
            if row['request_id'] in seen:raise ValueError('Reused native request identity')
            seen.add(row['request_id'])
            if arm['mtp'] and not (row['timings'].get('draft_n',0)>0 and row['timings'].get('draft_n_accepted',0)>0):
                raise ValueError('Native MTP acceptance unavailable')
        by_depth.setdefault(variant(arm),[]).extend(arm['rows'])
    for left,right in ((arms[0],arms[1]),(arms[3],arms[2])):
        for control,candidate in zip(left['rows'],right['rows'],strict=True):
            for key in ('prompt_sha256','repeat','task','mode','sampling','max_tokens_requested','occupied_prompt_depth_requested'):
                if control.get(key)!=candidate.get(key):raise ValueError('Matched request identity differs: '+key)
            ratios.append(eligible_rate(candidate)/eligible_rate(control))
    result={}
    for depth,rows in by_depth.items():
        result[str(depth)]={'rates':[eligible_rate(row) for row in rows],
            'pooled_reasoning_inclusive_decode_tps':sum(row['timings']['predicted_n']-1 for row in rows)*1000/
                sum(row['timings']['predicted_ms'] for row in rows),
            'wall_seconds':[row['wall_seconds'] for row in rows],
            'ttft_seconds':[row.get('ttft_seconds') for row in rows],
            'prompt_tokens':[row['usage'].get('prompt_tokens') for row in rows],
            'output_tokens':[row['usage']['completion_tokens'] for row in rows]}
    pooled=result[candidate_key]['pooled_reasoning_inclusive_decode_tps']/result[control_key]['pooled_reasoning_inclusive_decode_tps']-1
    paired=math.exp(sum(math.log(ratio) for ratio in ratios)/len(ratios))-1
    all_candidate_rates=result[candidate_key]['rates']
    return {'variants':result,'control_variant':control_key,'candidate_variant':candidate_key,
        'paired_ratios':ratios,'paired_geometric_gain':paired,'pooled_gain':pooled,
        'speed_improvement_qualified':pooled>=.05 and paired>=.05 and all(ratio>1 for ratio in ratios),
        'owner_100tps_target_met':min(all_candidate_rates)>=100 and result[candidate_key]['pooled_reasoning_inclusive_decode_tps']>=100,
        'declared_target_tps':target_tps,'declared_target_met':min(all_candidate_rates)>=target_tps and result[candidate_key]['pooled_reasoning_inclusive_decode_tps']>=target_tps,
        'rate_definition':'Reasoning-inclusive engine decode, not final-code-only throughput or end-to-end wall speed',
        'occupied_near128k_qualified':False,'automatic_promotion':False}


def retire(api,native):
    current=api.request('GET','/v1/status')
    if current.get('model')!=native or current.get('activity',{}).get('in_flight'):
        raise RuntimeError('Active/externally changed selection preserved; retirement deferred')
    api.request('POST','/v1/unload',{},timeout=90);after=api.request('GET','/v1/status')
    snapshot=after.get('load_memory_guard',{});report=guard_report(snapshot)
    from qwen36_allocation_guard import psutil
    listeners=[c for c in psutil.net_connections(kind='tcp') if c.laddr and c.laddr.port==19082 and c.status=='LISTEN']
    retired=after.get('loaded') is False and snapshot.get('retired') is True and not listeners
    clean=(report.get('status')=='bounded_inference_completed' and report.get('retired') is True and
        report.get('action_worker_retired') is True and report.get('telemetry_worker_retired') is True and
        not report.get('reason') and not report.get('retirement_error'))
    return {'after':after,'retired':retired,'guard_clean':clean,'guard':{k:report.get(k) for k in
        ('status','reason','host_extrema','allocations','ready_seconds','retired','action_worker_retired',
         'telemetry_worker_retired','retirement_error')}}


def arm(api,parent,mtp,index,repeats=2,occupied=0,backend_sampling=False,pageable=False,reasoning_budget_tokens=None,ubatch=256,engine='b11988',draft_sampling='probabilistic',gpu_kernel='auto',full_draft_head=False):
    api.idle_unloaded();assets.disk_guard(0)
    cfg=runtime.profile('ornith',mtp=mtp,backend_sampling=backend_sampling,pageable=pageable,ubatch=ubatch,engine=engine,draft_sampling=draft_sampling,gpu_kernel=gpu_kernel,full_draft_head=full_draft_head);native=cfg['model_name']
    record={'mtp':mtp,'backend_sampling':backend_sampling,'reasoning_budget_tokens':reasoning_budget_tokens,
        'variant':native,'native':native,'engine':engine,'draft_sampling':draft_sampling,'gpu_kernel':gpu_kernel,'rows':[],'profile':cfg}
    output=parent/(f'{index:02d}-mtp{mtp}'+('-gpu-sampling' if backend_sampling else ''));output.mkdir()
    try:
        record['load']=api.request('POST','/v1/load',{'model':native,'only_if_unloaded':True},timeout=600)
        if record['load'].get('loaded_model')!=native:raise RuntimeError('Exact native model load not confirmed')
        record['rows']=perform(output,native,repeats,occupied,task='code-explicit',mode='coding-thinking',
            host='192.168.0.13',port=8082,headers={'Authorization':'Bearer '+api.key},code_verifier=verify_code,
            ornith_reasoning_budget=reasoning_budget_tokens)
        for row in record['rows']:
            eligible_rate(row)
            if mtp and not (row['timings'].get('draft_n',0)>0 and row['timings'].get('draft_n_accepted',0)>0):
                raise RuntimeError('Requested MTP was not positively accepted by the native engine')
    except BaseException as error:
        record['error']=type(error).__name__+': '+str(error)
        path=output/'measurements.json'
        if path.exists():record['rows']=json.loads(path.read_text())
    finally:
        try:
            record.update(retire(api,native))
            path=Path(record['after']['load_memory_guard']['report']).parent
            text=(path/'stderr.log').read_text(errors='replace')
            record['target_sampler_evidence']=target_sampler_evidence(text)
            if engine in runtime.DRAFT_VOCAB_ENGINES:record['draft_vocab_evidence']=draft_vocab_evidence(text)
            if engine==runtime.BUDGET_ENGINE:record['gpu_budget_evidence']={'native_forced_overrides':text.count('Reasoning budget in FORCING. Overriding with forced token:'),'reasoning_budget_tokens':reasoning_budget_tokens,'full_draft_head':full_draft_head}
        except BaseException as error:record['retirement_error']=str(error)
        (output/'arm.json').write_text(json.dumps(record,indent=2)+'\n')
        print(json.dumps({'output':str(output),'mtp':mtp,'error':record.get('error'),'retired':record.get('retired'),
            'guard_clean':record.get('guard_clean'),'rates':[r.get('timings',{}).get('predicted_per_second') for r in record['rows']]}),flush=True)
    if (record.get('error') or not record.get('retired') or not record.get('guard_clean') or
            (backend_sampling and not record.get('target_sampler_evidence',{}).get('backend_sampling_not_disabled')) or
            (engine in runtime.DRAFT_VOCAB_ENGINES and not full_draft_head and not record.get('draft_vocab_evidence',{}).get('draft_subset_confirmed'))):
        raise RuntimeError('Spent native arm stopped; inspect preserved evidence before a changed trial')
    return record


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',action='store_true')
    parser.add_argument('--mtp',choices=(2,3,4,6),type=int,default=2)
    parser.add_argument('--backend-sampling',action='store_true')
    parser.add_argument('--control-mtp',choices=(0,2,3,4,6),type=int,default=0)
    parser.add_argument('--control-backend-sampling',action='store_true')
    parser.add_argument('--pageable',action='store_true')
    parser.add_argument('--reasoning-budget',type=int,choices=(4096,6144))
    parser.add_argument('--ubatch',type=int,choices=(32,128,256),default=256)
    parser.add_argument('--engine',choices=runtime.ENGINE_VERSIONS,default='b11988')
    parser.add_argument('--control-engine',choices=runtime.ENGINE_VERSIONS,default='b11988')
    parser.add_argument('--target-tps',type=int,choices=(100,120),default=100)
    parser.add_argument('--draft-sampling',choices=('probabilistic','greedy'),default='probabilistic')
    parser.add_argument('--control-draft-sampling',choices=('probabilistic','greedy'),default='probabilistic')
    parser.add_argument('--gpu-kernel',choices=('auto','mmq'),default='auto')
    parser.add_argument('--control-gpu-kernel',choices=('auto','mmq'),default='auto')
    parser.add_argument('--full-draft-head',action='store_true');parser.add_argument('--control-full-draft-head',action='store_true')
    parser.add_argument('--pilot-only',action='store_true');args=parser.parse_args()
    if args.reasoning_budget is not None and any(gpu and engine!=runtime.BUDGET_ENGINE for gpu,engine in
            ((args.backend_sampling,args.engine),(args.control_backend_sampling,args.control_engine))):
        parser.error('A separate reasoning budget disables target GPU sampling except on the pinned compatibility build; thinking and8192 cap must remain')
    control={'mtp':args.control_mtp,'backend_sampling':args.control_backend_sampling,'pageable':args.pageable,'reasoning_budget_tokens':args.reasoning_budget,'ubatch':args.ubatch,'engine':args.control_engine,'draft_sampling':args.control_draft_sampling,'gpu_kernel':args.control_gpu_kernel}
    candidate={'mtp':args.mtp,'backend_sampling':args.backend_sampling,'pageable':args.pageable,'reasoning_budget_tokens':args.reasoning_budget,'ubatch':args.ubatch,'engine':args.engine,'draft_sampling':args.draft_sampling,'gpu_kernel':args.gpu_kernel}
    control['full_draft_head']=args.control_full_draft_head;candidate['full_draft_head']=args.full_draft_head
    if any((v['mtp'],v['backend_sampling']) not in runtime.ORNITH_SCREEN_VARIANTS for v in (control,candidate)):
        parser.error('Requested combination is outside the staged Ornith-only matrix')
    if control==candidate:parser.error('Control and candidate must be distinct')
    declaration={'model':'Ornith-1.5-9B Q8_0','configured_context':131072,'kv':'Q8_0/Q8_0',
        'thinking':True,'temperature':.6,'top_k':20,'top_p':.95,'seed':42,'output_cap':8192,'target_generated_tps':args.target_tps,
        'pilot':{'mtp':args.mtp,'requests':1,'gate':f'Independent correctness, natural completion, positive native MTP acceptance and >={args.target_tps}TPS'},
        'matched_order':[control,candidate,candidate,control],'requests_per_matched_arm':2,
        'objective':'Maximize validated sustained decode above100TPS, without altering model or cache precision',
        'reasoning_budget_tokens':args.reasoning_budget,
        'draft_sampling':args.draft_sampling,'draft_tradeoff':'Greedy refers only to proposed draft tokens; target temperature0.6 and thinking remain enabled, with native sample-and-match verification',
        'reasoning_tradeoff':('No separate reasoning budget; thinking stays on inside the original8192 total cap. This avoids the native positive-budget/GPU-sampler incompatibility.' if args.reasoning_budget is None else
            'Positive thinking budget reserves final-code room. GPU combinations require the hash-pinned forced-token compatibility build; no thinking-off, output-cap extension or oracle change'),
        'promotion':f'None automatic; >=5% pooled and paired improvement plus every candidate position>={args.target_tps}TPS',
        'scope':'Short occupied input; no near128K or universal coding quality claim',
        'endpoint':'Shared controller8082 and owned backend19082; never a raw parallel model server'}
    if not args.run:print(json.dumps(declaration,indent=2));return
    api=ControllerAPI();api.idle_unloaded();assets.disk_guard(0)
    root=assets.ROOT/'benchmarks/2026-11-09'/(toronto_stamp()+f'_ornith9b-q8-mtp{args.mtp}'+
        ('-gpu-sampling' if args.backend_sampling else '')+('-'+args.engine if args.engine!='b11988' else '')+
        f'-above{args.target_tps}tps-'+secrets.token_hex(3));root.mkdir(parents=True)
    report={'declaration':declaration,'root':str(root),'complete':False,'automatic_promotion':False}
    try:
        report['source_sha256']={str(path):sha(path.read_bytes()) for path in
            (Path(__file__).resolve(),Path(runtime.__file__).resolve(),Path(__file__).with_name('qwen36_performance_screen.py'),
             Path(__file__).parent/'verifiers/verify_intervals_v2.py')}
        (root/'declaration.json').write_text(json.dumps(report,indent=2)+'\n')
        pilot=arm(api,root,index=0,repeats=1,**candidate);report['pilot']=pilot
        if eligible_rate(pilot['rows'][0])<args.target_tps:
            report['rejected']=f'Complete pilot below{args.target_tps}TPS; no controls spent and no unchanged replay'
            return
        if args.pilot_only:
            report['pilot_completed']=True
            report['not_qualified']='Pilot-only screen; no fresh matched acceptance or promotion'
            return
        arms=[]
        for index,variant in enumerate(declaration['matched_order'],1):
            arms.append(arm(api,root,index=index,**variant))
        report.update(summarize(arms,args.mtp,args.target_tps),complete=True)
    except BaseException as error:
        report['error']=type(error).__name__+': '+str(error)
        raise
    finally:
        (root/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({key:report.get(key) for key in ('root','complete','owner_100tps_target_met','speed_improvement_qualified','rejected')}),flush=True)


if __name__=='__main__':main()
