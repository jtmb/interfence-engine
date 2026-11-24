"""Build explicit scheduler/full-cache metadata qualification; no model activation."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-scheduler-cache-v1'
PRIOR=ROOT/'model-setup/2026-11-11-llama-sparse-cache-v1'


def patch_types(text):
    return replace_once(text,'struct ggml_backend_vk_context {','struct ggml_backend_vk_context {\n    bool (*strata_abort_callback)(void *) = nullptr;\n    void * strata_abort_data = nullptr;')


def patch_native(text):
    marker='static void * strata_workspace_get_proc(ggml_backend_reg_t, const char * name) {'
    lines=['    if (name && std::strcmp(name, "'+n+'") == 0) return reinterpret_cast<void *>('+n+');' for n in ('strata_sparse_kv_capabilities_v2','strata_sparse_kv_buffer_type_v2')]
    lines+=['    if (name && std::strcmp(name, "ggml_backend_set_abort_callback") == 0) return reinterpret_cast<void *>(strata_sparse_set_abort_callback);']
    return replace_once(text,marker,marker+'\n'+'\n'.join(lines))


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    old=json.loads((PRIOR/'build-receipt-v4.json').read_text());declaration=json.loads((WORK/'declaration.json').read_text())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items()) and all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    base=STAGE/'source/ggml/src/ggml-vulkan';types=base/'ggml-vulkan-types.h';native=base/'ggml-vulkan.cpp';cache=STAGE/'source/src/llama-kv-cache.cpp';cmake=STAGE/'source/CMakeLists.txt'
    for p in (types,native,base/'native_sparse_cache_adapter.hpp',cache,cmake,STAGE/'runtime/ggml-vulkan.dll',STAGE/'runtime/llama.dll'):
        backup=WORK/('before-'+p.name);assert not backup.exists();shutil.copy2(p,backup)
    receipt={'state':'preparing','model_loaded':False,'production_runtime_changed':False,'explicit_fixture_only':True}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1';types.write_text(patch_types(types.read_text()));native.write_text(patch_native(native.read_text()))
        cache.write_text(cache.read_text()+'\n#include "llama_scheduler_cache_fixture.hpp"\n')
        shutil.copy2(REPO/'scripts/runtime/patches/native_sparse_cache_adapter.hpp',base/'native_sparse_cache_adapter.hpp')
        shutil.copy2(REPO/'scripts/checks/llama_scheduler_cache_fixture.hpp',cache.parent/'llama_scheduler_cache_fixture.hpp')
        shutil.copy2(REPO/'scripts/checks/native_scheduler_cache_probe.cpp',STAGE/'source/native-scheduler-cache-probe.cpp')
        with cmake.open('a') as f:f.write('\nadd_executable(native-scheduler-cache-probe native-scheduler-cache-probe.cpp)\ntarget_link_libraries(native-scheduler-cache-probe PRIVATE ggml ggml-base llama)\ntarget_compile_features(native-scheduler-cache-probe PRIVATE cxx_std_17)\n')
        with (WORK/'build.log').open('x') as log:r=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),'--config','Release','--target','ggml-vulkan','llama','native-scheduler-cache-probe','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=900)
        if r.returncode:raise RuntimeError('Scheduler-cache build failed; source/log preserved')
        for name in ('ggml-vulkan.dll','llama.dll','native-scheduler-cache-probe.exe'):shutil.copy2(STAGE/'build/bin/Release'/name,STAGE/'runtime'/name)
        files={p:(digest(p) if Path(p).name in ('ggml-vulkan.dll','llama.dll') else h) for p,h in old['protected_native_inputs'].items()};exe=STAGE/'runtime/native-scheduler-cache-probe.exe';files[str(exe)]=digest(exe)
        paths=(types,native,base/'native_sparse_cache_adapter.hpp',cache,cache.parent/'llama_scheduler_cache_fixture.hpp',STAGE/'source/native-scheduler-cache-probe.cpp',cmake)
        sources={**old['source_sha256'],**{str(p.relative_to(STAGE/'source')).replace('\\','/'):digest(p) for p in paths}}
        assert all(digest(p)==h for p,h in files.items()) and all(digest(STAGE/'source'/p)==h for p,h in sources.items())
        receipt.update(state='built_not_model_qualified',observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),exe=str(exe),exe_sha256=digest(exe),runtime_directory=str(STAGE/'runtime'),protected_native_inputs=files,source_sha256=sources,protocol='scheduler-cache-v1',recipe_sha256=digest(WORK/'recipe.txt'),recipe_path=str(WORK/'recipe.txt'),capacity_bytes=declaration['capacity_bytes'],workspace_admission_bytes=declaration['workspace_admission_bytes'])
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('protected_native_inputs','source_sha256')},indent=2))


if __name__=='__main__':main()
