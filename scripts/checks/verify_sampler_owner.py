"""Explicit owned CPU sampler/MTP fixture execution; no loaded model or inference."""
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
from verify_vulkan_allocation import retire_owned_probe


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--label',choices=('baseline','candidate','candidate-slot','head-fixed-sliced','candidate-sliced'),required=True)
    args=parser.parse_args();work=args.manifest.parent;m=json.loads(args.manifest.read_text());digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    assert digest(m['exe'])==m['exe_sha256'] and all(digest(p)==h for p,h in m['protected_native_inputs'].items())
    result_path=work/(args.label+'-result.json');assert not result_path.exists()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight']
    env=os.environ.copy();env.pop('LLAMA_API_KEY',None);env.pop('STRATA_NATIVE_REQUEST_PRESSURE',None);env['STRATA_NATIVE_SAMPLER_OWNER_FIXTURE']='1';env['PATH']=str(Path(os.environ['SystemRoot'])/'System32')
    if args.label in ('candidate-slot','head-fixed-sliced','candidate-sliced'):env['STRATA_NATIVE_REQUEST_PRESSURE']='1'
    for key in ('TEMP','TMP','TMPDIR'):env[key]=str(work/'tmp')
    owner=process=reader=None;record={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'state':'admitting','model_loaded':False,'production_feature_selected':False,'manifest':args.manifest.name}
    try:
        owner=guard.DiagnosticOwnership('Local\\HeyDummyQwenManaged19082')
        with (work/(args.label+'.stderr.log')).open('x') as stderr:
            process=subprocess.Popen([m['exe']],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,text=True,env=env,cwd=work,creationflags=0x4|0x08000000)
            owner.attach(process);assert owner.contains(process);identity=guard.identity(process,m['exe'],[]);record['identity']=identity;guard.verify_identity(identity,process,m['exe'],[])
            messages=queue.Queue();reader=threading.Thread(target=lambda:messages.put(process.stdout.readline()),daemon=True);reader.start();psutil.Process(process.pid).resume()
            line=messages.get(timeout=45)
            if not line:raise RuntimeError('Native sampler owner fixture EOF: '+(work/(args.label+'.stderr.log')).read_text(encoding='utf-8',errors='replace')[-4000:])
            frame=json.loads(line);record['native']=frame
            if args.label=='baseline':
                assert frame['state']=='failed_native_sampler_or_MTP_owner' and frame['sampler_clone_candidate_alias_observed'] and not frame['sampler_clone_candidates_owned']
                assert frame['MTP_actual_class_and_vocab_only_contexts'];expected_exit=1
            elif args.label=='head-fixed-sliced':
                assert frame['state']=='failed_native_sampler_or_MTP_owner' and frame['sampler_clone_candidates_owned'] and frame['sampler_shifted_slice_offset']>0 and not frame['sampler_shifted_clone_copy_preserved']
                expected_exit=1
            else:
                assert frame['state']=='passed_native_sampler_and_MTP_control_owners_not_inference' and frame['sampler_clone_candidates_owned'] and not frame['sampler_clone_candidate_alias_observed'] and frame['native_continuation_checks']==128
                assert frame['MTP_actual_class_and_vocab_only_contexts'] and frame['MTP_checkpoint_unsupported_confirmed'];expected_exit=0
                if args.label in ('candidate-slot','candidate-sliced'):assert frame['actual_server_slot_cancel_ownership']
                if args.label=='candidate-sliced':assert frame['sampler_shifted_clone_copy_preserved'] and frame['sampler_shifted_source_retirement_preserved'] and frame['invalid_candidate_views_refused']==4
            p=psutil.Process(process.pid);modules=sorted({Path(x.path).name.lower() for x in p.memory_maps(grouped=True) if x.path.lower().endswith('.dll')});record['loaded_DLL_names']=modules
            record['no_inference_or_GPU_DLLs']=not any(n in modules for n in ('ggml-vulkan.dll','vulkan-1.dll','llama.dll','ggml.dll','ggml-cpu.dll'));assert record['no_inference_or_GPU_DLLs']
            record['listeners_absent']=not any(c.status==psutil.CONN_LISTEN for c in p.net_connections(kind='tcp'));assert record['listeners_absent']
            process.stdin.write('quit\n');process.stdin.flush();process.wait(timeout=15);assert process.returncode==expected_exit
            record.update(state='observed_native_sampler_ownership_failure_preserved' if expected_exit else 'passed_native_sampler_and_MTP_control_owners_not_model_inference',exit=process.returncode)
    except BaseException as error:record.update(state='failed_harness',error=str(error));raise
    finally:
        if owner:retire_owned_probe(owner,process);record['job_retired']=owner.active()==0;owner.close()
        if reader:reader.join(timeout=2)
        if process:
            for stream in (process.stdin,process.stdout):
                if stream:stream.close()
        with result_path.open('x') as f:json.dump(record,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in record.items() if k not in ('loaded_DLL_names','identity')},indent=2))


if __name__=='__main__':main()
