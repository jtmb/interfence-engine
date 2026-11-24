"""Add gated attention trace/shuffle experiment only to the owned isolated DLL."""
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
PRIOR=ROOT/'model-setup/2026-11-11-sparse-kv-q8-v1'


def patch_cpp(text):
    text=replace_once(text,'(old_amd_windows   ? 8 : 0)',
        '((old_amd_windows || strata_attention_wide_shuffle(device)) ? 8 : 0)')
    marker='    vk::PipelineShaderStageCreateFlags pipeline_shader_stage_create_flags{};'
    return replace_once(text,marker,'    strata_attention_trace_shader(pipeline, shader_module_create_info.pCode, shader_module_create_info.codeSize,\n'
        '        specialization_constants, device->subgroup_size_control ? required_subgroup_size : 0,\n'
        '        device->subgroup_require_full_support && require_full_subgroups);\n\n'+marker)


def patch_common(text):
    text=replace_once(text,'#include "ggml-vulkan-push-constants.h"',
        '#include "ggml-vulkan-push-constants.h"\n#include "native_attention_trace.hpp"')
    marker='    subctx->s->buffer->buf.pushConstants(pipeline->layout, vk::ShaderStageFlagBits::eCompute, 0, push_constant_size(push_constants), push_constant_data(push_constants));'
    return replace_once(text,marker,'    strata_attention_trace_dispatch(pipeline, descriptor_buffer_infos, push_constant_data(push_constants),\n'
        '        push_constant_size(push_constants), {wg0, wg1, wg2}, descriptor_set_idx, same);\n'+marker)


def patch_subgroup_policy(text):
    text=replace_once(text,'#include "ggml-vulkan-common.h"',
        '#include "ggml-vulkan-common.h"\n#include "attention_subgroup_policy.hpp"')
    return replace_once(text,'result.subgroup_size = n_rows < 4 ? 32 : device->subgroup_size;',
        'result.subgroup_size = n_rows < 4 ? attention_subgroup::choose(32, device->subgroup_size,\n'
        '            device->subgroup_size_control, device->subgroup_min_size, device->subgroup_max_size) : device->subgroup_size;')


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    declaration=json.loads((WORK/'declaration.json').read_text());old=json.loads((PRIOR/'q8-build-v5.json').read_text())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items())
    assert all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    status=ControllerAPI().request('GET','/v1/status')
    assert not status['loaded'] and not status['transition'] and not status['retiring'] and not status['activity']['in_flight']
    base=STAGE/'source/ggml/src/ggml-vulkan';cpp=base/'ggml-vulkan.cpp';common=base/'ggml-vulkan-common.h';dll=STAGE/'runtime/ggml-vulkan.dll'
    for path in (cpp,common,dll):shutil.copy2(path,WORK/('before-'+path.name))
    receipt={'state':'preparing','diagnostic_only':True,'default_behavior_changed':False,'model_loaded':False}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1'
        cpp.write_text(patch_cpp(cpp.read_text()));common.write_text(patch_common(common.read_text()))
        shutil.copy2(REPO/'scripts/runtime/patches/native_attention_trace.hpp',base/'native_attention_trace.hpp')
        with (WORK/'build.log').open('x') as log:r=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),
            '--config','Release','--target','ggml-vulkan','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=600)
        if r.returncode:raise RuntimeError('Attention trace build failed; source/log preserved')
        shutil.copy2(STAGE/'build/bin/Release/ggml-vulkan.dll',dll)
        new_pins={p:(digest(dll) if Path(p)==dll else h) for p,h in old['protected_native_inputs'].items()}
        assert all(digest(p)==h for p,h in new_pins.items())
        receipt.update(state='built_not_model_qualified',observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            native_files=new_pins,source_sha256={str(p.relative_to(STAGE/'source')).replace('\\','/'):digest(p)
                for p in (cpp,common,base/'native_attention_trace.hpp')},
            prior_manifest_sha256=digest(PRIOR/'q8-build-v5.json'),prior_DLL_backup_sha256=digest(WORK/'before-ggml-vulkan.dll'),
            mechanism='Read-only specialization/dispatch/SPIR-V evidence; explicit fixture-only existing wide-shuffle flag8 override.')
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'trace-build.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('native_files','source_sha256')},indent=2))


if __name__=='__main__':main()
