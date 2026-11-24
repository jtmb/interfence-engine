"""Owned CPU native server contract probe, not a recovery/model runner."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading

import psutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import qwen36_allocation_guard as guard
from windows_memory_census import host_memory_sample
from verify_vulkan_allocation import retire_owned_probe


def validate(frame):
    if frame.get('state')!='passed_actual_server_compute_owner_probe_recovery_still_refused':raise ValueError('Native server owner probe failed')
    expected={'exact_server_CPU_logit_components':128,'initial_actual_partial_responses':2,'microbatches_during_concurrent_cancel':2,'cancelled_reader_late_output_refusals':1,'peer_sampler_output_preserved':1,'stale_cancel_reused_slot_refusals':1,'stale_result_reused_slot_refusals':1,'peer_final_delivered_once':1,'actual_request_owner_releases':3,'real_queue_threads_retired':1,'partial_target_successful_microbatches':1,'partial_target_native_abort':2,'legacy_retry_batch_size':4,'legacy_abort2_KV_retry_boundary_observed':1,'partial_target_mutation_draft_preserved_no_publication':1,'partial_abort_request_releases':2,'partial_abort_queue_retired':1}
    if any(frame.get(k)!=v for k,v in expected.items()) or type(frame.get('yield_worker_cancel_deferrals')) is not int or frame['yield_worker_cancel_deferrals']<1:raise ValueError('Incomplete actual server ownership evidence')
    for name in ('actual_server_decode_MTP_sampling_postdecode_publication','synthetic_model_and_seeded_slots'):
        if frame.get(name) is not True:raise ValueError('Missing native execution scope')
    for name in ('native_launch_HTTP_tokenization_qualified','GPU_server_execution_qualified','server_recovery_qualified','unsafe_retry_executed','runtime_retry_installed','real_registered_model_loaded'):
        if frame.get(name) is not False:raise ValueError('Unsupported server acceptance claim')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--label',choices=('native','native-v2','native-v3','native-v4'),default='native');args=parser.parse_args()
    work=args.manifest.parent;m=json.loads(args.manifest.read_text());digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    assert m['state']=='built_actual_CPU_server_owner_probe_not_recovery' and digest(m['exe'])==m['exe_sha256'] and all(digest(p)==h for p,h in m['protected_native_inputs'].items())
    assert not m['runtime_retry_installed'] and not m['production_feature_selected'];result=work/(args.label+'-result.json');assert not result.exists()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks');assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    admission=host_memory_sample();assert min(admission['available_ram_bytes'],admission['commit_headroom_bytes'])>=2*2**30+64*2**20
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('LLAMA_','STRATA_','GGML_','VK_'))};env.update(STRATA_SERVER_COMPUTE_OWNER_FIXTURE='1',STRATA_MTP_PROCESS_FIXTURE='1');env['PATH']=str(Path(os.environ['SystemRoot'])/'System32')
    for key in ('TEMP','TMP','TMPDIR'):env[key]=str(work/'tmp')
    owner=process=reader=None;record={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'state':'admitting','manifest':args.manifest.name,'production_feature_selected':False,'runtime_retry_installed':False,'admission':admission}
    try:
        owner=guard.DiagnosticOwnership('Local\\HeyDummyQwenManaged19082')
        with (work/(args.label+'.stderr.log')).open('x') as stderr:
            process=subprocess.Popen([m['exe']],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,text=True,env=env,cwd=work,creationflags=0x4|0x08000000)
            owner.attach(process);assert owner.contains(process);record['identity']=guard.identity(process,m['exe'],[]);guard.verify_identity(record['identity'],process,m['exe'],[])
            messages=queue.Queue();reader=threading.Thread(target=lambda:messages.put(process.stdout.readline()),daemon=True);reader.start();psutil.Process(process.pid).resume();line=messages.get(timeout=90)
            if not line:raise RuntimeError('Actual server owner probe EOF; native stderr retained')
            frame=json.loads(line);record['native']=frame;p=psutil.Process(process.pid);modules=sorted({Path(x.path).name.lower() for x in p.memory_maps(grouped=True) if x.path.lower().endswith('.dll')});record['loaded_DLL_names']=modules
            record['no_GPU_or_inference_DLLs']=not any(n in modules for n in ('ggml-vulkan.dll','vulkan-1.dll','llama.dll','ggml.dll','ggml-cpu.dll'));assert record['no_GPU_or_inference_DLLs']
            record['listeners_absent']=not any(c.status==psutil.CONN_LISTEN for c in p.net_connections(kind='tcp'));assert record['listeners_absent'];process.stdin.write('quit\n');process.stdin.flush();process.wait(timeout=15);record['exit']=process.returncode;assert process.returncode==0
            validate(frame);record['state']='passed_actual_CPU_server_ownership_probe_NOT_server_recovery'
    except BaseException as e:record.update(state='failed',error=str(e));raise
    finally:
        try:
            if owner:retire_owned_probe(owner,process);record['job_retired']=owner.active()==0;owner.close()
            if process:record['exit']=process.returncode
            if reader:reader.join(timeout=2)
            if process:
                for stream in (process.stdin,process.stdout):
                    if stream:stream.close()
        finally:
            with result.open('x') as f:json.dump(record,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in record.items() if k not in ('loaded_DLL_names','identity','admission')},indent=2))


if __name__=='__main__':main()
