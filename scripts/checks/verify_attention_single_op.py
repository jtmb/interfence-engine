"""Explicit owned single-op GPU attention diagnostic; no model/server or promotion."""
import argparse
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import psutil

from verify_persistent_allocations import save
from verify_vulkan_allocation import retire_owned_probe
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import qwen36_allocation_guard as guard
import interactive_guard_settings as settings
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from agentic9b_screen import ControllerAPI


def validate_rows(rows):
    names={'padded-q8','materialized-q8','materialized-f32'}
    if len(rows)!=3 or {r.get('path') for r in rows}!=names:raise ValueError('All declared single-op paths required')
    for row in rows:
        if (row.get('reference_checks')!=512 or type(row.get('failed')) is not int or not 0<=row['failed']<=512 or
                row.get('absolute_tolerance')!=0.002 or row.get('attention_nodes')!=1 or
                row.get('cache_writes_or_gather') is not False or row.get('all_GPU_inputs_unchanged') is not True):
            raise ValueError('Single-op correctness/coverage contract changed')
        error=row.get('max_absolute_error')
        if type(error) not in (int,float) or not math.isfinite(error) or error<0 or ((row['failed']==0)!=(error<=0.002)):
            raise ValueError('Single-op error magnitude contradicts numeric result')
    return all(r['failed']==0 for r in rows)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--label',required=True);parser.add_argument('--run',action='store_true')
    parser.add_argument('--wide-shuffle',action='store_true');args=parser.parse_args()
    root=args.manifest.resolve().parent
    if not args.run or not root.is_relative_to(Path(r'D:\Codex\strata\model-setup').resolve()):raise ValueError('Explicit declared native diagnostic required')
    if not args.label or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in args.label):raise ValueError('Unique safe label required')
    manifest=json.loads(args.manifest.read_text());digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    if manifest.get('kind')!='attention-single-op-v1' or any(digest(p)!=h for p,h in manifest['inputs'].items()):raise ValueError('Pinned diagnostic inputs differ')
    if digest(manifest['exe'])!=manifest['exe_sha256']:raise ValueError('Single-op executable differs')
    if args.wide_shuffle and manifest.get('attention_trace') is not True:raise ValueError('Explicit instrumented native manifest required for shuffle diagnostic')
    api=ControllerAPI()
    def idle():
        s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
        if s['loaded'] or s['transition'] or s['retiring'] or s['activity']['in_flight'] or b['job'] is not None or b['setup']['state']!='idle':raise RuntimeError('Existing controller work takes priority')
    idle();work=root/args.label;work.mkdir(exist_ok=False)
    owner=telemetry=process=watchdog=None;ended=threading.Event();abort=[]
    result={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'state':'admitting','model_loaded':False,'goal_actions':False}
    result['wide_shuffle_requested']=args.wide_shuffle
    try:
        owner=guard.DiagnosticOwnership('Local\\HeyDummyQwenManaged19082');telemetry=guard.NativeTelemetry();first=telemetry.sample()
        payload=260*2**20
        if min(first['available_ram'],first['commit_limit']-first['committed'])<2*2**30+payload or first['gpu_total']-first['gpu_dedicated']<2**30+payload:raise RuntimeError('Unchanged conservative synthetic cushion unavailable')
        policy=guard.Policy(first,time.monotonic(),interactive_policy=settings.defaults());reason=policy.check(first,time.monotonic(),admission=True)
        if reason:raise RuntimeError(reason)
        env=os.environ.copy();env['PATH']=manifest['runtime_directory']+os.pathsep+env['PATH'];env.pop('LLAMA_API_KEY',None)
        for key in ('STRATA_VK_ATTENTION_DIAGNOSTIC','STRATA_VK_ATTENTION_TRACE_DIR','STRATA_VK_ATTENTION_WIDE_SHUFFLE'):
            env.pop(key,None)
        if manifest.get('attention_trace') is True:
            trace=work/'trace';trace.mkdir();env['STRATA_VK_ATTENTION_TRACE_DIR']=str(trace)
            env['STRATA_VK_ATTENTION_DIAGNOSTIC']='1';env['STRATA_VK_SPARSE_KV_FIXTURE']='1'
            if args.wide_shuffle:env['STRATA_VK_ATTENTION_WIDE_SHUFFLE']='1'
        for key in ('TEMP','TMP','TMPDIR'):env[key]=manifest['tmp_directory']
        command=[manifest['exe'],manifest['runtime_directory'],first['gpu_name'],manifest['capture_directory']]
        with (work/'stdout.jsonl').open('x') as out,(work/'stderr.log').open('x') as err:
            process=subprocess.Popen(command,stdout=out,stderr=err,env=env,cwd=work,creationflags=0x4|0x08000000)
            owner.attach(process)
            if not owner.contains(process):raise RuntimeError('Single-op Job ownership unavailable')
            identity=guard.identity(process,command[0],command[1:]);guard.verify_identity(identity,process,command[0],command[1:]);result['identity']=identity
            deadline=time.monotonic()+60
            def monitor():
                last=0
                try:
                    while not ended.wait(.25) and process.poll() is None:
                        reason=policy.check(telemetry.sample(),time.monotonic())
                        if reason:raise RuntimeError(reason)
                        if time.monotonic()>deadline:raise TimeoutError('Bounded single-op diagnostic deadline')
                        if time.monotonic()-last>=1:idle();last=time.monotonic()
                except BaseException as error:
                    abort.append(str(error))
                    if process.poll() is None:owner.retire(process)
            watchdog=threading.Thread(target=monitor,daemon=True);watchdog.start();psutil.Process(process.pid).resume();process.wait(timeout=75)
        rows=[json.loads(line) for line in (work/'stdout.jsonl').read_text().splitlines()]
        passed=validate_rows(rows)
        result.update(state='passed_single_op_not_model_acceptance' if passed else 'failed_numeric_reference',rows=rows,exit=process.returncode)
        if process.returncode!=(0 if passed else 1) or abort:raise RuntimeError('Single-op exit/guard witness inconsistent')
    except BaseException as error:
        result.update(state='failed',error=str(error));raise
    finally:
        ended.set()
        if watchdog:watchdog.join(timeout=10)
        if owner:retire_owned_probe(owner,process);result['job_retired']=owner.active()==0;owner.close()
        if telemetry:telemetry.close()
        result['abort_reasons']=abort;save(work/'result.json',result)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if passed else 1)


if __name__=='__main__':main()
