"""Bounded native synthetic Vulkan fixture with exact Job ownership; no model/server."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'runtime'))
import build_native_workspace as build
import interactive_guard_settings as settings
import qwen36_allocation_guard as guard
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'benchmarks'))
from agentic9b_screen import ControllerAPI
from analyze_native_workspace import summarize_rounds


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label',required=True)
    parser.add_argument('--manifest',type=Path,default=build.WORK/'build-receipt.json')
    parser.add_argument('--flush-deferred',action='store_true')
    parser.add_argument('--reset-descriptors',action='store_true')
    parser.add_argument('--settle-ms',type=int,choices=(1000,6000,10000),default=1000)
    args=parser.parse_args()
    if not args.label or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in args.label):
        raise ValueError('Safe unique receipt label required')
    prefix=build.WORK/args.label
    output=prefix.with_suffix('.stdout.jsonl');error=prefix.with_suffix('.stderr.log');result_path=prefix.with_suffix('.result.json')
    assert not any(p.exists() for p in (output,error,result_path))
    api=ControllerAPI();status=api.request('GET','/v1/status');bench=api.request('GET','/v1/benchmarks')
    assert not status['loaded'] and not status['transition'] and status['activity']['in_flight']==0
    assert bench['job'] is None and bench['setup']['state']=='idle'
    if not args.manifest.resolve().is_relative_to(build.WORK.resolve()):
        raise ValueError('Fixture manifest must stay in its declared receipt directory')
    receipt=json.loads(args.manifest.read_text())
    assert receipt['state']=='built_not_model_qualified'
    runtime=build.STAGE/'runtime'
    assert all(hashlib.sha256((runtime/i['name']).read_bytes()).hexdigest()==i['sha256'] for i in receipt['files'])
    command=[str(runtime/'native-workspace-probe.exe'),str(runtime),str(args.settle_ms)]
    owner=telemetry=process=None
    record=dict(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        kind='Bounded synthetic Vulkan buffer reclamation, not model inference',model_loaded=False,
        installed_model_settings_changed=False,state='admitting',flush_deferred=args.flush_deferred,
        reset_descriptors=args.reset_descriptors,settle_ms=args.settle_ms)
    try:
        owner=guard.DiagnosticOwnership('Local\\HeyDummyQwenManaged19082')
        telemetry=guard.NativeTelemetry();first=telemetry.sample()
        policy=guard.Policy(first,time.monotonic(),interactive_policy=settings.defaults())
        reason=policy.check(first,time.monotonic(),admission=True)
        if reason:raise RuntimeError('Admission refused: '+reason)
        environment=os.environ.copy();environment['STRATA_VK_WORKSPACE_MODE']='measure'
        environment.pop('STRATA_VK_WORKSPACE_FLUSH_DEFERRED',None)
        if args.flush_deferred:environment['STRATA_VK_WORKSPACE_FLUSH_DEFERRED']='1'
        environment.pop('STRATA_VK_WORKSPACE_RESET_DESCRIPTORS',None)
        if args.reset_descriptors:environment['STRATA_VK_WORKSPACE_RESET_DESCRIPTORS']='1'
        environment.pop('GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM',None)
        environment.pop('LLAMA_API_KEY',None)
        environment['VK_LOADER_DEBUG']='error'
        deadline=time.monotonic()+120
        with output.open('xb') as out,error.open('xb') as err:
            process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=out,stderr=err,env=environment,
                cwd=runtime,creationflags=0x4|0x08000000)
            owner.attach(process)
            assert owner.contains(process)
            identity=guard.identity(process,command[0],command[1:])
            guard.verify_identity(identity,process,command[0],command[1:]);record['ownership']=identity
            psutil.Process(process.pid).resume()
            samples=[]
            while process.poll() is None:
                sample=telemetry.sample()
                samples.append({k:sample[k] for k in ('at','available_ram','committed','commit_limit',
                    'gpu_dedicated','gpu_shared','pages_input','pages_output')})
                reason=policy.check(sample,time.monotonic())
                if reason:raise RuntimeError('Fixture safely stopped: '+reason)
                if time.monotonic()>deadline:raise TimeoutError('Native fixture120-second bound')
            record['exit']=process.returncode
            if process.returncode:raise RuntimeError('Native fixture failed; stdout/stderr retained')
        rows=[json.loads(line) for line in output.read_text().splitlines() if line.startswith('{')]
        assert rows[-1].get('passed') is True and rows[-1]['rounds']==3
        summarize_rounds(rows[:-1],args.settle_ms)
        record.update(state='passed_synthetic_not_model_accepted',result=rows[-1],rounds=rows[:-1],samples=samples,
            measurement='Exact native allocation bytes, K32 PrivateUsage and paired system commit/limits; host activity can interfere. Not working-set savings or causal attribution from endpoints.')
    except BaseException as failure:
        record.update(state='failed',error=str(failure))
        raise
    finally:
        # Native exit and asynchronous Job accounting are separate witnesses.
        if process and owner:owner.retire(process)
        if owner:record['job_retired']=owner.active()==0;owner.close()
        if telemetry:telemetry.close()
        with result_path.open('x') as stream:json.dump(record,stream,indent=2);stream.write('\n')
    print(json.dumps({k:v for k,v in record.items() if k not in ('samples','ownership')},indent=2))


if __name__=='__main__':main()
