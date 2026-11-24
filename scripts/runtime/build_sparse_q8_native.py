"""Build a new Q8-only fixture target; preserve the v2 Vulkan DLL and F32 target."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE

WORK=ROOT/'model-setup/2026-11-11-sparse-kv-q8-v1'
PRIOR=ROOT/'model-setup/2026-11-11-sparse-kv-native-v1'


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    declaration=json.loads((WORK/'declaration.json').read_text())
    original=json.loads((PRIOR/'sparse-build-v2.json').read_text())
    assert all(digest(p)==h for p,h in original['protected_native_inputs'].items()),'Prior native inputs differ'
    assert all(digest(STAGE/'source'/p)==h for p,h in original['source_sha256'].items()),'Prior source differs'
    assert shutil.disk_usage('C:\\').free>=15*2**30
    assert shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'))
    from agentic9b_screen import ControllerAPI
    api=ControllerAPI();status=api.request('GET','/v1/status');bench=api.request('GET','/v1/benchmarks')
    assert not status['loaded'] and not status['transition'] and not status['retiring'] and not status['activity']['in_flight']
    assert bench['job'] is None and bench['setup']['state']=='idle'
    cmake=STAGE/'source/CMakeLists.txt';fixture=STAGE/'source/native-sparse-q8-probe.cpp'
    assert not fixture.exists() and 'native-sparse-q8-probe' not in cmake.read_text(),'Do not replay incremental builder'
    shutil.copy2(cmake,WORK/'before-CMakeLists.txt')
    receipt={'state':'preparing','protocol':'ggml-q8','model_loaded':False,'production_runtime_changed':False,
        'diagnostic_only':True,'capture_protocol':'attention-inputs-v1',
        'known_attention_failure':'Dense Q8/F32 synthetic attention currently fails; no sparse or model qualification.'}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1'
        shutil.copy2(REPO/'scripts/checks/native_sparse_q8_probe.cpp',fixture)
        shutil.copy2(REPO/'scripts/checks/native_attention_capture.hpp',STAGE/'source/native_attention_capture.hpp')
        with cmake.open('a') as f:f.write('''
add_executable(native-sparse-q8-probe native-sparse-q8-probe.cpp)
target_link_libraries(native-sparse-q8-probe PRIVATE ggml-base ggml)
target_compile_features(native-sparse-q8-probe PRIVATE cxx_std_17)
''')
        with (WORK/'build.log').open('x') as log:
            r=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),'--config','Release',
                '--target','native-sparse-q8-probe','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=600)
        if r.returncode:raise RuntimeError('Q8 fixture build failed; source/log preserved')
        exe=STAGE/'runtime/native-sparse-q8-probe.exe'
        assert not exe.exists(),'Q8 runtime target already exists'
        shutil.copy2(STAGE/'build/bin/Release/native-sparse-q8-probe.exe',exe)
        assert all(digest(p)==h for p,h in original['protected_native_inputs'].items()),'Original native runtime changed'
        receipt.update(state='built_not_model_qualified',observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            exe=str(exe),exe_sha256=digest(exe),runtime_directory=str(STAGE/'runtime'),
            protected_native_inputs={**original['protected_native_inputs'],str(exe):digest(exe)},
            source_sha256={**original['source_sha256'],'native-sparse-q8-probe.cpp':digest(fixture),
                'native_attention_capture.hpp':digest(STAGE/'source/native_attention_capture.hpp'),
                'CMakeLists.txt':digest(cmake)},prior_manifest_sha256=digest(PRIOR/'sparse-build-v2.json'),
            prior_v2_native_runtime_unchanged=True,attention_absolute_tolerance=0.002,
            cache_type='Q8_0',ordinary_allocation_path_changed=False)
    except BaseException as error:
        receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'q8-build.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('protected_native_inputs','source_sha256')},indent=2))


if __name__=='__main__':main()
