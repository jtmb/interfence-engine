"""Guarded, explicit GPU operator-ABI prerequisite, not an MTP recovery runner."""
import argparse
import datetime
import hashlib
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

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import interactive_guard_settings as settings
import qwen36_allocation_guard as guard
from verify_vulkan_allocation import retire_owned_probe
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from agentic9b_screen import ControllerAPI


def f32(value):
    return struct.unpack('<f',struct.pack('<f',value))[0]


def fixture_inputs():
    return [((token*7+j*3)%31-15)/64+0.5*((r*5+j*7)%23-11)/128
            for r,token in enumerate((0,1,5,6)) for j in range(128)]


def packed_reference(inputs,which):
    result=bytearray();dequantized=[]
    for row in range(4):
        values=[f32(inputs[row*128+j]*(0.5 if which else 1)) for j in range(64)];decoded=[]
        for block in range(2):
            group=values[block*32:(block+1)*32];scale=f32(max(map(abs,group))/127);inv=f32(1/scale) if scale else 0
            half=struct.pack('<e',scale);result.extend(half);stored=struct.unpack('<e',half)[0]
            for value in group:
                norm=f32(value*inv);quantum=math.floor(norm+0.5) if norm>=0 else math.ceil(norm-0.5)
                if not -127<=quantum<=127:raise ValueError('Independent packed oracle range')
                result.append(quantum%256);decoded.append(stored*quantum)
        dequantized.append(decoded)
    result.extend(bytes(68*(256-4)))
    return bytes(result),dequantized


def validate_frame(frame):
    if frame.get('fixture')!='static-dynamic-vulkan-bridge-v1' or frame.get('state')!='passed_operator_bridge_not_MTP_recovery' or frame.get('absolute_tolerance')!=0.002:
        raise ValueError('Bridge identity or numeric gate changed')
    for name in ('MTP_process_executed','GPU_recovery_qualified','runtime_retry_installed','real_model_loaded'):
        if frame.get(name) is not False:raise ValueError('Unsupported bridge acceptance claim: '+name)
    if not (frame.get('GPU_buffer_device_matches') is True and frame.get('read_only_inputs_unchanged') is True and
            frame.get('reference_checks')==576 and frame.get('exact_packed_bytes')==34816 and
            type(frame.get('explicit_GPU_operator_count')) is int and frame['explicit_GPU_operator_count']>=5 and
            0<frame.get('GPU_buffer_bytes',0)<=64*2**20 and frame.get('GPU_native_status')==0 and frame.get('CPU_native_status')==0):
        raise ValueError('GPU ownership/compute evidence incomplete')
    if not math.isfinite(frame.get('max_absolute_error_vs_CPU',math.inf)) or not 0<=frame['max_absolute_error_vs_CPU']<=0.002:raise ValueError('Native numeric gate failed')
    inputs=fixture_inputs()
    if frame.get('inputs')!=inputs:raise ValueError('Actual token/hidden bridge input differs from independent recipe')
    decoded=[]
    for which,name in enumerate(('packed_k','packed_v')):
        expected,values=packed_reference(inputs,which);actual=frame.get(name)
        if not isinstance(actual,list) or any(type(v) is not int or not 0<=v<=255 for v in actual) or bytes(actual)!=expected:
            raise ValueError('Independent exact Q8 packed bytes failed: '+name)
        decoded.append(values)
    keys,values=decoded;attention=[]
    for b in range(4):
        for head in range(2):
            query=inputs[b*128+head*64:b*128+(head+1)*64]
            scores=[sum(k*q for k,q in zip(keys[r],query))*0.125 for r in range(b+1)]
            high=max(scores);weights=[math.exp(s-high) for s in scores];total=sum(weights)
            attention.extend(sum(weights[r]*values[r][c] for r in range(b+1))/total for c in range(64))
    logits=[sum(attention[b*128+j]*(((token*11+j*5)%37-18)/128) for j in range(128)) for b in range(4) for token in range(16)]
    maximum=0
    for name,expected in (('attention',attention),('logits',logits)):
        actual=frame.get(name)
        if not isinstance(actual,list) or len(actual)!=len(expected):raise ValueError('Independent output extent differs: '+name)
        for a,b in zip(actual,expected):
            if type(a) not in (float,int) or not math.isfinite(a) or abs(a-b)>0.002:raise ValueError('Independent numeric reference failed: '+name)
            maximum=max(maximum,abs(a-b))
    return {'independent_numeric_checks':576,'independent_exact_packed_bytes':34816,'max_absolute_error':maximum,'absolute_tolerance':0.002}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--run',action='store_true');args=parser.parse_args()
    work=args.manifest.parent.resolve()
    if not args.run or not work.is_relative_to(Path(r'D:\Codex\strata\model-setup').resolve()):raise ValueError('Explicit --run and owned receipt root required')
    manifest=json.loads(args.manifest.read_text());declaration=json.loads((work/'declaration.json').read_text())
    assert manifest['state']=='built_static_dynamic_Vulkan_bridge_not_MTP_recovery' and not manifest['runtime_retry_installed'] and not manifest['production_feature_selected']
    assert digest(manifest['exe'])==manifest['exe_sha256'] and all(digest(p)==h for p,h in manifest['runtime_DLL_sha256'].items())
    assert all(digest(p)==h for p,h in manifest['protected_native_inputs'].items())
    result_path=work/'native-result.json';assert not result_path.exists()
    api=ControllerAPI()
    def idle():
        s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
        if s['loaded'] or s['transition'] or s['retiring'] or s['activity']['in_flight'] or b['job'] is not None or b['setup']['state']!='idle':raise RuntimeError('Controller work preserved; no bridge admission')
    idle();owner=telemetry=process=watchdog=None;ended=threading.Event();abort=[];samples=[];frames=[]
    record={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'state':'admitting','manifest':args.manifest.name,'production_feature_selected':False,'runtime_retry_installed':False,'live_model_savings_proven':False}
    try:
        owner=guard.DiagnosticOwnership('Local\\HeyDummyQwenManaged19082');telemetry=guard.NativeTelemetry();first=telemetry.sample();payload=declaration['synthetic_admission_payload_bytes']
        record['admission']={k:first[k] for k in ('available_ram','committed','commit_limit','gpu_total','gpu_dedicated','gpu_name')}
        if min(first['available_ram'],first['commit_limit']-first['committed'])<2*2**30+payload or first['gpu_total']-first['gpu_dedicated']<2**30+payload:raise RuntimeError('Unchanged synthetic admission cushions unavailable')
        policy=guard.Policy(first,time.monotonic(),interactive_policy=settings.defaults());reason=policy.check(first,time.monotonic(),admission=True)
        if reason:raise RuntimeError(reason)
        environment={k:v for k,v in os.environ.items() if not k.upper().startswith(('LLAMA_','STRATA_','GGML_','VK_')) and k.upper() not in ('OPENAI_API_KEY','ANTHROPIC_API_KEY')}
        environment['STRATA_VULKAN_BRIDGE_FIXTURE']='1';environment['PATH']=manifest['runtime']+os.pathsep+str(Path(os.environ['SystemRoot'])/'System32')
        for key in ('TEMP','TMP','TMPDIR','LOCALAPPDATA'):environment[key]=str(work/'tmp')
        command=[manifest['exe'],str(Path(manifest['runtime'])/'ggml-vulkan.dll'),first['gpu_name']]
        with (work/'native.stderr.log').open('xb') as stderr:
            process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,text=True,env=environment,cwd=work,creationflags=0x4|0x08000000)
            owner.attach(process);assert owner.contains(process);identity=guard.identity(process,command[0],command[1:]);guard.verify_identity(identity,process,command[0],command[1:]);record['identity']=identity
            deadline=time.monotonic()+150
            def monitor():
                last_status=0
                try:
                    while not ended.wait(.25) and process.poll() is None:
                        sample=telemetry.sample();now=time.monotonic();reason=policy.check(sample,now)
                        samples.append({k:sample[k] for k in ('available_ram','committed','commit_limit','gpu_total','gpu_dedicated')})
                        if reason:raise RuntimeError('Bridge emergency: '+reason)
                        if now>deadline:raise TimeoutError('Bridge150-second ceiling')
                        if now-last_status>=1:idle();last_status=now
                except BaseException as error:
                    abort.append(str(error))
                    if process.poll() is None:owner.retire(process)
            watchdog=threading.Thread(target=monitor,daemon=True);watchdog.start();psutil.Process(process.pid).resume()
            def frame(phase,command=None):
                if command:process.stdin.write(command+'\n');process.stdin.flush()
                line=process.stdout.readline()
                if not line:raise RuntimeError('Bridge EOF in '+phase+'; stderr retained')
                if len(line)>1024*1024:raise ValueError('Bridge bounded frame exceeded')
                value=json.loads(line)
                if value.get('phase')!=phase:raise ValueError('Bridge phase mismatch')
                frames.append(value);return value
            frame('initialized')
            modules={str(Path(m.path).resolve()):digest(m.path) for m in psutil.Process(process.pid).memory_maps(grouped=True) if Path(m.path).name.lower() in ('ggml-vulkan.dll','ggml.dll','ggml-base.dll','llama.dll')}
            assert modules and all(p in manifest['runtime_DLL_sha256'] and manifest['runtime_DLL_sha256'][p]==h for p,h in modules.items())
            assert any(Path(p).name.lower()=='ggml-vulkan.dll' for p in modules) and not any(Path(p).name.lower()=='llama.dll' for p in modules)
            record['observed_pinned_module_sha256']=modules
            computed=frame('computed','compute');record['independent_reference']=validate_frame(computed)
            record['listeners_absent']=not any(c.status==psutil.CONN_LISTEN for c in psutil.Process(process.pid).net_connections(kind='tcp'));assert record['listeners_absent']
            frame('released','release')
            record['Vulkan_DLL_absent_after_explicit_owner_retirement']=not any(Path(m.path).name.lower()=='ggml-vulkan.dll' for m in psutil.Process(process.pid).memory_maps(grouped=True))
            assert record['Vulkan_DLL_absent_after_explicit_owner_retirement']
            process.stdin.write('quit\n');process.stdin.flush();process.wait(timeout=15);record['exit']=process.returncode
            assert process.returncode==0 and not abort and samples
            record['state']='passed_static_dynamic_Vulkan_operator_bridge_not_MTP_recovery'
    except BaseException as error:record.update(state='failed',error=str(error));raise
    finally:
        ended.set()
        try:
            if watchdog:watchdog.join(timeout=10)
            retire_owned_probe(owner,process)
            if process:record['exit']=process.returncode
            if owner:record['job_retired']=owner.active()==0;owner.close()
            if telemetry:telemetry.close()
            if process:
                for stream in (process.stdin,process.stdout):
                    if stream:stream.close()
        finally:
            record.update(frames=frames,abort_reasons=abort,guard_samples=samples)
            with result_path.open('x') as f:json.dump(record,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in record.items() if k not in ('frames','guard_samples','identity','observed_pinned_module_sha256')},indent=2))


if __name__=='__main__':main()
