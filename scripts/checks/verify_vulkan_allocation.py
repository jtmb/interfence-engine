"""Explicit bounded direct-Vulkan allocation/bind/map census, never a model load."""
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

from verify_persistent_allocations import read_probe_frame, save, synthetic_budget
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import windows_memory_census as census
import qwen36_allocation_guard as guard
import interactive_guard_settings as settings
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from agentic9b_screen import ControllerAPI


RETIREMENT_POLICIES={
    'direct':dict(hold_mapping=False,explicit_unmap_policy=True,memory_first_policy=False),
    'explicit-destroy-first':dict(hold_mapping=True,explicit_unmap_policy=True,memory_first_policy=False),
    'implicit-destroy-first':dict(hold_mapping=True,explicit_unmap_policy=False,memory_first_policy=False),
    'explicit-memory-first':dict(hold_mapping=True,explicit_unmap_policy=True,memory_first_policy=True),
    'implicit-memory-first':dict(hold_mapping=True,explicit_unmap_policy=False,memory_first_policy=True),
}


def operation_plan(kind,flush_deferred=False,retirement='direct',host_controls=False):
    if kind not in ('device-local','host-visible'):raise ValueError('Explicit supported memory-type policy required')
    if retirement not in RETIREMENT_POLICIES:raise ValueError('Unknown native retirement policy')
    hold_mapping=RETIREMENT_POLICIES[retirement]['hold_mapping']
    if hold_mapping and kind!='host-visible':raise ValueError('Persistent mapping requires host-visible memory')
    operations=[('buffer-created','create'),('memory-allocated','allocate'),('memory-bound','bind')]
    if hold_mapping:operations.insert(2,('memory-persistently-mapped','map'))
    elif kind=='host-visible':operations += [('memory-mapped','map'),('memory-unmapped','unmap')]
    operations += [
        ('transfer-data-checked','fill-check'),('resource-released','release'),('release-delayed','idle'),
        ('reuse-buffer-created','create'),('reuse-memory-allocated','allocate'),('reuse-memory-bound','bind'),
        ('reuse-transfer-data-checked','fill-check'),('reuse-released','release'),
        ('synthetic-device-destroyed','device-destroy'),('device-destroy-delayed','idle')]
    if hold_mapping:
        index=next(i for i,pair in enumerate(operations) if pair[0]=='reuse-memory-bound')
        operations.insert(index,('reuse-memory-persistently-mapped','map'))
    if flush_deferred:
        index=next(i for i,pair in enumerate(operations) if pair[0]=='release-delayed')+1
        operations[index:index]=[('driver-deferred-free-flushed','flush-deferred')]
    if host_controls:
        operations.insert(0,('host-idle-control-before','idle'))
        index=next(i for i,pair in enumerate(operations) if pair[0]=='transfer-data-checked')+1
        operations.insert(index,('host-idle-control-live','idle'))
        index=next(i for i,pair in enumerate(operations) if pair[0]=='reuse-buffer-created')
        operations.insert(index,('host-idle-control-after','idle'))
    return operations


def read_measured_frame(process,expected,abort,stderr_path,send=None,measure_host=False):
    if not measure_host:
        if send:send()
        return read_probe_frame(process,expected,abort,stderr_path),None
    observer=psutil.Process();target=psutil.Process(process.pid)
    host_before=census.host_memory_sample()
    private_before=target.memory_info().private;observer_before=observer.memory_info().private
    started=time.monotonic()
    if send:send()
    frame=read_probe_frame(process,expected,abort,stderr_path)
    command_seconds=time.monotonic()-started
    private_after=target.memory_info().private;observer_after=observer.memory_info().private
    host_after=census.host_memory_sample()
    return frame,dict(host_before=host_before,host_after=host_after,command_seconds=command_seconds,
        host_committed_delta_bytes=host_after['committed_bytes']-host_before['committed_bytes'],
        host_limit_delta_bytes=host_after['commit_limit_bytes']-host_before['commit_limit_bytes'],
        native_private_delta_bytes=private_after-private_before,observer_private_delta_bytes=observer_after-observer_before,
        native_private_before_bytes=private_before,native_private_after_bytes=private_after,
        caveat='Live host counters include other workloads; compare idle controls. Process/GPU values can overlap and must not be added as independent host charges.')


def observe_released_backing(process,seconds,abort):
    """No child input/Vulkan call or counter subprocess during this time series."""
    if type(seconds) not in (int,float) or not 0<seconds<=10:
        raise ValueError('Explicit bounded release observation required')
    target=psutil.Process(process.pid);observer=psutil.Process();started=time.monotonic();rows=[]
    while True:
        if abort or process.poll() is not None:raise RuntimeError('Owned release observation interrupted: '+str(abort))
        private=target.memory_info().private
        host=census.host_memory_sample()
        rows.append(dict(elapsed_seconds=time.monotonic()-started,native_private_bytes=private,
            observer_private_bytes=observer.memory_info().private,host=host))
        if time.monotonic()-started>=seconds:break
        time.sleep(.05)
    return dict(duration_seconds=time.monotonic()-started,samples=rows,
        further_child_commands_or_Vulkan_calls=False,counter_subprocesses=False,
        caveat='Existing resource watchdog remains active; user workloads are preserved and can move host counters.')


def validate_frame(frame,operation,kind,address_mode,residency='default',retirement='direct'):
    selected=RETIREMENT_POLICIES[retirement]
    if 'hold_mapping' in frame:
        if any(frame.get(key) is not value for key,value in selected.items()):
            raise ValueError('Native retirement policy differs from declared request')
    elif retirement!='direct':raise ValueError('Native persistent-map/free policy not observed')
    if frame.get('device_address_enabled') is not (address_mode=='on'):
        raise ValueError('Native device-address feature differs from declared request')
    if 'pageable_feature_enabled' in frame:
        if (frame['pageable_feature_enabled'] is not (residency=='pageable') or
                frame.get('memory_priority_enabled') is not (residency=='pageable')):
            raise ValueError('Native pageable/dependency features differ from declared request')
    elif residency=='pageable':raise ValueError('Native pageable feature not observed')
    if frame.get('buffer_alive'):
        flags=frame.get('memory_flags',0)
        if not flags&1:raise ValueError('Actual memory is not device-local')
        if kind=='device-local' and flags&2:raise ValueError('Device-only probe silently selected CPU-visible memory')
        if kind=='host-visible' and flags&7!=7:raise ValueError('Host-visible coherent device-local memory unavailable')
    expected={'allocate':('memory_alive',True),'bind':('bound',True),'map':('mapped',True),
        'unmap':('mapped',False),'fill-check':('GPU_endpoint_check',True),'device-destroy':('device_alive',False)}
    if operation in expected:
        key,value=expected[operation]
        if frame.get(key) is not value:raise ValueError('Native operation did not establish '+key)
    if operation in ('release','flush-deferred') and any(frame.get(k) is not False for k in ('buffer_alive','memory_alive','bound','mapped')):
        raise ValueError('Native resource release not confirmed')
    if selected['hold_mapping']:
        if operation=='fill-check' and frame.get('mapped') is not True:
            raise ValueError('Persistent mapping was not held during native GPU work')
        if operation=='release' and (frame.get('mapped_at_release') is not True or
                frame.get('explicit_unmap_performed') is not selected['explicit_unmap_policy']):
            raise ValueError('Native release did not follow the observed mapping policy')


def retire_owned_probe(owner,process):
    # Process exit and Job accounting are separate. Retained exact Job retirement
    # waits for accounting/descendants even if Popen already reports exit0.
    if owner and process:owner.retire(process)
    if owner and owner.active():raise RuntimeError('Direct probe Job retirement not verified')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--label',required=True)
    parser.add_argument('--kind',choices=('device-local','host-visible'),required=True)
    parser.add_argument('--device-address',choices=('on','off'),default='on')
    parser.add_argument('--residency',choices=('default','pageable'),default='default')
    parser.add_argument('--retirement',choices=tuple(RETIREMENT_POLICIES),default='direct')
    parser.add_argument('--flush-deferred',action='store_true')
    parser.add_argument('--measure-host-commit',action='store_true')
    parser.add_argument('--release-observe-seconds',type=float,default=0)
    parser.add_argument('--unit-mib',type=int,choices=(64,128,256),default=128)
    parser.add_argument('--manifest',type=Path)
    parser.add_argument('--run',action='store_true')
    args=parser.parse_args();root=args.output_dir.resolve()
    if not 0<=args.release_observe_seconds<=10 or (args.release_observe_seconds and not args.measure_host_commit):
        raise ValueError('Release observation requires host measurement and a0..10-second explicit bound')
    if not args.run or not root.is_relative_to(Path(r'D:\Codex\strata\model-setup').resolve()):
        raise ValueError('Explicit authorized --run and owned receipt root required')
    if not args.label or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in args.label):
        raise ValueError('Safe unique output label required')
    declaration=json.loads((root/'declaration.json').read_text())
    manifest=args.manifest or root/'direct-build.json'
    if not manifest.resolve().is_relative_to(root):raise ValueError('Native build manifest outside owned receipt root')
    build=json.loads(manifest.read_text())
    exe=Path(build['exe']);budget=synthetic_budget(args.unit_mib)
    if hashlib.sha256(exe.read_bytes()).hexdigest()!=build['exe_sha256']:raise ValueError('Direct probe binary changed')
    for path,expected in build['loader_sha256'].items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=expected:raise ValueError('System Vulkan loader changed')
    api=ControllerAPI()
    def idle():
        status=api.request('GET','/v1/status');bench=api.request('GET','/v1/benchmarks')
        if status['loaded'] or status['transition'] or status['retiring'] or status['activity']['in_flight'] or bench['job'] is not None or bench['setup']['state']!='idle':
            raise RuntimeError('Active controller/model/work preserved')
    idle();work=root/args.label
    owner=reader=telemetry=process=watchdog=None;ended=threading.Event();abort=[];rows=[];receipt_owned=False
    result=dict(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),state='admitting',
        actual_allocation_limit_bytes=budget['unit_bytes'],conservative_admission_budget=budget,
        requested_memory_kind=args.kind,device_address=args.device_address,residency=args.residency,model_loaded=False,
        flush_deferred=args.flush_deferred,
        retirement=args.retirement,
        measure_host_commit=args.measure_host_commit,
        release_observe_seconds=args.release_observe_seconds,
        model_settings_changed=False,goal_actions=False,production_runtime_changed=False)
    try:
        work.mkdir(exist_ok=False);receipt_owned=True
        owner=guard.DiagnosticOwnership();telemetry=guard.NativeTelemetry();first=telemetry.sample()
        result['admission_sample']={k:first[k] for k in ('available_ram','committed','commit_limit','gpu_total','gpu_dedicated')}
        if min(first['available_ram'],first['commit_limit']-first['committed'])<budget['minimum_ram_commit_bytes']:
            raise RuntimeError('Conservative synthetic payload plus unchanged2GiB admission cushion unavailable')
        if first['gpu_total']-first['gpu_dedicated']<budget['minimum_free_gpu_bytes']:raise RuntimeError('Synthetic GPU admission cushion unavailable')
        policy=guard.Policy(first,time.monotonic(),interactive_policy=settings.defaults());reason=policy.check(first,time.monotonic(),admission=True)
        if reason:raise RuntimeError(reason)
        operation_plan(args.kind,args.flush_deferred,args.retirement,args.measure_host_commit) # Reject unsupported combinations before spawn.
        command=[str(exe),first['gpu_name'],str(budget['unit_bytes']),args.kind,args.device_address,args.residency,args.retirement]
        environment=os.environ.copy();environment.pop('LLAMA_API_KEY',None)
        environment['TEMP']=environment['TMP']=environment['TMPDIR']=str(root/'source/tmp')
        stderr_path=work/'native.stderr.log'
        with stderr_path.open('xb') as stderr:
            process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,text=True,
                cwd=exe.parent,env=environment,creationflags=0x4|0x08000000)
            owner.attach(process)
            if not owner.contains(process):raise RuntimeError('Direct probe not attached to owned Job')
            identity=guard.identity(process,command[0],command[1:]);guard.verify_identity(identity,process,command[0],command[1:])
            result['native_identity']=identity;deadline=time.monotonic()+180
            def monitor():
                last_status=0
                try:
                    while not ended.wait(.25) and process.poll() is None:
                        sample=telemetry.sample();reason=policy.check(sample,time.monotonic())
                        if reason:raise RuntimeError('Direct probe emergency: '+reason)
                        if time.monotonic()>deadline:raise TimeoutError('Direct Vulkan180-second ceiling')
                        if time.monotonic()-last_status>=1:idle();last_status=time.monotonic()
                except BaseException as error:
                    abort.append(str(error))
                    if process.poll() is None:owner.retire(process)
            watchdog=threading.Thread(target=monitor,daemon=True);watchdog.start();psutil.Process(process.pid).resume()
            def capture(label,operation=None):
                nonlocal reader
                def send():
                    process.stdin.write(operation+'\n');process.stdin.flush()
                frame,call_measurement=read_measured_frame(process,operation or 'baseline',abort,stderr_path,
                    send if operation else None,args.measure_host_commit)
                validate_frame(frame,operation,args.kind,args.device_address,args.residency,args.retirement)
                release_observation=observe_released_backing(process,args.release_observe_seconds,abort) if (
                    operation=='release' and args.release_observe_seconds) else None
                if reader is None:reader=census.WindowsMemoryCensus(identity)
                data=reader.snapshot();data['native_frame']=frame
                if call_measurement is not None:data['call_measurement']=call_measurement
                if release_observation is not None:data['release_observation']=release_observation
                data['gpu_process_memory']=census.gpu_process_memory(identity)
                if not data['complete'] or data['summary']['allocations_with_unknown_charge']:
                    raise RuntimeError('Incomplete allocation metadata; no completed attribution claim')
                name=f'census-{len(rows):02}-{label}.json';save(work/name,data)
                rows.append(dict(label=label,file=name,native_frame=frame,
                    private_usage_bytes=data['process_memory_before']['private'],summary=data['summary'],
                    gpu_process_memory=data['gpu_process_memory'],call_measurement=call_measurement,
                    release_observation=({k:v for k,v in release_observation.items() if k!='samples'}|{
                        'sample_count':len(release_observation['samples'])}) if release_observation else None))
            capture('baseline')
            for label,operation in operation_plan(args.kind,args.flush_deferred,args.retirement,args.measure_host_commit):
                if label.endswith('delayed') and (ended.wait(1) or abort):raise RuntimeError('Observation interrupted: '+str(abort))
                capture(label,operation)
            process.stdin.write('quit\n');process.stdin.flush();process.wait(timeout=15)
            if process.returncode or abort:raise RuntimeError('Direct probe failed: '+str(abort))
            result.update(state='direct_Vulkan_calls_measured_not_model_acceptance',exit=process.returncode,
                GPU_transfer_endpoint_checks=2,full_buffer_or_model_numerical_acceptance=False)
    except BaseException as error:
        result.update(state='failed',error=str(error));raise
    finally:
        ended.set()
        if watchdog:watchdog.join(timeout=10)
        if reader:reader.close()
        retire_owned_probe(owner,process)
        if owner:result['job_retired']=owner.active()==0;owner.close()
        if telemetry:telemetry.close()
        if process:
            for stream in (process.stdin,process.stdout):
                if stream:stream.close()
        result.update(phases=rows,abort_reasons=abort)
        if receipt_owned:save(work/'result.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('phases','native_identity')},indent=2))
    baseline=rows[0]['private_usage_bytes']
    print(json.dumps([dict(phase=r['label'],private_delta=r['private_usage_bytes']-baseline,
        memory_type=r['native_frame']['memory_type'],flags=r['native_frame']['memory_flags'],
        GPU_total_committed=sum(g['value'] for g in r['gpu_process_memory'].get('gauges',[]) if g['path'].endswith('total committed'))
            if r['gpu_process_memory']['available'] else None) for r in rows],indent=2))


if __name__=='__main__':main()
