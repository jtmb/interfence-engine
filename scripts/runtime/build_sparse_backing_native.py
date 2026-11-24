"""Incremental bounded sparse backing candidate; no model or production routing."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-sparse-backing-v1'
PRIOR=ROOT/'model-setup/2026-11-11-attention-value-v1'


def patch_native(text):
    marker='static void * strata_workspace_get_proc(ggml_backend_reg_t, const char * name) {'
    return replace_once(text,marker,marker+'\n'+ '\n'.join(
        '    if (name && std::strcmp(name, "'+name+'") == 0) return reinterpret_cast<void *>('+name+');'
        for name in ('strata_sparse_kv_backing_stats_v1','strata_sparse_kv_test_policy_v1')))


def patch_types(text):
    return replace_once(text,'struct vk_device_struct {','struct vk_device_struct {\n    uint64_t strata_sparse_memory_objects=0;')


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    old=json.loads((PRIOR/'build-receipt-v2.json').read_text());declaration=json.loads((WORK/'declaration.json').read_text())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items()) and all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert all(digest(p)==h for p,h in declaration['source_inputs'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    base=STAGE/'source/ggml/src/ggml-vulkan';cpp=base/'ggml-vulkan.cpp';types=base/'ggml-vulkan-types.h'
    copies={REPO/'scripts/runtime/patches'/name:base/name for name in ('native_sparse_kv.hpp','sparse_kv_ranges.hpp')}
    copies.update({REPO/'scripts/checks'/name:STAGE/'source'/target for name,target in
        (('native_sparse_kv_probe.cpp','native-sparse-kv-probe.cpp'),('sparse_kv_ranges_test.cpp','sparse-kv-ranges-test.cpp'),('sparse_backing_fixture.hpp','sparse_backing_fixture.hpp'))})
    for p in (cpp,types,*copies.values(),STAGE/'runtime/ggml-vulkan.dll',STAGE/'runtime/llama.dll',STAGE/'runtime/native-sparse-kv-probe.exe'):
        backup=WORK/('before-'+p.name);assert not backup.exists()
        if p.exists():shutil.copy2(p,backup)
    receipt={'state':'preparing','model_loaded':False,'production_runtime_changed':False}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1';cpp.write_text(patch_native(cpp.read_text()));types.write_text(patch_types(types.read_text()))
        for source,target in copies.items():shutil.copy2(source,target)
        with (WORK/'build.log').open('x') as log:r=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),'--config','Release','--target',
            'ggml-vulkan','native-sparse-kv-probe','sparse-kv-ranges-test','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=900)
        if r.returncode:raise RuntimeError('Batched sparse backing build failed; source/log preserved')
        with (WORK/'native-policy-CPU.log').open('x') as log:
            subprocess.run([str(STAGE/'build/bin/Release/sparse-kv-ranges-test.exe')],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=15)
        for name in ('ggml-vulkan.dll','native-sparse-kv-probe.exe'):shutil.copy2(STAGE/'build/bin/Release'/name,STAGE/'runtime'/name)
        files={p:(digest(p) if Path(p).name in ('ggml-vulkan.dll','native-sparse-kv-probe.exe') else h) for p,h in old['protected_native_inputs'].items()}
        sources={**old['source_sha256'],**{str(p.relative_to(STAGE/'source')).replace('\\','/'):digest(p) for p in (cpp,types,*copies.values())}}
        assert all(digest(p)==h for p,h in files.items()) and all(digest(STAGE/'source'/p)==h for p,h in sources.items())
        receipt={**old,**receipt,'state':'built_not_model_qualified','observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'protected_native_inputs':files,'source_sha256':sources,'recipe_path':str(WORK/'recipe.txt'),'recipe_sha256':digest(WORK/'recipe.txt'),
            'candidate':'bounded-sparse-page-offset-backing-v1','native_policy_CPU_passed':True,'sparse_max_chunk_bytes':16*2**20,'sparse_object_limit_policy':'min(256, device_maxMemoryAllocationCount / 4)'}
        failure={**receipt,'exe':str(STAGE/'runtime/native-sparse-kv-probe.exe'),'exe_sha256':digest(STAGE/'runtime/native-sparse-kv-probe.exe'),
            'protocol':'ggml-kv','sparse_batch_failure_fixture':True,'diagnostic_only':True}
        with (WORK/'failure-fixture-manifest.json').open('x') as f:json.dump(failure,f,indent=2);f.write('\n')
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('protected_native_inputs','source_sha256')},indent=2))


if __name__=='__main__':main()
