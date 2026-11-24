"""Build isolated real llama attention-rotation graphs, never activate a model."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-rotation-cache-v1'
PRIOR=ROOT/'model-setup/2026-11-11-scheduler-cache-v1'


def client_source(text):
    if text.count('strata_scheduler_cache_fixture_v1')!=3:raise ValueError('Pinned scheduler client API changed')
    return replace_once(text.replace('strata_scheduler_cache_fixture_v1','strata_rotation_cache_fixture_v1'),
        'scheduler-cache-v1','rotation-cache-v1')


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    old=json.loads((PRIOR/'build-receipt.json').read_text());declaration=json.loads((WORK/'declaration.json').read_text())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items()) and all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert all(digest(p)==h for p,h in declaration['source_inputs'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    source=STAGE/'source';cache=source/'src/llama-kv-cache.cpp';cmake=source/'CMakeLists.txt';dll=STAGE/'runtime/llama.dll'
    for path in (cache,cmake,dll):
        backup=WORK/('before-'+path.name);assert not backup.exists();shutil.copy2(path,backup)
    receipt={'state':'preparing','model_loaded':False,'production_runtime_changed':False,'explicit_fixture_only':True}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1';cache.write_text(cache.read_text()+'\n#include "llama_rotation_cache_fixture.hpp"\n')
        shutil.copy2(REPO/'scripts/checks/llama_rotation_cache_fixture.hpp',cache.parent/'llama_rotation_cache_fixture.hpp')
        client=source/'native-rotation-cache-probe.cpp';client.write_text(client_source((REPO/'scripts/checks/native_scheduler_cache_probe.cpp').read_text()))
        with cmake.open('a') as f:f.write('\nadd_executable(native-rotation-cache-probe native-rotation-cache-probe.cpp)\ntarget_link_libraries(native-rotation-cache-probe PRIVATE ggml ggml-base llama)\ntarget_compile_features(native-rotation-cache-probe PRIVATE cxx_std_17)\n')
        with (WORK/'build.log').open('x') as log:result=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),'--config','Release','--target','llama','native-rotation-cache-probe','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=900)
        if result.returncode:raise RuntimeError('Native rotation build failed; source/log preserved')
        for name in ('llama.dll','native-rotation-cache-probe.exe'):shutil.copy2(STAGE/'build/bin/Release'/name,STAGE/'runtime'/name)
        files={p:(digest(p) if Path(p)==dll else h) for p,h in old['protected_native_inputs'].items()};exe=STAGE/'runtime/native-rotation-cache-probe.exe';files[str(exe)]=digest(exe)
        paths=(cache,cmake,cache.parent/'llama_rotation_cache_fixture.hpp',client,cache.parent/'llama-graph.cpp',cache.parent/'llama-graph.h',cache.parent/'llama-impl.h')
        sources={**old['source_sha256'],**{str(p.relative_to(source)).replace('\\','/'):digest(p) for p in paths}}
        assert all(digest(p)==h for p,h in files.items()) and all(digest(source/p)==h for p,h in sources.items())
        assert all(digest(p)==h for p,h in declaration['source_inputs'].items())
        receipt.update(state='built_not_model_qualified',observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),exe=str(exe),exe_sha256=digest(exe),runtime_directory=str(STAGE/'runtime'),protected_native_inputs=files,source_sha256=sources,protocol='rotation-cache-v1',recipe_sha256=digest(WORK/'recipe.txt'),recipe_path=str(WORK/'recipe.txt'),capacity_bytes=declaration['capacity_bytes'],workspace_admission_bytes=declaration['workspace_admission_bytes'])
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('protected_native_inputs','source_sha256')},indent=2))


if __name__=='__main__':main()
