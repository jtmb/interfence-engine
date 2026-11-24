"""Incremental CPU group-recovery fixture; preserves the actual partial baseline."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_context_partial_native import BUILD, PRIOR, WORK, patch_cache_header, patch_context_header, patch_wrapper
from build_native_workspace import CMAKE, REPO, STAGE, replace_once


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    old=json.loads((WORK/'build-receipt-v2.json').read_text());mtp=json.loads((PRIOR/'build-receipt-v3.json').read_text())
    assert not (WORK/'build-recovery-v1.json').exists() and not (WORK/'recovery-declaration.json').exists()
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items())
    assert all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert all(digest(STAGE/'source'/p)==h for p,h in mtp['source_sha256'].items() if p not in old['source_sha256'])
    baseline=json.loads((WORK/'baseline-result.json').read_text());assert baseline['exit']==0 and baseline['job_retired'] and digest(old['exe'])==old['exe_sha256']
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=17*2**30
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks');assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    source=STAGE/'source'
    copies={
        'runtime/patches/native_cpu_context_checkpoint.hpp':'src/native_cpu_context_checkpoint.hpp',
        'runtime/patches/native_cpu_context_checkpoint_api.hpp':'src/native_cpu_context_checkpoint_api.hpp',
        'runtime/patches/native_speculative_group_checkpoint.hpp':'common/native_speculative_group_checkpoint.hpp',
        'runtime/patches/native_mtp_control_checkpoint.hpp':'common/native_mtp_control_checkpoint.hpp',
        'checks/native_context_group_fixture.hpp':'common/native_context_group_fixture.hpp',
        'checks/native_context_partial_probe.hpp':'src/native_context_partial_probe.hpp',
        'checks/native_context_partial_fixture.hpp':'src/native_context_partial_fixture.hpp',
        'checks/context_partial_fixture.cpp':'context-partial-fixture.cpp',
    }
    changes=('src/llama-context.h','src/llama-kv-cache.h','src/llama-context.cpp','common/speculative.cpp','CMakeLists.txt',*copies.values())
    inputs=[REPO/'scripts'/p for p in copies]+[Path(__file__),REPO/'scripts/runtime/build_context_partial_native.py',REPO/'scripts/checks/test_context_partial.py',REPO/'scripts/checks/verify_context_partial.py']
    declaration={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'owner':'CPU host context/MTP wrapper/caller result transaction across actual success-then-abort','peak_disk_estimate_bytes':2*2**30,'fixture_payload_estimate_bytes':64*2**20,'paths':[str(source/p) for p in changes],'before_source_sha256':{p:digest(source/p) for p in changes if (source/p).exists()},'new_source_sha256':{str(p):digest(p) for p in inputs},'baseline_executable_sha256':old['exe_sha256'],'scope':'CPU-host only; stage complete raw attention/recurrent tensors, metadata and output backing. Drop derived graphs and swap a fresh allocator, then rebuild on explicit continuation. Group capture publishes identities only after all captures succeed. Cancellation/config/storage/shared/backend/grammar owners refuse. All callbacks checked before non-allocating commit at serialized owner boundary. Synthetic native graph, not learned model, MTP process/draft or server request recovery.','preservation':'No retry route or production activation. No model/profile/Q8/context/MTP/placement/sampling/thread/guard/driver/pagefile/workload/goal changes. Immutable baseline/failure/declarations and protected deployed inputs remain.','regeneration':'Reuse existing CPU static build/dependencies; keep unique failures and baseline executable. No cache/build snapshots. Empty owned tmp only may be cleaned after positive retirement.'}
    with (WORK/'recovery-declaration.json').open('x') as f:json.dump(declaration,f,indent=2);f.write('\n')
    for name in changes:
        path=source/name
        if path.exists():
            backup=WORK/('before-recovery-'+Path(name).name);assert not backup.exists();shutil.copy2(path,backup)
    receipt={'state':'preparing','production_feature_selected':False,'runtime_retry_installed':False}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(WORK/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1'
        for name,patch in (('src/llama-context.h',patch_context_header),('src/llama-kv-cache.h',patch_cache_header),('common/speculative.cpp',patch_wrapper)):
            path=source/name;path.write_text(patch(path.read_text(encoding='utf-8')),encoding='utf-8')
        context=source/'src/llama-context.cpp';context.write_text(replace_once(context.read_text(encoding='utf-8'),'#include "native_context_partial_fixture.hpp"','#include "native_cpu_context_checkpoint.hpp"\n#include "native_context_partial_fixture.hpp"'),encoding='utf-8')
        for src,dst in copies.items():shutil.copy2(REPO/'scripts'/src,source/dst)
        with (source/'CMakeLists.txt').open('a') as f:f.write('''
if (STRATA_CONTEXT_PARTIAL_FIXTURE)
  target_compile_definitions(llama-common PRIVATE STRATA_CONTEXT_GROUP_FIXTURE=1)
  target_link_libraries(context-partial-fixture PRIVATE llama-common server-context vendor::cpp-httplib)
endif()
''')
        with (WORK/'recovery-configure-v1.log').open('x') as log:subprocess.run([str(CMAKE),'-S',str(source),'-B',str(BUILD)],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
        with (WORK/'recovery-build-v1.log').open('x') as log:subprocess.run([str(CMAKE),'--build',str(BUILD),'--config','Release','--target','context-partial-fixture','-j','2'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
        exe=BUILD/'bin/Release/context-partial-fixture.exe';target=WORK/'recovery-context-partial-fixture.exe';assert not target.exists();shutil.copy2(exe,target)
        receipt.update(state='built_CPU_context_group_restore_not_live_acceptance',exe=str(target),exe_sha256=digest(target))
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        receipt.update(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_sha256={p:digest(source/p) for p in set(mtp['source_sha256'])|set(old['source_sha256'])|set(changes)},protected_native_inputs=old['protected_native_inputs'])
        with (WORK/'build-recovery-v1.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_sha256','protected_native_inputs')},indent=2))


if __name__=='__main__':main()
