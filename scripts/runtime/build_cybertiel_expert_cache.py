"""Build an isolated mapped-expert working-set candidate; never load a model or install it."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

ROOT=Path(r'D:\Codex\strata\model-console\expert-cache-clang-build')
PINNED=ROOT.parent/'loader-build'
COMMIT='abb76ab380c7f3f731e365a859fb4cc64e939bb8'
SOURCE=Path(__file__).resolve().parents[2]
VS=Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools')
CMAKE=VS/'Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe'

HOOK=r'''
static void cybertiel_release_completed_experts(ggml_backend_cpu_context * cpu, ggml_cgraph * graph) {
#ifdef _WIN32
    static const size_t budget = [] {
        const char * value = std::getenv("GGML_CPU_EXPERT_RESIDENT_MIB");
        if (!value) return size_t(0);
        char * end = nullptr;
        unsigned long mib = std::strtoul(value, &end, 10);
        return !*value || *end || mib < 1 || mib > 16384 ? size_t(0) : size_t(mib)*1024*1024;
    }();
    if (!budget) return;
    if (!cpu->expert_cache) {
        cpu->expert_cache.reset(new cybertiel_mapped_expert_cache(budget));
        std::fprintf(stderr,"cybertiel mapped expert cache enabled: budget=%zu bytes\n",budget);
    }
    for (int n=0;n<ggml_graph_n_nodes(graph);++n) {
        const ggml_tensor * node=ggml_graph_node(graph,n);
        if (node->op != GGML_OP_MUL_MAT_ID) continue;
        const ggml_tensor * weights=node->src[0], * ids=node->src[2];
        static int reported=0;
        if (reported<2 && weights && ids) {
            ++reported;
            std::fprintf(stderr,"cybertiel mapped expert op: name=%s experts=%lld ids=%lld,%lld,%lld,%lld\n",
                weights->name,(long long)weights->ne[2],(long long)ids->ne[0],(long long)ids->ne[1],
                (long long)ids->ne[2],(long long)ids->ne[3]);
        }
        if (!weights || !ids || !weights->data || !ids->data || ids->type != GGML_TYPE_I32 ||
                weights->ne[2]<1 || weights->ne[2]>512 || weights->ne[3]!=1 ||
                ids->ne[2]!=1 || ids->ne[3]!=1 ||
                (!std::strstr(weights->name,".ffn_gate_exps.weight") &&
                 !std::strstr(weights->name,".ffn_up_exps.weight"))) continue;
        bool seen[512]{};
        for (int64_t row=0;row<ids->ne[1];++row) for (int64_t k=0;k<ids->ne[0];++k) {
            int32_t expert;
            std::memcpy(&expert,(const char *)ids->data+row*ids->nb[1]+k*ids->nb[0],sizeof(expert));
            if (expert<0 || expert>=weights->ne[2] || seen[expert]) continue;
            seen[expert]=true;
            cpu->expert_cache->touch((const char *)weights->data+size_t(expert)*weights->nb[2],weights->nb[2]);
        }
    }
#else
    GGML_UNUSED(cpu); GGML_UNUSED(graph);
#endif
}
'''

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    if os.name!='nt':raise RuntimeError('Windows build only')
    for drive in ('C:\\','D:\\'):
        if shutil.disk_usage(drive).free < 17*2**30:raise RuntimeError('15GiB floor plus 2GiB stage unavailable')
    archive=PINNED/'source.tar.gz'
    if digest(archive)!='2e7b15ac1b42a02c0c5256f3268b312cae60d2ad7b98354ccb567a7182ffeb33':
        raise RuntimeError('Pinned source archive differs')
    ROOT.mkdir(exist_ok=False)
    receipt={'owner':'CyberTiel mapped-expert candidate','peak_stage_estimate_bytes':2*2**30,
        'regeneration':str(Path(__file__).resolve()),'protected_inputs':[str(PINNED),str(archive)],
        'installed_runtime_unchanged':True,'commit':COMMIT,'state':'building'}
    try:
        (ROOT/'owner.json').write_text(json.dumps(receipt,indent=2)+'\n')
        tmp=ROOT/'tmp';tmp.mkdir()
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(tmp)
        os.environ['MSBUILDDISABLENODEREUSE']='1'
        parent=ROOT/'source';parent.mkdir()
        with tarfile.open(archive) as tar:
            for item in tar.getmembers():
                if '/tools/ui/' in item.name:continue
                if (not item.name.startswith('llama.cpp-'+COMMIT) or not (item.isdir() or item.isfile()) or
                        not (parent/item.name).resolve().is_relative_to(parent.resolve())):
                    raise RuntimeError('Unexpected source archive member')
                tar.extract(item,parent,filter='data')
        source=parent/('llama.cpp-'+COMMIT)
        header=SOURCE/'scripts/runtime/patches/cybertiel_mapped_expert_cache.hpp'
        shutil.copy2(header,source/'ggml/src/ggml-cpu'/header.name)
        target=source/'ggml/src/ggml-cpu/ggml-cpu.cpp'
        text=target.read_text()
        replacements=[('#include <vector>','#include <vector>\n#include <memory>\n#include <cstdlib>\n#include <cstring>\n#ifdef _WIN32\n#include "cybertiel_mapped_expert_cache.hpp"\n#endif'),
            ('    bool                use_ref;  // use reference implementation',
             '    bool                use_ref;  // use reference implementation\n#ifdef _WIN32\n    std::unique_ptr<cybertiel_mapped_expert_cache> expert_cache;\n#endif'),
            ('static const char * ggml_backend_cpu_get_name',HOOK+'\nstatic const char * ggml_backend_cpu_get_name'),
            ('    return ggml_graph_compute(&cpu_plan->cgraph, &cpu_plan->cplan);',
             '    const auto result=ggml_graph_compute(&cpu_plan->cgraph, &cpu_plan->cplan);\n    if (result==GGML_STATUS_SUCCESS) cybertiel_release_completed_experts((ggml_backend_cpu_context *)backend->context,&cpu_plan->cgraph);\n    return result;'),
            ('    return ggml_graph_compute(cgraph, &cplan);',
             '    const auto result=ggml_graph_compute(cgraph, &cplan);\n    if (result==GGML_STATUS_SUCCESS) cybertiel_release_completed_experts(cpu_ctx,cgraph);\n    return result;')]
        for old,new in replacements:
            if text.count(old)!=1:raise RuntimeError('Pinned CPU hook differs: '+old[:70])
            text=text.replace(old,new)
        target.write_text(text)
        llvm=VS/'VC/Tools/Llvm/x64'
        configure=[str(CMAKE),'-S',str(source),'-B',str(ROOT/'build'),'-G','Visual Studio 17 2022','-A','x64','-T','ClangCL',
            '-DBUILD_SHARED_LIBS=ON','-DGGML_BACKEND_DL=ON','-DGGML_NATIVE=OFF','-DGGML_CPU_ALL_VARIANTS=ON',
            '-DGGML_OPENMP=ON','-DOpenMP_C_FLAGS=-fopenmp=libomp','-DOpenMP_CXX_FLAGS=-fopenmp=libomp',
            '-DOpenMP_C_LIB_NAMES=libomp','-DOpenMP_CXX_LIB_NAMES=libomp',
            '-DOpenMP_libomp_LIBRARY='+str(llvm/'lib/libomp.lib'),
            '-DOpenMP_C_INCLUDE_DIR='+str(llvm/'lib/clang/19/include'),
            '-DOpenMP_CXX_INCLUDE_DIR='+str(llvm/'lib/clang/19/include'),
            '-DGGML_VULKAN=OFF','-DGGML_RPC=OFF','-DLLAMA_BUILD_TESTS=OFF',
            '-DLLAMA_BUILD_EXAMPLES=OFF','-DLLAMA_BUILD_SERVER=OFF','-DLLAMA_BUILD_TOOLS=OFF','-DLLAMA_CURL=OFF']
        build=[str(CMAKE),'--build',str(ROOT/'build'),'--config','Release','--target','ggml-cpu-haswell','-j','2']
        for label,command in (('configure',configure),('build',build)):
            result=subprocess.run(command,capture_output=True,text=True,timeout=900)
            (ROOT/(label+'.log')).write_text(result.stdout+'\n'+result.stderr)
            if result.returncode:raise RuntimeError(label+' failed: '+(result.stdout+'\n'+result.stderr)[-8000:])
        runtime=ROOT/'runtime';runtime.mkdir()
        original=json.loads((PINNED/'runtime-manifest.json').read_text())
        for item in original['files']:
            src=PINNED/'runtime'/item['name']
            if digest(src)!=item['sha256']:raise RuntimeError('Original runtime changed: '+item['name'])
            shutil.copy2(src,runtime/item['name'])
        built=ROOT/'build/bin/Release/ggml-cpu-haswell.dll'
        shutil.copy2(built,runtime/built.name)
        receipt.update(state='built',configure=configure,build=build,header_sha256=digest(header),
            patched_cpu_source_sha256=digest(target),openmp=True,compiler='ClangCL19',
            files=[{'name':p.name,'bytes':p.stat().st_size,'sha256':digest(p)} for p in sorted(runtime.iterdir())],
            mechanism='Read-only mapped expert LRU after completed CPU graphs; no numerical kernel changes',
            fixture_status='not_run',model_spawned=False)
        prior=ROOT.parent/'expert-cache-build/build-receipt.json'
        fixture=json.loads(prior.read_text())
        if fixture.get('header_sha256')==receipt['header_sha256'] and fixture.get('fixture_status')=='passed':
            receipt.update(fixture_status='passed',mapped_page_fixture=fixture['mapped_page_fixture'],
                           fixture_reused_from=str(prior))
    except BaseException as error:
        receipt.update(state='failed',error=str(error));raise
    finally:
        (ROOT/'build-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({'state':receipt['state'],'output':str(runtime),'cpu_sha256':digest(built),
                      'installed_runtime_unchanged':True,'model_spawned':False}))

if __name__=='__main__':main()
