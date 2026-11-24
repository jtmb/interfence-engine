"""Extend only the owned experimental Vulkan build; never install or load models."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, WORK as PREVIOUS, replace_once

WORK=ROOT/'model-setup/2026-11-11-sparse-kv-native-v1'


def patch_native(text):
    text=replace_once(text,'#include "native_workspace_vulkan.hpp"',
        '#include "native_workspace_vulkan.hpp"\n#include "native_sparse_kv.hpp"')
    marker='static void * strata_workspace_get_proc(ggml_backend_reg_t, const char * name) {'
    additions='\n'.join('    if (name && std::strcmp(name, "'+name+'") == 0) return reinterpret_cast<void *>('+name+');'
        for name in ('strata_sparse_kv_create_v1','strata_sparse_kv_cover_v1','strata_sparse_kv_stats_v1','strata_sparse_kv_graph_v1'))
    return replace_once(text,marker,marker+'\n'+additions)


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    declaration=json.loads((WORK/'declaration.json').read_text())
    previous=json.loads((PREVIOUS/'build-host-settle-v8-receipt.json').read_text())
    pins=json.loads((PREVIOUS/'build-host-settle-v8-source-pin-reconciliation.json').read_text())
    assert pins['original_manifest_sha256']==digest(PREVIOUS/'build-host-settle-v8-receipt.json')
    assert all(digest(STAGE/'runtime'/p['name'])==p['sha256'] for p in previous['files'])
    assert all(digest(STAGE/'source'/p)==h for p,h in pins['canonical_current_source_sha256'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30
    assert shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    from agentic9b_screen import ControllerAPI
    s=ControllerAPI().request('GET','/v1/status')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and s['activity']['in_flight']==0
    native=STAGE/'source/ggml/src/ggml-vulkan/ggml-vulkan.cpp'
    with (WORK/'before-native.cpp').open('xb') as f:f.write(native.read_bytes())
    for name in ('ggml-vulkan.dll',):shutil.copy2(STAGE/'runtime'/name,WORK/('before-'+name))
    shutil.copy2(STAGE/'source/CMakeLists.txt',WORK/'before-CMakeLists.txt')
    receipt={'state':'preparing','model_loaded':False,'production_runtime_changed':False}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['VULKAN_SDK']=str(PREVIOUS/'portable');os.environ['MSBUILDDISABLENODEREUSE']='1'
        native.write_text(patch_native(native.read_text()))
        for name in ('native_sparse_kv.hpp','sparse_kv_ranges.hpp'):shutil.copy2(REPO/'scripts/runtime/patches'/name,native.parent/name)
        for source,target in (('native_sparse_kv_probe.cpp','native-sparse-kv-probe.cpp'),('sparse_kv_ranges_test.cpp','sparse-kv-ranges-test.cpp')):
            shutil.copy2(REPO/'scripts/checks'/source,STAGE/'source'/target)
        with (STAGE/'source/CMakeLists.txt').open('a') as f:f.write('''
add_executable(native-sparse-kv-probe native-sparse-kv-probe.cpp)
target_link_libraries(native-sparse-kv-probe PRIVATE ggml-base ggml)
target_compile_features(native-sparse-kv-probe PRIVATE cxx_std_17)
add_executable(sparse-kv-ranges-test sparse-kv-ranges-test.cpp)
target_include_directories(sparse-kv-ranges-test PRIVATE ggml/src/ggml-vulkan)
target_compile_features(sparse-kv-ranges-test PRIVATE cxx_std_17)
''')
        with (WORK/'build.log').open('x') as log:
            r=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),'--config','Release','--target',
                'ggml-vulkan','native-sparse-kv-probe','sparse-kv-ranges-test','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=600)
        if r.returncode:raise RuntimeError('Native sparse build failed; unique source/log retained')
        subprocess.run([str(STAGE/'build/bin/Release/sparse-kv-ranges-test.exe')],check=True,timeout=15)
        for name in ('ggml-vulkan.dll','native-sparse-kv-probe.exe'):shutil.copy2(STAGE/'build/bin/Release'/name,STAGE/'runtime'/name)
        files={str(p):digest(p) for p in sorted((STAGE/'runtime').iterdir()) if p.is_file()}
        files[str(Path(r'C:\Windows\System32\vulkan-1.dll'))]=digest(Path(r'C:\Windows\System32\vulkan-1.dll'))
        receipt.update(state='built_not_model_qualified',observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            exe=str(STAGE/'runtime/native-sparse-kv-probe.exe'),exe_sha256=digest(STAGE/'runtime/native-sparse-kv-probe.exe'),
            runtime_directory=str(STAGE/'runtime'),protected_native_inputs=files,
            source_sha256={str(p.relative_to(STAGE/'source')).replace('\\','/'):digest(p) for p in
                (native,native.parent/'native_sparse_kv.hpp',native.parent/'sparse_kv_ranges.hpp',STAGE/'source/native-sparse-kv-probe.cpp')},
            native_range_CPU_passed=True,ordinary_allocation_path_changed=False)
    except BaseException as error:
        receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'sparse-build.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('protected_native_inputs','source_sha256')},indent=2))


if __name__=='__main__':
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
    main()
