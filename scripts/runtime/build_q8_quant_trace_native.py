"""Isolated Q8 arithmetic observation, no model or production activation."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-q8-quant-trace-v1'
PRIOR=ROOT/'model-setup/2026-11-11-rotation-cache-v1'


def patch_shader(text):
    text=replace_once(text,'#include "types.glsl"','#ifdef STRATA_Q8_QUANT_TRACE\n#extension GL_EXT_buffer_reference : require\n#endif\n\n#include "types.glsl"')
    marker='#if defined(DATA_A_Q8_0)\nvoid quantize(uint dst_idx, uint src_idx)'
    text=replace_once(text,marker,'#ifdef STRATA_Q8_QUANT_TRACE\nlayout(buffer_reference, std430, buffer_reference_align = 4) buffer StrataQ8Trace { uint words[]; };\n#endif\n\n'+marker)
    marker='        data_q[dst_idx].qs[j] = int8_t(round(x0));'
    return replace_once(text,marker,marker+'''
#ifdef STRATA_Q8_QUANT_TRACE
        if (src_idx == uint(p.param3) + get_aoffset()) {
            const uint64_t address = uint64_t(floatBitsToUint(p.param1)) | (uint64_t(floatBitsToUint(p.param2)) << 32);
            StrataQ8Trace trace = StrataQ8Trace(address);
            trace.words[0] = 0x51543831; trace.words[1] = 1; trace.words[2] = src_idx; trace.words[3] = dst_idx;
            trace.words[4] = p.ne00; trace.words[5] = p.ne01; trace.words[6] = 32; trace.words[7] = 8;
            const uint at = 8 + uint(j) * 8;
            trace.words[at] = uint(j); trace.words[at+1] = floatBitsToUint(amax);
            trace.words[at+2] = floatBitsToUint(d); trace.words[at+3] = floatBitsToUint(id);
            trace.words[at+4] = floatBitsToUint(float(data_s[src_idx+j])); trace.words[at+5] = floatBitsToUint(x0);
            trace.words[at+6] = floatBitsToUint(round(x0)); trace.words[at+7] = uint(int8_t(round(x0)));
        }
#endif''')


def patch_generator(text):
    marker='    auto get_type_str = [](bool f16) {'
    addition='    string_to_spv("set_rows_f32_q8_0_i64_trace", "copy_to_quant.comp", {{"STRATA_Q8_QUANT_TRACE", "1"}, {"SET_ROWS", "1"}, {"DATA_A_Q8_0", "1"}, {"B_TYPE", "uvec2"}, {"B_SIZE", "64"}, {"S_TYPE", "float"}, {"D_TYPE", "float"}, {"FLOAT_TYPE", "float"}});\n\n'
    return replace_once(text,marker,addition+marker)


def patch_types(text):
    text=replace_once(text,'    vk_pipeline pipeline_set_rows_i64[2][GGML_TYPE_COUNT];','    vk_pipeline pipeline_set_rows_i64[2][GGML_TYPE_COUNT];\n    vk_pipeline strata_q8_trace_pipeline;')
    return replace_once(text,'struct ggml_backend_vk_context {','struct ggml_backend_vk_context {\n    vk_buffer strata_q8_trace_buffer;')


def patch_native(text):
    text=replace_once(text,'#include "attention_subgroup_policy.hpp"','#include "attention_subgroup_policy.hpp"\n#include "native_q8_quant_trace.hpp"')
    text=replace_once(text,'#undef SET_ROWS','#undef SET_ROWS\n\n    if (strata_q8_trace_enabled()) ggml_vk_create_pipeline(device, device->strata_q8_trace_pipeline, "set_rows_f32_q8_0_i64_trace", set_rows_f32_q8_0_i64_trace_len, set_rows_f32_q8_0_i64_trace_data, "main", 3, sizeof(vk_op_binary_push_constants), {1, 1, 1}, {1}, 1, true);')
    marker='    strata_attention_trace_shader(pipeline, shader_module_create_info.pCode, shader_module_create_info.codeSize,'
    text=replace_once(text,marker,'    strata_q8_trace_shader(pipeline, shader_module_create_info.pCode, shader_module_create_info.codeSize);\n'+marker)
    start=text.index('void ggml_vk_set_rows(');end=text.index('\nvoid ggml_vk_silu_back(',start);old=text[start:end]
    new=replace_once(old,'    ggml_vk_op_f32<vk_op_binary_push_constants>(ctx, subctx, src0, src1, nullptr, nullptr, dst, GGML_OP_SET_ROWS, {','    vk_op_binary_push_constants trace_pc {')
    new=replace_once(new,'    });','    };\n    const bool trace = strata_q8_trace_prepare(ctx, src0, src1, dst, trace_pc);\n    ggml_vk_op_f32(ctx, subctx, src0, src1, nullptr, nullptr, dst, GGML_OP_SET_ROWS, std::move(trace_pc), trace ? ctx->device->strata_q8_trace_pipeline : nullptr);')
    text=replace_once(text,old,new)
    marker='static void * strata_workspace_get_proc(ggml_backend_reg_t, const char * name) {'
    return replace_once(text,marker,marker+'\n    if (name && std::strcmp(name, "strata_q8_quant_trace_read_v1") == 0) return reinterpret_cast<void *>(strata_q8_quant_trace_read_v1);')


def patch_fixture(text):
    marker='        check_outputs(actual,count,"full-builder",own.contexts[0]->get_n_kv());'
    code='''        if (std::getenv("STRATA_Q8_QUANT_TRACE") && first==0 && count==16) {
            using read_fn=bool (*)(ggml_backend_t,uint32_t *,size_t);
            auto reg=ggml_backend_dev_backend_reg(ggml_backend_get_device(gpu));
            auto read=reinterpret_cast<read_fn>(ggml_backend_reg_get_proc_address(reg,"strata_q8_quant_trace_read_v1"));
            std::vector<uint32_t> words(1024);require(read && read(gpu,words.data(),words.size()),"Actual Q8 shader arithmetic capture unavailable");
            capture("quantizer-intermediates",words.data(),words.size()*4);
        }
'''
    return replace_once(text,marker,code+marker)


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    old=json.loads((PRIOR/'build-receipt-v2.json').read_text());declaration=json.loads((WORK/'declaration.json').read_text())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items()) and all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert all(digest(p)==h for p,h in declaration['source_inputs'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    base=STAGE/'source/ggml/src/ggml-vulkan';native=base/'ggml-vulkan.cpp';types=base/'ggml-vulkan-types.h';shader=base/'vulkan-shaders/copy_to_quant.comp';generator=shader.parent/'vulkan-shaders-gen.cpp';fixture=STAGE/'source/src/llama_rotation_cache_fixture.hpp'
    for p in (native,types,shader,generator,fixture,STAGE/'runtime/ggml-vulkan.dll',STAGE/'runtime/llama.dll'):
        target=WORK/('before-'+p.name);assert not target.exists();shutil.copy2(p,target)
    original_spv=STAGE/'build/ggml/src/ggml-vulkan/vulkan-shaders.spv/set_rows_f32_q8_0_i64.spv';shutil.copy2(original_spv,WORK/'before-set_rows_f32_q8_0_i64.spv')
    receipt={'state':'preparing','model_loaded':False,'production_runtime_changed':False,'diagnostic_only':True}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1';native.write_text(patch_native(native.read_text()));types.write_text(patch_types(types.read_text()));shader.write_text(patch_shader(shader.read_text()));generator.write_text(patch_generator(generator.read_text()));fixture.write_text(patch_fixture(fixture.read_text()))
        shutil.copy2(REPO/'scripts/runtime/patches/native_q8_quant_trace.hpp',base/'native_q8_quant_trace.hpp')
        with (WORK/'build.log').open('x') as log:result=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),'--config','Release','--target','ggml-vulkan','llama','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=900)
        if result.returncode:raise RuntimeError('Q8 arithmetic trace build failed; source/log retained')
        for name in ('ggml-vulkan.dll','llama.dll'):shutil.copy2(STAGE/'build/bin/Release'/name,STAGE/'runtime'/name)
        files={p:(digest(p) if Path(p).name in ('ggml-vulkan.dll','llama.dll') else h) for p,h in old['protected_native_inputs'].items()}
        sources={**old['source_sha256'],**{str(p.relative_to(STAGE/'source')).replace('\\','/'):digest(p) for p in (native,types,shader,generator,fixture,base/'native_q8_quant_trace.hpp')}}
        assert all(digest(p)==h for p,h in files.items()) and all(digest(STAGE/'source'/p)==h for p,h in sources.items())
        assert digest(original_spv)==digest(WORK/'before-set_rows_f32_q8_0_i64.spv'),'Diagnostic conditional changed stock shader bytes'
        receipt.update({**old,'state':'built_not_model_qualified','observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'protected_native_inputs':files,'source_sha256':sources,'recipe_path':str(WORK/'recipe.txt'),'recipe_sha256':digest(WORK/'recipe.txt'),
            'quant_trace_source_block':declaration['quant_trace_source_block'],'stock_shader_unchanged':True,'diagnostic_only':True})
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('protected_native_inputs','source_sha256')},indent=2))


if __name__=='__main__':main()
