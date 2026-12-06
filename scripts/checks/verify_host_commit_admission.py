"""Finite native allocation/refusal fixtures; no model, server or installation."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import psutil

HERE=Path(__file__).resolve()
sys.path.insert(0,str(HERE.parents[1]/'runtime'))
sys.path.insert(0,str(HERE.parents[1]/'benchmarks'))
import build_host_commit_admission as build
import interactive_guard_settings as settings
import native_allocation_runtime as native
import qwen36_allocation_guard as guard
from agentic9b_screen import ControllerAPI


def write(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--run',action='store_true')
    parser.add_argument('--reuse-probe-receipt',type=Path,help='Reuse the compatible previously compiled/pinned fixture')
    args=parser.parse_args()
    declaration={'positions':['preserve','refuse'],'maximum_child_seconds_each':120,'maximum_tensor_payload_bytes':262144,
        'extra_commit_admission_cushion_bytes':2*2**30,'negative_case':'Child-only1TiB requested floor/50ms wait; no host memory hog or saved-settings change',
        'additional_peak_bytes':8*2**20,'model_loaded':False}
    if not args.run:print(json.dumps(declaration,indent=2));return
    output=args.manifest.parent;result_path=output/'native-probe-v1.json'
    if result_path.exists():raise RuntimeError('Previous fixture outcome preserved')
    descriptor={'adapter':native.ADAPTER,'manifest':str(args.manifest),'manifest_sha256':native.sha(args.manifest)}
    native.verified_bundle(descriptor,str(build.ORIGINAL/'runtime/llama-server.exe'))
    receipt=json.loads(args.manifest.read_text());runtime=Path(receipt['runtime_directory']);api=ControllerAPI()
    result={'status':'failed','declaration':declaration,'positions':[],'attempt_suffix':'-probe-v1'}
    try:
        api.idle_unloaded()
        (output/'tmp').mkdir(exist_ok=True)
        environment={k.upper():v for k,v in os.environ.items()}
        for key in ('TEMP','TMP','TMPDIR'):environment[key]=str(output/'tmp')
        environment['VSCMD_SKIP_SENDTELEMETRY']='1'
        if args.reuse_probe_receipt:
            prior=args.reuse_probe_receipt
            if not prior.resolve().is_relative_to(native.OWNED_ROOT.resolve()):raise RuntimeError('Prior fixture receipt outside the owned native-allocation root')
            prior_result=json.loads(prior.read_text());probe=prior.parent/'host-commit-native-probe.exe'
            if (prior_result.get('status')!='passed_synthetic_not_model_accepted' or
                    native.sha(probe)!=prior_result['probe_sha256'] or
                    native.sha(HERE.with_name('host_commit_native_probe.cpp'))!=prior_result['probe_source_sha256']):
                raise RuntimeError('Compatible native fixture reuse pins differ')
            result['reused_probe_receipt_sha256']=native.sha(prior)
        else:
            prepared=subprocess.run(['cmd.exe','/d','/c',str(output/'prepare-msvc-v4.cmd')],cwd=output,
                capture_output=True,text=True,env=environment,timeout=30)
            if prepared.returncode:raise RuntimeError('Existing MSVC environment could not initialize')
            for line in prepared.stdout.splitlines():
                if '=' in line and not line.startswith('='):
                    key,value=line.split('=',1);environment[key.upper()]=value
            compiler=Path(environment['VCTOOLSINSTALLDIR'])/'bin/Hostx64/x64/cl.exe';probe=output/'host-commit-native-probe.exe'
            original_lib=build.ORIGINAL/'build/ggml/src/Release'
            command=[str(compiler),'/nologo','/std:c++17','/EHsc','/O2','/MD','/DGGML_SHARED',
                '/I'+str(build.REPO/'native/llama.cpp/ggml/include'),str(HERE.with_name('host_commit_native_probe.cpp')),
                '/Fo'+str(output/'native-probe.obj'),'/Fe'+str(probe),'/link','/LIBPATH:'+str(original_lib),'ggml-base.lib','ggml.lib']
            build.run_owned(command,output,'probe-compile',environment,120,result)
        result['probe_sha256']=native.sha(probe);result['probe_source_sha256']=native.sha(HERE.with_name('host_commit_native_probe.cpp'))
        for mode in declaration['positions']:
            api.idle_unloaded();native.verified_bundle(descriptor,str(build.ORIGINAL/'runtime/llama-server.exe'))
            owner=telemetry=process=None;row={'mode':mode,'status':'failed'}
            try:
                owner=guard.DiagnosticOwnership();telemetry=guard.NativeTelemetry();first=telemetry.sample()
                policy=guard.Policy(first,time.monotonic(),interactive_policy=settings.defaults())
                reason=policy.check(first,time.monotonic(),admission=True)
                if reason:raise RuntimeError('Fixture admission refused: '+reason)
                if min(first['available_ram'],first['commit_limit']-first['committed'])<2*2**30+8*2**20:
                    raise RuntimeError('Synthetic payload lacks its unchanged2GiB admission cushion')
                env=dict(environment);env['PATH']=str(runtime)+';'+env['PATH']
                env[native.ENV]='1;200000000;200000000;30000' if mode=='preserve' else '1;1099511627776;0;50'
                for key in list(env):
                    if key.endswith(('API_KEY','APIKEY')):env.pop(key,None)
                row['native_allocation_environment']=env[native.ENV]
                with (output/('probe-'+mode+'.stdout.jsonl')).open('xb') as stdout,(output/('probe-'+mode+'.stderr.log')).open('xb') as stderr:
                    command=[str(probe),str(runtime),mode]
                    process=subprocess.Popen(command,cwd=runtime,env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,
                        creationflags=0x4|0x08000000)
                    owner.attach(process)
                    if not owner.contains(process):raise RuntimeError('Native fixture is outside its retained Job')
                    identity=guard.identity(process,command[0],command[1:]);row['ownership']=identity
                    guard.verify_identity(identity,process,command[0],command[1:]);psutil.Process(process.pid).resume()
                    started=time.monotonic();samples=[]
                    while process.poll() is None:
                        sample=telemetry.sample();samples.append(sample)
                        reason=policy.check(sample,time.monotonic())
                        if reason:raise RuntimeError('Fixture stopped by unchanged guard: '+reason)
                        if time.monotonic()-started>120:raise TimeoutError('Native fixture deadline')
                    row['exit']=process.returncode;row['wall_seconds']=time.monotonic()-started
                    if process.returncode:raise RuntimeError('Native fixture failed; logs retained')
                lines=(output/('probe-'+mode+'.stdout.jsonl')).read_text().splitlines()
                rows=[json.loads(line) for line in lines if line.startswith('{')]
                if not rows or not rows[-1].get('passed'):raise RuntimeError('Native completion receipt missing')
                if mode=='preserve' and rows[-1].get('preserved_bytes')!=262144:raise RuntimeError('Full native byte check missing')
                if mode=='refuse':
                    stderr=(output/('probe-'+mode+'.stderr.log')).read_text(errors='replace')
                    if ('host_commit_admission: waiting' not in stderr or
                            'Host commit allocation admission wait expired before native allocation' not in stderr):
                        raise RuntimeError('Expected pre-allocation refusal provenance missing')
                row.update(status='passed',native_result=rows[-1],samples=samples)
            finally:
                if process and owner:owner.retire(process)
                if owner:row['job_retired']=owner.active()==0;owner.close()
                if telemetry:telemetry.close()
                result['positions'].append(row)
        result.update(status='passed_synthetic_not_model_accepted',after=api.idle_unloaded())
    except BaseException as error:
        result['error']=type(error).__name__+': '+str(error);raise
    finally:
        api.key=None;write(result_path,result)
        print(json.dumps({k:v for k,v in result.items() if k in ('status','error','probe_sha256')},indent=2),flush=True)


if __name__=='__main__':main()
