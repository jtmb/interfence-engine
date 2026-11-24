"""Explicit transport + quiescent cancellation fixture; no production activation."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_context_partial_native import BUILD
from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-gpu-checkpoint-v1'
PRIOR=ROOT/'model-setup/2026-11-11-gpu-mtp-v1'
PRIOR_RUNNER=ROOT/'model-setup/2026-11-11-gpu-checkpoint-prior-runner.py'
CMAKE_APPEND='''
if (STRATA_GPU_CHECKPOINT_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN OR NOT STRATA_GPU_MTP_FIXTURE)
    message(FATAL_ERROR "Quiescent checkpoint fixture requires owned static CPU build and pinned dynamic Vulkan")
  endif()
  target_compile_definitions(llama PRIVATE STRATA_GPU_CHECKPOINT_FIXTURE=1)
  target_compile_definitions(llama-common PRIVATE STRATA_GPU_CHECKPOINT_FIXTURE=1)
  add_executable(gpu-checkpoint-fixture gpu-checkpoint-fixture.cpp)
  target_compile_features(gpu-checkpoint-fixture PRIVATE cxx_std_17)
  target_link_libraries(gpu-checkpoint-fixture PRIVATE llama-common server-context vendor::cpp-httplib)
endif()
'''


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def patch_header(text):
    return replace_once(text,'struct llama_context {','struct llama_context {\n    friend struct strata_context_boundary;\n    bool strata_checkpoint_poisoned=false;')


def patch_context(text):
    text=replace_once(text,'#include "llama-context.h"','''#include "llama-context.h"
#if defined(STRATA_GPU_CHECKPOINT_FIXTURE)
#include "native_context_boundary.hpp"
thread_local strata_context_boundary * strata_active_context_boundary=nullptr;
#endif''')
    marker='llm_graph_result * llama_context::process_ubatch(const llama_ubatch & ubatch, llm_graph_type gtype, llama_memory_context_i * mctx, ggml_status & ret) {'
    text=replace_once(text,marker,marker+'''
#if defined(STRATA_GPU_CHECKPOINT_FIXTURE)
    if (strata_checkpoint_poisoned) {ret=GGML_STATUS_FAILED;return nullptr;}
    if (strata_active_context_boundary && strata_active_context_boundary->context==this) {
        ret=strata_active_context_boundary->admit(*this);
        if (ret!=GGML_STATUS_SUCCESS) return nullptr;
    }
#endif''')
    text=replace_once(text,'    ret = GGML_STATUS_SUCCESS;\n#if defined(STRATA_CONTEXT_PARTIAL_FIXTURE)','''    ret = GGML_STATUS_SUCCESS;
#if defined(STRATA_GPU_CHECKPOINT_FIXTURE)
    if (strata_active_context_boundary && strata_active_context_boundary->context==this) strata_active_context_boundary->success(*this);
#endif
#if defined(STRATA_CONTEXT_PARTIAL_FIXTURE)''')
    marker='int llama_context::decode(const llama_batch_ext & batch_inp) {'
    return replace_once(text,marker,marker+'''
#if defined(STRATA_GPU_CHECKPOINT_FIXTURE)
    if (strata_checkpoint_poisoned) {LLAMA_LOG_ERROR("poisoned context requires retirement\\n");return -3;}
#endif''')


def main():
    source=STAGE/'source';old=json.loads((PRIOR/'build-receipt-v2.json').read_text())
    assert not WORK.exists() and all(digest(source/p)==h for p,h in old['source_sha256'].items())
    assert all(digest(p)==h for p,h in old['runtime_DLL_sha256'].items()) and all(digest(p)==h for p,h in old['protected_native_inputs'].items())
    assert json.loads((PRIOR/'native-result.json').read_text())['job_retired']
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=17*2**30
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks');assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    pins=json.loads((PRIOR/'before-hashes.json').read_text());assert all((digest(p) if Path(p).is_file() else None)==h for p,h in pins.items())
    copies={'runtime/patches/native_context_transport.hpp':'src/native_context_transport.hpp','runtime/patches/native_context_boundary.hpp':'src/native_context_boundary.hpp','runtime/patches/native_cpu_context_checkpoint_api.hpp':'src/native_cpu_context_checkpoint_api.hpp','runtime/patches/native_cpu_context_checkpoint.hpp':'src/native_cpu_context_checkpoint.hpp','runtime/patches/native_speculative_group_checkpoint.hpp':'common/native_speculative_group_checkpoint.hpp','runtime/patches/native_vulkan_checkpoint_transport.hpp':'common/native_vulkan_checkpoint_transport.hpp','checks/native_gpu_checkpoint_fixture.hpp':'common/native_gpu_checkpoint_fixture.hpp','checks/gpu_checkpoint_fixture.cpp':'gpu-checkpoint-fixture.cpp'}
    changes=('src/llama-context.h','src/llama-context.cpp','common/speculative.cpp','CMakeLists.txt',*copies.values())
    inputs=[REPO/'scripts'/p for p in copies]+[Path(__file__),REPO/'scripts/checks/verify_gpu_checkpoint.py',REPO/'scripts/checks/verify_gpu_mtp.py',REPO/'scripts/checks/test_gpu_checkpoint.py']
    patch_header((source/'src/llama-context.h').read_text(encoding='utf-8'));patch_context((source/'src/llama-context.cpp').read_text(encoding='utf-8'))
    WORK.mkdir()
    try:
        (WORK/'tmp').mkdir()
        declaration={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'owner':'Explicit bounded GPU transport and exact-owner synchronized microbatch cancellation/restore qualification','peak_disk_estimate_bytes':2*2**30,'synthetic_admission_payload_bytes':256*2**20,'max_single_device_tensor_bytes':16*2**20,'max_visible_group_payload_bytes':64*2**20,'scope':'GPU target partial decode, actual MTP process catch-up and draft success-then-cancel at pre-apply synchronized microbatch boundary. Explicit transfer capability only; CPU default still refuses GPU. Stage all captures and complete all owner/cancel preflights before device writes; exact readback before host metadata commit. Unknown partial writes poison BOTH contexts until retirement. Not in-flight Vulkan cancellation or arbitrary native2/-2 retry.','source_inputs':{str(p):digest(p) for p in inputs},'before_source_sha256':{p:digest(source/p) for p in changes if (source/p).exists()},'paths':[str(source/p) for p in changes],'prior_closeout_sha256':digest(PRIOR/'final-closeout.json'),'prior_guarded_runner_backup':str(PRIOR_RUNNER),'prior_guarded_runner_sha256':digest(PRIOR_RUNNER),'preservation':'No production retry/activation/model/goal/service/profile/precision/context/placement/sampling/thread/workload changes. Runtime Vulkan DLL/shaders stay pinned.256MiB fixture allowance plus existing2GiB host/1GiB GPU cushions and200MB emergencies unchanged. Snapshot visible budgets are not host/allocator bounds or memory savings.','regeneration':'Reuse single CPU/static build and qualified pinned Vulkan DLL. Preserve all before-source, prior runner, executable/failure/receipt stages. Child-only D: tmp/LOCALAPPDATA cache cleanup only after exact owned retirement. No old builder replay.'}
        with (WORK/'declaration.json').open('x') as f:json.dump(declaration,f,indent=2);f.write('\n')
        with (WORK/'before-hashes.json').open('x') as f:json.dump(pins,f,indent=2);f.write('\n')
        for p in changes:
            if (source/p).exists():shutil.copy2(source/p,WORK/('before-'+Path(p).name))
        receipt={'state':'preparing','production_feature_selected':False,'runtime_retry_installed':False,'runtime':old['runtime'],'runtime_DLL_sha256':old['runtime_DLL_sha256'],'protected_native_inputs':old['protected_native_inputs']}
        try:
            for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(WORK/'tmp')
            os.environ['MSBUILDDISABLENODEREUSE']='1'
            for name,patch in (('src/llama-context.h',patch_header),('src/llama-context.cpp',patch_context)):
                p=source/name;p.write_text(patch(p.read_text(encoding='utf-8')),encoding='utf-8')
            for src,dst in copies.items():shutil.copy2(REPO/'scripts'/src,source/dst)
            with (source/'common/speculative.cpp').open('a') as f:f.write('\n#if defined(STRATA_GPU_CHECKPOINT_FIXTURE)\n#include "native_gpu_checkpoint_fixture.hpp"\n#endif\n')
            with (source/'CMakeLists.txt').open('a') as f:f.write(CMAKE_APPEND)
            with (WORK/'configure.log').open('x') as log:subprocess.run([str(CMAKE),'-S',str(source),'-B',str(BUILD),'-DSTRATA_GPU_CHECKPOINT_FIXTURE=ON'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
            with (WORK/'build.log').open('x') as log:subprocess.run([str(CMAKE),'--build',str(BUILD),'--config','Release','--target','gpu-checkpoint-fixture','context-partial-fixture','-j','2'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
            exe=BUILD/'bin/Release/gpu-checkpoint-fixture.exe';out=WORK/exe.name;shutil.copy2(exe,out)
            regression=BUILD/'bin/Release/context-partial-fixture.exe';shutil.copy2(regression,WORK/'CPU-group-regression.exe')
            receipt.update(state='built_GPU_quiescent_checkpoint_fixture_not_server_recovery',exe=str(out),exe_sha256=digest(out),CPU_regression_exe=str(WORK/'CPU-group-regression.exe'),CPU_regression_exe_sha256=digest(WORK/'CPU-group-regression.exe'))
        except BaseException as error:receipt.update(state='failed',error=str(error));raise
        finally:
            receipt.update(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_sha256={p:digest(source/p) for p in set(old['source_sha256'])|set(changes)})
            with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
        print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_sha256','protected_native_inputs','runtime_DLL_sha256')},indent=2))
    finally:pass


if __name__=='__main__':main()
