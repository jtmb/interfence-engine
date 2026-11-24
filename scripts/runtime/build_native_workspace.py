"""Side-by-side Vulkan workspace telemetry/trim build; never install or load a model."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(r'D:\Codex\strata')
WORK = ROOT/'model-setup/2026-11-10-native-workspace-v1'
STAGE = ROOT/'model-console/native-workspace-v1'
ORIGINAL = ROOT/'model-console/expert-stream-pageable-build'
REPO = Path(__file__).resolve().parents[2]
VS = Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools')
CMAKE = VS/'Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Pinned native hook differs: '+old[:100])
    return text.replace(old, new)


def patch_source(source):
    base = source/'ggml/src/ggml-vulkan'
    changes = {}
    path = base/'ggml-vulkan-types.h'
    text = path.read_text()
    text = replace_once(text, '#pragma once', '#pragma once\n#include "native_workspace_policy.hpp"')
    text = replace_once(text, 'struct vk_buffer_struct {', '''struct vk_buffer_struct {
    uint64_t workspace_allocation_bytes = 0;
    uint64_t workspace_allocation_id = 0;
    uint32_t workspace_memory_type = UINT32_MAX;
    uint32_t workspace_heap = UINT32_MAX;
    bool workspace_imported = false;''')
    text = replace_once(text, 'struct ggml_backend_vk_context {', '''struct ggml_backend_vk_context {
    native_workspace::state workspace_control_state;''')
    path.write_text(text)
    changes[str(path.relative_to(source))] = digest(path)
    path = base/'ggml-vulkan-buffers.cpp'
    text = path.read_text()
    old = 'buf->device_memory = device->device.allocateMemory({ size, memory_type_idx, &import_info });'
    text = replace_once(text, old, old+'''
            buf->workspace_allocation_bytes = size;
            buf->workspace_memory_type = memory_type_idx;
            buf->workspace_heap = mem_props.memoryTypes[memory_type_idx].heapIndex;
            buf->workspace_imported = true;''')
    old = 'buf->device_memory = device->device.allocateMemory({ mem_req.size, *mtype_it, &mem_flags_info });'
    text = replace_once(text, old, old+'''
                    buf->workspace_allocation_bytes = mem_req.size;
                    buf->workspace_memory_type = *mtype_it;
                    buf->workspace_heap = mem_props.memoryTypes[*mtype_it].heapIndex;''')
    text = replace_once(text, '    device->memory_logger->log_allocation(buf, size);', '''    static std::atomic<uint64_t> next_workspace_id{1};
    buf->workspace_allocation_id = next_workspace_id.fetch_add(1);
    device->memory_logger->log_allocation(buf, size);''')
    path.write_text(text)
    changes[str(path.relative_to(source))] = digest(path)
    path = base/'ggml-vulkan.cpp'
    text = path.read_text()
    text = replace_once(text, 'static void ggml_backend_vk_synchronize(ggml_backend_t backend) {',
        '#include "native_workspace_vulkan.hpp"\n\nstatic void ggml_backend_vk_synchronize(ggml_backend_t backend) {')
    text = replace_once(text, '''    ggml_vk_synchronize(ctx);

    ggml_vk_graph_cleanup(ctx);
}

bool ggml_vk_is_empty''', '''    ggml_vk_synchronize(ctx);

    ggml_vk_graph_cleanup(ctx);
    strata_workspace_checkpoint(ctx, false);
}

bool ggml_vk_is_empty''')
    text = replace_once(text, 'static const struct ggml_backend_reg_i ggml_backend_vk_reg_i = {', '''static void * strata_workspace_get_proc(ggml_backend_reg_t, const char * name) {
    if (name && std::strcmp(name, "strata_workspace_control_v1") == 0)
        return reinterpret_cast<void *>(strata_workspace_control_v1);
    return nullptr;
}

static const struct ggml_backend_reg_i ggml_backend_vk_reg_i = {''')
    text = replace_once(text, '    /* .get_proc_address = */ NULL,',
                        '    /* .get_proc_address = */ strata_workspace_get_proc,')
    path.write_text(text)
    changes[str(path.relative_to(source))] = digest(path)
    for name in ('native_workspace_policy.hpp', 'native_workspace_vulkan.hpp'):
        shutil.copy2(REPO/'scripts/runtime/patches'/name, base/name)
        changes[str((base/name).relative_to(source))] = digest(base/name)
    return changes


def main():
    declaration = json.loads((WORK/'declaration.json').read_text())
    assert not STAGE.exists() and str(STAGE) in declaration['generated_paths']
    assert shutil.disk_usage('C:\\').free >= 15*2**30
    assert shutil.disk_usage('D:\\').free >= 15*2**30+declaration['stage_estimate_bytes']
    prior = ROOT/'model-setup/2026-11-10-recovery-accounting-v1/native-allocation-audit.json'
    audit = json.loads(prior.read_text())
    assert all(digest(ORIGINAL/'source'/name) == expected for name,expected in audit['read_only_source_hashes'].items())
    portable = WORK/'portable'
    assert all((portable/name).is_file() for name in ('Bin/glslc.exe','Lib/vulkan-1.lib','Include/vulkan/vulkan.hpp'))
    STAGE.mkdir()
    receipt = dict(state='preparing', installed_runtime_unchanged=True, model_loaded=False,
                   owner='Native workspace measurement and guarded reclamation',
                   observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
    try:
        temp = STAGE/'tmp'
        temp.mkdir()
        for key in ('TEMP','TMP','TMPDIR'): os.environ[key] = str(temp)
        os.environ['VULKAN_SDK'] = str(portable)
        os.environ['MSBUILDDISABLENODEREUSE'] = '1'
        source = STAGE/'source'
        shutil.copytree(ORIGINAL/'source',source,
            ignore=shutil.ignore_patterns('.git','build','node_modules','__pycache__'))
        receipt['patched_source_sha256'] = patch_source(source)
        policy_test = source/'native-workspace-policy-test.cpp'
        shutil.copy2(REPO/'scripts/checks/native_workspace_policy_test.cpp', policy_test)
        probe = source/'native-workspace-probe.cpp'
        shutil.copy2(REPO/'scripts/checks/native_workspace_probe.cpp', probe)
        with (source/'CMakeLists.txt').open('a') as stream:
            stream.write('''
add_executable(native-workspace-policy-test native-workspace-policy-test.cpp)
target_include_directories(native-workspace-policy-test PRIVATE ggml/src/ggml-vulkan)
target_compile_features(native-workspace-policy-test PRIVATE cxx_std_17)
add_executable(native-workspace-probe native-workspace-probe.cpp)
target_link_libraries(native-workspace-probe PRIVATE ggml-base ggml)
target_compile_features(native-workspace-probe PRIVATE cxx_std_17)
''')
        configure=[str(CMAKE),'-S',str(source),'-B',str(STAGE/'build'),'-G','Visual Studio 17 2022','-A','x64',
            '-DBUILD_SHARED_LIBS=ON','-DGGML_BACKEND_DL=ON','-DGGML_NATIVE=OFF',
            '-DGGML_VULKAN=ON','-DGGML_CPU=OFF','-DGGML_RPC=OFF','-DLLAMA_BUILD_TESTS=OFF',
            '-DLLAMA_BUILD_EXAMPLES=OFF','-DLLAMA_BUILD_SERVER=OFF','-DLLAMA_BUILD_TOOLS=OFF',
            '-DLLAMA_CURL=OFF','-DGGML_OPENMP=OFF',
            '-DSPIRV-Headers_DIR='+str(portable/'Lib/cmake/SPIRV-Headers')]
        build=[str(CMAKE),'--build',str(STAGE/'build'),'--config','Release','--target',
            'ggml-vulkan','native-workspace-policy-test','native-workspace-probe','-j','2']
        receipt.update(configure=configure,build=build,state='building')
        for label, command in (('configure',configure),('build',build)):
            with (WORK/(label+'.log')).open('x') as log:
                result=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=3600)
            if result.returncode: raise RuntimeError(label+' failed; original evidence retained')
        policy=STAGE/'build/bin/Release/native-workspace-policy-test.exe'
        tested=subprocess.run([str(policy)],capture_output=True,text=True,timeout=30)
        with (WORK/'native-policy-tests.log').open('x') as log:log.write(tested.stdout+tested.stderr)
        if tested.returncode: raise RuntimeError('Native policy/ownership CPU tests failed')
        runtime=STAGE/'runtime'
        runtime.mkdir()
        original=json.loads((ORIGINAL/'build-receipt.json').read_text())
        for entry in original['files']:
            path=ORIGINAL/'runtime'/entry['name']
            if digest(path)!=entry['sha256']:raise RuntimeError('Original native runtime changed')
            shutil.copy2(path,runtime/path.name)
        shutil.copy2(STAGE/'build/bin/Release/ggml-vulkan.dll',runtime/'ggml-vulkan.dll')
        shutil.copy2(STAGE/'build/bin/Release/native-workspace-probe.exe',runtime/'native-workspace-probe.exe')
        receipt.update(state='built_not_model_qualified',native_policy_cpu_tests=True,
            runtime_directory=str(runtime),output_owner_root=str(STAGE),
            files=[dict(name=p.name,bytes=p.stat().st_size,sha256=digest(p)) for p in sorted(runtime.iterdir())],
            unchanged_original_native_files=True,changes='Only side-by-side Vulkan DLL plus diagnostic fixture; no shader-source, model/profile/context/cache/placement/MTP/threads changes.')
    except BaseException as error:
        receipt.update(state='failed',error=str(error))
        raise
    finally:
        with (WORK/'build-receipt.json').open('x') as stream:json.dump(receipt,stream,indent=2);stream.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('files','configure','build','patched_source_sha256')},indent=2))


if __name__=='__main__': main()
