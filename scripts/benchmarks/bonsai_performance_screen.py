"""Guarded text-only Bonsai setup screen; never attach an unverified MTP head."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import bonsai_model as model
import qwen36_allocation_guard as guard
from qwen36_performance_screen import perform


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',choices=('q8_0','f16'),default='q8_0')
    p.add_argument('--threads',type=int,choices=(6,8,12),default=12)
    p.add_argument('--ubatch',type=int,choices=(128,256),default=128)
    p.add_argument('--depth',type=int,choices=(0,32768,128000),default=0)
    p.add_argument('--repeats',type=int,choices=(1,2,3),default=3)
    a=p.parse_args();plan=model.build_plan(a.cache,a.threads,a.ubatch)
    if (shutil.disk_usage('C:\\').free<15*guard.GIB
            or shutil.disk_usage(guard.ROOT).free<15*guard.GIB+256*2**20):
        raise guard.GuardError('Storage admission failed')
    guard.preflight(plan)
    active=subprocess.run(['wsl.exe','-d','kali-linux','-u','root','--',
        '/root/.opencode/bin/opencode','api','GET','/api/session/active'],
        capture_output=True,text=True,timeout=20,check=True)
    if json.loads(active.stdout)['data']:raise guard.GuardError('Active native work preserved')
    stamp=datetime.datetime.now().astimezone().strftime('%Y-%m-%d_%H%M%S')
    output=guard.ROOT/(stamp+f'_bonsai2-27b-q2-c131072-i{a.depth}-medium-'+a.cache)
    output.mkdir(exist_ok=False);started=time.time()
    plan.update(screen_request={'mode':'bonsai-medium','repeats':a.repeats,
        'task':'code-explicit','occupied_depth_requested':a.depth},
        owner='User-selected Bonsai setup within original local-model optimization task',
        physical_volume='D: NTFS BC35429A',
        regeneration=subprocess.list2cmdline([sys.executable,'-B',str(Path(__file__).resolve()),*sys.argv[1:]]))
    paths=[Path(__file__),Path(model.__file__),Path(guard.__file__),
        Path(__file__).with_name('qwen36_performance_screen.py'),
        Path(__file__).parent/'verifiers/verify_intervals_v2.py']
    plan['source_sha256']={str(s):hashlib.sha256(s.read_bytes()).hexdigest() for s in paths}
    for source,sha in plan['source_sha256'].items():
        raw=Path(source).read_bytes();snapshot=guard.ROOT/('source-'+sha+'.py')
        if hashlib.sha256(raw).hexdigest()!=sha:raise guard.GuardError('Source changed before run')
        if not snapshot.exists():snapshot.write_bytes(raw)
        elif snapshot.read_bytes()!=raw:raise guard.GuardError('Source witness differs')
    (output/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    os.environ['STRATA_BENCHMARK_DIR']=str(output)
    import experiment
    from run import cleanup
    report={}
    try:
        environment=experiment.environment()
        action=lambda:perform(output,model.NATIVE,a.repeats,a.depth,'code-explicit','bonsai-medium')
        report=guard.run_guard(plan,output,ready_action=action,environment=environment,
            action_timeout=3600 if a.depth else 900,sample_limit=4096)
    finally:
        no_spawn=report.get('spawn_attempted') is False
        reconciliation=cleanup(output,{'server_stopped':report.get('retired'),
            'no_spawn_attempted':no_spawn,
            'children_after_unload':[] if report.get('retired') or no_spawn else ['unknown']},started)
        (output/'cleanup.json').write_text(json.dumps(reconciliation,indent=2)+'\n')
    rows=json.loads((output/'measurements.json').read_text()) if (output/'measurements.json').exists() else []
    print(json.dumps({'output':str(output),'status':report.get('status'),
        'reason':report.get('reason'),'retired':report.get('retired'),
        'mtp_available':False,'context_capacity':131072,
        'correct':[r.get('correct') for r in rows],
        'decode_tps':[r.get('timings',{}).get('predicted_per_second') for r in rows],
        'host_extrema':report.get('host_extrema')},indent=2),flush=True)
    if report.get('status')!='bounded_inference_completed' or not report.get('retired'):
        raise SystemExit(1)


if __name__=='__main__':main()
