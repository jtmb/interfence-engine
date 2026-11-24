"""Pinned Qwopus quantization/131072/MTP screens using existing guards and oracles."""
import argparse
import datetime
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'runtime'))
import qwen36_allocation_guard as guard
import qwopus_model as model
from qwen36_performance_screen import perform


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--quant',choices=model.LIVE_QUANTS,default='q4km')
    p.add_argument('--draft-sampling',choices=('greedy','probabilistic'),default='probabilistic')
    p.add_argument('--temperature',type=float,choices=(0.,.6,1.),default=1.)
    p.add_argument('--gpu-layers',type=int,default=44)
    p.add_argument('--cpu-ffn',type=int,default=0)
    p.add_argument('--mtp',type=int,choices=(1,2,3,4,6,8),default=3)
    p.add_argument('--threads',type=int,default=12)
    p.add_argument('--cpu-affinity',choices=('none','ccd0','ccd1'),default='none')
    p.add_argument('--ubatch',type=int,default=256)
    p.add_argument('--depth',type=int,choices=(0,32768,128000),default=0)
    p.add_argument('--repeats',type=int,choices=(1,2,3),default=3)
    p.add_argument('--task',choices=('json','code-explicit'),default='code-explicit')
    p.add_argument('--mode',choices=('greedy','qwopus-medium','qwopus-low'),default='qwopus-medium')
    p.add_argument('--plan-only',action='store_true')
    p.add_argument('--repack',action='store_true',help='CPU layout repacking only; original quantization unchanged')
    p.add_argument('--kv',choices=('q8_0','q5_0','q5_1'),default='q8_0',help='Qwopus target and MTP K/V precision; selected weights remain unchanged')
    p.add_argument('--kv-v',choices=('q8_0','q5_0','q5_1'),help='Optional separate V precision; Q5 minimum, K remains at --kv')
    p.add_argument('--kv-cpu',action='store_true',help='Place cache in RAM; model/context/precision/guards unchanged')
    p.add_argument('--ffn-mode',choices=('all','gate-up'),default='all')
    p.add_argument('--batch-threads',type=int,choices=(6,8,12))
    p.add_argument('--backend-sampling',action='store_true',help='Run supported target samplers on the backend; retain target distribution and precision')
    p.add_argument('--no-op-offload',action='store_true',help='Keep operations on host tensors on CPU; selected weights and precision unchanged')
    p.add_argument('--draft-p-min',type=float,choices=(0.,.5,.75,.9),default=0.,help='Skip low-confidence drafts; target still verifies every accepted token')
    p.add_argument('--erase-between',action='store_true',help='Private diagnostic only: erase the owned native slot between completed replies')
    a=p.parse_args();plan=model.build_plan(a.gpu_layers,a.mtp,a.ubatch,a.threads,a.cpu_ffn,a.repack,a.kv,not a.kv_cpu,a.ffn_mode,a.batch_threads,a.backend_sampling,a.draft_p_min,a.quant,a.draft_sampling,a.cpu_affinity,a.no_op_offload,a.kv_v)
    if a.plan_only:print(json.dumps(plan,indent=2));return
    if shutil.disk_usage('C:\\').free < 15*guard.GIB or shutil.disk_usage(guard.ROOT).free < 15*guard.GIB+256*2**20:
        raise guard.GuardError('Storage guard failed before stage creation')
    guard.preflight(plan)
    active=subprocess.run(['wsl.exe','-d','kali-linux','-u','root','--',
        '/root/.opencode/bin/opencode','api','GET','/api/session/active'],
        capture_output=True,text=True,timeout=20,check=True)
    if json.loads(active.stdout)['data']:raise guard.GuardError('Active OpenCode work preserved')
    stamp=datetime.datetime.now().astimezone().strftime('%Y-%m-%d_%H%M%S')
    # Full options live in plan.json. A compact descriptive name plus their hash
    # leaves room for runtime cache filenames under this existing Windows root.
    signature=hashlib.sha256(json.dumps(vars(a),sort_keys=True).encode()).hexdigest()[:8]
    effort=a.mode.removeprefix('qwopus-')
    output=guard.ROOT/(stamp+f'_qwopus-{a.quant}-c128k-g{a.gpu_layers}-f{a.cpu_ffn}-m{a.mtp}-d{a.depth}-{effort}-{signature}')
    if len(str(output/'scratch/localappdata'))>=230:
        raise guard.GuardError('Owned run path leaves insufficient Windows path headroom')
    output.mkdir(exist_ok=False)
    started=time.time()
    slot_cache=None
    if a.erase_between:
        slot_cache=output/'slot-cache';slot_cache.mkdir()
        plan['argv']+=['--slot-save-path',str(slot_cache)]
    plan['screen_request']={'task':a.task,'mode':a.mode,'repeats':a.repeats,'occupied_depth_requested':a.depth,'erase_between':a.erase_between,'temperature':a.temperature}
    paths=[pathlib.Path(__file__),pathlib.Path(model.__file__),pathlib.Path(guard.__file__),pathlib.Path(__file__).with_name('qwen36_performance_screen.py')]
    plan['source_sha256']={str(s):hashlib.sha256(s.read_bytes()).hexdigest() for s in paths}
    for source,sha in plan['source_sha256'].items():
        snapshot=guard.ROOT/('source-'+sha+'.py');raw=pathlib.Path(source).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=sha:raise guard.GuardError('Source changed before run')
        if not snapshot.exists():snapshot.write_bytes(raw)
        elif snapshot.read_bytes()!=raw:raise guard.GuardError('Source witness differs')
    (output/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    callback=lambda:perform(output,plan['model_id'],a.repeats,a.depth,a.task,a.mode,erase_between=a.erase_between,target_temperature=a.temperature)
    os.environ['STRATA_BENCHMARK_DIR']=str(output)
    import experiment
    from run import cleanup
    report={};guard_entered=False
    try:
        environment=experiment.environment()
        guard_entered=True
        report=guard.run_guard(plan,output,ready_action=callback,action_timeout=3600 if a.depth else 900,
            sample_limit=4096,environment=environment)
    finally:
        no_spawn=not guard_entered or report.get('spawn_attempted') is False
        reconciliation=cleanup(output,{'server_stopped':report.get('retired'),
            'no_spawn_attempted':no_spawn,
            'children_after_unload':[] if report.get('retired') or no_spawn else ['unknown']},started)
        (output/'cleanup.json').write_text(json.dumps(reconciliation,indent=2)+'\n')
        # This diagnostic never saves state. Remove only its own empty directory
        # after positive child retirement; unexpected files remain protected.
        if slot_cache and (output/'result.json').exists():
            retired=json.loads((output/'result.json').read_text()).get('retired')
            if retired and not any(slot_cache.iterdir()):slot_cache.rmdir()
    rows=json.loads((output/'measurements.json').read_text()) if (output/'measurements.json').exists() else []
    print(json.dumps({'output':str(output),'status':report['status'],'reason':report.get('reason'),
        'retired':report.get('retired'),'ready_seconds':report.get('ready_seconds'),
        'correct':[r.get('correct') for r in rows],
        'decode_tps':[r['timings'].get('predicted_per_second') for r in rows],
        'draft_n':[r['timings'].get('draft_n') for r in rows],
        'draft_n_accepted':[r['timings'].get('draft_n_accepted') for r in rows],
        'host_extrema':report.get('host_extrema'),'action_error':report.get('action',{}).get('error')},indent=2),flush=True)
    if report['status']!='bounded_inference_completed' or not report['retired'] or report.get('retirement_error'):
        raise SystemExit(1)


if __name__=='__main__':main()
