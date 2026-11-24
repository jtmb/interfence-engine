"""Retain actual native attention I/O in the isolated fixture, not model routing."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE
from build_q8_quant_trace_native import patch_fixture

WORK=ROOT/'model-setup/2026-11-11-attention-io-v1'
PRIOR=ROOT/'model-setup/2026-11-11-q8-reciprocal-v1'


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    old=json.loads((PRIOR/'build-receipt-readback-v2.json').read_text());declaration=json.loads((WORK/'declaration.json').read_text())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items()) and all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    fixture=STAGE/'source/src/llama_rotation_cache_fixture.hpp';dll=STAGE/'runtime/llama.dll'
    for p in (fixture,dll):
        backup=WORK/('before-'+p.name);assert not backup.exists();shutil.copy2(p,backup)
    receipt={'state':'preparing','model_loaded':False,'production_runtime_changed':False,'diagnostic_only':True}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1';fixture.write_text(patch_fixture((REPO/'scripts/checks/llama_rotation_cache_fixture.hpp').read_text()))
        with (WORK/'build.log').open('x') as log:r=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),'--config','Release','--target','llama','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=600)
        if r.returncode:raise RuntimeError('Attention I/O fixture build failed; source/log preserved')
        shutil.copy2(STAGE/'build/bin/Release/llama.dll',dll)
        receipt={**old,**receipt,'state':'built_not_model_qualified','observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'protected_native_inputs':{p:(digest(dll) if Path(p)==dll else h) for p,h in old['protected_native_inputs'].items()},
            'source_sha256':{**old['source_sha256'],'src/llama_rotation_cache_fixture.hpp':digest(fixture)},
            'recipe_path':str(WORK/'recipe.txt'),'recipe_sha256':digest(WORK/'recipe.txt'),'attention_tensor_capture':True}
        assert all(digest(p)==h for p,h in receipt['protected_native_inputs'].items()) and all(digest(STAGE/'source'/p)==h for p,h in receipt['source_sha256'].items())
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('protected_native_inputs','source_sha256')},indent=2))


if __name__=='__main__':main()
