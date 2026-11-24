"""CPU-native server decode/queue/cancel/publication probe; no recovery activation."""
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

WORK=ROOT/'model-setup/2026-11-11-server-recovery-owners-v1'
PRIOR=ROOT/'model-setup/2026-11-11-gpu-checkpoint-v1'
DECL='''#if defined(STRATA_SERVER_COMPUTE_OWNER_FIXTURE)
struct strata_context_partial_probe;
extern "C" bool strata_test_server_compute_owners(llama_context *,llama_context *,common_speculative *,llama_context *,uint64_t *,size_t);
extern "C" bool strata_test_server_partial_abort(llama_context *,llama_context *,common_speculative *,strata_context_partial_probe *,uint64_t *,size_t);
#endif
'''
CMAKE_APPEND='''
if (STRATA_SERVER_COMPUTE_OWNER_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN OR NOT STRATA_GPU_CHECKPOINT_FIXTURE)
    message(FATAL_ERROR "Server owner probe reuses the owned static CPU fixture build")
  endif()
  target_compile_definitions(server-context PRIVATE STRATA_SERVER_COMPUTE_OWNER_FIXTURE=1)
  target_compile_definitions(llama PRIVATE STRATA_SERVER_COMPUTE_OWNER_FIXTURE=1)
  target_compile_definitions(llama-common PRIVATE STRATA_SERVER_COMPUTE_OWNER_FIXTURE=1)
  target_include_directories(server-context PRIVATE ${PROJECT_SOURCE_DIR}/src ${PROJECT_SOURCE_DIR}/common)
  add_executable(server-compute-owner-fixture server-compute-owner-fixture.cpp)
  target_include_directories(server-compute-owner-fixture PRIVATE ${PROJECT_SOURCE_DIR})
  target_compile_features(server-compute-owner-fixture PRIVATE cxx_std_17)
  target_link_libraries(server-compute-owner-fixture PRIVATE server-context llama-common vendor::cpp-httplib)
endif()
'''


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def patch_context(text):
    return replace_once(text,'struct server_context_impl {',DECL+'''struct server_context_impl {
#if defined(STRATA_SERVER_COMPUTE_OWNER_FIXTURE)
    friend bool strata_test_server_compute_owners(llama_context *,llama_context *,common_speculative *,llama_context *,uint64_t *,size_t);
    friend bool strata_test_server_partial_abort(llama_context *,llama_context *,common_speculative *,strata_context_partial_probe *,uint64_t *,size_t);
#endif''')+'\n#if defined(STRATA_SERVER_COMPUTE_OWNER_FIXTURE)\n#include "native_server_compute_owners.hpp"\n#endif\n'


def main():
    source=STAGE/'source';old=json.loads((PRIOR/'build-receipt-v5.json').read_text());assert not WORK.exists()
    assert all(digest(source/p)==h for p,h in old['source_sha256'].items()) and all(digest(p)==h for p,h in old['runtime_DLL_sha256'].items())
    assert json.loads((PRIOR/'native-v4-result.json').read_text())['job_retired']
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=17*2**30
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks');assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    pins=json.loads((PRIOR/'before-hashes.json').read_text());assert all((digest(p) if Path(p).is_file() else None)==h for p,h in pins.items())
    copies={'checks/native_server_compute_owners.hpp':'tools/server/native_server_compute_owners.hpp','checks/native_server_compute_owners_common.hpp':'common/native_server_compute_owners_common.hpp','checks/server_compute_owner_fixture.cpp':'server-compute-owner-fixture.cpp'}
    changes=('tools/server/server-context.cpp','common/speculative.cpp','CMakeLists.txt',*copies.values());inputs=[REPO/'scripts'/p for p in copies]+[Path(__file__),REPO/'scripts/checks/verify_server_compute_owners.py',REPO/'scripts/checks/test_server_compute_owners.py',REPO/'scripts/checks/checkpoint_cost_admission.py']
    patch_context((source/'tools/server/server-context.cpp').read_text(encoding='utf-8'));WORK.mkdir()
    try:
        (WORK/'tmp').mkdir()
        declaration={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'owner':'Actual CPU-native server decode/MTP/sampling/queue/cancel/publication ownership probe and read-only production checkpoint cost refusal','peak_disk_estimate_bytes':2*2**30,'synthetic_host_admission_bytes':64*2**20,'source_inputs':{str(p):digest(p) for p in inputs},'generated_paths':[str(source/p) for p in changes],'prior_closeout_sha256':digest(PRIOR/'final-closeout.json'),'scope':'Seeded native server slots, real target/hybrid/draft contexts and MTP decode/post_decode/native samplers/partial and final responses; real queue yield worker and concurrent reader stop after first completed microbatch. Stale result/task IDs versus reused slots. Separately observe actual partial abort2 entering legacy smaller-batch outcome without executing its retry. This is an ownership probe/refusal, not server rollback or HTTP/model quality acceptance.','preservation':'No production route/status handling/retry/guard or lifecycle changes. Only compile-time fixture declarations/friends/includes. No GPU execution/module loading, learned models, profiles/settings/workloads/goals/services or shader/DLL rebuild.2GiB host admission cushion plus64MiB payload unchanged.','regeneration':'Reuse single static CPU build. Keep exact before-source and executable/log/result stages; only empty owned tmp may be removed after positive Job retirement. No old builder replay.'}
        with (WORK/'declaration.json').open('x') as f:json.dump(declaration,f,indent=2);f.write('\n')
        with (WORK/'before-hashes.json').open('x') as f:json.dump(pins,f,indent=2);f.write('\n')
        for rel in changes:
            if (source/rel).exists():shutil.copy2(source/rel,WORK/('before-'+Path(rel).name))
        receipt={'state':'preparing','production_feature_selected':False,'runtime_retry_installed':False,'runtime_DLL_sha256':old['runtime_DLL_sha256'],'protected_native_inputs':old['protected_native_inputs']}
        try:
            for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(WORK/'tmp')
            os.environ['MSBUILDDISABLENODEREUSE']='1'
            p=source/'tools/server/server-context.cpp';p.write_text(patch_context(p.read_text(encoding='utf-8')),encoding='utf-8')
            for src,dst in copies.items():shutil.copy2(REPO/'scripts'/src,source/dst)
            with (source/'common/speculative.cpp').open('a') as f:f.write('\n#if defined(STRATA_SERVER_COMPUTE_OWNER_FIXTURE)\n#include "native_server_compute_owners_common.hpp"\n#endif\n')
            with (source/'CMakeLists.txt').open('a') as f:f.write(CMAKE_APPEND)
            with (WORK/'configure.log').open('x') as log:subprocess.run([str(CMAKE),'-S',str(source),'-B',str(BUILD),'-DSTRATA_SERVER_COMPUTE_OWNER_FIXTURE=ON'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
            with (WORK/'build.log').open('x') as log:subprocess.run([str(CMAKE),'--build',str(BUILD),'--config','Release','--target','server-compute-owner-fixture','-j','2'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
            exe=BUILD/'bin/Release/server-compute-owner-fixture.exe';out=WORK/exe.name;shutil.copy2(exe,out);receipt.update(state='built_actual_CPU_server_owner_probe_not_recovery',exe=str(out),exe_sha256=digest(out))
        except BaseException as error:receipt.update(state='failed',error=str(error));raise
        finally:
            receipt.update(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_sha256={p:digest(source/p) for p in set(old['source_sha256'])|set(changes)})
            with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
        print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_sha256','protected_native_inputs','runtime_DLL_sha256')},indent=2))
    finally:pass


if __name__=='__main__':main()
