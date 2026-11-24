"""Versioned isolated MMQ scale-before-narrow patch. Never deploy or load a model."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-attention-dispatch-v1'


def patch_shader(text):
    return replace_once(text,'Sf[r][c] += ACC_TYPE(acc) * ACC_TYPE(Qf[qib].ds.x) * k_dm.x;',
        '// Scale the integer dot before narrowing: a raw int32 sum can exceed\n'
        '                    // F16 range even when the dequantized contribution is small.\n'
        '                    Sf[r][c] += ACC_TYPE(float(acc) * float(Qf[qib].ds.x) * float(k_dm.x));')


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    declaration=json.loads((WORK/'mmq-scale-declaration.json').read_text())
    old=json.loads((WORK/'subgroup-build.json').read_text())
    manifest=json.loads((WORK/'single-op-subgroup-manifest.json').read_text())
    assert all(digest(p)==h for p,h in manifest['inputs'].items()) and digest(manifest['exe'])==manifest['exe_sha256']
    assert all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight']
    assert b['job'] is None and b['setup']['state']=='idle'
    shader=STAGE/'source/ggml/src/ggml-vulkan/vulkan-shaders/flash_attn.comp';dll=STAGE/'runtime/ggml-vulkan.dll'
    patched=patch_shader(shader.read_text())
    for p in (shader,dll):
        backup=WORK/('before-mmq-scale-'+p.name)
        assert not backup.exists(),'Do not replay the incremental MMQ build'
        shutil.copy2(p,backup)
    receipt={'state':'preparing','diagnostic_only':True,'model_loaded':False,'ordinary_runtime_changed':False}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1';shader.write_text(patched)
        with (WORK/'mmq-scale-build.log').open('x') as log:r=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),
            '--config','Release','--target','ggml-vulkan','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=600)
        if r.returncode:raise RuntimeError('MMQ scale build failed; source/log retained')
        shutil.copy2(STAGE/'build/bin/Release/ggml-vulkan.dll',dll)
        pins={p:(digest(dll) if Path(p)==dll else h) for p,h in old['native_files'].items()}
        assert all(digest(p)==h for p,h in pins.items())
        sources={**old['source_sha256'],str(shader.relative_to(STAGE/'source')).replace('\\','/'):digest(shader)}
        assert all(digest(STAGE/'source'/p)==h for p,h in sources.items())
        receipt.update(state='built_not_model_qualified',observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            native_files=pins,source_sha256=sources,prior_manifest_sha256=digest(WORK/'subgroup-build.json'),
            prior_DLL_backup_sha256=digest(WORK/'before-mmq-scale-ggml-vulkan.dll'),
            mechanism='Multiply int32 dot and stored scales in F32, narrow scaled contribution to unchanged ACC_TYPE; no precision policy change.')
        updated={**manifest,'inputs':{**manifest['inputs'],**pins,str(shader):digest(shader)},
            'observed_at':receipt['observed_at'],'native_manifest_sha256':None,'mmq_scale_before_narrow':True}
        assert all(digest(p)==h for p,h in updated['inputs'].items())
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'mmq-scale-build.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    updated['native_manifest_sha256']=digest(WORK/'mmq-scale-build.json')
    with (WORK/'single-op-mmq-scale-manifest.json').open('x') as f:json.dump(updated,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('native_files','source_sha256')},indent=2))


if __name__=='__main__':main()
