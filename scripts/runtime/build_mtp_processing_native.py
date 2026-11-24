"""Actual CPU MTP process/draft/accept recovery on a non-learned synthetic graph."""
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

WORK=ROOT/'model-setup/2026-11-11-mtp-processing-v1'
PRIOR=ROOT/'model-setup/2026-11-11-context-partial-v1'


def patch_vocab_header(text):
    return replace_once(text,'struct llama_vocab {','struct llama_vocab {\n    friend void strata_mtp_fixture_vocab_init(llama_vocab &);')


def patch_abort_observer(text):
    start=text.index('int llama_context::decode(')
    return text[:start]+replace_once(text[start:],'                case GGML_STATUS_ABORTED:      return  2;','''                case GGML_STATUS_ABORTED:
#if defined(STRATA_NATIVE_MTP_PROCESS_FIXTURE)
                    if (strata_partial_probe && strata_partial_probe->context==this) ++strata_partial_probe->aborted_returns;
#endif
                    return 2;''')


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest();source=STAGE/'source';old=json.loads((PRIOR/'build-recovery-v2.json').read_text())
    assert not WORK.exists() and all(digest(source/p)==h for p,h in old['source_sha256'].items()) and all(digest(p)==h for p,h in old['protected_native_inputs'].items())
    prior_result=json.loads((PRIOR/'recovery-result.json').read_text());assert prior_result['exit']==0 and prior_result['job_retired']
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=17*2**30
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks');assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    copies={'runtime/patches/native_cpu_context_checkpoint.hpp':'src/native_cpu_context_checkpoint.hpp','checks/native_mtp_processing_vocab.hpp':'src/native_mtp_processing_vocab.hpp','checks/native_mtp_processing_model.hpp':'common/native_mtp_processing_model.hpp','checks/native_mtp_processing_fixture.hpp':'common/native_mtp_processing_fixture.hpp','checks/mtp_processing_fixture.cpp':'mtp-processing-fixture.cpp','checks/native_context_partial_probe.hpp':'src/native_context_partial_probe.hpp'}
    changes=('src/llama-vocab.h','src/llama-vocab.cpp','src/llama-context.cpp','common/speculative.cpp','CMakeLists.txt',*copies.values())
    inputs=[REPO/'scripts'/p for p in copies]+[Path(__file__),REPO/'scripts/checks/verify_mtp_processing.py',REPO/'scripts/checks/test_mtp_processing.py']
    pins=json.loads((PRIOR/'before-hashes.json').read_text());assert all((digest(p) if Path(p).is_file() else None)==h for p,h in pins.items())
    WORK.mkdir()
    try:
        (WORK/'tmp').mkdir()
        declaration={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'owner':'Actual CPU MTP process/draft/accept and cancellation-refusal qualification','peak_disk_estimate_bytes':2*2**30,'fixture_payload_estimate_bytes':64*2**20,'paths':[str(source/p) for p in changes],'before_source_sha256':{p:digest(source/p) for p in changes if (source/p).exists()},'source_inputs':{str(p):digest(p) for p in inputs},'prior_closeout_sha256':digest(PRIOR/'final-closeout.json'),'scope':'Use real common_speculative_process/draft/accept, native CPU target/draft contexts and registered native CPU sampler. Synthetic16-token table/projection plus token/hidden state input, real Q8 attention/recurrent ops. Test-only empty-vocab initialization; no learned model files. Observe actual existing native abort2 branch without changing return statuses. Process returns false on failed draft catch-up; draft may publish partial proposals despite internal native abort. Explicit group restore must remove partial tokens/distributions and match untouched native controls. No production retry or model action.','safety':'Preserve all214 protected inputs,25 deployed modules/settings/200MB emergencies/precision/context/Q8/MTP/placement/sampling/threads/workloads/replaced paused goal. CPU-only static fixtures; no Vulkan/GPU/shared backend or actual server request recovery claim. Clear only own injected fault. Same2GiB+64MiB fixture admission and exact owned Job controls.','regeneration':'Reuse existing CPU/static build. Preserve prior baseline/recovery/MTP executables, unique failures, original source and receipts. No builds/caches copied into evidence. Empty owned tmp may be removed only after build and native consumers retire.'}
        with (WORK/'declaration.json').open('x') as f:json.dump(declaration,f,indent=2);f.write('\n')
        with (WORK/'before-hashes.json').open('x') as f:json.dump(pins,f,indent=2);f.write('\n')
        for name in changes:
            path=source/name
            if path.exists():shutil.copy2(path,WORK/('before-'+Path(name).name))
        receipt={'state':'preparing','production_feature_selected':False,'runtime_retry_installed':False}
        try:
            for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(WORK/'tmp')
            os.environ['MSBUILDDISABLENODEREUSE']='1'
            header=source/'src/llama-vocab.h';header.write_text(patch_vocab_header(header.read_text(encoding='utf-8')),encoding='utf-8')
            context=source/'src/llama-context.cpp';context.write_text(patch_abort_observer(context.read_text(encoding='utf-8')),encoding='utf-8')
            with (source/'src/llama-vocab.cpp').open('a') as f:f.write('\n#if defined(STRATA_NATIVE_MTP_PROCESS_FIXTURE)\n#include "native_mtp_processing_vocab.hpp"\n#endif\n')
            with (source/'common/speculative.cpp').open('a') as f:f.write('\n#if defined(STRATA_NATIVE_MTP_PROCESS_FIXTURE)\n#include "native_mtp_processing_fixture.hpp"\n#endif\n')
            for src,dst in copies.items():shutil.copy2(REPO/'scripts'/src,source/dst)
            with (source/'CMakeLists.txt').open('a') as f:f.write('''
if (STRATA_NATIVE_MTP_PROCESS_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN OR NOT STRATA_CONTEXT_PARTIAL_FIXTURE)
    message(FATAL_ERROR "MTP processing fixture requires existing CPU/static context fixture")
  endif()
  target_compile_definitions(llama PRIVATE STRATA_NATIVE_MTP_PROCESS_FIXTURE=1)
  target_compile_definitions(llama-common PRIVATE STRATA_NATIVE_MTP_PROCESS_FIXTURE=1)
  add_executable(mtp-processing-fixture mtp-processing-fixture.cpp)
  target_compile_features(mtp-processing-fixture PRIVATE cxx_std_17)
  target_link_libraries(mtp-processing-fixture PRIVATE llama-common server-context vendor::cpp-httplib)
endif()
''')
            with (WORK/'configure.log').open('x') as log:subprocess.run([str(CMAKE),'-S',str(source),'-B',str(BUILD),'-DSTRATA_NATIVE_MTP_PROCESS_FIXTURE=ON'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
            with (WORK/'build.log').open('x') as log:subprocess.run([str(CMAKE),'--build',str(BUILD),'--config','Release','--target','mtp-processing-fixture','-j','2'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
            exe=BUILD/'bin/Release/mtp-processing-fixture.exe';shutil.copy2(exe,WORK/exe.name);receipt.update(state='built_actual_CPU_MTP_processing_fixture_not_live_acceptance',exe=str(WORK/exe.name),exe_sha256=digest(exe))
        except BaseException as error:receipt.update(state='failed',error=str(error));raise
        finally:
            receipt.update(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_sha256={p:digest(source/p) for p in set(old['source_sha256'])|set(changes)},protected_native_inputs=old['protected_native_inputs'])
            with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
        print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_sha256','protected_native_inputs')},indent=2))
    finally:pass


if __name__=='__main__':main()
