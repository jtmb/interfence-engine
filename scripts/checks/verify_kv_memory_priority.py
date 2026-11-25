"""Finite private Vulkan priority fixture with unchanged resource guards; no model."""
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
    root=Path(sys.argv[1]).resolve();output=root/'kv-priority-v1'
    if not output.is_relative_to(owned_root()):raise RuntimeError('Owned artifacts stage required')
    suffix='v3' if sys.argv[2:]==['--multibuffer-repair'] else 'v2' if sys.argv[2:]==['--multibuffer'] else 'v1'
    if suffix not in ('v2','v3'):raise RuntimeError('Current fixture requires the explicit multibuffer correction; preserve originalv1')
    receipt_path=output/('native-fixture-'+suffix+'.json')
    if receipt_path.exists():raise RuntimeError('Preserve previous fixture; no unchanged replay')
    built=json.loads((output/'build-receipt-v2.json').read_text())
    audited=json.loads((output/'shader-audit-v1.json').read_text())
    if (built['status']!='built_pending_shader_and_native_qualification' or
            not audited['complete_array_order_and_bytes_identical'] or
            audited['candidate_dll_sha256']!=build.sha(output/'ggml-vulkan.dll')):
        raise RuntimeError('Complete build and original-shader gates required')
    from build_kv_memory_priority import usage,TASK_LIMIT
    if usage(root.parent)+8*2**20>TASK_LIMIT:raise RuntimeError('Fixture complete peak does not fit existing allowance')
    runtime=output/'runtime'
    if not runtime.is_dir():raise RuntimeError('Reuse existing exact native fixture links')
    record={'status':'failed','scope':'Two finite new synthetic transfer/priority fixtures, disabled then enabled. No learned model/server/request or production change; no residency/speed claim.',
        'maximum_tensor_payload_bytes':2*2**20+8192,'maximum_child_seconds':120,'additional_peak_bytes':8*2**20,
        'positions':[],'attempt_suffix':'-priority-fixture-'+suffix,'build_receipt_sha256':build.sha(output/'build-receipt-v2.json'),
        'shader_audit_sha256':build.sha(output/'shader-audit-v1.json')}
    api=ControllerAPI()
    try:
        api.idle_unloaded()
        cache=output/'fixture-cache';assert cache.is_dir()
        original=root/'sampler-backup-v1/runtime'
        for source in original.iterdir():
            if not source.is_file():continue
            selected=output/'ggml-vulkan.dll' if source.name=='ggml-vulkan.dll' else source
            if not (runtime/source.name).exists():os.link(selected,runtime/source.name)
            assert os.path.samefile(selected,runtime/source.name)
        record['runtime_files']=[{'name':p.name,'bytes':p.stat().st_size,'sha256':build.sha(p)} for p in sorted(runtime.iterdir())]
        env={key.upper():value for key,value in os.environ.items()}
        for key in ('TEMP','TMP','TMPDIR'):env[key]=str(root/'tmp')
        env.update(PYTHONDONTWRITEBYTECODE='1',VSCMD_SKIP_SENDTELEMETRY='1')
        prepared=subprocess.run(['cmd.exe','/d','/c',str(root/'prepare-msvc-v4.cmd')],env=env,cwd=root,capture_output=True,text=True,timeout=30)
        assert prepared.returncode==0
        for line in prepared.stdout.splitlines():
            if '=' in line and not line.startswith('='):
                key,value=line.split('=',1);env[key.upper()]=value
        core_source=build.REPO/'native/llama.cpp/src/llama-kv-cache.cpp';text=core_source.read_text()
        start=text.index('        if (priority_env && !no_alloc && !ggml_backend_buft_is_host(buft)) {')
        stop=text.index('        LLAMA_LOG_INFO("%s: %10s KV buffer',start)
        include=output/'kv-priority-hook.inc'
        if include.exists():
            assert suffix=='v3' and include.read_text()==text[start:stop]
            failed=json.loads((output/'native-fixture-v2.json').read_text())
            assert failed['status']=='failed' and failed['steps']['fixture-compile']['job_retired']
        else:
            with include.open('x') as f:f.write(text[start:stop])
        record['actual_cache_hook_source_sha256']=build.sha(core_source);record['actual_cache_hook_include_sha256']=build.sha(include)
        source=SCRIPTS/'checks/kv_priority_native_probe.cpp';probe=output/('kv-priority-probe-'+suffix+'.exe')
        lib=build.ORIGINAL/'build/ggml/src/Release';compiler=Path(env['VCTOOLSINSTALLDIR'])/'bin/Hostx64/x64/cl.exe'
        command=[str(compiler),'/nologo','/std:c++17','/EHsc','/O2','/MD','/DGGML_SHARED',
            '/I'+str(build.REPO/'native/llama.cpp/ggml/include'),'/I'+str(build.REPO/'native/llama.cpp/ggml/src'),
            '/I'+str(output),str(source),'/Fo'+str(output/('probe-'+suffix+'.obj')),
            '/Fe'+str(probe),'/link','/LIBPATH:'+str(lib),'ggml-base.lib','ggml.lib']
        build.run_owned(command,output,'fixture-compile',env,120,record)
        record.update(probe_source_sha256=build.sha(source),probe_sha256=build.sha(probe))
        for mode in ('disabled','enabled'):
            api.idle_unloaded();owner=telemetry=process=None;row={'mode':mode,'status':'failed'}
            try:
                owner=guard.DiagnosticOwnership();telemetry=guard.NativeTelemetry();first=telemetry.sample()
                policy=guard.Policy(first,time.monotonic(),interactive_policy=settings.defaults())
                reason=policy.check(first,time.monotonic(),admission=True)
                if reason:raise RuntimeError('Native fixture admission: '+reason)
                if min(first['available_ram'],first['commit_limit']-first['committed'])<2*2**30+8*2**20:
                    raise RuntimeError('Original synthetic2GiB resource cushion is not available')
                environment=dict(env);environment['PATH']=str(runtime)+';'+environment['PATH']
                environment['LOCALAPPDATA']=str(cache);environment['APPDATA']=str(cache)
                for key in list(environment):
                    if key.endswith(('API_KEY','APIKEY')) or key.startswith(('GGML_VK_','LLAMA_KV_MEMORY_PRIORITY')):
                        environment.pop(key,None)
                environment['STRATA_VK_HOST_COMMIT_ADMISSION']='1;200000000;200000000;30000'
                if mode=='enabled':environment.update(GGML_VK_ENABLE_MEMORY_PRIORITY='1',GGML_VK_ENABLE_PAGEABLE_MEMORY='1')
                with (output/('fixture-'+mode+'-'+suffix+'.stdout.jsonl')).open('xb') as stdout,(output/('fixture-'+mode+'-'+suffix+'.stderr.log')).open('xb') as stderr:
                    command=[str(probe),str(runtime),mode]
                    process=subprocess.Popen(command,cwd=runtime,env=environment,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,
                        creationflags=0x4|0x08000000)
                    owner.attach(process);assert owner.contains(process)
                    identity=guard.identity(process,command[0],command[1:]);row['ownership']=identity
                    guard.verify_identity(identity,process,command[0],command[1:]);psutil.Process(process.pid).resume()
                    started=time.monotonic();samples=[]
                    while process.poll() is None:
                        sample=telemetry.sample();samples.append(sample)
                        reason=policy.check(sample,time.monotonic())
                        if reason:raise RuntimeError('Native fixture unchanged guard: '+reason)
                        if time.monotonic()-started>120:raise TimeoutError('Native fixture deadline')
                    row.update(exit=process.returncode,wall_seconds=time.monotonic()-started)
                    if process.returncode:raise RuntimeError('Native priority fixture failed; inspect saved stderr')
                rows=[json.loads(line) for line in (output/('fixture-'+mode+'-'+suffix+'.stdout.jsonl')).read_text().splitlines() if line.startswith('{')]
                assert rows[-1]['passed'] and rows[-1]['verified_bytes']==2097152 and rows[-1]['checks']==8
                assert rows[-1]['priority_calls_accepted']==(16 if mode=='enabled' else 0)
                if mode=='enabled':
                    assert '2 backing owners' in (output/('fixture-'+mode+'-'+suffix+'.stderr.log')).read_text()
                row.update(status='passed',native_result=rows[-1],samples=samples)
            finally:
                if process and owner:owner.retire(process)
                if owner:row['job_retired']=owner.active()==0;owner.close()
                if telemetry:telemetry.close()
                record['positions'].append(row)
        assert all(build.sha(runtime/p['name'])==p['sha256'] for p in record['runtime_files'])
        record.update(status='passed_synthetic_not_model_qualified',after=api.idle_unloaded())
    except BaseException as error:record['error']=type(error).__name__+': '+str(error);raise
    finally:
        api.key=None;build.write(receipt_path,record)
        print(json.dumps({k:v for k,v in record.items() if k in ('status','error','probe_sha256')},indent=2),flush=True)


if __name__=='__main__':main()
