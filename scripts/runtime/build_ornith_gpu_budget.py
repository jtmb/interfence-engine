"""Pin upstream GPU/reasoning-budget compatibility onto the checked chunked build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

import agentic9b_runtime as runtime
import build_ornith_draft_vocab as build
import build_ornith_chunked_vocab as chunked
import build_ornith_linked_vulkan as linked
from backend_updates import installed,sha
from prepare_ornith_draft_vocab import FILES

# The PR's displayed base branch is six commits past its actual merge base.
# Pin the one-commit delta, not the moving/diverged branch comparison.
BASE='7d56da7e546f54fb1fa54ef2bc9ad9a872860ab0'
HEAD='067b416473039ec76e7196ee19727b5ac1b85b21'
PATHS={'common/reasoning-budget.cpp','common/reasoning-budget.h','common/sampling.cpp'}
WORK=runtime.assets.WORK/'draft-vocab-gpu-budget-build-v2'
VERSION='b12177-vsub-budget'
DESTINATION=runtime.assets.ROOT/'backend-updates/llamacpp'/VERSION
FORCED_TEST=r'''#include "reasoning-budget.h"
#include "llama.h"
#include <cstdio>
int main() {
    if (common_reasoning_budget_get_forced_token(nullptr) != LLAMA_TOKEN_NULL) return 1;
    auto * s = common_reasoning_budget_init(nullptr, {{100}}, {{101}}, {102, 101}, 2, REASONING_BUDGET_COUNTING);
    if (common_reasoning_budget_get_forced_token(s) != LLAMA_TOKEN_NULL) return 2;
    llama_sampler_accept(s, 10);
    if (common_reasoning_budget_get_forced_token(s) != LLAMA_TOKEN_NULL) return 3;
    llama_sampler_accept(s, 11);
    if (common_reasoning_budget_get_forced_token(s) != 102) return 4;
    auto * copy = llama_sampler_clone(s);
    if (common_reasoning_budget_get_forced_token(copy) != 102) return 5;
    llama_sampler_accept(s, 102);
    if (common_reasoning_budget_get_forced_token(s) != 101) return 6;
    if (common_reasoning_budget_get_forced_token(copy) != 102) return 7;
    llama_sampler_accept(s, 101);
    if (common_reasoning_budget_get_forced_token(s) != LLAMA_TOKEN_NULL) return 8;
    llama_sampler_reset(copy);
    if (common_reasoning_budget_get_forced_token(copy) != LLAMA_TOKEN_NULL) return 9;
    llama_sampler_free(copy); llama_sampler_free(s);
    puts("FORCED_BUDGET_CPU_PASSED");
    return 0;
}
'''


def patch_text(comparison):
    files=comparison.get('files',[])
    if ({f['filename'] for f in files}!=PATHS or len(files)!=3 or comparison.get('status')!='ahead' or
            comparison.get('total_commits')!=1):
        raise RuntimeError('Unreviewed budget patch surface')
    text=''
    for f in files:
        if f.get('status')!='modified' or not f.get('patch'):raise RuntimeError('Truncated budget patch')
        name=f['filename'];text+=f'diff --git a/{name} b/{name}\n--- a/{name}\n+++ b/{name}\n'+f['patch']+'\n'
    return text.encode()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',action='store_true');args=parser.parse_args()
    declaration={'owner':'Owner120TPS continuation;130TPS raw candidate truncated, preserve thinking with a positive budget and actual GPU sampling',
        'generated_paths':[str(WORK),str(DESTINATION)],'reused_build':str(build.WORK/'build'),'peak_generated_estimate_bytes':256*2**20,
        'regeneration':'build_ornith_gpu_budget.py --run; pinned PR25919 delta, synthetic checks and commands retained',
        'protected_inputs':'All model/Q8 weights, existing bundles, failures, frozen prompt/oracle, public profiles, credentials and user workloads',
        'upstream_base':BASE,'upstream_head':HEAD,'tradeoff':'Unmerged compatibility patch; forced thinking-end tokens can change answers; native MTP/GPU correctness still required',
        'models_loaded':False,'inference_sent':False,'qualified_speed_upgrade':False}
    if not args.run:print(json.dumps(declaration,indent=2));return
    if os.name!='nt' or WORK.exists() or DESTINATION.exists():raise RuntimeError('Native stage unavailable/already exists; preserve')
    if any(k.startswith(('GGML_','LLAMA_ARG_')) for k in os.environ):raise RuntimeError('Inherited native overrides preserved')
    if shutil.disk_usage('C:\\').free<15*2**30 or shutil.disk_usage(runtime.assets.ROOT).free<15*2**30+declaration['peak_generated_estimate_bytes']:
        raise RuntimeError('Storage floors unavailable')
    old=installed('llamacpp',runtime.CHUNKED_ENGINE)
    prior=json.loads((build.WORK/'build-receipt.native-checks.json').read_bytes());stream=json.loads((chunked.WORK/'build-receipt.json').read_bytes())
    source=build.WORK/'source'/('llama.cpp-'+build.COMMIT)
    tree=json.loads((build.WORK/'source-tree.json').read_bytes());expected={p['path']:p['sha'] for p in tree['tree'] if p['type']=='blob'}
    for path in source.rglob('*'):
        if not path.is_file():continue
        name=path.relative_to(source).as_posix()
        digest=stream['source_changes'][name]['after_sha256'] if name in stream['source_changes'] else prior['patched_source_sha256'].get(name)
        if not (sha(path)==digest if digest else build.git_blob(path.read_bytes())==expected.get(name)):raise RuntimeError('Source input changed: '+name)
    WORK.mkdir();report={'declaration':declaration,'state':'building'}
    try:
        (WORK/'declaration.json').write_text(json.dumps(declaration,indent=2)+'\n')
        comparison=build.fetch(f'https://api.github.com/repos/HermiG/llama.cpp/compare/{BASE}...{HEAD}',2*2**20)
        (WORK/'comparison.json').write_bytes(comparison)
        patch=WORK/'gpu-budget.diff';patch.write_bytes(patch_text(json.loads(comparison)))
        environment={**os.environ,'MSBUILDDISABLENODEREUSE':'1'}
        def command(label,argv,*,cwd=WORK,env=environment,timeout=600):
            result=subprocess.run([str(v) for v in argv],cwd=cwd,env=env,capture_output=True,text=True,errors='replace',timeout=timeout)
            (WORK/(label+'.log')).write_text(result.stdout+'\n'+result.stderr)
            report.setdefault('commands',[]).append({'label':label,'argv':[str(v) for v in argv],'exit_code':result.returncode})
            print(json.dumps({'stage':label,'exit_code':result.returncode}),flush=True)
            if result.returncode:raise RuntimeError(label+' failed: '+(result.stdout+result.stderr)[-3500:])
            return result.stdout
        command('patch-check',[build.GIT,'apply','--check',patch],cwd=source)
        before={name:sha(source/name) for name in PATHS}
        command('patch-apply',[build.GIT,'apply',patch],cwd=source)
        report.update(patch_sha256=sha(patch),source_changes={name:{'before_sha256':before[name],'after_sha256':sha(source/name)} for name in sorted(PATHS)})
        fixture=WORK/'test-forced-budget.cpp';fixture.write_text(FORCED_TEST)
        hook=WORK/'link-and-budget-tests.cmake'
        text=(linked.WORK/'link-pinned-vulkan.cmake').read_text()+'''
if(CMAKE_CURRENT_SOURCE_DIR STREQUAL CMAKE_SOURCE_DIR)
  function(ornith_add_budget_tests)
    add_executable(ornith-test-reasoning-budget "${CMAKE_SOURCE_DIR}/tests/test-reasoning-budget.cpp")
    target_link_libraries(ornith-test-reasoning-budget PRIVATE llama-common)
    add_executable(ornith-test-forced-budget "FIXTURE")
    target_link_libraries(ornith-test-forced-budget PRIVATE llama-common)
  endfunction()
  cmake_language(DEFER CALL ornith_add_budget_tests)
endif()
'''.replace('FIXTURE',fixture.as_posix())
        hook.write_text(text)
        command('configure-budget',[build.CMAKE,'-S',source,'-B',build.WORK/'build','-DCMAKE_PROJECT_INCLUDE='+str(hook)])
        command('build-budget',[build.CMAKE,'--build',build.WORK/'build','--config','Release','--target','llama-server','ornith-test-reasoning-budget','ornith-test-forced-budget','-j','2'])
        binary=build.WORK/'build/bin/Release';cpu={**environment,'GGML_DISABLE_VULKAN':'1'}
        command('reasoning-budget-cpu',[binary/'ornith-test-reasoning-budget.exe'],env=cpu)
        result=command('forced-budget-cpu',[binary/'ornith-test-forced-budget.exe'],env=cpu)
        if 'FORCED_BUDGET_CPU_PASSED' not in result:raise RuntimeError('Forced-budget check not confirmed')
        DESTINATION.mkdir();payload=DESTINATION/'payload';payload.mkdir()
        for name in FILES:
            shutil.copy2(binary/name,payload/name)
            if sha(binary/name)!=sha(payload/name):raise RuntimeError('Native package differs')
        devices=command('budget-devices',[payload/'llama-server.exe','--list-devices'],timeout=15)
        if 'Vulkan0: AMD Radeon RX 7900 XT (' not in devices:raise RuntimeError('Native GPU identity differs')
        files={name:sha(payload/name) for name in FILES};exe=payload/'llama-server.exe'
        info={'engine':'llamacpp','version':VERSION,'exe':str(exe),'exe_sha256':sha(exe),'files':files,'payload':str(payload),'installed':True,
            'source_commit':build.COMMIT,'patch_head':build.PR_HEAD,'native_cpu_fixture_passed':True,'global_engine_activation':False,
            'vulkan_registration':'linked ggml_backend_vk_reg','device_identity_confirmed':True,'draft_head_copy_max_bytes':8*2**20,
            'chunked_source_sha256':runtime.CHUNKED_SOURCE_SHA256,'cross_chunk_cpu_fixture_passed':True,
            'gpu_budget_patch_head':HEAD,'gpu_budget_patch_sha256':sha(patch),'reasoning_and_forced_budget_cpu_tests_passed':True}
        (DESTINATION/'installed.json').write_text(json.dumps(info,indent=2)+'\n')
        report.update(state='packaged_device_checked',native_files=files,exe_sha256=sha(exe),
            bundle_sha256=hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            previous_bundle_unchanged=installed('llamacpp',runtime.CHUNKED_ENGINE)==old,reasoning_and_forced_budget_cpu_tests_passed=True,
            inference_sent=False,qualified_speed_upgrade=False)
    except BaseException as error:
        report.update(state='failed',error=type(error).__name__+': '+str(error));raise
    finally:
        (WORK/'build-receipt.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({k:report.get(k) for k in ('state','exe_sha256','bundle_sha256','patch_sha256','reasoning_and_forced_budget_cpu_tests_passed','error','qualified_speed_upgrade')}),flush=True)


if __name__=='__main__':main()
