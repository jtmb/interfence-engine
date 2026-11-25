"""Build only a side-by-side Vulkan allocation gate; never installs or loads it."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from artifact_root import ensure_owned_root, owned_root, system_root

REPO=Path(__file__).resolve().parents[2]
ROOT=Path(r'D:\Codex\strata')
ORIGINAL=ROOT/'model-console/expert-stream-pageable-build'
PORTABLE=ROOT/'model-setup/2026-11-10-native-workspace-v1/portable'
VS=Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools')
CMAKE=VS/'Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe'
NINJA=VS/'Common7/IDE/CommonExtensions/Microsoft/CMake/Ninja/ninja.exe'
ADDITIONAL_PEAK=560*2**20


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)


def bytes_under(root):
    return sum((Path(d)/name).stat().st_size for d,_,files in os.walk(root) for name in files)


def windows_argv(command):
    import ctypes
    shell=ctypes.WinDLL('shell32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    shell.CommandLineToArgvW.argtypes=[ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_int)]
    shell.CommandLineToArgvW.restype=ctypes.POINTER(ctypes.c_wchar_p)
    kernel.LocalFree.argtypes=[ctypes.c_void_p]
    count=ctypes.c_int();values=shell.CommandLineToArgvW(command,ctypes.byref(count))
    if not values:raise ctypes.WinError(ctypes.get_last_error())
    try:return [values[i] for i in range(count.value)]
    finally:kernel.LocalFree(values)


def stage_runtime(output,original,receipt):
    compiled=output/'build/bin/ggml-vulkan.dll'
    if not compiled.is_file():raise RuntimeError('Ninja Vulkan output is missing')
    runtime=output/'runtime';runtime.mkdir(exist_ok=True)
    expected={row['name'] for row in original['files']}
    if any(p.name not in expected for p in runtime.iterdir()):raise RuntimeError('Unexpected runtime staging member')
    for member in original['files']:
        name=member['name'];path=ORIGINAL/'runtime'/name
        if sha(path)!=member['sha256']:raise RuntimeError('Original runtime changed during build')
        source=compiled if name=='ggml-vulkan.dll' else path;target=runtime/name
        if target.exists():
            if sha(target)!=sha(source):raise RuntimeError('Existing staged member differs: '+name)
        else:
            with source.open('rb') as src,target.open('xb') as dst:shutil.copyfileobj(src,dst,1024*1024)
    receipt.update(state='built_not_model_qualified',runtime_directory=str(runtime),
        original_receipt_sha256=sha(ORIGINAL/'build-receipt.json'),
        files=[{'name':p.name,'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(runtime.iterdir())],
        retained_output_bytes=bytes_under(output))
    if receipt['retained_output_bytes']>ADDITIONAL_PEAK:raise RuntimeError('Final retained output exceeded declaration')


def run_owned(command,output,label,environment,timeout,receipt,*,cwd=None,maximum_output_bytes=None):
    import psutil
    from qwen36_allocation_guard import DiagnosticOwnership
    limit=ADDITIONAL_PEAK-32*2**20 if maximum_output_bytes is None else maximum_output_bytes
    if type(limit) is not int or not 0<limit<=ADDITIONAL_PEAK:
        raise ValueError('Explicit owned output limit is outside the existing build cap')
    owner=DiagnosticOwnership();process=None;record={'command':command,'status':'failed','maximum_output_bytes':limit}
    def check_output():
        current=bytes_under(output);receipt['peak_observed_output_bytes']=max(receipt.get('peak_observed_output_bytes',0),current)
        if current>limit:raise RuntimeError('Build reached its declared output stop margin')
    try:
        check_output()
        with (output/(label+receipt['attempt_suffix']+'.log')).open('x',encoding='utf-8') as log:
            process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                cwd=cwd or output,env=environment,creationflags=0x4|0x08000000)
            owner.attach(process)
            if not owner.contains(process):raise RuntimeError('Build child is outside its private Job')
            record['pid']=process.pid;record['created']=psutil.Process(process.pid).create_time()
            psutil.Process(process.pid).resume();started=time.monotonic()
            while process.poll() is None:
                check_output()
                if time.monotonic()-started>timeout:raise RuntimeError('Declared build deadline reached')
                time.sleep(.5)
            record['exit']=process.returncode
            check_output()
            if process.returncode:raise RuntimeError(label+' failed; inspect its retained log')
            record['status']='passed'
    finally:
        if process is not None:
            owner.retire(process);record['job_retired']=owner.active()==0
        owner.close();receipt.setdefault('steps',{})[label]=record


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True);parser.add_argument('--build',action='store_true')
    parser.add_argument('--resume',action='store_true',help='Reuse a preserved stage after an inspected tool failure')
    parser.add_argument('--repair-generator',action='store_true',help='Replace only this retired generated MSBuild tree with Ninja')
    parser.add_argument('--finish',action='store_true',help='Finish staging after a verified successful build and copy-path failure')
    args=parser.parse_args()
    output=Path(args.output)
    declaration={'additional_peak_bytes':ADDITIONAL_PEAK,'coordinator_reserved_peak_bytes':49177008994,
        'previous_task_allowance_bytes':72*2**20,'combined_reserved_peak_bytes':49177008994+72*2**20+ADDITIONAL_PEAK,
        'ceiling_bytes':100000000000,'generated_root':str(output),'no_source_or_dependency_copy':True,
        'target':'ggml-vulkan only, original kernels and original other runtime members',
        'reason_for_targeted_build':'Existing Vulkan objects contain different experimental operators; reusing them would mix unrelated math changes.',
        'regeneration':str(Path(__file__).resolve()),'installed_runtime_unchanged':True,'model_loaded':False}
    if not args.build:print(json.dumps(declaration,indent=2));return
    if os.name!='nt':raise RuntimeError('Windows compiler executor required')
    allowed=owned_root()
    if not output.is_absolute() or not output.resolve().is_relative_to(allowed):raise RuntimeError('Output outside the artifacts root')
    attempt_suffix=''
    if output.exists():
        receipts=sorted(output.glob('build-receipt*.json'),key=lambda p:p.stat().st_mtime_ns)
        previous=json.loads(receipts[-1].read_text())
        if (not args.resume or previous.get('state')!='failed' or len(receipts)>=10 or
                any(row.get('pid') and not row.get('job_retired') for row in previous.get('steps',{}).values())):
            raise RuntimeError('Previous outcome/owned processes require inspection before continuation')
        attempt_suffix='-v'+str(len(receipts)+1)
    if shutil.disk_usage(system_root()).free<15*2**30 or shutil.disk_usage(ensure_owned_root()).free<15*2**30+ADDITIONAL_PEAK:
        raise RuntimeError('Compiler disk reserves unavailable')
    source=REPO/'native/llama.cpp';vulkan=source/'ggml/src/ggml-vulkan';old=ORIGINAL/'source/ggml/src/ggml-vulkan'
    unchanged={}
    for path in vulkan.rglob('*'):
        if not path.is_file():continue
        name=path.relative_to(vulkan).as_posix()
        if name in ('ggml-vulkan-buffers.cpp','host-commit-admission.hpp'):continue
        if not (old/name).is_file() or sha(path)!=sha(old/name):raise RuntimeError('Unrelated Vulkan source differs: '+name)
        unchanged[name]=sha(path)
    for member in ('Bin/glslc.exe','Lib/vulkan-1.lib','Include/vulkan/vulkan.hpp'):
        if not (PORTABLE/member).is_file():raise RuntimeError('Existing portable Vulkan dependency missing: '+member)
    original=json.loads((ORIGINAL/'build-receipt.json').read_text())
    if any(sha(ORIGINAL/'runtime'/row['name'])!=row['sha256'] for row in original['files']):raise RuntimeError('Original runtime pin changed')
    output.mkdir(parents=True,exist_ok=args.resume)
    receipt={**declaration,'state':'failed','attempt_suffix':attempt_suffix,'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'unchanged_vulkan_source_sha256':unchanged,'source_sha256':{str(p.relative_to(REPO)):sha(p) for p in
            (vulkan/'ggml-vulkan-buffers.cpp',vulkan/'host-commit-admission.hpp',REPO/'scripts/checks/host_commit_admission_test.cpp')},
        'dependency_sha256':{member:sha(PORTABLE/member) for member in ('Bin/glslc.exe','Lib/vulkan-1.lib','Include/vulkan/vulkan.hpp')}}
    try:
        if args.finish:
            if (not args.resume or not previous.get('native_policy_cpu_tests') or
                    previous.get('source_sha256')!=receipt['source_sha256'] or
                    previous.get('steps',{}).get('vulkan-build',{}).get('status')!='passed' or
                    not previous['steps']['vulkan-build'].get('job_retired')):
                raise RuntimeError('Only a verified completed build may finish without recompilation')
            receipt.update(native_policy_cpu_tests=True,reused_completed_build_receipt=str(receipts[-1]),
                reused_completed_build_receipt_sha256=sha(receipts[-1]))
            stage_runtime(output,original,receipt)
            return
        environment={key.upper():value for key,value in os.environ.items()};temp=output/'tmp';temp.mkdir(exist_ok=args.resume)
        for key in ('TEMP','TMP','TMPDIR'):environment[key]=str(temp)
        environment.update(VULKAN_SDK=str(PORTABLE),MSBUILDDISABLENODEREUSE='1',PYTHONDONTWRITEBYTECODE='1')
        if args.repair_generator:
            import psutil
            build=output/'build'
            if (not args.resume or build.resolve().parent!=output.resolve() or build.is_symlink() or
                    not (build/'CMakeCache.txt').is_file()):raise RuntimeError('Generated build containment check failed')
            if any(row.get('pid') and psutil.pid_exists(row['pid']) and
                    psutil.Process(row['pid']).create_time()==row['created'] for row in previous.get('steps',{}).values()):
                raise RuntimeError('A prior owned compiler process is still present')
            cache=(build/'CMakeCache.txt').read_bytes()
            if b'CMAKE_GENERATOR:INTERNAL=Visual Studio 17 2022' not in cache:
                raise RuntimeError('Only the observed incompatible MSBuild output is eligible for this repair')
            removed=bytes_under(build)
            with (output/('failed-msbuild-cache'+attempt_suffix+'.txt')).open('xb') as stream:stream.write(cache)
            shutil.rmtree(build)
            write(output/('generator-repair'+attempt_suffix+'.json'),{'removed_path':str(build),'removed_bytes':removed,
                'regeneration':'Same pinned source and dependencies, Ninja generator in the same output path',
                'prior_jobs_verified_retired':True,'failure_logs_receipts_and_cache_preserved':True})
        vcvars=VS/'VC/Auxiliary/Build/vcvars64.bat'
        prepare_script=output/('prepare-msvc'+attempt_suffix+'.cmd')
        with prepare_script.open('x',newline='') as stream:
            stream.write('@echo off\r\ncall "'+str(vcvars)+'" >nul\r\nif errorlevel 1 exit /b 1\r\nset\r\n')
        prepared=subprocess.run(['cmd.exe','/d','/c',str(prepare_script)],cwd=output,
            capture_output=True,text=True,env=environment,timeout=30)
        if prepared.returncode:
            receipt['environment_initialization_error']={'exit':prepared.returncode,'stderr':prepared.stderr[:2000]}
            raise RuntimeError('Existing MSVC environment could not initialize')
        for line in prepared.stdout.splitlines():
            if '=' in line and not line.startswith('='):
                key,value=line.split('=',1);environment[key.upper()]=value
        test=output/'host-commit-admission-test.exe'
        compiler=Path(environment['VCTOOLSINSTALLDIR'])/'bin/Hostx64/x64/cl.exe'
        if not compiler.is_file():raise RuntimeError('Initialized MSVC compiler path does not exist')
        command=[str(compiler),'/nologo','/std:c++17','/EHsc','/O2','/DNDEBUG','/I'+str(vulkan),
            str(REPO/'scripts/checks/host_commit_admission_test.cpp'),'/Fo'+str(output/'policy-test.obj'),'/Fe'+str(test)]
        run_owned(command,output,'policy-compile',environment,120,receipt)
        run_owned([str(test)],output,'policy-test',environment,30,receipt)
        receipt['native_policy_cpu_tests']=True
        configure=[str(CMAKE),'-S',str(source),'-B',str(output/'build'),'-G','Ninja',
            '-DCMAKE_MAKE_PROGRAM='+str(NINJA),'-DCMAKE_BUILD_TYPE=Release',
            '-DBUILD_SHARED_LIBS=ON','-DGGML_BACKEND_DL=ON','-DGGML_NATIVE=OFF','-DGGML_VULKAN=ON',
            '-DGGML_CPU=OFF','-DGGML_RPC=OFF','-DGGML_OPENMP=OFF','-DLLAMA_CURL=OFF',
            '-DLLAMA_BUILD_TESTS=OFF','-DLLAMA_BUILD_EXAMPLES=OFF','-DLLAMA_BUILD_SERVER=OFF','-DLLAMA_BUILD_TOOLS=OFF',
            '-DSPIRV-Headers_DIR='+str(PORTABLE/'Lib/cmake/SPIRV-Headers')]
        run_owned(configure,output,'configure',environment,180,receipt)
        run_owned([str(CMAKE),'--build',str(output/'build'),'--config','Release','--target','ggml-vulkan','-j','2'],
            output,'vulkan-build',environment,1800,receipt)
        stage_runtime(output,original,receipt)
    except BaseException as error:
        receipt.update(state='failed',error=type(error).__name__+': '+str(error));raise
    finally:
        write(output/('build-receipt'+attempt_suffix+'.json'),receipt)
        print(json.dumps({k:v for k,v in receipt.items() if k in ('state','error','native_policy_cpu_tests',
            'retained_output_bytes','peak_observed_output_bytes','combined_reserved_peak_bytes')},indent=2),flush=True)


if __name__=='__main__':main()
