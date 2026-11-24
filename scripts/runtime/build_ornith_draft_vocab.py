"""Build a private draft-head candidate from pinned source; never register/load it."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile

import agentic9b_models as assets
import agentic9b_runtime as runtime
from backend_updates import open_url,sha

COMMIT='6c01da6278ab6c69ed67d9124806b50d2b299ba7'
PR_BASE='52c9bad94678485e82362331cb62b4f71fd3f0e6'
PR_HEAD='632d8e3106d867de7775a59322c19312b4ff476d'
WORK=assets.WORK/'draft-vocab-build-v1'
VS=Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools')
CMAKE=VS/'Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe'
GIT=Path(r'C:\Program Files\Git\cmd\git.exe')
NATIVE_UI_FILES={'tools/ui/CMakeLists.txt','tools/ui/ui.h.in','tools/ui/ui.cpp.in'}
PATCH_PATHS={
    'common/arg.cpp','common/common.h','common/speculative.cpp','docs/speculative.md','include/llama.h',
    'scripts/build-draft-vocab.py','src/llama-context.cpp','src/llama-context.h','src/llama-graph.cpp','src/llama-graph.h',
    'tests/CMakeLists.txt','tests/test-draft-vocab.cpp','tools/cli/README.md','tools/server/README.md',
    'tools/server/tests/unit/test_speculative.py','tools/server/tests/utils.py',
}


def git_blob(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()


def patch_text(comparison):
    files=comparison.get('files',[])
    if (comparison.get('status')!='ahead' or comparison.get('total_commits')!=1 or
            {f['filename'] for f in files}!=PATCH_PATHS or len(files)!=len(PATCH_PATHS)):
        raise RuntimeError('Pinned draft-vocab patch surface differs')
    result=[]
    for item in files:
        name=item['filename'];patch=item.get('patch')
        if item['status'] not in ('added','modified') or not patch or '..' in PurePosixPath(name).parts:
            raise RuntimeError('Unreviewed or truncated patch')
        result.append(f'diff --git a/{name} b/{name}\n')
        if item['status']=='added':result.append('new file mode 100644\n')
        result.append(('--- /dev/null\n' if item['status']=='added' else f'--- a/{name}\n')+f'+++ b/{name}\n'+patch+'\n')
    return ''.join(result).encode()


def extract_verified(archive,parent,tree):
    """Verify every archive blob against the immutable upstream Git tree before writing."""
    if tree.get('truncated'):raise RuntimeError('Source tree inventory truncated')
    expected={item['path']:item['sha'] for item in tree['tree'] if item['type']=='blob'}
    if any(item.get('mode')=='120000' for item in tree['tree']):raise RuntimeError('Source symlink requires separate review')
    prefix='llama.cpp-'+COMMIT;seen=set()
    with tarfile.open(fileobj=io.BytesIO(archive),mode='r:gz') as tar:
        members=tar.getmembers()
        for item in members:
            parts=PurePosixPath(item.name).parts
            if (not parts or parts[0]!=prefix or '..' in parts or not (item.isdir() or item.isfile()) or
                    not (parent/item.name).resolve().is_relative_to(parent.resolve())):
                raise RuntimeError('Source archive escapes its declared root or contains links')
            if item.isdir():continue
            relative='/'.join(parts[1:])
            data=tar.extractfile(item).read()
            if relative in seen or expected.get(relative)!=git_blob(data):raise RuntimeError('Source blob differs: '+relative)
            seen.add(relative)
        if seen!=set(expected):raise RuntimeError('Source archive omitted pinned Git blobs')
        for item in members:
            relative='/'.join(PurePosixPath(item.name).parts[1:])
            # The disabled web-UI subtree exceeds Windows MAX_PATH at this root.
            # Its blobs were verified above; none are compiled into this candidate.
            if relative.startswith('tools/ui/') and relative not in NATIVE_UI_FILES:continue
            target=parent/item.name
            if item.isfile() and target.exists():
                if git_blob(target.read_bytes())!=expected[relative]:
                    raise RuntimeError('Existing source differs; preserved: '+relative)
                continue
            tar.extract(item,parent,filter='data')
    return parent/prefix


def fetch(url,limit):
    with open_url(url) as response:data=response.read(limit+1)
    if len(data)>limit:raise RuntimeError('Declared source-download size bound exceeded')
    return data


def resume_ui_templates(only_supported=False):
    """Repair only the inspected no-UI header dependency; reuse compiled objects."""
    previous='build-receipt.ui-resume.json' if only_supported else 'build-receipt.resume1.json'
    suffix='native-checks' if only_supported else 'ui-resume'
    prior=json.loads((WORK/previous).read_text())
    log=(WORK/('build.ui-resume.log' if only_supported else 'build.log')).read_text(errors='replace')
    result_path=WORK/('build-receipt.'+suffix+'.json')
    inspected_failure=('error MSB1009: Project file does not exist.' in log and 'test-sampling.vcxproj' in log if only_supported else
        'tools/ui/ui.h.in' in log and 'file SHA256 failed to read file' in log)
    if (prior.get('state')!='failed' or not prior.get('commands') or prior['commands'][-1].get('label')!='build' or
            prior['commands'][-1].get('exit_code')!=1 or not inspected_failure or result_path.exists()):
        raise RuntimeError('Not the inspected UI/Windows-test-target build failure; preserved')
    source=WORK/'source'/('llama.cpp-'+COMMIT);binary=WORK/'build/bin/Release'
    if any((binary/name).exists() for name in ('ggml-vulkan.dll','ggml-cuda.dll','ggml-hip.dll')):
        raise RuntimeError('Unexpected GPU backend before CPU-only checks; preserved')
    tree=json.loads((WORK/'source-tree.json').read_bytes());expected={p['path']:p['sha'] for p in tree['tree'] if p['type']=='blob'}
    for path in source.rglob('*'):
        if not path.is_file():continue
        relative=path.relative_to(source).as_posix()
        valid=(sha(path)==prior['patched_source_sha256'][relative] if relative in prior['patched_source_sha256'] else
            expected.get(relative)==git_blob(path.read_bytes()))
        if not valid:raise RuntimeError('Private source changed; preserve rather than overwrite: '+relative)
    archive=WORK/'source.tar.gz'
    if sha(archive)!=prior['source_archive_sha256']:raise RuntimeError('Verified source archive changed')
    environment=dict(os.environ)
    for key in ('TEMP','TMP','TMPDIR'):environment[key]=str(WORK/'tmp')
    environment.update(PYTHONDONTWRITEBYTECODE='1',MSBUILDDISABLENODEREUSE='1')
    if any(k in environment for k in ('GGML_BACKEND_PATH','GGML_BACKEND_DIR')):raise RuntimeError('Inherited backend path preserved')
    receipt={'declaration':prior['declaration'],'state':'repairing_ui_templates',
        'prior_receipt':previous,'prior_failure_preserved':True,'repair':[],
        'source_archive_sha256':prior['source_archive_sha256'],'patch_sha256':prior['patch_sha256'],
        'patched_source_sha256':prior['patched_source_sha256'],'model_loaded':False,'installed_runtime_changed':False}
    try:
        with tarfile.open(archive,'r:gz') as tar:
            for name in ('tools/ui/ui.h.in','tools/ui/ui.cpp.in'):
                data=tar.extractfile('llama.cpp-'+COMMIT+'/'+name).read()
                if git_blob(data)!=expected[name]:raise RuntimeError('Pinned UI template differs')
                target=source/name
                if target.exists():
                    if target.read_bytes()!=data:raise RuntimeError('Existing UI template differs; preserved')
                else:
                    target.parent.mkdir(parents=True,exist_ok=True)
                    with target.open('xb') as output:output.write(data)
                receipt['repair'].append({'path':name,'sha256':hashlib.sha256(data).hexdigest()})
        def command(label,argv,*,cwd=WORK/'tmp',timeout=1800):
            result=subprocess.run([str(v) for v in argv],cwd=cwd,env=environment,capture_output=True,text=True,errors='replace',timeout=timeout)
            with (WORK/(label+'.'+suffix+'.log')).open('x') as output:output.write(result.stdout+'\n'+result.stderr)
            receipt.setdefault('commands',[]).append({'label':label,'argv':[str(v) for v in argv],'exit_code':result.returncode})
            print(json.dumps({'stage':label,'exit_code':result.returncode}),flush=True)
            if result.returncode:raise RuntimeError(label+' failed: '+(result.stdout+'\n'+result.stderr)[-6000:])
            return result.stdout
        command('build',[CMAKE,'--build',WORK/'build','--config','Release','--target','llama-server','llama-tokenize','test-draft-vocab','-j','2'])
        for name in ('test-draft-vocab',):command(name,[binary/(name+'.exe')])
        receipt['unavailable_upstream_windows_shared_targets']=['test-sampling','test-reasoning-budget']
        runtime.verify_engine({'engine_version':runtime.MSVC_ENGINE,'screen_selection':'ornith','artifact_kind':runtime.KIND,
            'exe':runtime.MSVC_EXE,'exe_sha256':runtime.MSVC_EXE_SHA256})
        original=Path(runtime.MSVC_EXE).with_name('ggml-vulkan.dll');copied=binary/original.name
        if copied.exists():raise RuntimeError('Unexpected Vulkan DLL before CPU checks; preserved')
        shutil.copy2(original,copied)
        if sha(original)!=sha(copied):raise RuntimeError('Pinned Vulkan copy differs')
        text=command('help',[binary/'llama-server.exe','--help'],cwd=binary)
        if '--spec-draft-vocab' not in text:raise RuntimeError('Draft-vocabulary CLI not present')
        receipt.update(state='built_cpu_checked',vulkan_backend_sha256=sha(copied),fixture_cpu_tests=True,synthetic_cpu_fixture_models=True,
            native_files={p.name:{'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(binary.iterdir()) if p.is_file()},
            abi_and_gpu_acceptance='Pending guarded native model request; build/CPU tests are not120TPS acceptance')
    except BaseException as error:
        receipt.update(state='failed',error=type(error).__name__+': '+str(error));raise
    finally:
        with result_path.open('x') as output:json.dump(receipt,output,indent=2)
        print(json.dumps({'state':receipt['state'],'output':str(WORK),'model_loaded':False,'installed_runtime_changed':False}),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',action='store_true')
    parser.add_argument('--resume-source-stage',action='store_true');parser.add_argument('--resume-ui-templates',action='store_true')
    parser.add_argument('--finish-supported-targets',action='store_true');args=parser.parse_args()
    recoveries=sum((args.resume_source_stage,args.resume_ui_templates,args.finish_supported_targets))
    if recoveries and not args.run:parser.error('Explicit --run is required for staged-source recovery')
    if recoveries>1:parser.error('Choose one inspected build-stage recovery')
    declaration={'owner':'Research-directed GPU draft-head optimization toward120TPS',
        'source_commit':COMMIT,'patch_base':PR_BASE,'patch_head':PR_HEAD,'patch_reference':'https://github.com/ggml-org/llama.cpp/pull/31031',
        'generated_root':str(WORK),'peak_generated_estimate_bytes':3*2**30,
        'regeneration':'build_ornith_draft_vocab.py --run; hashes and complete commands retained',
        'protected_inputs':'All installed runtimes, models, public profiles, credentials, sessions, prior failures and protected scratch',
        'mechanism':'Only a draft-context copied Q8 LM-head row subset; target full head and weights unchanged',
        'native_backend':'Independent copy of exact b12177 MSVC Vulkan DLL; build all other components from the same upstream commit, with the reviewed draft-only patch',
        'tradeoffs':'Unmerged upstream patch; extra memory, reduced proposal coverage and new native correctness/ABI gates; no assumed losslessness or speed gain',
        'model_loaded':False,'installed_runtime_changed':False,'qualified_speed_upgrade':False}
    if not args.run:print(json.dumps(declaration,indent=2));return
    if os.name!='nt' or not CMAKE.is_file() or not GIT.is_file():raise RuntimeError('Existing native build tools unavailable; no install attempted')
    if shutil.disk_usage('C:\\').free<15*2**30 or shutil.disk_usage(assets.ROOT).free<18*2**30:
        raise RuntimeError('15GiB storage floor plus declared D: stage unavailable')
    if args.resume_ui_templates:resume_ui_templates();return
    if args.finish_supported_targets:resume_ui_templates(only_supported=True);return
    runtime.verify_engine({'engine_version':runtime.MSVC_ENGINE,'screen_selection':'ornith','artifact_kind':runtime.KIND,
        'exe':runtime.MSVC_EXE,'exe_sha256':runtime.MSVC_EXE_SHA256})
    prior=None
    if args.resume_source_stage:
        prior=json.loads((WORK/'build-receipt.json').read_text())
        if (prior.get('state')!='failed' or not prior.get('error','').startswith('FileNotFoundError:') or
                'ChatAttachmentsListItemMcpPrompt.svelte' not in prior['error'] or prior.get('commands') or
                prior.get('declaration',{}).get('source_commit')!=COMMIT or (WORK/'build-receipt.resume1.json').exists()):
            raise RuntimeError('Not the inspected pre-build MAX_PATH failure; preserved')
    else:WORK.mkdir(exist_ok=False)
    receipt={'declaration':declaration,'state':'staging'}
    if prior:receipt.update(prior_failure=prior['error'],recovery='Verify cached source again; skip disabled UI writes, retain original failure receipt and partial UI')
    try:
        (WORK/('resume-declaration.json' if prior else 'declaration.json')).write_text(json.dumps(declaration,indent=2)+'\n')
        tmp=WORK/'tmp';tmp.mkdir(exist_ok=bool(prior))
        environment=dict(os.environ)
        for key in ('TEMP','TMP','TMPDIR'):environment[key]=str(tmp)
        environment.update(PYTHONDONTWRITEBYTECODE='1',MSBUILDDISABLENODEREUSE='1')
        if any(k in environment for k in ('GGML_BACKEND_PATH','GGML_BACKEND_DIR')):
            raise RuntimeError('Inherited out-of-tree backend selection; no implicit CPU-test fallback')
        tree_raw=fetch(f'https://api.github.com/repos/ggml-org/llama.cpp/git/trees/{COMMIT}?recursive=1',8*2**20)
        tree=json.loads(tree_raw)
        if prior:
            if json.loads((WORK/'source-tree.json').read_bytes())!=tree:raise RuntimeError('Cached source inventory differs; preserved')
            archive=(WORK/'source.tar.gz').read_bytes()
        else:
            (WORK/'source-tree.json').write_bytes(tree_raw)
            archive=fetch(f'https://codeload.github.com/ggml-org/llama.cpp/tar.gz/{COMMIT}',128*2**20)
            (WORK/'source.tar.gz').write_bytes(archive)
        parent=WORK/'source';parent.mkdir(exist_ok=bool(prior));source=extract_verified(archive,parent,tree)
        receipt.update(source_archive_sha256=hashlib.sha256(archive).hexdigest(),verified_source_blobs=sum(item['type']=='blob' for item in tree['tree']))
        comparison=json.loads(fetch(f'https://api.github.com/repos/praneshgo/llama.cpp/compare/{PR_BASE}...{PR_HEAD}',4*2**20))
        patch=WORK/'draft-vocab.diff';patch.write_bytes(patch_text(comparison))
        receipt['patch_sha256']=sha(patch)
        def command(label,argv,*,cwd=WORK,timeout=1200):
            result=subprocess.run([str(v) for v in argv],cwd=cwd,env=environment,capture_output=True,text=True,errors='replace',timeout=timeout)
            (WORK/(label+'.log')).write_text(result.stdout+'\n'+result.stderr)
            receipt.setdefault('commands',[]).append({'label':label,'argv':[str(v) for v in argv],'cwd':str(cwd),'exit_code':result.returncode})
            print(json.dumps({'stage':label,'exit_code':result.returncode}),flush=True)
            if result.returncode:raise RuntimeError(label+' failed: '+(result.stdout+'\n'+result.stderr)[-6000:])
            return result.stdout
        command('patch-check',[GIT,'apply','--check',patch],cwd=source)
        command('patch-apply',[GIT,'apply',patch],cwd=source)
        receipt['patched_source_sha256']={name:sha(source/name) for name in sorted(PATCH_PATHS)}
        build=WORK/'build'
        configure=[CMAKE,'-S',source,'-B',build,'-G','Visual Studio 17 2022','-A','x64',
            '-DBUILD_SHARED_LIBS=ON','-DGGML_BACKEND_DL=ON','-DGGML_NATIVE=OFF','-DGGML_AVX2=ON',
            '-DGGML_VULKAN=OFF','-DGGML_CUDA=OFF','-DGGML_HIP=OFF','-DGGML_RPC=OFF',
            '-DLLAMA_BUILD_TESTS=ON','-DLLAMA_BUILD_EXAMPLES=OFF','-DLLAMA_BUILD_SERVER=ON','-DLLAMA_BUILD_TOOLS=ON',
            '-DLLAMA_BUILD_APP=OFF','-DLLAMA_BUILD_UI=OFF','-DLLAMA_USE_PREBUILT_UI=OFF','-DLLAMA_OPENSSL=OFF','-DLLAMA_CONNECT=OFF']
        command('configure',configure)
        command('build',[CMAKE,'--build',build,'--config','Release','--target','llama-server','llama-tokenize','test-draft-vocab','-j','2'],timeout=1800)
        binary=build/'bin/Release'
        # CPU tests run before a Vulkan module exists beside this new executable.
        for name in ('test-draft-vocab',):
            command(name,[binary/(name+'.exe')],cwd=tmp)
        receipt['unavailable_upstream_windows_shared_targets']=['test-sampling','test-reasoning-budget']
        original=Path(runtime.MSVC_EXE).with_name('ggml-vulkan.dll')
        copied=binary/original.name
        if copied.exists():raise RuntimeError('Unexpected pre-existing Vulkan DLL in new build')
        shutil.copy2(original,copied)
        if sha(original)!=sha(copied):raise RuntimeError('Copied pinned Vulkan backend differs')
        help_text=command('help',[binary/'llama-server.exe','--help'],cwd=binary)
        if '--spec-draft-vocab' not in help_text:raise RuntimeError('New draft-vocab CLI is not available')
        receipt.update(state='built_cpu_checked',vulkan_backend_sha256=sha(copied),
            native_files={p.name:{'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(binary.iterdir()) if p.is_file()},
            abi_and_gpu_acceptance='Pending guarded native model request; copied backend is not end-to-end acceptance',
            fixture_cpu_tests=True,model_loaded=False,installed_runtime_changed=False)
    except BaseException as error:
        receipt.update(state='failed',error=type(error).__name__+': '+str(error));raise
    finally:
        # Still-active candidate build inputs/objects are retained until qualification;
        # preserve failures and never touch prior protected paths.
        (WORK/('build-receipt.resume1.json' if prior else 'build-receipt.json')).write_text(json.dumps(receipt,indent=2)+'\n')
        print(json.dumps({'state':receipt['state'],'output':str(WORK),'model_loaded':False,'installed_runtime_changed':False}),flush=True)


if __name__=='__main__':main()
