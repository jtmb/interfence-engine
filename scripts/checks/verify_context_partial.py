"""Owned CPU native partial-processing fixture; never invokes a registered model."""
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


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--label',choices=('baseline','baseline-v2','recovery'),required=True);args=parser.parse_args()
    work=args.manifest.parent;m=json.loads(args.manifest.read_text());digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    assert digest(m['exe'])==m['exe_sha256'] and all(digest(p)==h for p,h in m['protected_native_inputs'].items())
    assert not m['runtime_retry_installed'] and not m['production_feature_selected'];result_path=work/(args.label+'-result.json');assert not result_path.exists()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks');assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    admission=host_memory_sample();assert min(admission['available_ram_bytes'],admission['commit_headroom_bytes'])>=2*2**30+64*2**20
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('LLAMA_','STRATA_'))};env['STRATA_CONTEXT_PARTIAL_FIXTURE']='1';env['PATH']=str(Path(os.environ['SystemRoot'])/'System32')
    for key in ('TEMP','TMP','TMPDIR'):env[key]=str(work/'tmp')
    owner=process=reader=None;record={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'state':'admitting','manifest':args.manifest.name,'production_feature_selected':False,'admission':admission}
    try:
        owner=guard.DiagnosticOwnership('Local\\HeyDummyQwenManaged19082')
        with (work/(args.label+'.stderr.log')).open('x') as stderr:
            process=subprocess.Popen([m['exe']],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,text=True,env=env,cwd=work,creationflags=0x4|0x08000000)
            owner.attach(process);assert owner.contains(process);record['identity']=guard.identity(process,m['exe'],[]);guard.verify_identity(record['identity'],process,m['exe'],[])
            messages=queue.Queue();reader=threading.Thread(target=lambda:messages.put(process.stdout.readline()),daemon=True);reader.start();psutil.Process(process.pid).resume()
            line=messages.get(timeout=90)
            if not line:raise RuntimeError('Native partial context fixture EOF; stderr preserved')
            frame=json.loads(line);record['native']=frame
            p=psutil.Process(process.pid);modules=sorted({Path(x.path).name.lower() for x in p.memory_maps(grouped=True) if x.path.lower().endswith('.dll')});record['loaded_DLL_names']=modules
            record['no_inference_or_GPU_DLLs']=not any(n in modules for n in ('ggml-vulkan.dll','vulkan-1.dll','llama.dll','ggml.dll','ggml-cpu.dll'));assert record['no_inference_or_GPU_DLLs']
            record['listeners_absent']=not any(c.status==psutil.CONN_LISTEN for c in p.net_connections(kind='tcp'));assert record['listeners_absent']
            process.stdin.write('quit\n');process.stdin.flush();process.wait(timeout=15);record['exit']=process.returncode;assert process.returncode==0,'Native fixture failure retained'
            assert frame['actual_target_hybrid_and_draft_KV_contexts'] and frame['actual_initial_target_and_draft_decode']
            assert frame['completed_microbatches_before_abort']==1 and frame['native_abort_return_code']==2 and frame['native_abort_callback_checks']>0
            assert frame['partial_target_mutation_and_draft_preservation'] and frame['synthetic_graph_not_learned_model'] and not frame['runtime_retry_installed'] and not frame['real_registered_model_loaded']
            if args.label=='recovery':
                assert frame['context_restoration_qualified'] and frame['wrapper_result_restoration_qualified']
                assert frame['exact_native_continuation_output_components']==2048 and frame['derived_graph_allocator_rebuild_verified']
                assert frame['draft_completed_microbatches_before_abort']==1 and frame['draft_native_abort_return_code']==2
                assert frame['group_owner_cancellation_consumed_refusals']==4 and not frame['GPU_or_trained_model_recovery_qualified']
            else:assert not frame['context_restoration_qualified'] and not frame['wrapper_result_restoration_qualified']
            record['state']='passed_owned_CPU_partial_context_fixture_not_live_model_acceptance'
    except BaseException as error:record.update(state='failed',error=str(error));raise
    finally:
        try:
            if owner:
                retire_owned_probe(owner,process);record['job_retired']=owner.active()==0;owner.close()
            if reader:reader.join(timeout=2)
            if process:
                for stream in (process.stdin,process.stdout):
                    if stream:stream.close()
        finally:
            with result_path.open('x') as f:json.dump(record,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in record.items() if k not in ('loaded_DLL_names','identity','admission')},indent=2))


if __name__=='__main__':main()
