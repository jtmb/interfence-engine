"""Finite private Vulkan priority build in the existing native stage; no model."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import build_host_commit_admission as build
from artifact_root import ensure_owned_root, owned_root, system_root

TASK_LIMIT=662700032
RUNTIME_EVIDENCE=4846249
NEXT_PEAK=40*2**20


def usage(root):
    files={}
    for directory,_,names in os.walk(root):
        for name in names:
            st=(Path(directory)/name).stat();files[(st.st_dev,st.st_ino)]=st.st_size
    return sum(files.values())+RUNTIME_EVIDENCE


def run(command,root,output,label,env,receipt,timeout=180):
    import psutil
    from qwen36_allocation_guard import DiagnosticOwnership
    owner=DiagnosticOwnership();process=None;row={'status':'failed','command':command}
    try:
        with (output/(label+receipt.get('suffix','')+'.log')).open('x',encoding='utf-8') as log:
            process=subprocess.Popen(command,cwd=root/'build',env=env,stdin=subprocess.DEVNULL,
                stdout=log,stderr=subprocess.STDOUT,creationflags=0x4|0x08000000)
            owner.attach(process);assert owner.contains(process)
            row.update(pid=process.pid,created=psutil.Process(process.pid).create_time())
            psutil.Process(process.pid).resume();started=time.monotonic()
            while process.poll() is None:
                used=usage(root.parent);receipt['peak_task_bytes']=max(receipt['peak_task_bytes'],used)
                if used>TASK_LIMIT-2*2**20:raise RuntimeError('Existing task output stop margin reached')
                if time.monotonic()-started>timeout:raise RuntimeError('Finite native-build step deadline')
                time.sleep(.5)
            row['exit']=process.returncode
            if process.returncode:raise RuntimeError(label+' failed; preserve its log/source/output')
            row['status']='passed'
    finally:
        if process is not None:owner.retire(process);row['job_retired']=owner.active()==0
        owner.close();receipt.setdefault('steps',{})[label]=row


def validate_generated(cpp,spv):
    arrays=[]
    with cpp.open(encoding='utf-8') as stream:
        for line in stream:
            match=re.fullmatch(r'const uint64_t (\w+)_len = (\d+);\s*',line)
            if not match:continue
            name,size=match[1],int(match[2]);header=next(stream)
            if header.strip()!='const unsigned char '+name+'_data['+str(size)+'] = {':
                raise RuntimeError('Generated shader declaration differs')
            digest=hashlib.sha256();count=0
            for body in stream:
                if body.strip()=='};':break
                data=bytes(int(token,16) for token in body.strip().split(',') if token)
                digest.update(data);count+=len(data)
            source=spv[name+'.spv']
            if count!=size or build.sha(source)!=digest.hexdigest():raise RuntimeError('Generated shader does not match retained SPIR-V')
            arrays.append({'name':name,'bytes':size,'spv':str(source),'sha256':digest.hexdigest()})
    if not arrays:raise RuntimeError('No generated shader arrays')
    return arrays


def remove_generated(path,root,expected):
    if path.resolve().parent!=(root/'build/ggml/src/ggml-vulkan').resolve() or path.name!='mul_mm.comp.cpp':
        raise RuntimeError('Exact generated cleanup containment differs')
    st=path.stat()
    if path.is_symlink() or st.st_nlink!=1 or st.st_file_attributes&0x400 or build.sha(path)!=expected:
        raise RuntimeError('Generated file ownership/content differs')
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateFileW.argtypes=[ctypes.c_wchar_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p]
    kernel.CreateFileW.restype=ctypes.c_void_p
    kernel.SetFileInformationByHandle.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_void_p,ctypes.c_uint32]
    kernel.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=kernel.CreateFileW(str(path),0x80000000|0x10000,0,None,3,0x00200000,None)
    if handle==ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
    try:
        flag=ctypes.c_byte(1)
        if not kernel.SetFileInformationByHandle(handle,4,ctypes.byref(flag),1):raise ctypes.WinError(ctypes.get_last_error())
    finally:kernel.CloseHandle(handle)
    if path.exists():raise RuntimeError('Generated input retirement incomplete')
    return {'path':str(path),'bytes':st.st_size,'sha256':expected,'exclusive_handle_verified':True,
        'regeneration':'Emit the same named unsigned-char/uint64 arrays from the ordered retained SPIR-V manifest, including ggml-vulkan-shaders.hpp. Never rerun Ninja/glslc over original shaders.',
        'last_consumer':'Successful positively retired mul_mm compiler; object and all SPIR-V/source recipes/failures preserved'}


def main():
    root=Path(sys.argv[1]).resolve();output=root/'kv-priority-v1'
    if os.name!='nt' or root.name!='native-commit-v1' or not root.is_relative_to(owned_root()):
        raise RuntimeError('Existing Windows artifacts native stage required')
    suffix='';previous=None
    if output.exists():
        if sys.argv[2:]!=['--resume']:raise RuntimeError('Preserve prior outcome; inspected resume required')
        previous=json.loads((output/'build-receipt.json').read_text())
        if (previous['status']!='failed' or previous.get('generated_input_cleanup') is not None or
                set(previous.get('steps',{}))!={'compile-0'} or previous['steps']['compile-0']['status']!='failed' or
                previous['steps']['compile-0'].get('job_retired') is not True):
            raise RuntimeError('Only the inspected retired first-compile failure can resume')
        import psutil
        step=previous['steps']['compile-0']
        if psutil.pid_exists(step['pid']) and psutil.Process(step['pid']).create_time()==step['created']:
            raise RuntimeError('Previous native compiler still exists')
        suffix='-v2'
        if (output/('build-receipt'+suffix+'.json')).exists():raise RuntimeError('Preserve previous resumed outcome')
    before=usage(root.parent)
    if before+NEXT_PEAK>TASK_LIMIT:raise RuntimeError('Declared complete first-stage peak does not fit')
    if min(shutil.disk_usage(system_root()).free,shutil.disk_usage(ensure_owned_root()).free-NEXT_PEAK)<15*2**30:
        raise RuntimeError('Original compiler disk reserves unavailable')
    source=build.REPO/'native/llama.cpp';vulkan=source/'ggml/src/ggml-vulkan'
    pins={str(p.relative_to(source)):build.sha(p) for p in vulkan.rglob('*') if p.is_file()}
    expanded=json.loads((root/'original-shaders-expanded-commands.json').read_text())
    source_rows=json.loads((root/'build/compile_commands.json').read_text())
    shader_rows=[r for r in source_rows if r['file'].endswith('.comp.cpp') and Path(r['file']).parent==root/'build/ggml/src/ggml-vulkan']
    if not 1<=len(shader_rows)<=512:raise RuntimeError('Bounded complete shader compiler inventory required')
    large=next(r for r in shader_rows if Path(r['file']).name=='mul_mm.comp.cpp')
    cpp=Path(large['file']);cpp_sha=build.sha(cpp)
    spv={p.name:p for p in (root/'build').rglob('*.spv') if p.is_file()};assert len(spv)==1575
    arrays=validate_generated(cpp,spv)
    native=[r for r in source_rows if Path(r['file']).parent==vulkan and Path(r['file']).name in
        ('ggml-vulkan.cpp','ggml-vulkan-buffers.cpp','ggml-vulkan-debug.cpp')]
    assert len(native)==3
    output.mkdir(exist_ok=previous is not None)
    receipt={'status':'failed','scope':'Private default-off pageable memory and exact-owner priority API. No model/inference/controller/profile/public change. Original shaders retained.',
        'task_bytes_before':before,'first_stage_additional_peak_bytes':NEXT_PEAK,'task_limit_bytes':TASK_LIMIT,
        'project_reserved_peak_bytes':49839709026,'peak_task_bytes':before,'source_sha256':pins,'suffix':suffix,
        'previous_failed_receipt_sha256':build.sha(output/'build-receipt.json') if previous else None,
        'shader_compilation_inputs':len(shader_rows),'ordered_large_shader_arrays':arrays,'generated_input_cleanup':None}
    try:
        env={k.upper():v for k,v in os.environ.items()}
        for key in ('TEMP','TMP','TMPDIR'):env[key]=str(root/'tmp')
        env.update(PYTHONDONTWRITEBYTECODE='1',VSCMD_SKIP_SENDTELEMETRY='1')
        prepared=subprocess.run(['cmd.exe','/d','/c',str(root/'prepare-msvc-v4.cmd')],env=env,cwd=root,
            capture_output=True,text=True,timeout=30)
        assert prepared.returncode==0
        for line in prepared.stdout.splitlines():
            if '=' in line and not line.startswith('='):
                key,value=line.split('=',1);env[key.upper()]=value
        for index,row in enumerate(native+[large]+[r for r in shader_rows if r is not large]):
            obj=root/'build'/row['output']
            if obj.exists():raise RuntimeError('Preserve unexpected existing compiler object: '+str(obj))
            run(build.windows_argv(row['command']),root,output,'compile-'+str(index),env,receipt)
            assert obj.is_file()
            if index==len(native):
                receipt['generated_input_cleanup']=remove_generated(cpp,root,cpp_sha)
                build.write(output/'generated-input-retirement.json',receipt['generated_input_cleanup'])
        command=expanded['link']['command'];assert command.endswith(' && cd ."')
        args=build.windows_argv(command.split(' && ',1)[1][:-len(' && cd ."')])
        args=args[args.index('--')+1:]
        args=[a for a in args if not a.lower().startswith(('/implib:','/pdb:'))]
        args=[('/out:'+str(output/'ggml-vulkan.dll')) if a.lower().startswith('/out:') else a for a in args]
        args+=['/NOIMPLIB','/NOEXP']
        run(args,root,output,'link',env,receipt)
        assert all(build.sha(source/p)==digest for p,digest in pins.items())
        receipt.update(status='built_pending_shader_and_native_qualification',dll_sha256=build.sha(output/'ggml-vulkan.dll'),
            task_bytes_after=usage(root.parent))
    except BaseException as error:receipt['error']=type(error).__name__+': '+str(error);raise
    finally:
        build.write(output/('build-receipt'+suffix+'.json'),receipt)
        print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_sha256','ordered_large_shader_arrays','steps')},indent=2),flush=True)


if __name__=='__main__':main()
