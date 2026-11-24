"""Repair the observed linked/plugin mismatch without changing GPU kernels or guards."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import agentic9b_models as assets
import agentic9b_runtime as runtime
import build_ornith_draft_vocab as build
from backend_updates import sha,installed
from prepare_ornith_draft_vocab import FILES

WORK=assets.WORK/'draft-vocab-linked-build-v1'
VERSION='b12177-vsub-linked'
DESTINATION=assets.ROOT/'backend-updates/llamacpp'/VERSION
TOOLS=build.VS/'VC/Tools/MSVC/14.44.35207/bin/Hostx64/x64'
EXPORTS={'ggml_backend_is_vk','ggml_backend_vk_buffer_type','ggml_backend_vk_get_device_count',
    'ggml_backend_vk_get_device_description','ggml_backend_vk_get_device_memory',
    'ggml_backend_vk_host_buffer_type','ggml_backend_vk_init','ggml_backend_vk_reg'}


def exported_symbols(text):
    return set(re.findall(r'^\s+\d+\s+[0-9A-F]+\s+[0-9A-F]+\s+(\w+)\s*$',text,re.MULTILINE))


def link_hook(dll,implib):
    """Use upstream's linked registration branch; do not patch the registry/loader."""
    for path in (dll,implib):
        if any(c in str(path) for c in ('"',';','\n')):raise ValueError('Unsafe CMake import path')
    return '''if(CMAKE_CURRENT_SOURCE_DIR STREQUAL CMAKE_SOURCE_DIR)
  function(ornith_link_pinned_vulkan)
    add_library(ornith-pinned-vulkan SHARED IMPORTED GLOBAL)
    set_target_properties(ornith-pinned-vulkan PROPERTIES
      IMPORTED_LOCATION "DLL_PATH"
      IMPORTED_IMPLIB "IMPLIB_PATH")
    target_compile_definitions(ggml PRIVATE GGML_USE_VULKAN GGML_BACKEND_SHARED)
    target_link_libraries(ggml PRIVATE ornith-pinned-vulkan)
  endfunction()
  cmake_language(DEFER CALL ornith_link_pinned_vulkan)
endif()
'''.replace('DLL_PATH',Path(dll).as_posix()).replace('IMPLIB_PATH',Path(implib).as_posix())


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',action='store_true');args=parser.parse_args()
    declaration={'owner':'Owner120TPS continuation; repair demonstrated native backend linkage defect',
        'generated_paths':[str(WORK),str(DESTINATION)],'reused_build':str(build.WORK/'build'),
        'peak_generated_estimate_bytes':256*2**20,'regeneration':'build_ornith_linked_vulkan.py --run; pinned source and backend, commands/hook retained',
        'protected_inputs':'All installed runtimes including rejected b12177-vsub, original failures, model weights, public profiles, credentials and user workloads',
        'change':'Only link existing Vulkan DLL via ggml_backend_vk_reg; original dynamic plugin expected missing ggml_backend_init',
        'no_source_or_kernel_edits':True,'inference_sent':False,'models_loaded':False,'qualified_speed_upgrade':False}
    if not args.run:print(json.dumps(declaration,indent=2));return
    if os.name!='nt' or WORK.exists() or DESTINATION.exists():raise RuntimeError('Native stage unavailable/already exists; preserve')
    if any(k.startswith(('GGML_','LLAMA_ARG_')) for k in os.environ):raise RuntimeError('Inherited native override preserved')
    if shutil.disk_usage('C:\\').free<15*2**30 or shutil.disk_usage(assets.ROOT).free<15*2**30+declaration['peak_generated_estimate_bytes']:
        raise RuntimeError('Declared storage floors unavailable')
    original=installed('llamacpp',runtime.VSUB_ENGINE);reference=installed('llamacpp',runtime.MSVC_ENGINE)
    if (original['exe_sha256']!=runtime.VSUB_EXE_SHA256 or
            hashlib.sha256(json.dumps(original['files'],sort_keys=True,separators=(',',':')).encode()).hexdigest()!=runtime.VSUB_BUNDLE_SHA256):
        raise RuntimeError('Rejected runtime no longer matches its retained receipt')
    prior=json.loads((build.WORK/'build-receipt.native-checks.json').read_bytes())
    source=build.WORK/'source'/('llama.cpp-'+build.COMMIT)
    tree=json.loads((build.WORK/'source-tree.json').read_bytes());expected={p['path']:p['sha'] for p in tree['tree'] if p['type']=='blob'}
    for path in source.rglob('*'):
        if not path.is_file():continue
        name=path.relative_to(source).as_posix()
        valid=(sha(path)==prior['patched_source_sha256'][name] if name in prior['patched_source_sha256'] else
            expected.get(name)==build.git_blob(path.read_bytes()))
        if not valid:raise RuntimeError('Verified build input changed: '+name)
    WORK.mkdir()
    report={'declaration':declaration,'state':'building','source_commit':build.COMMIT,'patch_head':build.PR_HEAD}
    try:
        (WORK/'declaration.json').write_text(json.dumps(declaration,indent=2)+'\n')
        environment=dict(os.environ);environment['MSBUILDDISABLENODEREUSE']='1'
        def command(label,argv,*,env=environment,cwd=WORK,timeout=180):
            result=subprocess.run([str(v) for v in argv],cwd=cwd,env=env,capture_output=True,text=True,errors='replace',timeout=timeout)
            (WORK/(label+'.log')).write_text(result.stdout+'\n'+result.stderr)
            report.setdefault('commands',[]).append({'label':label,'argv':[str(v) for v in argv],'exit_code':result.returncode})
            print(json.dumps({'stage':label,'exit_code':result.returncode}),flush=True)
            if result.returncode:raise RuntimeError(label+' failed; preserved log: '+(result.stdout+result.stderr)[-3500:])
            return result.stdout
        dll=Path(reference['payload'])/'ggml-vulkan.dll'
        if sha(dll)!=original['files']['ggml-vulkan.dll']:raise RuntimeError('Pinned backend differs')
        exports=exported_symbols(command('vulkan-exports',[TOOLS/'dumpbin.exe','/EXPORTS',dll]))
        if exports!=EXPORTS or 'ggml_backend_init' in exports:raise RuntimeError('Not the diagnosed linked-only backend')
        text=command('rejected-devices',[original['exe'],'--list-devices'])
        if '(none)' not in text:raise RuntimeError('Rejected device discovery changed; inspect rather than rebuild blindly')
        definition=WORK/'ggml-vulkan.def';definition.write_text('LIBRARY ggml-vulkan.dll\nEXPORTS\n'+''.join('  '+s+'\n' for s in sorted(exports)))
        implib=WORK/'ggml-vulkan.lib'
        command('import-library',[TOOLS/'lib.exe','/NOLOGO','/MACHINE:X64','/DEF:'+str(definition),'/OUT:'+str(implib)])
        hook=WORK/'link-pinned-vulkan.cmake';hook.write_text(link_hook(dll,implib))
        command('configure-link',[build.CMAKE,'-S',source,'-B',build.WORK/'build','-DCMAKE_PROJECT_INCLUDE='+str(hook)])
        command('build-link',[build.CMAKE,'--build',build.WORK/'build','--config','Release','--target','llama-server','test-draft-vocab','-j','2'],timeout=600)
        binary=build.WORK/'build/bin/Release'
        # This explicitly disables linked GPU registration only for synthetic CPU fixtures.
        command('test-draft-vocab-cpu',[binary/'test-draft-vocab.exe'],env={**environment,'GGML_DISABLE_VULKAN':'1'})
        DESTINATION.mkdir();payload=DESTINATION/'payload';payload.mkdir()
        for name in FILES:
            shutil.copy2(binary/name,payload/name)
            if sha(binary/name)!=sha(payload/name):raise RuntimeError('New native package differs')
        text=command('linked-devices',[payload/'llama-server.exe','--list-devices'])
        if not re.search(r'Vulkan0:\s+AMD Radeon RX 7900 XT\s+\(',text):raise RuntimeError('Linked runtime still fails strict GPU identity')
        help_text=command('linked-help',[payload/'llama-server.exe','--help'])
        if '--spec-draft-vocab' not in help_text:raise RuntimeError('Draft-vocabulary feature absent')
        files={name:sha(payload/name) for name in FILES};exe=payload/'llama-server.exe'
        info={'engine':'llamacpp','version':VERSION,'exe':str(exe),'exe_sha256':sha(exe),'files':files,'payload':str(payload),'installed':True,
            'source_commit':build.COMMIT,'patch_head':build.PR_HEAD,'native_cpu_fixture_passed':True,'global_engine_activation':False,
            'vulkan_registration':'linked ggml_backend_vk_reg','link_hook_sha256':sha(hook),'device_identity_confirmed':True}
        (DESTINATION/'installed.json').write_text(json.dumps(info,indent=2)+'\n')
        report.update(state='packaged_device_checked',native_files=files,exe=str(exe),exe_sha256=sha(exe),
            bundle_sha256=hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            original_package_unchanged=installed('llamacpp',runtime.VSUB_ENGINE)==original,
            device_discovery_confirmed=True,synthetic_cpu_test_passed=True,
            inference_sent=False,qualified_speed_upgrade=False)
    except BaseException as error:
        report.update(state='failed',error=type(error).__name__+': '+str(error));raise
    finally:
        (WORK/'build-receipt.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({k:report.get(k) for k in ('state','exe_sha256','bundle_sha256','device_discovery_confirmed','error','qualified_speed_upgrade')}),flush=True)


if __name__=='__main__':main()
