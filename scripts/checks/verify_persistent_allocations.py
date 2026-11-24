"""Bounded original-backend persistent GPU buffers and read-only commitment census."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import psutil

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import windows_memory_census as census
import qwen36_allocation_guard as guard
import interactive_guard_settings as settings
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from agentic9b_screen import ControllerAPI


def save(path,value):
    with path.open('x') as stream:json.dump(value,stream,indent=2);stream.write('\n')


def synthetic_budget(unit_mib):
    if type(unit_mib) is not int or unit_mib not in (64,128,256,512):
        raise ValueError('Explicit bounded synthetic unit required')
    payload=2*unit_mib*2**20
    # Preserve the same2GiB admission cushion; only the synthetic payload scales.
    return dict(unit_bytes=unit_mib*2**20,total_bytes=payload,
                minimum_ram_commit_bytes=2*2**30+payload,minimum_free_gpu_bytes=2**30+payload)


def read_probe_frame(process, expected, abort, stderr_path):
    line=process.stdout.readline()
    if not line:
        tail=stderr_path.read_text(errors='replace')[-1600:] if stderr_path.is_file() else ''
        raise RuntimeError(f'Synthetic probe EOF during {expected}; exit={process.poll()}; abort={abort}; native stderr: {tail}')
    try:frame=json.loads(line)
    except ValueError as error:raise RuntimeError(f'Invalid synthetic frame during {expected}: {line[:200]!r}') from error
    if not isinstance(frame,dict) or frame.get('phase')!=expected:
        raise RuntimeError('Synthetic phase mismatch: expected '+expected)
    return frame


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--unit-mib',type=int,choices=(64,128,256,512),default=512)
    parser.add_argument('--manifest',type=Path)
    parser.add_argument('--label')
    parser.add_argument('--cpu-visibility',choices=('reviewed-rebar','device-only'),default='reviewed-rebar')
    parser.add_argument('--initialization',choices=('combined','separate'),default='combined')
    args=parser.parse_args();work=args.output_dir.resolve()
    if not args.run or not (work/'persistent-probe-declaration.json').is_file():
        raise ValueError('Predeclared output and explicit authorized --run required')
    if not work.is_relative_to(Path(r'D:\Codex\strata\model-setup').resolve()):
        raise ValueError('Receipt root must be in owned model-setup storage')
    api=ControllerAPI();status=api.request('GET','/v1/status');bench=api.request('GET','/v1/benchmarks')
    if status['loaded'] or status['transition'] or status['activity']['in_flight'] or bench['job'] is not None:
        raise RuntimeError('Active user engine/work preserved')
    manifest=args.manifest or work/'persistent-probe-build.json'
    if not manifest.resolve().is_relative_to(work):raise ValueError('Owned native build manifest required')
    build=json.loads(manifest.read_text());exe=Path(build['exe']);runtime=Path(build['original_runtime'])
    if hashlib.sha256(exe.read_bytes()).hexdigest()!=build['exe_sha256']:raise ValueError('Fixture binary changed')
    if any(hashlib.sha256((runtime/n).read_bytes()).hexdigest()!=h for n,h in build['original_dependency_sha256'].items()):
        raise ValueError('Original native dependencies changed')
    budget=synthetic_budget(args.unit_mib)
    if args.label:
        if any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in args.label):raise ValueError('Safe receipt label required')
        work=work/args.label
    owner=telemetry=process=reader=watchdog=None;ended=threading.Event();abort=[];rows=[]
    receipt_owned=not args.label
    result=dict(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),state='admitting',
        model_loaded=False,model_settings_changed=False,goal_actions=False,original_runtime=str(runtime),
        synthetic_budget=budget,cpu_visibility=args.cpu_visibility,initialization=args.initialization)
    try:
        if args.label:work.mkdir(exist_ok=False);receipt_owned=True
        owner=guard.DiagnosticOwnership();telemetry=guard.NativeTelemetry();first=telemetry.sample()
        result['admission_sample']={k:first[k] for k in ('available_ram','committed','commit_limit','gpu_total','gpu_dedicated')}
        if min(first['available_ram'],first['commit_limit']-first['committed'])<budget['minimum_ram_commit_bytes']:
            raise RuntimeError('Insufficient synthetic payload plus unchanged2GiB admission cushion; no user apps changed')
        if first['gpu_total']-first['gpu_dedicated']<budget['minimum_free_gpu_bytes']:raise RuntimeError('Insufficient GPU headroom for declared synthetic payload')
        policy=guard.Policy(first,time.monotonic(),interactive_policy=settings.defaults())
        reason=policy.check(first,time.monotonic(),admission=True)
        if reason:raise RuntimeError(reason)
        environment=os.environ.copy();environment['PATH']=str(runtime)+os.pathsep+environment.get('PATH','')
        environment.pop('LLAMA_API_KEY',None);environment.pop('STRATA_VK_WORKSPACE_MODE',None)
        environment.pop('GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM',None) # Original reviewed ReBAR allocation.
        if args.cpu_visibility=='device-only':environment['GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM']='1'
        command=[str(exe),str(runtime),'Vulkan0',first['gpu_name'],str(budget['unit_bytes'])]
        with (work/'persistent-probe.stderr.log').open('xb') as stderr:
            process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,
                text=True,env=environment,cwd=runtime,creationflags=0x4|0x08000000)
            owner.attach(process)
            if not owner.contains(process):raise RuntimeError('Synthetic process missing from private Job')
            identity=guard.identity(process,command[0],command[1:]);guard.verify_identity(identity,process,command[0],command[1:])
            result['native_identity']=identity;deadline=time.monotonic()+150
            def monitor():
                last_status=0
                try:
                    while not ended.wait(.25) and process.poll() is None:
                        sample=telemetry.sample();reason=policy.check(sample,time.monotonic())
                        if reason:raise RuntimeError('Synthetic emergency: '+reason)
                        if time.monotonic()>deadline:raise TimeoutError('Synthetic150-second ceiling')
                        if time.monotonic()-last_status>=1:
                            s=api.request('GET','/v1/status',timeout=5);last_status=time.monotonic()
                            if s['loaded'] or s['transition'] or s['activity']['in_flight']:
                                raise RuntimeError('New controller work takes priority; retire only the synthetic probe')
                except BaseException as error:
                    abort.append(str(error))
                    if process.poll() is None:owner.retire(process)
            watchdog=threading.Thread(target=monitor,daemon=True);watchdog.start();psutil.Process(process.pid).resume()
            def phase(label,command=None):
                nonlocal reader
                if command:process.stdin.write(command+'\n');process.stdin.flush()
                frame=read_probe_frame(process,'baseline' if command is None else command,abort,work/'persistent-probe.stderr.log')
                if reader is None:reader=census.WindowsMemoryCensus(identity)
                data=reader.snapshot();data['gpu_process_memory']=census.gpu_process_memory(identity);data['phase']=frame
                name=f'persistent-census-{len(rows):02}-{label}.json';save(work/name,data)
                rows.append(dict(label=label,file=name,phase=frame,complete=data['complete'],
                    private_usage_bytes=data['process_memory_before']['private'],summary=data['summary'],
                    gpu_process_memory=data['gpu_process_memory']))
            phase('baseline')
            def allocate(label,kind):
                if args.initialization=='separate':
                    phase(label+'-uninitialized','reserve-'+kind)
                    phase(label,'initialize')
                else:phase(label,'alloc-'+kind)
            allocate('weights-buffer','weights');allocate('weights-plus-compute','compute')
            def verify():
                process.stdin.write('verify\n');process.stdin.flush()
                return read_probe_frame(process,'verify',abort,work/'persistent-probe.stderr.log')
            verify()
            result['persistent_data_verified_before_release']=True
            phase('after-compute-free','free-last');verify()
            result['remaining_weights_verified_after_compute_free']=True
            phase('after-all-free','free-last')
            if ended.wait(1) or abort:raise RuntimeError('Synthetic observation interrupted: '+str(abort))
            # Same phase, no native allocation: a delayed driver/private-charge sample.
            phase('after-all-free-delayed','verify')
            allocate('weights-reused','weights');verify()
            result['reused_buffer_data_verified']=True
            phase('after-reused-free','free-last')
            process.stdin.write('quit\n');process.stdin.flush();process.wait(timeout=15)
            if process.returncode:raise RuntimeError('Synthetic allocation probe failed; original stderr retained')
            if abort:raise RuntimeError(str(abort))
            result.update(state='measured_synthetic_persistent_allocations_not_model_acceptance',exit=process.returncode)
    except BaseException as error:
        result.update(state='failed',error=str(error))
        raise
    finally:
        ended.set()
        if watchdog:watchdog.join(timeout=10)
        if reader:reader.close()
        if process and process.poll() is None and owner:owner.retire(process)
        if owner:result['job_retired']=owner.active()==0;owner.close()
        if telemetry:telemetry.close()
        if process:
            for stream in (process.stdin,process.stdout):
                if stream:stream.close()
        result.update(phases=rows,abort_reasons=abort)
        if receipt_owned:save(work/'persistent-probe-result.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('native_identity','phases')},indent=2))
    print(json.dumps([{'phase':r['label'],'live_bytes':r['phase'].get('requested_live_bytes',0),
        'private_usage_bytes':r['private_usage_bytes'],'allocation_commit_charge_sum_bytes':r['summary']['allocation_charge_sum_bytes'],
        'virtual_committed_extents':r['summary']['committed_virtual_extent_bytes'],
        'gpu_gauges':r['gpu_process_memory']} for r in rows],indent=2))


if __name__=='__main__':main()
