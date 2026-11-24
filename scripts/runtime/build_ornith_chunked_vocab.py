"""Bound reduced-head GPU transfer staging while retaining every selected Q8 byte."""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

import agentic9b_runtime as runtime
import build_ornith_draft_vocab as build
import build_ornith_linked_vulkan as linked
from backend_updates import sha,installed
from prepare_ornith_draft_vocab import FILES

WORK=runtime.assets.WORK/'draft-vocab-chunked-build-v1'
VERSION='b12177-vsub-chunked'
DESTINATION=runtime.assets.ROOT/'backend-updates/llamacpp'/VERSION
COPY_BEFORE='''        // one read per run of consecutive ids
        const size_t row_size = w->nb[1];
        std::vector<uint8_t> data(ids.size()*row_size);
        for (size_t i = 0; i < ids.size(); ) {
            size_t j = i + 1;
            while (j < ids.size() && ids[j] == ids[j - 1] + 1) {
                ++j;
            }
            ggml_backend_tensor_get(w, data.data() + i*row_size, (size_t) ids[i]*row_size, (j - i)*row_size);
            i = j;
        }
        ggml_backend_tensor_set(rows, data.data(), 0, data.size());
'''
COPY_AFTER='''        // Bound both readback and upload staging, preserving complete stored rows.
        const size_t row_size = w->nb[1];
        const size_t rows_per_copy = std::max<size_t>(1, (8*1024*1024)/row_size);
        std::vector<uint8_t> data(std::min(ids.size(), rows_per_copy)*row_size);
        for (size_t i = 0; i < ids.size(); ) {
            size_t j = i + 1;
            while (j < ids.size() && j - i < rows_per_copy && ids[j] == ids[j - 1] + 1) {
                ++j;
            }
            const size_t size = (j - i)*row_size;
            ggml_backend_tensor_get(w, data.data(), (size_t) ids[i]*row_size, size);
            ggml_backend_tensor_set(rows, data.data(), i*row_size, size);
            i = j;
        }
'''


def chunked_source(text):
    if text.count(COPY_BEFORE)!=1:raise RuntimeError('Reviewed full-head transfer block differs; preserve')
    return text.replace(COPY_BEFORE,COPY_AFTER,1)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',action='store_true');args=parser.parse_args()
    declaration={'owner':'Owner120TPS continuation; correct demonstrated reduced-head GPU staging pressure',
        'generated_paths':[str(WORK),str(DESTINATION)],'reused_build':str(build.WORK/'build'),
        'peak_generated_estimate_bytes':256*2**20,'regeneration':'build_ornith_chunked_vocab.py --run; exact source delta and commands retained',
        'protected_inputs':'Every installed bundle, model, frozen coding oracle, original failure, public profile, credential and user workload',
        'mechanism':'Read/write selected stored rows in <=8MiB chunks, not one272MiB upload; unchanged Q8 bits and target/full vocabulary',
        'tradeoff':'Additional load-time transfers; same reduced-head GPU footprint, no inference-kernel or guard changes',
        'models_loaded':False,'inference_sent':False,'qualified_speed_upgrade':False}
    if not args.run:print(json.dumps(declaration,indent=2));return
    if os.name!='nt' or WORK.exists() or DESTINATION.exists():raise RuntimeError('Native stage unavailable/already exists; preserve')
    if any(k.startswith(('GGML_','LLAMA_ARG_')) for k in os.environ):raise RuntimeError('Inherited native overrides preserved')
    if shutil.disk_usage('C:\\').free<15*2**30 or shutil.disk_usage(runtime.assets.ROOT).free<15*2**30+declaration['peak_generated_estimate_bytes']:
        raise RuntimeError('Declared storage floors unavailable')
    original=installed('llamacpp',runtime.LINKED_ENGINE)
    prior=json.loads((build.WORK/'build-receipt.native-checks.json').read_bytes())
    source=build.WORK/'source'/('llama.cpp-'+build.COMMIT)
    tree=json.loads((build.WORK/'source-tree.json').read_bytes());expected={p['path']:p['sha'] for p in tree['tree'] if p['type']=='blob'}
    for path in source.rglob('*'):
        if not path.is_file():continue
        name=path.relative_to(source).as_posix()
        if not (sha(path)==prior['patched_source_sha256'][name] if name in prior['patched_source_sha256'] else
                expected.get(name)==build.git_blob(path.read_bytes())):raise RuntimeError('Source input changed: '+name)
    WORK.mkdir()
    report={'declaration':declaration,'state':'building'}
    try:
        (WORK/'declaration.json').write_text(json.dumps(declaration,indent=2)+'\n')
        changed={}
        for name in ('src/llama-context.cpp','tests/test-draft-vocab.cpp'):
            path=source/name;before=path.read_text()
            if name.startswith('src/'):
                after=chunked_source(before)
            else:
                # This synthetic CPU fixture now exceeds8MiB in one contiguous run.
                if before.count('n_embd  = 64;')!=1 or before.count('id >= 30000')!=1:raise RuntimeError('Synthetic test fixture differs')
                after=before.replace('n_embd  = 64;','n_embd  = 256;').replace('id >= 30000','id >= 10000')
            (WORK/(path.name+'.diff')).write_text(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile=name,tofile=name)))
            path.write_text(after,newline='\n');changed[name]={'before_sha256':prior['patched_source_sha256'][name],'after_sha256':sha(path)}
        report['source_changes']=changed
        environment={**os.environ,'MSBUILDDISABLENODEREUSE':'1'}
        def command(label,argv,*,env=environment,timeout=600):
            result=subprocess.run([str(v) for v in argv],cwd=WORK,env=env,capture_output=True,text=True,errors='replace',timeout=timeout)
            (WORK/(label+'.log')).write_text(result.stdout+'\n'+result.stderr)
            report.setdefault('commands',[]).append({'label':label,'argv':[str(v) for v in argv],'exit_code':result.returncode})
            print(json.dumps({'stage':label,'exit_code':result.returncode}),flush=True)
            if result.returncode:raise RuntimeError(label+' failed: '+(result.stdout+result.stderr)[-3500:])
            return result.stdout
        command('build-chunked',[build.CMAKE,'--build',build.WORK/'build','--config','Release','--target','llama-server','test-draft-vocab','-j','2'])
        binary=build.WORK/'build/bin/Release'
        text=command('test-draft-vocab-cross-chunk-cpu',[binary/'test-draft-vocab.exe'],env={**environment,'GGML_DISABLE_VULKAN':'1'})
        if 'main: OK' not in text:raise RuntimeError('Cross-chunk synthetic row/logit check absent')
        DESTINATION.mkdir();payload=DESTINATION/'payload';payload.mkdir()
        for name in FILES:
            shutil.copy2(binary/name,payload/name)
            if sha(binary/name)!=sha(payload/name):raise RuntimeError('Packaged native file differs')
        devices=command('chunked-devices',[payload/'llama-server.exe','--list-devices'],timeout=15)
        if 'Vulkan0: AMD Radeon RX 7900 XT (' not in devices:raise RuntimeError('Native GPU identity differs')
        files={name:sha(payload/name) for name in FILES};exe=payload/'llama-server.exe'
        info={'engine':'llamacpp','version':VERSION,'exe':str(exe),'exe_sha256':sha(exe),'files':files,'payload':str(payload),'installed':True,
            'source_commit':build.COMMIT,'patch_head':build.PR_HEAD,'native_cpu_fixture_passed':True,'global_engine_activation':False,
            'vulkan_registration':'linked ggml_backend_vk_reg','device_identity_confirmed':True,'draft_head_copy_max_bytes':8*2**20,
            'chunked_source_sha256':changed['src/llama-context.cpp']['after_sha256'],'cross_chunk_cpu_fixture_passed':True}
        (DESTINATION/'installed.json').write_text(json.dumps(info,indent=2)+'\n')
        report.update(state='packaged_device_checked',native_files=files,exe_sha256=sha(exe),
            bundle_sha256=hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            previous_bundle_unchanged=installed('llamacpp',runtime.LINKED_ENGINE)==original,
            cross_chunk_cpu_fixture_passed=True,inference_sent=False,qualified_speed_upgrade=False)
    except BaseException as error:
        report.update(state='failed',error=type(error).__name__+': '+str(error));raise
    finally:
        (WORK/'build-receipt.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({k:report.get(k) for k in ('state','exe_sha256','bundle_sha256','source_changes','cross_chunk_cpu_fixture_passed','error','qualified_speed_upgrade')}),flush=True)


if __name__=='__main__':main()
