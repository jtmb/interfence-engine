"""Explicit MTP driver-control checkpoint adapter; no post-submit recovery routing."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-mtp-control-checkpoint-v1'
PRIOR=ROOT/'model-setup/2026-11-11-sampler-owner-v1'
BUILD=ROOT/'model-setup/2026-11-11-request-launch-v1/cpu-build'


def patch_sampler(text):
    text=replace_once(text,'''    auto * result = new common_sampler {
        /* .params  = */ gsmpl->params,
        /* .grmr    = */ llama_sampler_clone(gsmpl->grmr),
        /* .rbudget = */ llama_sampler_clone(gsmpl->rbudget),
        /* .chain   = */ llama_sampler_clone(gsmpl->chain),''','''    llama_sampler_ptr grammar(llama_sampler_clone(gsmpl->grmr));
    llama_sampler_ptr budget(llama_sampler_clone(gsmpl->rbudget));
    llama_sampler_ptr chain(llama_sampler_clone(gsmpl->chain));
    auto * result = new common_sampler {
        /* .params  = */ gsmpl->params,
        /* .grmr    = */ grammar.get(),
        /* .rbudget = */ budget.get(),
        /* .chain   = */ chain.get(),''')
    text=replace_once(text,'    result->cur_p.data = gsmpl->cur_p.data ? result->cur.data() : nullptr;',
        '    grammar.release();budget.release();chain.release();\n    result->cur_p.data = gsmpl->cur_p.data ? result->cur.data() : nullptr;')
    return text+'''\n#include "native_sampler_checkpoint.hpp"
#if defined(STRATA_NATIVE_MTP_CONTROL_CHECKPOINT_FIXTURE)
#define STRATA_SAMPLER_CHECKPOINT_TEST 1
#include "native_mtp_control_checkpoint_fixture.hpp"
#undef STRATA_SAMPLER_CHECKPOINT_TEST
#endif
'''


def patch_sampling_header(text):
    return text+'\n// Explicit host-control snapshot; visible bytes exclude opaque sampler allocations.\ncommon_sampler_ptr common_sampler_checkpoint_clone(common_sampler *,size_t,std::string &,size_t * used);\n'


def patch_native_chain(text):
    text=replace_once(text,'#include <numeric>','#include <numeric>\n#include <memory>')
    old='''    auto * result = llama_sampler_chain_init(chain_src->params);

    for (const auto & smpl : chain_src->samplers) {
        llama_sampler_chain_add(result, llama_sampler_clone(smpl.ptr));
    }

    return result;'''
    new='''    std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)> result(llama_sampler_chain_init(chain_src->params), llama_sampler_free);

    for (const auto & smpl : chain_src->samplers) {
        std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)> child(llama_sampler_clone(smpl.ptr), llama_sampler_free);
        llama_sampler_chain_add(result.get(), child.get());
        child.release();
    }

    return result.release();'''
    return replace_once(text,old,new)


def exception_policy_cmake():
    return '''
# Clone callbacks can throw through the C API; keep C++ owner unwinding enabled.
if (MSVC)
  target_compile_options(llama PRIVATE /EHc-)
  target_compile_options(llama-common PRIVATE /EHc-)
endif()
'''


def patch_speculative(text):
    at=text.index('struct common_speculative_impl_draft_mtp :');end=text.index('struct common_speculative_impl_ngram_simple :',at)
    body=text[at:end]
    body=replace_once(body,'    common_batch batch;','''    common_batch batch;
    std::shared_ptr<int> checkpoint_identity;
    uint64_t checkpoint_lease=0;
    std::shared_ptr<std::vector<std::vector<float>>> checkpoint_batch_inputs;
    std::shared_ptr<std::vector<std::string>> checkpoint_config_patterns;''')
    body=replace_once(body,'    void begin(llama_seq_id seq_id, const llama_tokens & prompt) override {',
        '    void begin(llama_seq_id seq_id, const llama_tokens & prompt) override {\n        checkpoint_identity.reset();checkpoint_lease=0;')
    body+='\n#include "native_mtp_control_checkpoint.hpp"\n\n'
    return text[:at]+body+text[end:]+'\n#if defined(STRATA_NATIVE_MTP_CONTROL_CHECKPOINT_FIXTURE)\n#include "native_mtp_control_checkpoint_fixture.hpp"\n#endif\n'


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    declaration=json.loads((WORK/'declaration.json').read_text());old=json.loads((PRIOR/'candidate-sliced-build-receipt.json').read_text())
    assert all(digest(p)==h for p,h in declaration['source_inputs'].items())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items()) and all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    s=ControllerAPI().request('GET','/v1/status');assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight']
    common=STAGE/'source/common';sampling=common/'sampling.cpp';header=common/'sampling.h';spec=common/'speculative.cpp';cmake=STAGE/'source/CMakeLists.txt';native=STAGE/'source/src/llama-sampler.cpp'
    for p in (sampling,header,spec,cmake,native):
        backup=WORK/('before-'+p.name);assert not backup.exists();shutil.copy2(p,backup)
    receipt={'state':'preparing','model_loaded':False,'production_feature_selected':False,'post_submit_recovery_installed':False};copies=[]
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1'
        sampling.write_text(patch_sampler(sampling.read_text(encoding='utf-8')),encoding='utf-8');header.write_text(patch_sampling_header(header.read_text(encoding='utf-8')),encoding='utf-8');spec.write_text(patch_speculative(spec.read_text(encoding='utf-8')),encoding='utf-8')
        native.write_text(patch_native_chain(native.read_text(encoding='utf-8')),encoding='utf-8')
        for name in ('native_sampler_checkpoint.hpp','native_mtp_control_checkpoint.hpp'):
            target=common/name;assert not target.exists();shutil.copy2(REPO/'scripts/runtime/patches'/name,target);copies.append(target)
        for name,target in (('native_mtp_control_checkpoint_fixture.hpp',common/'native_mtp_control_checkpoint_fixture.hpp'),('mtp_control_checkpoint_fixture.cpp',STAGE/'source/mtp-control-checkpoint-fixture.cpp')):
            assert not target.exists();shutil.copy2(REPO/'scripts/checks'/name,target);copies.append(target)
        with cmake.open('a') as f:f.write(exception_policy_cmake()+'''
if (STRATA_NATIVE_MTP_CONTROL_CHECKPOINT_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN)
    message(FATAL_ERROR "MTP control checkpoint fixture requires CPU static build")
  endif()
  target_compile_definitions(llama-common PRIVATE STRATA_NATIVE_MTP_CONTROL_CHECKPOINT_FIXTURE=1)
  add_executable(mtp-control-checkpoint-fixture mtp-control-checkpoint-fixture.cpp)
  target_link_libraries(mtp-control-checkpoint-fixture PRIVATE server-context vendor::cpp-httplib)
  target_compile_features(mtp-control-checkpoint-fixture PRIVATE cxx_std_17)
endif()
''')
        with (WORK/'configure.log').open('x') as log:subprocess.run([str(CMAKE),'-S',str(STAGE/'source'),'-B',str(BUILD),'-DSTRATA_NATIVE_MTP_CONTROL_CHECKPOINT_FIXTURE=ON'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
        with (WORK/'build.log').open('x') as log:subprocess.run([str(CMAKE),'--build',str(BUILD),'--config','Release','--target','mtp-control-checkpoint-fixture','-j','2'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
        exe=BUILD/'bin/Release/mtp-control-checkpoint-fixture.exe';shutil.copy2(exe,WORK/exe.name)
        assert all(digest(p)==h for p,h in old['protected_native_inputs'].items())
        receipt.update(state='built_MTP_host_control_checkpoint_not_context_recovery',observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),exe=str(WORK/exe.name),exe_sha256=digest(exe),
            source_sha256={str(p.relative_to(STAGE/'source')).replace('\\','/'):digest(p) for p in (sampling,header,spec,cmake,native,*copies)},protected_native_inputs=old['protected_native_inputs'])
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_sha256','protected_native_inputs')},indent=2))


if __name__=='__main__':main()
