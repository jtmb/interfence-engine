"""Incremental launch admission; never rerun the earlier pressure-stage builder."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-request-launch-v1'
PRIOR=ROOT/'model-setup/2026-11-11-request-pressure-v1'


def patch_context(text):
    marker='''                    // special case: if input is provided via CLI, tokenize it first'''
    text=replace_once(text,marker,'''                    if (server_request_pressure::enabled() && !request_pressure.admit(server_observe_pressure())) {
                        queue_tasks.defer(std::move(task));
                        break;
                    }

'''+marker)
    old='''        return request_pressure.defer(active,server_observe_pressure(),[&]() {
            llama_synchronize(ctx_tgt);if (ctx_dft) llama_synchronize(ctx_dft);
        },[&]() {queue_tasks.wait_for_tasks(50);},[&]() {
            server_task next(SERVER_TASK_TYPE_NEXT_RESPONSE);next.id=queue_tasks.get_new_id();queue_tasks.post(std::move(next));
        });'''
    new='''        const bool pending=queue_tasks.queue_tasks_deferred_size()>0;
        if (request_pressure.defer(active || pending,server_observe_pressure(),[&]() {
            llama_synchronize(ctx_tgt);if (ctx_dft) llama_synchronize(ctx_dft);
        },[&]() {queue_tasks.wait_for_tasks(50);},[&]() {
            server_task next(SERVER_TASK_TYPE_NEXT_RESPONSE);next.id=queue_tasks.get_new_id();queue_tasks.post(std::move(next));
        })) return true;
        if (pending) {
            queue_tasks.pop_deferred_task(-1);
            if (!active) return true;
        }
        return false;'''
    return replace_once(text,old,new)


def patch_queue(text):
    marker='''        server_task task = std::move(queue_tasks.front());
        queue_tasks.pop_front();
        lock.unlock();'''
    return replace_once(text,marker,'''        server_task task = std::move(queue_tasks.front());
        queue_tasks.pop_front();
        // A popped request may defer after cancellation was posted.
        if (task.type == SERVER_TASK_TYPE_CANCEL) {
            cleanup_pending_task(task.id_target);
        }
        lock.unlock();''')


def run():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    declaration=json.loads((WORK/'declaration.json').read_text());old=json.loads((PRIOR/'build-receipt-v4.json').read_text())
    assert all(digest(p)==h for p,h in declaration['source_inputs'].items())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items())
    assert all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    base=STAGE/'source/tools/server';context=base/'server-context.cpp';queue=base/'server-queue.cpp';cmake=STAGE/'source/CMakeLists.txt'
    fixture=STAGE/'source/request-launch-fixture.cpp';state=STAGE/'source/request_native_state_fixture.hpp'
    for p in (context,queue,cmake):
        backup=WORK/('before-'+p.name);assert not backup.exists();shutil.copy2(p,backup)
    assert not fixture.exists() and not state.exists()
    receipt={'state':'preparing','model_loaded':False,'production_feature_selected':False}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1'
        context.write_text(patch_context(context.read_text()));queue.write_text(patch_queue(queue.read_text()))
        shutil.copy2(REPO/'scripts/checks/request_launch_fixture.cpp',fixture)
        shutil.copy2(REPO/'scripts/checks/request_native_state_fixture.hpp',state)
        with cmake.open('a') as f:f.write('''
if (STRATA_REQUEST_NATIVE_STATE_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN)
    message(FATAL_ERROR "Native-state fixture requires CPU static build")
  endif()
  add_executable(request-launch-fixture request-launch-fixture.cpp)
  target_include_directories(request-launch-fixture PRIVATE src tools/server tools/mtmd vendor/cpp-httplib)
  target_link_libraries(request-launch-fixture PRIVATE server-context vendor::cpp-httplib)
  target_compile_features(request-launch-fixture PRIVATE cxx_std_17)
  if (WIN32)
    target_link_libraries(request-launch-fixture PRIVATE ws2_32 psapi)
  endif()
endif()
''')
        build=WORK/'cpu-build'
        configure=[str(CMAKE),'-S',str(STAGE/'source'),'-B',str(build),'-G','Visual Studio 17 2022','-A','x64',
            '-DBUILD_SHARED_LIBS=OFF','-DGGML_VULKAN=OFF','-DGGML_NATIVE=OFF','-DGGML_CPU_ALL_VARIANTS=OFF',
            '-DLLAMA_BUILD_COMMON=ON','-DLLAMA_BUILD_TESTS=OFF','-DLLAMA_BUILD_EXAMPLES=OFF','-DLLAMA_BUILD_TOOLS=OFF',
            '-DLLAMA_BUILD_SERVER=OFF','-DLLAMA_BUILD_APP=OFF','-DLLAMA_OPENSSL=OFF','-DLLAMA_CURL=OFF',
            '-DLLAMA_BUILD_UI=OFF','-DSTRATA_REQUEST_NATIVE_STATE_FIXTURE=ON']
        with (WORK/'configure.log').open('x') as log:subprocess.run(configure,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
        with (WORK/'build.log').open('x') as log:subprocess.run([str(CMAKE),'--build',str(build),'--config','Release','--target','request-launch-fixture','-j','2'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=1200)
        assert all(digest(p)==h for p,h in old['protected_native_inputs'].items())
        exe=build/'bin/Release/request-launch-fixture.exe'
        receipt.update(state='built_CPU_native_state_boundary_not_model_acceptance',observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            exe=str(exe),exe_sha256=digest(exe),protected_native_inputs=old['protected_native_inputs'],
            source_sha256={str(p.relative_to(STAGE/'source')).replace('\\','/'):digest(p) for p in (context,queue,cmake,fixture,state)},
            CPU_static_build=True,post_submit_rollback_qualified=False,MTP_carryover_qualified=False)
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_sha256','protected_native_inputs')},indent=2))


if __name__=='__main__':run()
