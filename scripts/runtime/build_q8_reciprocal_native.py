"""Incremental isolated Q8 reciprocal candidate; no model or production routing."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE
from patches.q8_reciprocal_refinement import patch_shader

WORK=ROOT/'model-setup/2026-11-11-q8-reciprocal-v1'
PRIOR=ROOT/'model-setup/2026-11-11-q8-quant-trace-v1'


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    old=json.loads((PRIOR/'build-receipt.json').read_text());declaration=json.loads((WORK/'declaration.json').read_text())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items())
    assert all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert all(digest(p)==h for p,h in declaration['source_inputs'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    shader=STAGE/'source/ggml/src/ggml-vulkan/vulkan-shaders/copy_to_quant.comp';dll=STAGE/'runtime/ggml-vulkan.dll'
    spv=STAGE/'build/ggml/src/ggml-vulkan/vulkan-shaders.spv/set_rows_f32_q8_0_i64.spv'
    for p in (shader,dll,STAGE/'runtime/llama.dll',spv):
        backup=WORK/('before-'+p.name);assert not backup.exists();shutil.copy2(p,backup)
    receipt={'state':'preparing','model_loaded':False,'production_runtime_changed':False}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1';shader.write_text(patch_shader(shader.read_text()))
        with (WORK/'build.log').open('x') as log:r=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),'--config','Release','--target','ggml-vulkan','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=900)
        if r.returncode:raise RuntimeError('Q8 reciprocal candidate build failed; source/log preserved')
        shutil.copy2(STAGE/'build/bin/Release/ggml-vulkan.dll',dll)
        files={p:(digest(dll) if Path(p)==dll else h) for p,h in old['protected_native_inputs'].items()}
        sources={**old['source_sha256'],str(shader.relative_to(STAGE/'source')).replace('\\','/'):digest(shader)}
        assert all(digest(p)==h for p,h in files.items()) and all(digest(STAGE/'source'/p)==h for p,h in sources.items())
        receipt={**old,'state':'built_not_model_qualified','observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'protected_native_inputs':files,'source_sha256':sources,'recipe_path':str(WORK/'recipe.txt'),'recipe_sha256':digest(WORK/'recipe.txt'),
            'diagnostic_only':False,'diagnostics_disabled_for_qualification':True,'candidate':'q8-f32-fma-reciprocal-residual-v1',
            'stock_shader_unchanged':False,'candidate_compiled_SPIRV_sha256':digest(spv)}
        receipt.pop('quant_trace_source_block',None);receipt.pop('capture_protocol',None)
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('protected_native_inputs','source_sha256')},indent=2))


if __name__=='__main__':main()
