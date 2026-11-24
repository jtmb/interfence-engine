"""Run only the explicit CPU MTP host-control fixture through owned Job controls."""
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


def validate_frame(frame):
    assert frame['state']=='passed_MTP_host_control_checkpoint_not_context_recovery'
    assert frame['native_sampler_continuations']==128 and frame['partial_clone_cleanup_cases']==2
    assert frame['two_sequence_restored_sampler_steps']==64 and frame['foreign_or_wrong_lease_refusals']==2
    assert 0<frame['tracked_visible_payload_bytes']<=64*1024*1024
    for key in ('unsupported_sampler_clone_refused','sampler_budget_refused','unqualified_grammar_refused',
            'backend_sampler_refused','MTP_control_snapshot','MTP_control_restore','MTP_budget_refusal_preserves_owner',
            'MTP_active_backend_refused','borrowed_and_rendered_batch_deep_owned','begin_invalidates_stale_checkpoint',
            'consumed_checkpoint_replay_refused'):
        assert frame[key] is True,key
    for key in ('target_draft_context_memory_restored','actual_partial_decode_recovered','MTP_device_checkpoint_qualified',
            'runtime_retry_installed','opaque_native_allocation_bytes_attributed','real_model_loaded'):
        assert frame[key] is False,key


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--label',choices=('native-control','native-diagnostic','native-control-v2','native-control-v3'),required=True)
    args=parser.parse_args();work=args.manifest.parent;m=json.loads(args.manifest.read_text());digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    assert m['state']=='built_MTP_host_control_checkpoint_not_context_recovery'
    assert not m['post_submit_recovery_installed'] and not m['production_feature_selected']
    assert digest(m['exe'])==m['exe_sha256'] and all(digest(p)==h for p,h in m['protected_native_inputs'].items())
    result_path=work/(args.label+'-result.json');assert not result_path.exists()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('LLAMA_','STRATA_'))}
    env['STRATA_MTP_CONTROL_CHECKPOINT_FIXTURE']='1';env['PATH']=str(Path(os.environ['SystemRoot'])/'System32')
    for key in ('TEMP','TMP','TMPDIR'):env[key]=str(work/'tmp')
    owner=process=reader=None;record={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'state':'admitting','manifest':args.manifest.name,'model_loaded':False,'production_feature_selected':False}
    try:
        owner=guard.DiagnosticOwnership('Local\\HeyDummyQwenManaged19082')
        with (work/(args.label+'.stderr.log')).open('x') as stderr:
            process=subprocess.Popen([m['exe']],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,text=True,env=env,cwd=work,creationflags=0x4|0x08000000)
            owner.attach(process);assert owner.contains(process);record['identity']=guard.identity(process,m['exe'],[]);guard.verify_identity(record['identity'],process,m['exe'],[])
            messages=queue.Queue();reader=threading.Thread(target=lambda:messages.put(process.stdout.readline()),daemon=True);reader.start();psutil.Process(process.pid).resume()
            line=messages.get(timeout=45)
            if not line:raise RuntimeError('MTP host-control fixture EOF; see retained stderr log')
            frame=json.loads(line);record['native']=frame
            p=psutil.Process(process.pid);modules=sorted({Path(x.path).name.lower() for x in p.memory_maps(grouped=True) if x.path.lower().endswith('.dll')});record['loaded_DLL_names']=modules
            record['no_inference_or_GPU_DLLs']=not any(n in modules for n in ('ggml-vulkan.dll','vulkan-1.dll','llama.dll','ggml.dll','ggml-cpu.dll'));assert record['no_inference_or_GPU_DLLs']
            record['listeners_absent']=not any(c.status==psutil.CONN_LISTEN for c in p.net_connections(kind='tcp'));assert record['listeners_absent']
            process.stdin.write('quit\n');process.stdin.flush();process.wait(timeout=15);record['exit']=process.returncode
            assert process.returncode==0,f"Native fixture exited {process.returncode}; failure frame and stderr preserved"
            validate_frame(frame)
            if args.label=='native-control-v3':
                assert frame['context_and_geometry_refusals']==2 and frame['invalid_batch_extent_refusals']==2
                for key in ('new_capture_invalidates_previous','borrowed_configuration_pattern_deep_owned','active_backend_restore_refused'):assert frame[key] is True,key
            record['state']='passed_CPU_MTP_host_control_checkpoint_not_context_recovery'
    except BaseException as error:record.update(state='failed',error=str(error));raise
    finally:
        try:
            if owner:
                retire_owned_probe(owner,process);record['job_retired']=owner.active()==0
                owner.close()
            if reader:reader.join(timeout=2)
            if process:
                for stream in (process.stdin,process.stdout):
                    if stream:stream.close()
        finally:
            with result_path.open('x') as f:json.dump(record,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in record.items() if k not in ('loaded_DLL_names','identity')},indent=2))


if __name__=='__main__':main()
