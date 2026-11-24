"""Isolated llama loader-side expert streaming build; original CPU/Vulkan kernels retained."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT=Path(r'D:\Codex\strata\model-console\expert-stream-pageable-build')
PINNED=ROOT.parent/'loader-build'
REPO=Path(__file__).resolve().parents[2]
COMMIT='abb76ab380c7f3f731e365a859fb4cc64e939bb8'
CMAKE=Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe')
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    for disk in ('C:\\','D:\\'):
        if shutil.disk_usage(disk).free<17*2**30:raise RuntimeError('15GiB reserve plus2GiB stage required')
    ROOT.mkdir(exist_ok=False)
    receipt=dict(owner='CyberTiel expert streaming loader',state='building',model_spawned=False,
        installed_runtime_unchanged=True,stage_estimate_bytes=2*2**30,regeneration=str(Path(__file__).resolve()))
    try:
        (ROOT/'owner.json').write_text(json.dumps(receipt,indent=2)+'\n')
        tmp=ROOT/'tmp';tmp.mkdir()
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(tmp)
        os.environ['MSBUILDDISABLENODEREUSE']='1'
        source=ROOT/'source'
        shutil.copytree(PINNED/'source'/('llama.cpp-'+COMMIT),source,
                        ignore=shutil.ignore_patterns('.git','node_modules','build','__pycache__'))
        header=REPO/'scripts/runtime/patches/cybertiel_stream_expert_upload.hpp'
        shutil.copy2(header,source/'src'/header.name)
        replacements={
            'src/llama-context.cpp':[
                ('if (backend_type == GGML_BACKEND_DEVICE_TYPE_CPU && !model.devices.empty()) {',
                 'if (backend_type == GGML_BACKEND_DEVICE_TYPE_CPU && !model.devices.empty() &&\n                !(std::getenv("CYBERTIEL_STREAM_EXPERT_RELEASE") && std::strcmp(std::getenv("CYBERTIEL_STREAM_EXPERT_RELEASE"),"1")==0)) {'),
                ('ggml_backend_tensor_set_async(backend, dst, (const uint8_t *) src->data + next*expert_size, next*expert_size, (e - next)*expert_size);',
                 'cybertiel_stream_expert_upload(backend, dst, (const uint8_t *) src->data + next*expert_size, next*expert_size, (e - next)*expert_size);'),
                ('ggml_backend_tensor_set_async(backend, dst, (const uint8_t *) src->data + offset, offset, size);',
                 'cybertiel_stream_expert_upload(backend, dst, (const uint8_t *) src->data + offset, offset, size);')],
            'src/llama-moe-cache.cpp':[
                ('ggml_backend_tensor_set_async(backend, bank, (const uint8_t *) w->data + fills[i].expert*expert_size, fills[i].slot*expert_size, n*expert_size);',
                 'cybertiel_stream_expert_upload(backend, bank, (const uint8_t *) w->data + fills[i].expert*expert_size, fills[i].slot*expert_size, n*expert_size);')]}
        patched={}
        for name,edits in replacements.items():
            target=source/name;text=target.read_text();text='#include "cybertiel_stream_expert_upload.hpp"\n'+text
            for old,new in edits:
                if text.count(old)!=1:raise RuntimeError('Pinned upload hook differs in '+name)
                text=text.replace(old,new)
            target.write_text(text);patched[name]=digest(target)
        configure=[str(CMAKE),'-S',str(source),'-B',str(ROOT/'build'),'-G','Visual Studio 17 2022','-A','x64',
            '-DBUILD_SHARED_LIBS=ON','-DGGML_BACKEND_DL=ON','-DGGML_NATIVE=OFF','-DGGML_VULKAN=OFF',
            '-DGGML_RPC=OFF','-DLLAMA_BUILD_TESTS=OFF','-DLLAMA_BUILD_EXAMPLES=OFF','-DLLAMA_BUILD_SERVER=OFF',
            '-DLLAMA_BUILD_TOOLS=OFF','-DLLAMA_CURL=OFF']
        build=[str(CMAKE),'--build',str(ROOT/'build'),'--config','Release','--target','llama','-j','2']
        for label,command in (('configure',configure),('build',build)):
            result=subprocess.run(command,capture_output=True,text=True,timeout=900)
            (ROOT/(label+'.log')).write_text(result.stdout+'\n'+result.stderr)
            if result.returncode:raise RuntimeError(label+' failed: '+(result.stdout+'\n'+result.stderr)[-8000:])
        runtime=ROOT/'runtime';runtime.mkdir()
        original=json.loads((PINNED/'runtime-manifest.json').read_text())
        for item in original['files']:
            src=PINNED/'runtime'/item['name']
            if digest(src)!=item['sha256']:raise RuntimeError('Pinned runtime changed')
            shutil.copy2(src,runtime/item['name'])
        shutil.copy2(ROOT/'build/bin/Release/llama.dll',runtime/'llama.dll')
        receipt.update(state='built',header_sha256=digest(header),patched_source_sha256=patched,
            original_cpu_vulkan=True,pageable_cpu_workspace=True,configure=configure,build=build,
            files=[dict(name=p.name,bytes=p.stat().st_size,sha256=digest(p)) for p in sorted(runtime.iterdir())])
        prior=ROOT.parent/'expert-stream-build/build-receipt.json'
        tested=json.loads(prior.read_text())
        if tested.get('fixture_status')=='passed' and tested.get('header_sha256')==receipt['header_sha256']:
            receipt.update(fixture_status='passed',fixture=tested['fixture'],fixture_reused_from=str(prior))
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:(ROOT/'build-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(dict(state=receipt['state'],runtime=str(runtime),original_cpu_vulkan=True,
        model_spawned=False,receipt_sha256=digest(ROOT/'build-receipt.json'))))
if __name__=='__main__':main()
