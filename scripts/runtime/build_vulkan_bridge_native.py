"""Build only an ABI/owned-operator prerequisite for GPU MTP, never a runtime DLL."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_context_partial_native import BUILD
from build_native_workspace import CMAKE, REPO, ROOT, STAGE

WORK=ROOT/'model-setup/2026-11-11-vulkan-bridge-v1'
PRIOR=ROOT/'model-setup/2026-11-11-mtp-processing-v1'
CMAKE_APPEND='''
if (STRATA_VULKAN_BRIDGE_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN OR GGML_BACKEND_DL OR NOT GGML_CPU)
    message(FATAL_ERROR "Bridge fixture must reuse static CPU libraries, not rebuild the Vulkan backend")
  endif()
  add_executable(vulkan-bridge-fixture vulkan-bridge-fixture.cpp)
  target_include_directories(vulkan-bridge-fixture PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
  target_compile_features(vulkan-bridge-fixture PRIVATE cxx_std_17)
  target_link_libraries(vulkan-bridge-fixture PRIVATE ggml ggml-cpu)
endif()
'''


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    source=STAGE/'source';old=json.loads((PRIOR/'build-receipt-v4.json').read_text())
    assert not WORK.exists()
    assert all(digest(source/p)==h for p,h in old['source_sha256'].items())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items())
    assert json.loads((PRIOR/'native-v3-result.json').read_text())['job_retired']
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=17*2**30
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    pins=json.loads((PRIOR/'before-hashes.json').read_text());assert all((digest(p) if Path(p).is_file() else None)==h for p,h in pins.items())
    inputs=[REPO/'scripts'/p for p in ('checks/native_vulkan_bridge_fixture.cpp','checks/verify_vulkan_bridge.py','checks/test_vulkan_bridge.py','runtime/build_vulkan_bridge_native.py')]
    runtime={str(p):digest(p) for p in (STAGE/'runtime').glob('*.dll')}
    assert digest(STAGE/'runtime/ggml-vulkan.dll')=='d98227226468d8e728b59734bd020f5c4a8c94bb6f7ff67985d10bb8a1556dcf'
    WORK.mkdir()
    try:
        (WORK/'tmp').mkdir()
        declaration={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'owner':'Static CPU GGML to existing pinned dynamic Vulkan module qualification','peak_disk_estimate_bytes':2*2**30,'synthetic_admission_payload_bytes':256*2**20,'individual_graph_buffer_limit_bytes':64*2**20,'runtime_DLLs_read_only':runtime,'before_native_source_sha256':old['source_sha256'],'source_inputs':{str(p):digest(p) for p in inputs},'protected_input_count':len(pins),'prior_closeout_sha256':digest(PRIOR/'final-closeout.json'),'generated_paths':[str(source/'vulkan-bridge-fixture.cpp'),str(WORK),str(BUILD/'bin/Release/vulkan-bridge-fixture.exe')],'scope':'Explicit ggml_backend_load of pinned DLL; actual GPU buffer ownership/operator support/native execution, exact Q8 packed bytes, immutable input readback and CPU plus independent reference checks at unchanged0.002. Synthetic token/hidden tables/attention/projection only; NOT actual common_speculative_process/draft or GPU recovery, and no dense abort2 fabricated.','preservation':'No model load, profile/setting/guard changes, runtime DLL rebuild/copy/deployment, service restart, workloads or replaced paused goal actions. Existing2GiB host/1GiB GPU admission cushions plus payload and200MB emergencies retained.','regeneration':'Reuse existing static CPU build. Only root CMake append and new standalone fixture source; no native engine/header/shader changes. Preserve exact before-CMake/source pins and all older results/executables. Only empty owned tmp may be removed after positive retirement.'}
        with (WORK/'declaration.json').open('x') as f:json.dump(declaration,f,indent=2);f.write('\n')
        with (WORK/'before-hashes.json').open('x') as f:json.dump(pins,f,indent=2);f.write('\n')
        shutil.copy2(source/'CMakeLists.txt',WORK/'before-CMakeLists.txt')
        receipt={'state':'preparing','production_feature_selected':False,'runtime_retry_installed':False,'runtime_DLL_sha256':runtime,'protected_native_inputs':old['protected_native_inputs']}
        try:
            for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(WORK/'tmp')
            os.environ['MSBUILDDISABLENODEREUSE']='1'
            shutil.copy2(inputs[0],source/'vulkan-bridge-fixture.cpp')
            with (source/'CMakeLists.txt').open('a') as f:f.write(CMAKE_APPEND)
            with (WORK/'configure.log').open('x') as log:subprocess.run([str(CMAKE),'-S',str(source),'-B',str(BUILD),'-DSTRATA_VULKAN_BRIDGE_FIXTURE=ON'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
            with (WORK/'build.log').open('x') as log:subprocess.run([str(CMAKE),'--build',str(BUILD),'--config','Release','--target','vulkan-bridge-fixture','-j','2'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
            exe=BUILD/'bin/Release/vulkan-bridge-fixture.exe';out=WORK/exe.name;shutil.copy2(exe,out)
            receipt.update(state='built_static_dynamic_Vulkan_bridge_not_MTP_recovery',exe=str(out),exe_sha256=digest(out),runtime=str(STAGE/'runtime'))
        except BaseException as error:receipt.update(state='failed',error=str(error));raise
        finally:
            receipt.update(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_sha256={p:digest(source/p) for p in set(old['source_sha256'])|{'vulkan-bridge-fixture.cpp'}})
            with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
        print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_sha256','protected_native_inputs','runtime_DLL_sha256')},indent=2))
    finally:pass


if __name__=='__main__':main()
