"""Native sampler clone ownership regression; CPU fixture only, never deploys."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-sampler-owner-v1'
PRIOR=ROOT/'model-setup/2026-11-11-request-launch-v1'
BUILD=PRIOR/'cpu-build'


def patch_clone(text):
    old='''struct common_sampler * common_sampler_clone(common_sampler * gsmpl) {
    return new common_sampler {'''
    text=replace_once(text,old,'''struct common_sampler * common_sampler_clone(common_sampler * gsmpl) {
    auto * result = new common_sampler {''')
    old='''        /* .rng     = */ gsmpl->rng,
    };
}

void common_sampler_copy'''
    return replace_once(text,old,'''        /* .rng     = */ gsmpl->rng,
    };
    result->cur_p.data = gsmpl->cur_p.data ? result->cur.data() : nullptr;
    return result;
}

void common_sampler_copy''')


def patch_slot_fixture(text):
    declaration='''#if defined(STRATA_NATIVE_SLOT_OWNER_FIXTURE)
extern "C" bool strata_test_actual_slot_owners(llama_context *,llama_context *,uint64_t *,size_t);
#endif

'''
    text=replace_once(text,'struct server_context_impl {',declaration+'''struct server_context_impl {
#if defined(STRATA_NATIVE_SLOT_OWNER_FIXTURE)
    friend bool strata_test_actual_slot_owners(llama_context *,llama_context *,uint64_t *,size_t);
#endif''')
    return text+'\n#if defined(STRATA_NATIVE_SLOT_OWNER_FIXTURE)\n#include "native_slot_owner_fixture.hpp"\n#endif\n'


def patch_candidate_views(text):
    marker='struct common_sampler * common_sampler_clone(common_sampler * gsmpl) {'
    helper='''static size_t common_sampler_candidate_offset(const common_sampler * source) {
    if (source->cur_p.data == nullptr) {
        if (source->cur_p.size != 0) throw std::invalid_argument("Null sampler candidate view has nonzero size");
        return 0;
    }
    const auto base = reinterpret_cast<uintptr_t>(source->cur.data());
    const auto data = reinterpret_cast<uintptr_t>(source->cur_p.data);
    if (data < base || (data - base) % sizeof(llama_token_data) != 0) {
        throw std::invalid_argument("Sampler candidate view is not owned storage");
    }
    const size_t offset = (data - base) / sizeof(llama_token_data);
    if (offset > source->cur.size() || source->cur_p.size > source->cur.size() - offset) {
        throw std::invalid_argument("Sampler candidate view exceeds owned storage");
    }
    return offset;
}

'''
    text=replace_once(text,marker,helper+marker+'\n    const size_t offset = common_sampler_candidate_offset(gsmpl);')
    text=replace_once(text,'    result->cur_p.data = gsmpl->cur_p.data ? result->cur.data() : nullptr;',
        '    result->cur_p.data = gsmpl->cur_p.data ? result->cur.data() : nullptr;\n    if (offset != 0) result->cur_p.data += offset;')
    text=replace_once(text,'''    GGML_ASSERT((src->grmr == nullptr) == (dst->grmr == nullptr));''',
        '''    const size_t offset = common_sampler_candidate_offset(src);

    GGML_ASSERT((src->grmr == nullptr) == (dst->grmr == nullptr));''')
    return replace_once(text,'    dst->cur_p.data = src->cur_p.data ? dst->cur.data() : nullptr; // re-point to dst\'s buffer',
        '    dst->cur_p.data = src->cur_p.data ? dst->cur.data() : nullptr;\n    if (offset != 0) dst->cur_p.data += offset;')


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    d=json.loads((WORK/'declaration.json').read_text());old=json.loads((PRIOR/'build-receipt-v3.json').read_text())
    assert all(digest(p)==h for p,h in d['source_inputs'].items())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items())
    assert all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+d['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    sampling=STAGE/'source/common/sampling.cpp';spec=STAGE/'source/common/speculative.cpp';cmake=STAGE/'source/CMakeLists.txt'
    for p in (sampling,spec,cmake):
        backup=WORK/('before-'+p.name);assert not backup.exists();shutil.copy2(p,backup)
    files=[];receipt={'state':'preparing_unfixed_native_regression','model_loaded':False,'production_feature_selected':False}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1'
        for name,target in (('native_sampler_owner_fixture.hpp','common/native_sampler_owner_fixture.hpp'),('native_mtp_owner_fixture.hpp','common/native_mtp_owner_fixture.hpp'),('sampler_owner_fixture.cpp','sampler-owner-fixture.cpp')):
            dest=STAGE/'source'/target;assert not dest.exists();shutil.copy2(REPO/'scripts/checks'/name,dest);files.append(dest)
        with sampling.open('a',encoding='utf-8') as f:f.write('\n#if defined(STRATA_NATIVE_SAMPLER_OWNER_FIXTURE)\n#include "native_sampler_owner_fixture.hpp"\n#endif\n')
        with spec.open('a',encoding='utf-8') as f:f.write('\n#if defined(STRATA_NATIVE_SAMPLER_OWNER_FIXTURE)\n#include "native_mtp_owner_fixture.hpp"\n#endif\n')
        with cmake.open('a') as f:f.write('''
if (STRATA_NATIVE_SAMPLER_OWNER_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN)
    message(FATAL_ERROR "Sampler owner fixture requires CPU static build")
  endif()
  target_compile_definitions(llama-common PRIVATE STRATA_NATIVE_SAMPLER_OWNER_FIXTURE=1)
  target_include_directories(llama-common PRIVATE ${PROJECT_SOURCE_DIR}/src ${PROJECT_SOURCE_DIR}/tools/server)
  add_executable(sampler-owner-fixture sampler-owner-fixture.cpp)
  target_link_libraries(sampler-owner-fixture PRIVATE llama-common)
  target_compile_features(sampler-owner-fixture PRIVATE cxx_std_17)
endif()
''')
        with (WORK/'configure.log').open('x') as log:subprocess.run([str(CMAKE),'-S',str(STAGE/'source'),'-B',str(BUILD),'-DSTRATA_NATIVE_SAMPLER_OWNER_FIXTURE=ON'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
        with (WORK/'baseline-build.log').open('x') as log:subprocess.run([str(CMAKE),'--build',str(BUILD),'--config','Release','--target','sampler-owner-fixture','-j','2'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
        exe=BUILD/'bin/Release/sampler-owner-fixture.exe';shutil.copy2(exe,WORK/'baseline-sampler-owner-fixture.exe')
        assert all(digest(p)==h for p,h in old['protected_native_inputs'].items())
        receipt.update(state='built_unfixed_CPU_regression_not_executed',observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),exe=str(WORK/'baseline-sampler-owner-fixture.exe'),exe_sha256=digest(exe),
            source_sha256={str(p.relative_to(STAGE/'source')).replace('\\','/'):digest(p) for p in (sampling,spec,cmake,*files)},protected_native_inputs=old['protected_native_inputs'],candidate_patch_applied=False)
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'baseline-build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_sha256','protected_native_inputs')},indent=2))


if __name__=='__main__':main()
