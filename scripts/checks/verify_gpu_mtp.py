"""Owned actual GPU synthetic MTP execution; no production inference or recovery."""
import argparse
import datetime
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import threading
import time

import psutil
from verify_vulkan_bridge import f32, digest, guard, settings, ControllerAPI, retire_owned_probe


def quantize_row(values):
    if len(values)!=64 or any(type(v) not in (int,float) or not math.isfinite(v) for v in values):raise ValueError('Actual prequant row must contain64 finite values')
    packed=bytearray()
    for start in (0,32):
        group=values[start:start+32];scale=f32(max(map(abs,group))/127);inverse=f32(1/scale) if scale else 0
        packed.extend(struct.pack('<e',scale))
        for value in group:
            normalized=f32(value*inverse);q=math.floor(normalized+0.5) if normalized>=0 else math.ceil(normalized-0.5)
            if not -127<=q<=127:raise ValueError('Independent Q8 quantum out of range')
            packed.append(q%256)
    return bytes(packed)


def validate_frame(frame):
    if frame.get('state')!='passed_actual_GPU_MTP_synthetic_processing_not_recovery' or frame.get('absolute_tolerance')!=0.002:raise ValueError('GPU MTP identity/tolerance changed')
    if frame.get('actual_MTP_process_draft_accept') is not True or frame.get('synthetic_not_learned_model') is not True:raise ValueError('Actual synthetic MTP evidence missing')
    for key in ('GPU_recovery_qualified','dense_cancellation_qualified','server_request_recovery_qualified','runtime_retry_installed'):
        if frame.get(key) is not False:raise ValueError('Unsupported acceptance claim: '+key)
    for key in ('target_GPU_nodes','draft_GPU_nodes','target_flash','draft_flash','target_matmul','draft_matmul','recurrent_GPU_copies'):
        if type(frame.get(key)) is not int or frame[key]<=0:raise ValueError('Missing actual GPU scheduler/operator evidence: '+key)
    if frame.get('GPU_state_tensor_owners')!=6 or frame.get('device_checkpoint_refusals')!=3 or not 0<frame.get('refusal_owned_bytes_preserved',0)<=4*2**20:raise ValueError('Device state/refusal evidence missing')
    if frame.get('numeric_components')!=13056 or frame.get('draft_tokens')!=6 or frame.get('accept_components')!=256 or frame.get('candidate_components')!=180:raise ValueError('Incomplete real MTP continuation comparisons')
    error=frame.get('max_absolute_error',math.inf)
    if not math.isfinite(error) or not 0<=error<=0.002:raise ValueError('GPU/CPU numeric gate failed')
    checked=0
    for name in ('target_packed_records','draft_packed_records'):
        records=frame.get(name)
        if not isinstance(records,list) or not 0<len(records)<=512:raise ValueError('Missing bounded actual prequant captures')
        for row in records:
            actual=row.get('packed')
            if not isinstance(actual,list) or any(type(v) is not int or not 0<=v<=255 for v in actual) or bytes(actual)!=quantize_row(row['input']):raise ValueError('Exact Q8 bytes differ from independent actual-input oracle')
            checked+=len(actual)
    if frame.get('exact_packed_bytes')!=checked:raise ValueError('Packed reference count differs')
    return {'independent_actual_input_packed_bytes':checked,'numeric_components':13056,'unchanged_tolerance':0.002}


def main(*,profile=None):
    profile=profile or {'built_state':'built_actual_GPU_MTP_synthetic_fixture_not_recovery','passed_state':'passed_owned_actual_GPU_MTP_synthetic_processing_not_recovery','validate':validate_frame,'environment':{}}
    parser=argparse.ArgumentParser();parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--label',choices=('native','native-v2','native-v3','native-v4'),default='native');parser.add_argument('--run',action='store_true');args=parser.parse_args()
    work=args.manifest.parent.resolve()
    if not args.run or not work.is_relative_to(Path(r'D:\Codex\strata\model-setup').resolve()):raise ValueError('Explicit --run and owned receipt root required')
    m=json.loads(args.manifest.read_text());dec=json.loads((work/'declaration.json').read_text())
    assert m['state']==profile['built_state'] and not m['production_feature_selected'] and not m['runtime_retry_installed']
    assert digest(m['exe'])==m['exe_sha256'] and all(digest(p)==h for p,h in m['runtime_DLL_sha256'].items()) and all(digest(p)==h for p,h in m['protected_native_inputs'].items())
    result_path=work/(args.label+'-result.json');assert not result_path.exists();api=ControllerAPI()
    def idle():
        s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
        if s['loaded'] or s['transition'] or s['retiring'] or s['activity']['in_flight'] or b['job'] is not None or b['setup']['state']!='idle':raise RuntimeError('Active user/controller work preserved')
    idle();owner=telemetry=process=watchdog=None;ended=threading.Event();abort=[];samples=[];frames=[]
    result={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'state':'admitting','manifest':args.manifest.name,'production_feature_selected':False,'runtime_retry_installed':False}
    try:
        owner=guard.DiagnosticOwnership('Local\\HeyDummyQwenManaged19082');telemetry=guard.NativeTelemetry();first=telemetry.sample();payload=dec['synthetic_admission_payload_bytes']
        result['admission']={k:first[k] for k in ('available_ram','committed','commit_limit','gpu_total','gpu_dedicated','gpu_name')}
        if min(first['available_ram'],first['commit_limit']-first['committed'])<2*2**30+payload or first['gpu_total']-first['gpu_dedicated']<2**30+payload:raise RuntimeError('Unchanged GPU synthetic admission cushions unavailable')
        policy=guard.Policy(first,time.monotonic(),interactive_policy=settings.defaults());reason=policy.check(first,time.monotonic(),admission=True)
        if reason:raise RuntimeError(reason)
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(('LLAMA_','STRATA_','GGML_','VK_')) and k.upper() not in ('OPENAI_API_KEY','ANTHROPIC_API_KEY')}
        env.update(STRATA_GPU_MTP_FIXTURE='1',STRATA_MTP_PROCESS_FIXTURE='1',STRATA_GPU_MTP_DLL=str(Path(m['runtime'])/'ggml-vulkan.dll'),STRATA_GPU_MTP_DEVICE=first['gpu_name'])
        env.update(profile['environment'])
        env['PATH']=m['runtime']+os.pathsep+str(Path(os.environ['SystemRoot'])/'System32')
        for key in ('TEMP','TMP','TMPDIR','LOCALAPPDATA'):env[key]=str(work/'tmp')
        with (work/(args.label+'.stderr.log')).open('xb') as stderr:
            process=subprocess.Popen([m['exe']],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,text=True,env=env,cwd=work,creationflags=0x4|0x08000000)
            owner.attach(process);assert owner.contains(process);identity=guard.identity(process,m['exe'],[]);guard.verify_identity(identity,process,m['exe'],[]);result['identity']=identity;deadline=time.monotonic()+150
            def monitor():
                last_status=0
                try:
                    while not ended.wait(.25) and process.poll() is None:
                        sample=telemetry.sample();now=time.monotonic();reason=policy.check(sample,now);samples.append({k:sample[k] for k in ('available_ram','committed','commit_limit','gpu_total','gpu_dedicated')})
                        if reason:raise RuntimeError('GPU MTP emergency: '+reason)
                        if now>deadline:raise TimeoutError('GPU MTP150-second ceiling')
                        if now-last_status>=1:idle();last_status=now
                except BaseException as error:
                    abort.append(str(error))
                    if process.poll() is None:owner.retire(process)
            watchdog=threading.Thread(target=monitor,daemon=True);watchdog.start();psutil.Process(process.pid).resume()
            def frame(phase,command=None):
                if command:process.stdin.write(command+'\n');process.stdin.flush()
                line=process.stdout.readline()
                if not line:raise RuntimeError('GPU MTP EOF in '+phase+'; native stderr retained')
                if len(line)>1024*1024:raise ValueError('GPU MTP frame exceeds declared bound')
                value=json.loads(line)
                if value.get('phase')!=phase:raise ValueError('GPU MTP phase mismatch')
                frames.append(value);return value
            frame('initialized')
            modules={str(Path(p.path).resolve()):digest(p.path) for p in psutil.Process(process.pid).memory_maps(grouped=True) if Path(p.path).name.lower() in ('ggml-vulkan.dll','ggml.dll','ggml-base.dll','llama.dll')}
            assert modules and all(m['runtime_DLL_sha256'].get(p)==h for p,h in modules.items()) and any(Path(p).name.lower()=='ggml-vulkan.dll' for p in modules) and not any(Path(p).name.lower()=='llama.dll' for p in modules)
            result['observed_pinned_module_sha256']=modules
            computed=frame('computed','compute');result['independent_reference']=profile['validate'](computed)
            result['listeners_absent']=not any(c.status==psutil.CONN_LISTEN for c in psutil.Process(process.pid).net_connections(kind='tcp'));assert result['listeners_absent']
            frame('released','release');result['Vulkan_DLL_absent_after_retirement']=not any(Path(p.path).name.lower()=='ggml-vulkan.dll' for p in psutil.Process(process.pid).memory_maps(grouped=True));assert result['Vulkan_DLL_absent_after_retirement']
            process.stdin.write('quit\n');process.stdin.flush();process.wait(timeout=15);assert process.returncode==0 and not abort and samples
            result['state']=profile['passed_state']
    except BaseException as error:result.update(state='failed',error=str(error));raise
    finally:
        ended.set()
        try:
            if watchdog:watchdog.join(timeout=10)
            retire_owned_probe(owner,process)
            if process:result['exit']=process.returncode
            if owner:result['job_retired']=owner.active()==0;owner.close()
            if telemetry:telemetry.close()
            if process:
                for stream in (process.stdin,process.stdout):
                    if stream:stream.close()
        finally:
            result.update(frames=frames,guard_samples=samples,abort_reasons=abort)
            with result_path.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('frames','guard_samples','identity','observed_pinned_module_sha256')},indent=2))


if __name__=='__main__':main()
