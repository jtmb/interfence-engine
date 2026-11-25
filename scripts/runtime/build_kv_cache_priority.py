"""Relink one cache-owner DLL from exact existing objects; no model or install."""
import json
import os
from pathlib import Path
import subprocess
import sys

import build_host_commit_admission as build
from artifact_root import owned_root
from build_kv_memory_priority import usage,TASK_LIMIT


def main():
    root=Path(sys.argv[1]).resolve();observe=sys.argv[2:]==['--owner-observation']
    output=root/('memory-policy-v1' if observe else 'kv-priority-v1')
    variant='owner-observation-v1' if observe else 'v2' if sys.argv[2:] in (['--multibuffer'],['--multibuffer-repair']) else 'v1'
    receipt_path=output/('cache-build-'+variant+'.json')
    if not root.is_relative_to(owned_root()) or receipt_path.exists():
        raise RuntimeError('Owned current stage and no prior cache build required')
    fixture_path=output/('native-fixture-v1.json' if observe else 'native-fixture-'+('v3' if sys.argv[2:]==['--multibuffer-repair'] else variant)+'.json');fixture=json.loads(fixture_path.read_text())
    if fixture['status']!='passed_synthetic_not_model_qualified' or not all(p['job_retired'] for p in fixture['positions']):
        raise RuntimeError('Native owner/byte/default gates must pass first')
    if observe and (fixture.get('normal_policy_owner_observation_passed') is not True or
            [p['mode'] for p in fixture['positions']]!=['disabled','observed','enabled'] or
            fixture.get('actual_cache_hook_source_sha256')!=build.sha(build.REPO/'native/llama.cpp/src/llama-kv-cache.cpp')):
        raise RuntimeError('Actual default/observed/enabled source, byte and refusal gates required')
    if usage(root.parent)+8*2**20>TASK_LIMIT:raise RuntimeError('Cache relink complete peak unavailable')
    source=build.REPO/'native/llama.cpp';old=build.ORIGINAL/'source';changed='src/llama-kv-cache.cpp'
    pins={}
    for path in (source/'src').rglob('*'):
        if path.is_file():
            rel=path.relative_to(source).as_posix();pins[rel]=build.sha(path)
            if rel!=changed and pins[rel]!=build.sha(old/rel):raise RuntimeError('Unrelated core source differs: '+rel)
    current=(source/changed).read_text();original=(old/changed).read_text()
    first=current.index('    const char * priority_env = getenv("LLAMA_KV_MEMORY_PRIORITY");')
    end=current.index('    // allocate the tensors',first)
    stripped=current[:first]+current[end:]
    first=stripped.index('        if ((priority_env || observe_owners_env) && !no_alloc && !ggml_backend_buft_is_host(buft)) {' if observe else
        '        if (priority_env && !no_alloc && !ggml_backend_buft_is_host(buft)) {')
    end=stripped.index('        LLAMA_LOG_INFO("%s: %10s KV buffer',first)
    stripped=stripped[:first]+stripped[end:]
    if stripped!=original:raise RuntimeError('Cache source delta is not exactly the two reviewed default-off blocks')
    original_build=build.ORIGINAL/'build';logs=original_build/'src/llama.dir/Release/llama.tlog'
    lines=(logs/'CL.command.1.tlog').read_text(encoding='utf-16').splitlines()
    index=next(i for i,line in enumerate(lines) if line.upper().endswith('\\LLAMA-KV-CACHE.CPP'))
    args=build.windows_argv(lines[index+1])
    args=[a for a in args[:-1] if not a.lower().startswith(('/fo','/fd'))]
    obj=output/('cache-owner-observation-v1.obj' if observe else 'cache-priority'+('-v2' if variant=='v2' else '')+'.obj')
    dll=output/('llama-observed-v1.dll' if observe else 'llama-priority'+('-v2' if variant=='v2' else '')+'.dll')
    args+=['/Fo'+str(obj),'/Fd'+str(output/('cache-priority-'+variant+'.pdb')),str(source/changed)]
    links=(logs/'link.command.1.tlog').read_text(encoding='utf-16').splitlines()
    link=build.windows_argv(' '.join(links[1:]));inputs={};new=[]
    for arg in link:
        lower=arg.lower()
        if lower.startswith(('/out:','/pdb:','/implib:')):continue
        if lower.endswith('.obj'):
            path=(original_build/'src'/arg).resolve()
            if not path.is_relative_to(original_build.resolve()):raise RuntimeError('Foreign object in original link')
            inputs[str(path)]=build.sha(path)
            arg=str(obj) if path.name.lower()=='llama-kv-cache.obj' else str(path)
        elif lower.endswith('.lib') and ('\\' in arg or '/' in arg):arg=str((original_build/'src'/arg).resolve())
        new.append(arg)
    if not 1<=len(inputs)<=256:raise RuntimeError('Bounded existing object inventory missing')
    record={'status':'failed','scope':'Only two default-off cache-priority blocks; reuse exact original source-compatible compiler objects/import libraries without copying them. No model/runtime install.',
        'additional_peak_bytes':8*2**20,'source_sha256':pins,'original_objects_sha256':inputs,'attempt_suffix':'-cache-priority-'+variant,
        'native_fixture_sha256':build.sha(fixture_path),'source_delta_exact':True}
    if observe:record['scope']='Only default-off cache priority/owner observation blocks; no allocation/math/shader change. Original44 compatible core objects and import libraries reused in place; no runtime install or model.'
    try:
        env={k.upper():v for k,v in os.environ.items()}
        for key in ('TEMP','TMP','TMPDIR'):env[key]=str(root/'tmp')
        env['PYTHONDONTWRITEBYTECODE']='1'
        prepared=subprocess.run(['cmd.exe','/d','/c',str(root/'prepare-msvc-v4.cmd')],env=env,cwd=root,capture_output=True,text=True,timeout=30)
        assert prepared.returncode==0
        for line in prepared.stdout.splitlines():
            if '=' in line and not line.startswith('='):
                key,value=line.split('=',1);env[key.upper()]=value
        tool=Path(env['VCTOOLSINSTALLDIR'])/'bin/Hostx64/x64'
        build.run_owned([str(tool/'cl.exe'),*args],output,'cache-compile',env,180,record)
        build.run_owned([str(tool/'link.exe'),*new,'/out:'+str(dll),'/NOIMPLIB','/NOEXP'],
            output,'cache-link',env,180,record)
        for label,path in [('original',build.ORIGINAL/'runtime/llama.dll'),('candidate',dll)]:
            build.run_owned([str(tool/'dumpbin.exe'),'/exports',str(path)],output,'exports-'+label,env,30,record)
        def exports(label):
            import re
            return re.findall(r'^\s*\d+\s+[0-9A-F]+\s+[0-9A-F]+\s+(\S+)',
                (output/('exports-'+label+record['attempt_suffix']+'.log')).read_text(),re.MULTILINE)
        if not exports('original') or exports('candidate')!=exports('original'):raise RuntimeError('Original exported API differs')
        assert all(build.sha(source/name)==digest for name,digest in pins.items())
        assert all(build.sha(Path(path))==digest for path,digest in inputs.items())
        record.update(status='built_not_model_qualified',dll_sha256=build.sha(dll),
            exported_api_identical=True,exported_symbols=len(exports('original')))
    except BaseException as error:record['error']=type(error).__name__+': '+str(error);raise
    finally:
        build.write(receipt_path,record);print(json.dumps({k:v for k,v in record.items() if k not in ('source_sha256','original_objects_sha256','steps')},indent=2),flush=True)


if __name__=='__main__':main()
