"""Synthetic real GPU MTP contexts; reuses qualified static/dynamic backend route."""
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

WORK=ROOT/'model-setup/2026-11-11-gpu-mtp-v1'
PRIOR=ROOT/'model-setup/2026-11-11-vulkan-bridge-v1'
CMAKE_APPEND='''
if (STRATA_GPU_MTP_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN OR NOT STRATA_NATIVE_MTP_PROCESS_FIXTURE)
    message(FATAL_ERROR "GPU MTP fixture requires static CPU build and explicit pinned dynamic backend")
  endif()
  target_compile_definitions(llama PRIVATE STRATA_GPU_MTP_FIXTURE=1)
  target_compile_definitions(llama-common PRIVATE STRATA_GPU_MTP_FIXTURE=1)
  add_executable(gpu-mtp-fixture gpu-mtp-fixture.cpp)
  target_compile_features(gpu-mtp-fixture PRIVATE cxx_std_17)
  target_link_libraries(gpu-mtp-fixture PRIVATE llama-common server-context vendor::cpp-httplib)
endif()
'''


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def patch_model_header(text):
    return replace_once(text,'struct llama_model {','struct llama_model {\n    friend void strata_gpu_mtp_place(llama_model &, ggml_backend_dev_t);')


def patch_context_header(text):
    return replace_once(text,'struct llama_context {','struct llama_context {\n    friend struct strata_gpu_mtp_inspector;')


def main():
    source=STAGE/'source';old=json.loads((PRIOR/'build-receipt.json').read_text())
    assert not WORK.exists() and all(digest(source/p)==h for p,h in old['source_sha256'].items())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items()) and all(digest(p)==h for p,h in old['runtime_DLL_sha256'].items())
    previous=json.loads((PRIOR/'native-result.json').read_text());assert previous['exit']==0 and previous['job_retired']
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=17*2**30
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    pins=json.loads((PRIOR/'before-hashes.json').read_text());assert all((digest(p) if Path(p).is_file() else None)==h for p,h in pins.items())
    copies={'checks/native_gpu_mtp_placement.hpp':'src/native_gpu_mtp_placement.hpp','checks/native_gpu_mtp_fixture.hpp':'common/native_gpu_mtp_fixture.hpp','checks/gpu_mtp_fixture.cpp':'gpu-mtp-fixture.cpp'}
    changes=('src/llama-model.h','src/llama-model.cpp','src/llama-context.h','common/speculative.cpp','CMakeLists.txt',*copies.values())
    inputs=[REPO/'scripts'/p for p in copies]+[Path(__file__),REPO/'scripts/checks/verify_gpu_mtp.py',REPO/'scripts/checks/test_gpu_mtp.py']
    # Validate all anchors without writing first.
    patch_model_header((source/'src/llama-model.h').read_text());patch_context_header((source/'src/llama-context.h').read_text())
    WORK.mkdir()
    try:
        (WORK/'tmp').mkdir()
        declaration={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'owner':'Actual synthetic GPU target/draft MTP processing and device-checkpoint refusal qualification','peak_disk_estimate_bytes':2*2**30,'synthetic_admission_payload_bytes':256*2**20,'source_inputs':{str(p):digest(p) for p in inputs},'before_source_sha256':{p:digest(source/p) for p in changes if (source/p).exists()},'generated_paths':[str(source/p) for p in changes],'prior_closeout_sha256':digest(PRIOR/'final-closeout.json'),'scope':'Fixture-only model GPU placement metadata and GPU copies of unchanged deterministic tables. Reuse original native MTP graph, target hybrid and draft Q8 contexts, real scheduler/process/draft/accept. Compare to CPU controls at unchanged0.002, observe real GPU/cache/recurrent owners and actual prequant-row packed bytes. Three device checkpoint refusals must preserve raw cache/recurrent/output and canonical bytes. No dense abort or device recovery fabricated.','preservation':'No learned/registered model files, production/profile/settings/guards/workload/goal actions, service restart or runtime DLL/shader rebuild. Existing2GiB host/1GiB GPU cushions plus256MiB allowance and200MB emergencies unchanged.','regeneration':'Single reused static CPU build, explicitly pinned old Vulkan DLL. Preserve before-source maps, earlier executable/receipt failures. Child-only D: tmp/LOCALAPPDATA cache may be removed only after positive retirement; never touch global/user cache.'}
        with (WORK/'declaration.json').open('x') as f:json.dump(declaration,f,indent=2);f.write('\n')
        with (WORK/'before-hashes.json').open('x') as f:json.dump(pins,f,indent=2);f.write('\n')
        for p in changes:
            if (source/p).exists():shutil.copy2(source/p,WORK/('before-'+Path(p).name))
        receipt={'state':'preparing','production_feature_selected':False,'runtime_retry_installed':False,'runtime':old['runtime'],'runtime_DLL_sha256':old['runtime_DLL_sha256'],'protected_native_inputs':old['protected_native_inputs']}
        try:
            for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(WORK/'tmp')
            os.environ['MSBUILDDISABLENODEREUSE']='1'
            for name,patch in (('src/llama-model.h',patch_model_header),('src/llama-context.h',patch_context_header)):
                p=source/name;p.write_text(patch(p.read_text()),encoding='utf-8')
            for src,dst in copies.items():shutil.copy2(REPO/'scripts'/src,source/dst)
            with (source/'src/llama-model.cpp').open('a') as f:f.write('\n#if defined(STRATA_GPU_MTP_FIXTURE)\n#include "native_gpu_mtp_placement.hpp"\n#endif\n')
            with (source/'common/speculative.cpp').open('a') as f:f.write('\n#if defined(STRATA_GPU_MTP_FIXTURE)\n#include "native_gpu_mtp_fixture.hpp"\n#endif\n')
            with (source/'CMakeLists.txt').open('a') as f:f.write(CMAKE_APPEND)
            with (WORK/'configure.log').open('x') as log:subprocess.run([str(CMAKE),'-S',str(source),'-B',str(BUILD),'-DSTRATA_GPU_MTP_FIXTURE=ON'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
            with (WORK/'build.log').open('x') as log:subprocess.run([str(CMAKE),'--build',str(BUILD),'--config','Release','--target','gpu-mtp-fixture','-j','2'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
            exe=BUILD/'bin/Release/gpu-mtp-fixture.exe';out=WORK/exe.name;shutil.copy2(exe,out)
            receipt.update(state='built_actual_GPU_MTP_synthetic_fixture_not_recovery',exe=str(out),exe_sha256=digest(out))
        except BaseException as error:receipt.update(state='failed',error=str(error));raise
        finally:
            receipt.update(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_sha256={p:digest(source/p) for p in set(old['source_sha256'])|set(changes)})
            with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
        print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_sha256','protected_native_inputs','runtime_DLL_sha256')},indent=2))
    finally:pass


if __name__=='__main__':main()
