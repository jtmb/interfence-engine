"""Opt-in pre-prepare pressure gate and CPU-only native queue/HTTP qualification."""
import datetime
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-request-pressure-v1'
PRIOR=ROOT/'model-setup/2026-11-11-sparse-backing-v1'


def patch_context(text):
    text=replace_once(text,'#include "server-queue.h"','#include "server-queue.h"\n#include "server_request_pressure.hpp"')
    text=replace_once(text,'    std::vector<server_slot> slots;','    std::vector<server_slot> slots;\n    server_request_pressure request_pressure;')
    marker='    void update_slots() {'
    text=replace_once(text,marker,'''    bool pressure_before_prepare() {
        if (!server_request_pressure::enabled()) return false;
        const bool active=std::any_of(slots.begin(),slots.end(),[](const server_slot & slot) {return slot.is_processing() && !slot.audio_wait;});
        return request_pressure.defer(active,server_observe_pressure(),[&]() {
            llama_synchronize(ctx_tgt);if (ctx_dft) llama_synchronize(ctx_dft);
        },[&]() {queue_tasks.wait_for_tasks(50);},[&]() {
            server_task next(SERVER_TASK_TYPE_NEXT_RESPONSE);next.id=queue_tasks.get_new_id();queue_tasks.post(std::move(next));
        });
    }

'''+marker+'\n        if (pressure_before_prepare()) return;')
    marker='''                        if (slot.task && slot.task->id == task.id_target) {
                            slot.release();'''
    return replace_once(text,marker,'''                        if (slot.task && slot.task->id == task.id_target) {
                            if (server_request_pressure::enabled()) {
                                llama_synchronize(ctx_tgt);if (ctx_dft) llama_synchronize(ctx_dft);
                            }
                            slot.release();''')


def patch_queue_header(text):
    marker='    // end the start_loop routine\n    void terminate();'
    return replace_once(text,marker,marker+'\n\n    // Wake on a queued task or shutdown; never consume tasks on the waiting thread.\n    void wait_for_tasks(int milliseconds);')


def patch_queue(text):
    marker='void server_queue::terminate() {'
    return replace_once(text,marker,'''void server_queue::wait_for_tasks(int milliseconds) {
    if (milliseconds<0 || milliseconds>1000) throw std::invalid_argument("Bounded queue wait required");
    std::unique_lock<std::mutex> lock(mutex_tasks);
    condition_tasks.wait_for(lock,std::chrono::milliseconds(milliseconds),[&]() {return !running || !queue_tasks.empty();});
}

'''+marker)


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    declaration=json.loads((WORK/'declaration-v2.json').read_text());old=json.loads((PRIOR/'build-receipt.json').read_text())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items()) and all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert all(digest(p)==h for p,h in declaration['source_inputs'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    base=STAGE/'source/tools/server';context=base/'server-context.cpp';queue=base/'server-queue.cpp';qh=base/'server-queue.h';cmake=STAGE/'source/CMakeLists.txt'
    for p in (context,queue,qh,cmake):
        backup=WORK/('before-'+p.name);assert not backup.exists();shutil.copy2(p,backup)
    receipt={'state':'preparing','model_loaded':False,'production_runtime_changed':False}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1';context.write_text(patch_context(context.read_text()));queue.write_text(patch_queue(queue.read_text()));qh.write_text(patch_queue_header(qh.read_text()))
        header=base/'server_request_pressure.hpp';shutil.copy2(REPO/'scripts/runtime/patches/server_request_pressure.hpp',header)
        fixture=STAGE/'source/request-pressure-fixture.cpp';shutil.copy2(REPO/'scripts/checks/request_pressure_fixture.cpp',fixture)
        # Reuse the native server's actual component library without server/UI binaries.
        component=base/'CMakeLists.txt';fragment=component.read_text().split('# llama-server-impl:',1)[0]
        fragment=re.sub(r'(?m)^    (server-[a-z-]+\.(?:cpp|h))$',r'    ${PROJECT_SOURCE_DIR}/tools/server/\1',fragment)
        fragment=fragment.replace('${CMAKE_CURRENT_SOURCE_DIR}', '${PROJECT_SOURCE_DIR}/tools/server').replace('PRIVATE ../mtmd','PRIVATE ${PROJECT_SOURCE_DIR}/tools/mtmd')
        local=base/'request-pressure-components.cmake';local.write_text(fragment)
        with cmake.open('a') as f:f.write('''
if (NOT TARGET mtmd)
  add_subdirectory(tools/mtmd)
endif()
include(tools/server/request-pressure-components.cmake)
add_executable(request-pressure-fixture request-pressure-fixture.cpp)
target_include_directories(request-pressure-fixture PRIVATE tools/server tools/mtmd vendor/cpp-httplib)
target_link_libraries(request-pressure-fixture PRIVATE server-context vendor::cpp-httplib)
if (WIN32)
  target_link_libraries(server-context PUBLIC psapi)
  target_link_libraries(request-pressure-fixture PRIVATE ws2_32)
endif()
target_compile_features(request-pressure-fixture PRIVATE cxx_std_17)
''')
        with (WORK/'build.log').open('x') as log:r=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),'--config','Release','--target','request-pressure-fixture','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=900)
        if r.returncode:raise RuntimeError('Native request pressure build failed; source/log preserved')
        assert all(digest(p)==h for p,h in old['protected_native_inputs'].items()),'Inference runtime must not change in CPU boundary stage'
        exe=STAGE/'build/bin/Release/request-pressure-fixture.exe';shutil.copy2(exe,WORK/exe.name)
        receipt.update(state='built_CPU_boundary_not_live_HTTP_or_model_qualified',observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),exe=str(WORK/exe.name),exe_sha256=digest(exe),
            source_sha256={str(p.relative_to(STAGE/'source')).replace('\\','/'):digest(p) for p in (context,queue,qh,header,cmake,fixture,local)},
            protected_native_inputs=old['protected_native_inputs'],runtime_directory=str(STAGE/'runtime'),known_pre_submit_pressure_gate=True,
            post_submit_minus2_or_abort2_recovery_qualified=False,production_feature_selected=False,
            fixture_dependencies={str(p):digest(p) for p in (STAGE/'build/bin/Release').glob('*.dll')})
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('protected_native_inputs','source_sha256')},indent=2))


if __name__=='__main__':main()
