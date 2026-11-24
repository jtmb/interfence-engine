"""Opt-in llama cache adapter and bounded real-class fixture; never deploy/load models."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-llama-sparse-cache-v1'
PRIOR=ROOT/'model-setup/2026-11-11-attention-dispatch-v1'


def patch_native(text):
    text=replace_once(text,'#include "native_sparse_kv.hpp"','#include "native_sparse_kv.hpp"\n#include "native_sparse_cache_adapter.hpp"')
    marker='    ggml_backend_vk_context * ctx = (ggml_backend_vk_context *)backend->context;\n\n    ctx->device->diag_cgraph = nullptr;'
    text=replace_once(text,marker,'    const auto admission = strata_sparse_cache_admit(backend, cgraph);\n'
        '    if (admission != GGML_STATUS_SUCCESS) return admission;\n'+marker)
    marker='static void * strata_workspace_get_proc(ggml_backend_reg_t, const char * name) {'
    exports=('strata_sparse_kv_capabilities_v1','strata_sparse_kv_buffer_type_v1','strata_sparse_kv_buffer_type_free_v1','strata_sparse_kv_policy_v1')
    return replace_once(text,marker,marker+'\n'+'\n'.join('    if (name && std::strcmp(name, "'+n+'") == 0) return reinterpret_cast<void *>('+n+');' for n in exports))


def patch_header(text):
    text=replace_once(text,'#include <unordered_map>','#include <functional>\n#include <unordered_map>')
    text=replace_once(text,'class llama_kv_cache : public llama_memory_i {',
        'using llama_cache_buffer_adapter = std::function<ggml_backend_buffer_type_t(ggml_backend_buffer_type_t, ggml_type, ggml_type, uint32_t, bool)>;\n\nclass llama_kv_cache : public llama_memory_i {')
    return replace_once(text,'const char *   name_tag = "");','const char *   name_tag = "",\n        const llama_cache_buffer_adapter & buffer_adapter = {});')


def patch_cache(text):
    text=replace_once(text,'const char * name_tag) :','const char * name_tag,\n    const llama_cache_buffer_adapter & buffer_adapter) :')
    marker='        ggml_context * ctx = ctx_for_buft(buft);'
    text=replace_once(text,marker,'        if (buffer_adapter) {\n'
        '            buft = buffer_adapter(buft, type_k, type_v, n_stream, v_trans);\n'
        '            if (!buft) throw std::runtime_error("cache buffer adapter refused requested capabilities");\n'
        '        }\n\n'+marker)
    return text+'\n#include "llama_sparse_cache_fixture.hpp"\n'


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    declaration=json.loads((WORK/'declaration.json').read_text());old=json.loads((PRIOR/'mmq-scale-build.json').read_text())
    pair=json.loads((ROOT/'model-setup/2026-11-11-sparse-kv-q8-v1/q8-build-mmq-scale.json').read_text())
    assert all(digest(p)==h for p,h in old['native_files'].items()) and all(digest(STAGE/'source'/p)==h for p,h in pair['source_sha256'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    base=STAGE/'source/ggml/src/ggml-vulkan';native=base/'ggml-vulkan.cpp';cache=STAGE/'source/src/llama-kv-cache.cpp';header=cache.with_suffix('.h');cmake=STAGE/'source/CMakeLists.txt'
    for p in (native,base/'native_sparse_kv.hpp',cache,header,cmake,STAGE/'runtime/ggml-vulkan.dll',STAGE/'runtime/llama.dll'):
        backup=WORK/('before-'+p.name);assert not backup.exists();shutil.copy2(p,backup)
    receipt={'state':'preparing','model_loaded':False,'production_runtime_changed':False,'explicit_fixture_only':True}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1'
        native.write_text(patch_native(native.read_text()));cache.write_text(patch_cache(cache.read_text()));header.write_text(patch_header(header.read_text()))
        for name in ('native_sparse_kv.hpp','native_sparse_cache_adapter.hpp'):shutil.copy2(REPO/'scripts/runtime/patches'/name,base/name)
        shutil.copy2(REPO/'scripts/checks/llama_sparse_cache_fixture.hpp',cache.parent/'llama_sparse_cache_fixture.hpp')
        shutil.copy2(REPO/'scripts/checks/native_llama_cache_probe.cpp',STAGE/'source/native-llama-cache-probe.cpp')
        with cmake.open('a') as f:f.write('\nadd_executable(native-llama-cache-probe native-llama-cache-probe.cpp)\ntarget_link_libraries(native-llama-cache-probe PRIVATE ggml ggml-base llama)\ntarget_compile_features(native-llama-cache-probe PRIVATE cxx_std_17)\n')
        with (WORK/'build.log').open('x') as log:r=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),'--config','Release','--target','ggml-vulkan','llama','native-llama-cache-probe','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=900)
        if r.returncode:raise RuntimeError('High-level cache build failed; source/log preserved')
        for name in ('ggml-vulkan.dll','llama.dll','native-llama-cache-probe.exe'):shutil.copy2(STAGE/'build/bin/Release'/name,STAGE/'runtime'/name)
        files={p:(digest(p) if Path(p).name in ('ggml-vulkan.dll','llama.dll') else h) for p,h in old['native_files'].items()}
        exe=STAGE/'runtime/native-llama-cache-probe.exe';files[str(exe)]=digest(exe);assert all(digest(p)==h for p,h in files.items())
        sources={**pair['source_sha256'],**{str(p.relative_to(STAGE/'source')).replace('\\','/'):digest(p) for p in (native,base/'native_sparse_kv.hpp',base/'native_sparse_cache_adapter.hpp',cache,header,cache.parent/'llama_sparse_cache_fixture.hpp',STAGE/'source/native-llama-cache-probe.cpp',cmake)}}
        receipt.update(state='built_not_model_qualified',observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),exe=str(exe),exe_sha256=digest(exe),runtime_directory=str(STAGE/'runtime'),protected_native_inputs=files,source_sha256=sources,protocol='llama-cache-v1')
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('protected_native_inputs','source_sha256')},indent=2))


if __name__=='__main__':main()
