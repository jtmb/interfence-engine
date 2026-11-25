"""Four finite allocator/data fixtures on an existing runtime, never a model load."""
import argparse
import datetime
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import psutil

SCRIPTS=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(SCRIPTS/'runtime'),str(SCRIPTS/'benchmarks')]
from artifact_root import owned_root
import build_host_commit_admission as build
import interactive_guard_settings as settings
import qwen36_allocation_guard as guard
from agentic9b_screen import ControllerAPI


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-stage',type=Path,required=True);parser.add_argument('--run',action='store_true')
    args=parser.parse_args();root=args.native_stage.resolve();output=root/'buffer-packing-v1'
    caps=[65536,131072,1073741824,2147483648]
    declaration={'scope':'Native packing/complete tensor data and actual max-buffer readback only. Last two cases query1GiB/2GiB limits but allocate only1MiB, never a model. No speed or physical residency claim.',
        'caps_bytes':caps,'maximum_tensor_bytes_each':1048576,'complete_tensor_checks_each':9,
        'maximum_child_seconds':120,'maximum_loads':0,'maximum_additional_unique_bytes':8*2**20}
    if not args.run:print(json.dumps(declaration,indent=2));return
    if os.name!='nt' or root.name!='native-commit-v1' or not root.is_relative_to(owned_root()):
        raise RuntimeError('Existing Windows artifacts native stage required')
    if output.exists():raise RuntimeError('Preserve previous fixture; no unchanged replay')
    priority=root/'kv-priority-v1'
    spec=importlib.util.spec_from_file_location('saved_packing_budget',priority/'matched-priority-v1.py')
    budgeting=importlib.util.module_from_spec(spec);spec.loader.exec_module(budgeting)
    speed=json.loads((priority/'priority-speed-outcome-v1.json').read_text())
    if speed['status']!='rejected_first_pair_below_declared_gain' or speed['dispatched']!=['b1','a1']:
        raise RuntimeError('Earlier priority comparison must have stopped, not run concurrently')
    paths=[Path(row['output'])/'result.json' for row in speed['completed']]
    accounting=budgeting.account(paths)
    if accounting['combined_known_bytes']+declaration['maximum_additional_unique_bytes']>budgeting.LIMIT:
        raise RuntimeError('Complete fixture peak exceeds existing task reservation')
    manifest_path=priority/'model-v2/runtime-manifest.json';manifest=json.loads(manifest_path.read_text())
    runtime=Path(manifest['runtime_directory'])
    if any(build.sha(runtime/row['name'])!=row['sha256'] for row in manifest['files']):raise RuntimeError('Existing native bundle changed')
    api=ControllerAPI();api.idle_unloaded()
    output.mkdir();record={'status':'failed','declaration':declaration,'accounting_before':accounting,
        'runtime_manifest_sha256':build.sha(manifest_path),'positions':[],'attempt_suffix':'-v1'}
    try:
        cache=output/'fixture-cache';cache.mkdir();temporary=output/'tmp';temporary.mkdir()
        env={key.upper():value for key,value in os.environ.items()}
        for key in ('TEMP','TMP','TMPDIR'):env[key]=str(temporary)
        env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',LOCALAPPDATA=str(cache),APPDATA=str(cache))
        prepared=subprocess.run(['cmd.exe','/d','/c',str(root/'prepare-msvc-v4.cmd')],cwd=root,env=env,capture_output=True,text=True,timeout=30)
        if prepared.returncode:raise RuntimeError('Existing compiler preparation failed')
        for line in prepared.stdout.splitlines():
            if '=' in line and not line.startswith('='):
                key,value=line.split('=',1);env[key.upper()]=value
        source=SCRIPTS/'checks/vulkan_buffer_packing_probe.cpp';probe=output/'buffer-packing-probe.exe'
        compiler=Path(env['VCTOOLSINSTALLDIR'])/'bin/Hostx64/x64/cl.exe'
        libraries=build.ORIGINAL/'build/ggml/src/Release'
        build.run_owned([str(compiler),'/nologo','/std:c++17','/EHsc','/O2','/MD','/DGGML_SHARED',
            '/I'+str(build.REPO/'native/llama.cpp/ggml/include'),str(source),'/Fo'+str(output/'probe.obj'),'/Fe'+str(probe),
            '/link','/LIBPATH:'+str(libraries),'ggml-base.lib','ggml.lib'],output,'compile',env,120,record)
        record.update(probe_source_sha256=build.sha(source),probe_sha256=build.sha(probe))
        for cap in caps:
            api.idle_unloaded();owner=telemetry=process=None;row={'cap_bytes':cap,'status':'failed'}
            try:
                owner=guard.DiagnosticOwnership();telemetry=guard.NativeTelemetry();sample=telemetry.sample()
                policy=guard.Policy(sample,time.monotonic(),interactive_policy=settings.defaults())
                reason=policy.check(sample,time.monotonic(),admission=True)
                if reason:raise RuntimeError('Unchanged native admission: '+reason)
                if min(sample['available_ram'],sample['commit_limit']-sample['committed'])<2*2**30+8*2**20:
                    raise RuntimeError('Original synthetic2GiB headroom cushion unavailable')
                environment=dict(env);environment['PATH']=str(runtime)+';'+environment['PATH']
                for key in list(environment):
                    if key.endswith(('API_KEY','APIKEY')) or key.startswith(('GGML_VK_','LLAMA_KV_MEMORY_PRIORITY')):
                        environment.pop(key,None)
                environment.update(GGML_VK_SUBALLOCATION_BLOCK_SIZE=str(cap),GGML_VK_ENABLE_MEMORY_PRIORITY='1',GGML_VK_ENABLE_PAGEABLE_MEMORY='1',
                    STRATA_VK_HOST_COMMIT_ADMISSION='1;200000000;200000000;30000')
                with (output/(str(cap)+'.stdout.jsonl')).open('xb') as stdout,(output/(str(cap)+'.stderr.log')).open('xb') as stderr:
                    command=[str(probe),str(runtime),str(cap)]
                    process=subprocess.Popen(command,cwd=runtime,env=environment,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,
                        creationflags=0x4|0x08000000)
                    owner.attach(process)
                    if not owner.contains(process):raise RuntimeError('Native fixture Job ownership missing')
                    identity=guard.identity(process,command[0],command[1:]);row['ownership']=identity
                    guard.verify_identity(identity,process,command[0],command[1:]);psutil.Process(process.pid).resume()
                    started=time.monotonic();samples=[]
                    while process.poll() is None:
                        sample=telemetry.sample();samples.append(sample);reason=policy.check(sample,time.monotonic())
                        if reason:raise RuntimeError('Unchanged native guard: '+reason)
                        if time.monotonic()-started>120:raise TimeoutError('Finite allocator fixture deadline')
                        if build.bytes_under(output)>declaration['maximum_additional_unique_bytes']-2**20:
                            raise RuntimeError('Fixture output stop margin reached')
                    row.update(exit=process.returncode,wall_seconds=time.monotonic()-started)
                    if process.returncode:raise RuntimeError('Native packing fixture failed; preserve stderr and do not replay')
                values=[json.loads(line) for line in (output/(str(cap)+'.stdout.jsonl')).read_text().splitlines() if line.startswith('{')]
                result=values[-1]
                if (result['passed'] is not True or result['effective_max_buffer_bytes']!=cap or
                        result['tensors']!=64 or result['total_buffer_bytes']!=1048576 or result['complete_byte_checks']!=9):
                    raise RuntimeError('Native packing/data/readback contract differs')
                expected=16 if cap==65536 else 8 if cap==131072 else 1
                if result['backing_owners']!=expected:raise RuntimeError('Native allocator did not produce the declared exact topology')
                row.update(status='passed',native=result,samples=samples)
            finally:
                if process is not None and owner:owner.retire(process)
                if owner:row['job_retired']=owner.active()==0;owner.close()
                if telemetry:telemetry.close()
                record['positions'].append(row)
        api.idle_unloaded()
        if any(build.sha(runtime/row['name'])!=row['sha256'] for row in manifest['files']):raise RuntimeError('Native bundle drift')
        record.update(status='passed_native_packing_not_model_or_speed_qualified',finished_at=datetime.datetime.now().astimezone().isoformat())
    except BaseException as error:record['error']=type(error).__name__+': '+str(error);raise
    finally:
        api.key=None;record['retained_fixture_bytes']=build.bytes_under(output)
        build.write(output/'fixture-receipt-v1.json',record)
        print(json.dumps({key:value for key,value in record.items() if key in ('status','error','retained_fixture_bytes','probe_sha256')},indent=2),flush=True)


if __name__=='__main__':main()
