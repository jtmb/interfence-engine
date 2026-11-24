"""Explicit bounded persistent GPU-capacity comparison; no model or engine load."""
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

from verify_vulkan_allocation import read_measured_frame, retire_owned_probe
from verify_persistent_allocations import save
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import windows_memory_census as census
import qwen36_allocation_guard as guard
import interactive_guard_settings as settings
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from agentic9b_screen import ControllerAPI

CAPACITY=256*2**20
UNIT=64*2**20
READBACK=4*2**20


def operations(mode,protocol='capacity'):
    if mode not in ('dense','sparse'):raise ValueError('Explicit supported backing adapter required')
    if protocol=='ggml-kv':return ['idle','create','allocate','verify','grow','verify','release','idle']
    if protocol=='ggml-q8':return ['idle','create','allocate','verify','grow','verify','save','clear','restore','recheck','release','idle']
    if protocol=='llama-cache':return ['idle','create','write','verify','refuse','grow','verify','save','clear','restore','verify','release','idle']
    if protocol=='scheduler-cache':return ['idle','create','write','verify','refuse','grow','verify','save','clear','restore','verify','release','idle']
    if protocol=='rotation-cache':return ['idle','create','write','verify','refuse','grow','verify','save','clear','restore','verify','release','idle']
    if protocol!='capacity':raise ValueError('Unsupported native measurement protocol')
    plan=['idle','create','allocate','verify']
    if mode=='sparse':plan+=['grow','verify']*3
    return plan+['release','idle']


def validate(frame,operation,mode,previous,protocol='capacity'):
    if protocol=='scheduler-cache':
        from verify_scheduler_cache import validate_frame
        return validate_frame(frame,operation,mode,previous)
    if protocol=='rotation-cache':
        from verify_scheduler_cache import validate_frame
        return validate_frame(frame,operation,mode,previous,expected_fixture='rotation-cache-v1')
    if protocol=='llama-cache':
        from verify_llama_cache import validate_frame
        return validate_frame(frame,operation,mode,previous)
    if frame.get('mode')!=mode or frame.get('capacity_bytes')!=CAPACITY or frame.get('model_loaded') is not False:
        raise ValueError('Persistent virtual capacity/adapter identity changed')
    backed=frame.get('backed_bytes');old=previous.get('backed_bytes',0)
    if type(backed) is not int or not 0<=backed<=CAPACITY:
        raise ValueError('Unknown or excessive native backing')
    if protocol not in ('capacity','ggml-kv','ggml-q8'):raise ValueError('Unsupported evidence protocol')
    if protocol in ('ggml-kv','ggml-q8'):
        if backed and not frame.get('memory_flags',0)&1:raise ValueError('Native cache moved off device-local memory')
        if operation=='grow' and (backed<old or frame.get('device_address')!=previous.get('device_address')):
            raise ValueError('Native sparse cache growth lost state/address')
        if operation=='verify' and any(type(frame.get(key)) is not int or frame[key]<=0 for key in
                ('GGML_compute_checks','zero_checks','negative_checks','verified_bytes','full_data_hash')):
            raise ValueError('Native compute/zero/refusal evidence incomplete')
        if operation=='release' and backed!=0:raise ValueError('Native cache retirement unconfirmed')
        if protocol=='ggml-q8':
            if (frame.get('fixture')!='q8-lifecycle-v1' or frame.get('cache_type')!='Q8_0' or
                    frame.get('padded_attention_stride_rows')!=2 or frame.get('attention_tolerance')!=0.002):
                raise ValueError('Declared Q8 attention contract changed')
            error=frame.get('attention_max_abs_error')
            if type(error) not in (int,float) or not math.isfinite(error) or not 0<=error<=0.002:
                raise ValueError('Independent attention error unavailable or outside declared tolerance')
            for key in ('GGML_compute_checks','Q8_reference_checks','zero_checks','preserve_checks',
                    'negative_checks','clear_checks','restore_checks','saved_state_bytes'):
                if type(frame.get(key)) is not int or frame[key]<previous.get(key,0):
                    raise ValueError('Missing or regressed Q8 lifecycle counter: '+key)
            if operation in ('verify','recheck'):
                if (frame['GGML_compute_checks']-previous.get('GGML_compute_checks',0)!=512 or
                        frame['Q8_reference_checks']<=previous.get('Q8_reference_checks',0) or
                        type(frame.get('packed_state_hash')) is not int or frame['packed_state_hash']<=0):
                    raise ValueError('Complete Q8 numeric/packed-state evidence required')
            if operation=='save' and frame['saved_state_bytes']<=0:raise ValueError('Packed cache state was not saved')
            if operation=='clear' and (frame['clear_checks']<=0 or backed!=old):raise ValueError('Live backing clear unverified')
            if operation=='restore' and (frame['restore_checks']!=frame['saved_state_bytes'] or backed!=old):
                raise ValueError('Packed state restore incomplete or backing changed')
        return
    if operation=='allocate' and backed!=(UNIT if mode=='sparse' else CAPACITY):
        raise ValueError('Initial backing differs from explicit adapter')
    if operation=='grow' and (backed!=old+UNIT or frame.get('device_address')!=previous.get('device_address')):
        raise ValueError('Persistent capacity growth lost coverage or changed virtual address')
    if backed and frame.get('memory_flags',0)&7!=7:
        raise ValueError('Device-local/host-visible/coherent placement was not preserved')
    if operation=='verify' and (frame.get('verified_bytes')!=backed or frame.get('initialized_bytes')!=backed or
            type(frame.get('full_data_hash')) is not int):
        raise ValueError('Full persistent data verification missing')
    if operation=='release' and backed!=0:raise ValueError('Persistent backing release not confirmed')


def admission_payload(protocol,declaration,manifest):
    if protocol not in ('scheduler-cache','rotation-cache'):return CAPACITY+READBACK
    capacity=declaration.get('capacity_bytes');workspace=declaration.get('workspace_admission_bytes')
    if (type(capacity) is not int or not 0<capacity<=2*2**30 or type(workspace) is not int or not 256*2**20<=workspace<=2**30 or
            manifest.get('capacity_bytes')!=capacity or manifest.get('workspace_admission_bytes')!=workspace):
        raise ValueError('Explicit full-footprint capacity and conservative workspace admission required')
    return capacity+workspace


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--mode',choices=('dense','sparse'),required=True)
    parser.add_argument('--protocol',choices=('capacity','ggml-kv','ggml-q8','llama-cache','scheduler-cache','rotation-cache'),default='capacity')
    parser.add_argument('--manifest',type=Path)
    parser.add_argument('--label')
    parser.add_argument('--run',action='store_true')
    args=parser.parse_args();root=args.output_dir.resolve()
    if not args.run or not root.is_relative_to(Path(r'D:\Codex\strata\model-setup').resolve()):
        raise ValueError('Explicit authorized run and owned declaration required')
    declaration=json.loads((root/'declaration.json').read_text())
    manifest_path=args.manifest or root/'sparse-build.json'
    if not manifest_path.resolve().is_relative_to(root):raise ValueError('Build manifest outside declared receipt root')
    manifest=json.loads(manifest_path.read_text())
    if args.protocol=='ggml-q8' and manifest.get('protocol')!='ggml-q8':raise ValueError('Q8-specific build declaration required')
    if args.protocol=='llama-cache' and manifest.get('protocol')!='llama-cache-v1':raise ValueError('Real cache-class build declaration required')
    if args.protocol=='scheduler-cache' and manifest.get('protocol')!='scheduler-cache-v1':raise ValueError('Real scheduler build declaration required')
    if args.protocol=='rotation-cache' and manifest.get('protocol')!='rotation-cache-v1':raise ValueError('Native rotation build declaration required')
    exe=Path(manifest['exe']);digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    if digest(exe)!=manifest['exe_sha256'] or any(digest(p)!=h for p,h in manifest['protected_native_inputs'].items()):
        raise ValueError('Native probe/input changed')
    payload=admission_payload(args.protocol,declaration,manifest)
    if args.protocol in ('scheduler-cache','rotation-cache'):
        recipe_path=Path(manifest['recipe_path'])
        if recipe_path.resolve().parent!=root or digest(recipe_path)!=manifest['recipe_sha256']:raise ValueError('Pinned full-cache recipe differs')
    api=ControllerAPI()
    def idle():
        s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
        if s['loaded'] or s['transition'] or s['retiring'] or s['activity']['in_flight'] or b['job'] is not None or b['setup']['state']!='idle':
            raise RuntimeError('Existing controller work takes priority')
    label=args.label or (args.protocol+'-'+args.mode)
    if not label or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in label):raise ValueError('Safe unique label required')
    idle();work=root/label;owned=False
    owner=telemetry=process=watchdog=reader=None;ended=threading.Event();abort=[];rows=[]
    result=dict(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),state='admitting',mode=args.mode,
        capacity_bytes=CAPACITY,readback_bytes=READBACK,model_loaded=False,model_settings_changed=False,goal_actions=False)
    result['protocol']=args.protocol
    if args.protocol=='llama-cache':result['capacity_bytes']=34*2**20
    if args.protocol in ('scheduler-cache','rotation-cache'):result['capacity_bytes']=manifest['capacity_bytes']
    result['admission_payload_bytes']=payload
    try:
        work.mkdir(exist_ok=False);owned=True
        owner=guard.DiagnosticOwnership('Local\\HeyDummyQwenManaged19082');telemetry=guard.NativeTelemetry();first=telemetry.sample()
        result['admission_sample']={k:first[k] for k in ('available_ram','committed','commit_limit','gpu_total','gpu_dedicated')}
        if min(first['available_ram'],first['commit_limit']-first['committed'])<2*2**30+payload:
            raise RuntimeError('Unchanged conservative RAM/commit cushion unavailable')
        if first['gpu_total']-first['gpu_dedicated']<2**30+payload:raise RuntimeError('Synthetic GPU cushion unavailable')
        policy=guard.Policy(first,time.monotonic(),interactive_policy=settings.defaults())
        reason=policy.check(first,time.monotonic(),admission=True)
        if reason:raise RuntimeError(reason)
        environment=os.environ.copy();environment.pop('LLAMA_API_KEY',None)
        for name in ('STRATA_Q8_QUANT_TRACE','STRATA_Q8_TRACE_SOURCE_BLOCK','STRATA_Q8_TRACE_DIR','STRATA_ROTATION_CAPTURE_DIR',
                'STRATA_ROTATION_ATTN_CAPTURE','STRATA_ROTATION_PARTIAL_CAPTURE','STRATA_ATTN_MATH_TRACE','STRATA_VK_SPARSE_BATCH_TEST','STRATA_VK_ATTENTION_DIAGNOSTIC','STRATA_VK_ATTENTION_TRACE_DIR','STRATA_VK_ATTENTION_WIDE_SHUFFLE'):
            environment.pop(name,None)
        for key in ('TEMP','TMP','TMPDIR'):environment[key]=str(root/'source/tmp')
        command=[str(exe),first['gpu_name'],args.mode]
        if args.protocol in ('ggml-kv','ggml-q8','llama-cache','scheduler-cache','rotation-cache'):
            command.insert(1,manifest['runtime_directory'])
            environment['STRATA_VK_SPARSE_KV_FIXTURE']='1'
            environment.pop('STRATA_VK_WORKSPACE_MODE',None)
        if args.protocol=='llama-cache':environment['STRATA_LLAMA_SPARSE_CACHE_FIXTURE']='1'
        if args.protocol in ('scheduler-cache','rotation-cache'):
            environment['STRATA_LLAMA_SCHEDULER_CACHE_FIXTURE']='1';environment['STRATA_VK_SPARSE_LARGE_FIXTURE']='1'
            command.append(str(recipe_path))
        if args.protocol=='rotation-cache':environment['STRATA_LLAMA_ROTATION_CACHE_FIXTURE']='1'
        if manifest.get('sparse_batch_failure_fixture') is True:
            if args.protocol!='ggml-kv' or args.mode!='sparse':raise ValueError('Batched fault tests require the separate sparse fixture')
            environment['STRATA_VK_SPARSE_BATCH_TEST']='1'
        if manifest.get('capture_protocol')=='attention-inputs-v1':
            capture=work/'capture';capture.mkdir()
            environment['STRATA_Q8_CAPTURE_DIR']=str(capture)
        if manifest.get('capture_protocol')=='rotation-inputs-v1':
            capture=work/'capture';capture.mkdir();environment['STRATA_ROTATION_CAPTURE_DIR']=str(capture)
        if manifest.get('attention_tensor_capture') is True:
            if manifest.get('capture_protocol')!='rotation-inputs-v1':raise ValueError('Owned native rotation tensor capture required')
            pipeline=work/'attention-pipeline';pipeline.mkdir();environment['STRATA_ROTATION_ATTN_CAPTURE']='1'
            environment['STRATA_VK_ATTENTION_DIAGNOSTIC']='1';environment['STRATA_VK_ATTENTION_TRACE_DIR']=str(pipeline)
        if manifest.get('attention_partial_capture') is True:
            if manifest.get('attention_tensor_capture') is not True:raise ValueError('Attention I/O evidence required before split capture')
            environment['STRATA_ROTATION_PARTIAL_CAPTURE']='1'
        if manifest.get('attention_math_trace') is True:
            if manifest.get('attention_partial_capture') is not True:raise ValueError('Existing split and I/O capture required for math reconciliation')
            environment['STRATA_ATTN_MATH_TRACE']='1'
        if 'quant_trace_source_block' in manifest:
            block=manifest['quant_trace_source_block']
            if type(block) is not int or not 0<=block<=1024*1024 or block%32:raise ValueError('Bounded explicit Q8 trace source block required')
            trace=work/'quant-trace';trace.mkdir();environment['STRATA_Q8_QUANT_TRACE']='1'
            environment['STRATA_Q8_TRACE_SOURCE_BLOCK']=str(block);environment['STRATA_Q8_TRACE_DIR']=str(trace)
        stderr_path=work/'native.stderr.log'
        with stderr_path.open('xb') as stderr:
            process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,text=True,
                cwd=exe.parent,env=environment,creationflags=0x4|0x08000000)
            owner.attach(process)
            if not owner.contains(process):raise RuntimeError('Exact native Job ownership unavailable')
            identity=guard.identity(process,command[0],command[1:]);guard.verify_identity(identity,process,command[0],command[1:]);result['identity']=identity
            deadline=time.monotonic()+180
            def monitor():
                last=0
                try:
                    while not ended.wait(.25) and process.poll() is None:
                        reason=policy.check(telemetry.sample(),time.monotonic())
                        if reason:raise RuntimeError('Persistent capacity emergency: '+reason)
                        if time.monotonic()>deadline:raise TimeoutError('Bounded capacity fixture deadline')
                        if time.monotonic()-last>=1:idle();last=time.monotonic()
                except BaseException as error:
                    abort.append(str(error))
                    if process.poll() is None:owner.retire(process)
            watchdog=threading.Thread(target=monitor,daemon=True);watchdog.start();psutil.Process(process.pid).resume()
            previous={}
            for index,operation in enumerate([None]+operations(args.mode,args.protocol)):
                def send():process.stdin.write(operation+'\n');process.stdin.flush()
                frame,measurement=read_measured_frame(process,operation or 'baseline',abort,stderr_path,send if operation else None,True)
                validate(frame,operation,args.mode,previous,args.protocol);previous=frame
                if reader is None:reader=census.WindowsMemoryCensus(identity)
                data=reader.snapshot()
                if not data['complete'] or data['summary']['allocations_with_unknown_charge']:
                    raise RuntimeError('Incomplete native charge census')
                data.update(native_frame=frame,call_measurement=measurement)
                name=f'census-{index:02}-{operation or "baseline"}.json';save(work/name,data)
                rows.append(dict(operation=operation or 'baseline',native=frame,paired=measurement,census_file=name))
            process.stdin.write('quit\n');process.stdin.flush();process.wait(timeout=15)
            if process.returncode or abort:raise RuntimeError('Native capacity test failed: '+str(abort))
            result.update(state='passed_persistent_capacity_not_model_acceptance',exit=process.returncode)
    except BaseException as error:
        result.update(state='failed',error=str(error));raise
    finally:
        ended.set()
        if watchdog:watchdog.join(timeout=10)
        if reader:reader.close()
        if owner:
            retire_owned_probe(owner,process);result['job_retired']=owner.active()==0;owner.close()
        if telemetry:telemetry.close()
        if process:
            for stream in (process.stdin,process.stdout):
                if stream:stream.close()
        result.update(phases=rows,abort_reasons=abort)
        if owned:save(work/'result.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('phases','identity')},indent=2))
    print(json.dumps([dict(operation=r['operation'],backed_bytes=r['native']['backed_bytes'],verified_bytes=r['native']['verified_bytes'],
        full_data_hash=r['native']['full_data_hash'],system_commit_delta=r['paired']['host_committed_delta_bytes'],
        private_delta=r['paired']['native_private_delta_bytes'],observer_delta=r['paired']['observer_private_delta_bytes']) for r in rows],indent=2))


if __name__=='__main__':main()
