"""One guarded native GPU timing trace; diagnostic rates never qualify120TPS."""
import argparse
import json
import math
from pathlib import Path
import re
import secrets

import ornith9b_performance as performance

assets=performance.assets
runtime=performance.runtime
TIMING=re.compile(r'^(.+): (\d+) x ([\d.eE+-]+) us = ([\d.eE+-]+) us(?: \(.*\))?$')


def parse_timings(text):
    """Consume complete native print frames, without double counting totals/tail."""
    frames=0;pending=None;ops={}
    for line in text.splitlines():
        if line=='Vulkan Timings:':pending=[];continue
        if pending is None:continue
        match=TIMING.fullmatch(line)
        if match:
            name,count,average,total=match.groups();count=int(count);average=float(average);total=float(total)
            if count<1 or not all(math.isfinite(v) and v>=0 for v in (average,total)):
                raise ValueError('Invalid native profiler counters')
            pending.append((name,count,total));continue
        if not line.startswith('Total time: '):continue
        try:total=float(line.removeprefix('Total time: ').removesuffix(' us.'))
        except ValueError:raise ValueError('Malformed native profiler frame') from None
        if not math.isfinite(total) or total<=0 or not pending or not math.isclose(sum(p[2] for p in pending),total,rel_tol=.002,abs_tol=.1):
            raise ValueError('Incomplete/inconsistent native profiler frame; do not infer a hotspot')
        for name,count,duration in pending:
            item=ops.setdefault(name,{'name':name,'calls':0,'instrumented_inclusive_gpu_us':0})
            item['calls']+=count;item['instrumented_inclusive_gpu_us']+=duration
        pending=None;frames+=1
    if not frames:raise ValueError('Native GPU timestamp evidence unavailable')
    ranked=sorted(ops.values(),key=lambda item:item['instrumented_inclusive_gpu_us'],reverse=True)
    total=sum(item['instrumented_inclusive_gpu_us'] for item in ranked)
    for item in ranked:item['share_of_printed_instrumented_gpu_time']=item['instrumented_inclusive_gpu_us']/total
    return {'complete_print_frames':frames,'operations':ranked,'printed_instrumented_gpu_us':total,
        'unflushed_tail_excluded':True,'uninstrumented_wall_attribution':False,'qualified_speed_upgrade':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',action='store_true');args=parser.parse_args()
    declaration={'owner':'Research-directed native GPU profiling toward120TPS, not a repeated speed pilot',
        'model':'Same pinned Ornith Q8_0','context':131072,'target_draft_cache':'Q8_0','thinking':True,
        'mtp':3,'ubatch':128,'draft_sampling':'greedy','gpu_kernel':'auto with timestamp instrumentation',
        'target_sampling':{'temperature':.6,'top_k':20,'top_p':.95,'seed':42},'reasoning_budget_tokens':None,'total_output_cap':8192,
        'scope':'One frozen code request through shared controller8082/owned backend19082; no app, CPU or resource-policy changes',
        'peak_generated_estimate_bytes':100*2**20,'generated_root':str(assets.ROOT/'benchmarks'),
        'regeneration':'ornith9b_gpu_profile.py --run; retain unique trace, declaration and failures',
        'protected_inputs':'All weights, public profiles, prior receipts, user sessions, credentials and protected scratch',
        'tradeoff':'Native timestamp mode synchronizes each graph and may serialize operations; its TPS and timing shares are instrumented diagnostics only',
        'qualified_speed_upgrade':False,'automatic_promotion':False}
    if not args.run:print(json.dumps(declaration,indent=2));return
    api=performance.ControllerAPI();api.idle_unloaded();assets.disk_guard(declaration['peak_generated_estimate_bytes'])
    stamp=performance.toronto_stamp();root=assets.ROOT/'benchmarks'/stamp[:10]/(stamp+'_ornith9b-gpu-operation-profile-'+secrets.token_hex(3))
    root.mkdir(parents=True)
    try:
        report={'declaration':declaration,'root':str(root),'qualified_speed_upgrade':False,'automatic_promotion':False}
        report['source_sha256']={str(p):performance.sha(p.read_bytes()) for p in
            (Path(__file__).resolve(),Path(runtime.__file__).resolve(),Path(performance.__file__).resolve())}
        (root/'declaration.json').write_text(json.dumps(report,indent=2)+'\n')
        try:
            performance.arm(api,root,mtp=3,index=0,repeats=1,backend_sampling=True,pageable=True,ubatch=128,
                engine=runtime.MSVC_ENGINE,draft_sampling='greedy',gpu_kernel='profile')
        except RuntimeError as error:report['arm_error']=str(error)  # Wrong code remains a failure, not a profiler score.
        arm=json.loads((root/'00-mtp3-gpu-sampling/arm.json').read_text())
        report.update({key:arm.get(key) for key in ('error','retired','guard_clean','guard','target_sampler_evidence')})
        if not arm.get('retired') or not arm.get('guard_clean'):raise RuntimeError('GPU diagnostic did not confirm clean retirement; inspect before any retry')
        if not arm.get('target_sampler_evidence',{}).get('backend_sampling_not_disabled'):
            raise RuntimeError('Requested native sampler was not confirmed')
        guard=performance.guard_report(arm['after']['load_memory_guard'])
        log=Path(arm['after']['load_memory_guard']['report']).with_name('stderr.log')
        report['native_stderr_sha256']=performance.sha(log.read_bytes())
        report['gpu_profile']=parse_timings(log.read_text(errors='replace'))
        report['request_outcomes']=[{key:row.get(key) for key in
            ('correct','finish','usage','timings','wall_seconds','ttft_seconds','request_id')} for row in arm.get('rows',[])]
        report['all_workers_retired']=all(guard.get(key) is True for key in ('retired','action_worker_retired','telemetry_worker_retired'))
        report['diagnostic_complete']=report['all_workers_retired']
    except BaseException as error:
        report['diagnostic_error']=type(error).__name__+': '+str(error)
        raise
    finally:
        # No generated scratch: keep this unique diagnostic and original failure witnesses.
        (root/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({key:report.get(key) for key in
            ('root','diagnostic_complete','diagnostic_error','retired','guard_clean','all_workers_retired','qualified_speed_upgrade')}),flush=True)


if __name__=='__main__':main()
