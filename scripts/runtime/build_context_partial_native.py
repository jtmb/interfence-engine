"""Actual CPU llama_context partial processing, isolated from production/model files."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-context-partial-v1'
PRIOR=ROOT/'model-setup/2026-11-11-mtp-control-checkpoint-v1'
BUILD=ROOT/'model-setup/2026-11-11-request-launch-v1/cpu-build'


def patch_context(text):
    text=replace_once(text,'#include "llama-context.h"','#include "llama-context.h"\n#if defined(STRATA_CONTEXT_PARTIAL_FIXTURE)\n#include "native_context_partial_probe.hpp"\n#endif')
    marker='''    ret = GGML_STATUS_SUCCESS;

    return res;
}

int llama_context::encode'''
    return replace_once(text,marker,'''    ret = GGML_STATUS_SUCCESS;
#if defined(STRATA_CONTEXT_PARTIAL_FIXTURE)
    if (strata_partial_probe && strata_partial_probe->context==this && strata_partial_probe->armed) {
        synchronize();++strata_partial_probe->successful;strata_partial_probe->stop=true;
    }
#endif

    return res;
}

int llama_context::encode''')+'\n#if defined(STRATA_CONTEXT_PARTIAL_FIXTURE)\n#include "native_context_partial_fixture.hpp"\n#endif\n'


def patch_context_header(text):
    return replace_once(text,'struct llama_context {','''struct llama_context {
    friend struct strata_cpu_context_checkpoint;
    std::shared_ptr<int> strata_checkpoint_identity;
    uint64_t strata_checkpoint_lease=0;''')


def patch_cache_header(text):
    return replace_once(text,'class llama_kv_cache : public llama_memory_i {','class llama_kv_cache : public llama_memory_i {\n    friend struct strata_cpu_context_checkpoint;')


def patch_wrapper(text):
    text=replace_once(text,'    std::vector<double> synth_probs;\n};','''    std::vector<double> synth_probs;
    std::shared_ptr<int> strata_checkpoint_identity;
    uint64_t strata_checkpoint_lease=0;
};''')
    marker='''    for (auto & impl : spec->impls) {
        common_time_meas tm(impl->t_begin_us, !impl->gen_perf);'''
    text=replace_once(text,marker,'''    spec->strata_checkpoint_identity.reset();spec->strata_checkpoint_lease=0;
'''+marker)
    return text+'\n#if defined(STRATA_CONTEXT_GROUP_FIXTURE)\n#include "native_speculative_group_checkpoint.hpp"\n#include "native_context_group_fixture.hpp"\n#endif\n'


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest();d=json.loads((WORK/'declaration.json').read_text());old=json.loads((PRIOR/'build-receipt-v3.json').read_text())
    assert all(digest(p)==h for p,h in d['source_inputs'].items())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items()) and all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+d['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks');assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    context=STAGE/'source/src/llama-context.cpp';cmake=STAGE/'source/CMakeLists.txt'
    for p in (context,cmake):
        backup=WORK/('before-'+p.name);assert not backup.exists();shutil.copy2(p,backup)
    receipt={'state':'preparing','production_feature_selected':False,'runtime_retry_installed':False};files=[]
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(WORK/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1'
        context.write_text(patch_context(context.read_text(encoding='utf-8')),encoding='utf-8')
        for name in ('native_context_partial_probe.hpp','native_context_partial_model.hpp','native_context_partial_fixture.hpp'):
            target=STAGE/'source/src'/name;assert not target.exists();shutil.copy2(REPO/'scripts/checks'/name,target);files.append(target)
        target=STAGE/'source/context-partial-fixture.cpp';assert not target.exists();shutil.copy2(REPO/'scripts/checks/context_partial_fixture.cpp',target);files.append(target)
        with cmake.open('a') as f:f.write('''
if (STRATA_CONTEXT_PARTIAL_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN)
    message(FATAL_ERROR "Partial context fixture requires CPU static build")
  endif()
  target_compile_definitions(llama PRIVATE STRATA_CONTEXT_PARTIAL_FIXTURE=1)
  add_executable(context-partial-fixture context-partial-fixture.cpp)
  target_compile_features(context-partial-fixture PRIVATE cxx_std_17)
  target_link_libraries(context-partial-fixture PRIVATE llama)
endif()
''')
        with (WORK/'configure.log').open('x') as log:subprocess.run([str(CMAKE),'-S',str(STAGE/'source'),'-B',str(BUILD),'-DSTRATA_CONTEXT_PARTIAL_FIXTURE=ON'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
        with (WORK/'build.log').open('x') as log:subprocess.run([str(CMAKE),'--build',str(BUILD),'--config','Release','--target','context-partial-fixture','-j','2'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
        exe=BUILD/'bin/Release/context-partial-fixture.exe';shutil.copy2(exe,WORK/exe.name);assert all(digest(p)==h for p,h in old['protected_native_inputs'].items())
        receipt.update(state='built_real_CPU_partial_context_fixture_not_recovery',observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),exe=str(WORK/exe.name),exe_sha256=digest(exe),source_sha256={str(p.relative_to(STAGE/'source')).replace('\\','/'):digest(p) for p in (context,cmake,*files)},protected_native_inputs=old['protected_native_inputs'])
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_sha256','protected_native_inputs')},indent=2))


if __name__=='__main__':main()
