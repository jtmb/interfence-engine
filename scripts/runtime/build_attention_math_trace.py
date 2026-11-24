"""Explicit scalar-Q8 attention arithmetic observation; no model activation."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_native_workspace import CMAKE, REPO, ROOT, STAGE, replace_once

WORK=ROOT/'model-setup/2026-11-11-attention-math-v1'
PRIOR=ROOT/'model-setup/2026-11-11-attention-io-v1'


def patch_shader(text):
    marker='#include "flash_attn_dequant.glsl"'
    text=replace_once(text,marker,marker+'''
#ifdef STRATA_ATTN_MATH_TRACE
layout(binding = 4, std430) buffer StrataAttentionMath { uint strata_words[]; };
bool strata_selected() { return iq2 == 8 && iq3 == 0 && i == 0 && split_k_index == 0 && p.gqa_ratio == 1; }
#endif''')
    marker='    uint32_t q_offset = gqa_iq1*p.nb01 + (iq2*p.nb02 + iq3*p.nb03) / 4;'
    text=replace_once(text,marker,marker+'''
#ifdef STRATA_ATTN_MATH_TRACE
    if (strata_selected() && tid == 0) {
        strata_words[0]=0x41544d31; strata_words[1]=1; strata_words[2]=8; strata_words[3]=2;
        strata_words[4]=Br; strata_words[5]=Bc; strata_words[6]=D_split; strata_words[7]=row_split;
        strata_words[8]=SubGroupSize; strata_words[9]=HSK; strata_words[10]=HSV; strata_words[11]=p.k_num;
        strata_words[12]=p.split_kv; strata_words[13]=WorkGroupSize; strata_words[14]=32768; strata_words[15]=1;
    }
#endif''')
    marker='        vals = round(vals * qd_inv);'
    text=replace_once(text,marker,'''#ifdef STRATA_ATTN_MATH_TRACE
        const vec4 strata_input=vals;
        const vec4 strata_normalized=vals*qd_inv;
#endif
'''+marker+'''
#ifdef STRATA_ATTN_MATH_TRACE
        if (strata_selected() && r == 2) for (uint lane=0;lane<4;++lane) {
            const uint at=16+(d*4+lane)*8;
            strata_words[at]=floatBitsToUint(strata_input[lane]); strata_words[at+1]=floatBitsToUint(amax);
            strata_words[at+2]=floatBitsToUint(qd); strata_words[at+3]=floatBitsToUint(qd_inv);
            strata_words[at+4]=floatBitsToUint(strata_normalized[lane]); strata_words[at+5]=floatBitsToUint(vals[lane]);
        }
#endif''')
    marker='    FLOAT_TYPEV4 Of[rows_per_thread][HSV_per_thread / 4];'
    text=replace_once(text,marker,'''#ifdef STRATA_ATTN_MATH_TRACE
    if (strata_selected() && tid < HSK/4) for (uint lane=0;lane<4;++lane) {
        const uint c=tid*4+lane, at=16+c*8, block=2*qf_stride+c/32;
        const uint qs=uint(Qf[block].qs[(c%32)/4]);
        strata_words[at+6]=floatBitsToUint(float(Qf[block].ds.x));
        strata_words[at+7]=uint(int(qs << (24-8*(c%4))) >> 24);
    }
#endif
'''+marker)
    marker='        if (LOGIT_SOFTCAP) {'
    text=replace_once(text,marker,'''#ifdef STRATA_ATTN_MATH_TRACE
        if (strata_selected() && j == 0 && d_tid == 0) for (uint r=0;r<rows_per_thread;++r) if (tile_row(r) == 2)
            for (uint c=0;c<cols_per_thread;++c) {
                const uint key=c*cols_per_iter+col_tid;
                if (key<14) strata_words[2304+key*8]=floatBitsToUint(float(Sf[r][c]));
            }
#endif
'''+marker)
    marker='        float eMf[rows_per_thread];'
    text=replace_once(text,marker,'''#ifdef STRATA_ATTN_MATH_TRACE
        if (strata_selected() && j == 0 && d_tid == 0) for (uint r=0;r<rows_per_thread;++r) if (tile_row(r) == 2)
            for (uint c=0;c<cols_per_thread;++c) {
                const uint key=c*cols_per_iter+col_tid;
                if (key<14) strata_words[2304+key*8+1]=floatBitsToUint(float(Sf[r][c]));
            }
#endif
'''+marker)
    marker='                Lf[r] += Pf[r];'
    text=replace_once(text,marker,marker+'''
#ifdef STRATA_ATTN_MATH_TRACE
                const uint key=j*Bc+c*cols_per_iter+col_tid;
                if (strata_selected() && j == 0 && tile_row(r) == 2 && d_tid == 0 && key<14) {
                    const uint at=2304+key*8;
                    strata_words[at+2]=floatBitsToUint(Mf[r]); strata_words[at+3]=floatBitsToUint(exp(float(Sf[r][c])-Mf[r]));
                    strata_words[at+4]=floatBitsToUint(float(Pf[r])); strata_words[at+5]=floatBitsToUint(Lf[r]);
                    strata_words[at+6]=floatBitsToUint(eMf[r]); strata_words[at+7]=key;
                }
#endif''')
    marker='                    Of[r][d] += FLOAT_TYPEV4(Pf[r] * Vf);'
    text=replace_once(text,marker,marker+'''
#ifdef STRATA_ATTN_MATH_TRACE
                    const uint key=j*Bc+c*cols_per_iter+col_tid;
                    if (strata_selected() && j == 0 && tile_row(r) == 2 && key<14) for (uint lane=0;lane<4;++lane) {
                        const uint component=4*(d*D_split+d_tid)+lane, at=4096+(key*HSV+component)*4;
                        strata_words[at]=floatBitsToUint(float(Vf[lane]));
                        strata_words[at+1]=floatBitsToUint(float(Pf[r])*float(Vf[lane]));
                        strata_words[at+2]=floatBitsToUint(float(FLOAT_TYPEV4(Pf[r]*Vf)[lane]));
                        strata_words[at+3]=floatBitsToUint(float(Of[r][d][lane]));
                    }
#endif''')
    marker='    if (p.k_num > 1) {'
    return replace_once(text,marker,'''#ifdef STRATA_ATTN_MATH_TRACE
    if (strata_selected() && col_tid == 0) for (uint r=0;r<rows_per_thread;++r) if (tile_row(r) == 2) {
        if (d_tid == 0) { strata_words[3328]=floatBitsToUint(Lf[r]); strata_words[3329]=floatBitsToUint(Mf[r]); }
        for (uint d=0;d<HSV_per_thread/4;++d) for (uint lane=0;lane<4;++lane)
            strata_words[3072+4*(d*D_split+d_tid)+lane]=floatBitsToUint(float(Of[r][d][lane]));
    }
#endif
'''+marker)


def patch_generator(text):
    marker='            string_to_spv("flash_attn_f32_f16", "flash_attn.comp",\n                merge_maps(fa_base_dict, {{"Q_TYPE", "float"}, {"D_TYPE", "float"}, {"D_TYPEV4", "vec4"}, {"MMQ", "1"}, {"FA_MMQ_MIXED", "1"}}), fp16, false, false, f16acc, "_int8");'
    return replace_once(text,marker,marker+'\n            if (fp16 && !f16acc) string_to_spv("flash_attn_f32_f16_math_trace", "flash_attn.comp",\n                merge_maps(fa_base_dict, {{"Q_TYPE", "float"}, {"D_TYPE", "float"}, {"D_TYPEV4", "vec4"}, {"MMQ", "1"}, {"FA_MMQ_MIXED", "1"}, {"STRATA_ATTN_MATH_TRACE", "1"}}), fp16, false, false, f16acc);')


def expand_trace_shader(text):
    text=replace_once(text,'strata_words[0]=0x41544d31; strata_words[1]=1;','strata_words[0]=0x41544d31; strata_words[1]=2;')
    marker='            Of[r][d] = FLOAT_TYPE(eMf) * Of[r][d];'
    text=replace_once(text,marker,marker+'''
#ifdef STRATA_ATTN_MATH_TRACE
            if (strata_selected() && tile_row(r) == 2) {
                if (d_tid == 0) {
                    const uint at=22048+col_tid*4;
                    strata_words[at]=floatBitsToUint(eMf); strata_words[at+1]=floatBitsToUint(float(FLOAT_TYPE(eMf)));
                    strata_words[at+2]=floatBitsToUint(Lf[r]); strata_words[at+3]=floatBitsToUint(Mf[r]);
                }
                for (uint lane=0;lane<4;++lane) strata_words[20000+col_tid*256+4*(d*D_split+d_tid)+lane]=floatBitsToUint(float(Of[r][d][lane]));
            }
#endif''')
    marker='    if (strata_selected() && col_tid == 0) for (uint r=0;r<rows_per_thread;++r) if (tile_row(r) == 2) {'
    return replace_once(text,marker,'''    if (strata_selected()) for (uint r=0;r<rows_per_thread;++r) if (tile_row(r) == 2)
        for (uint d=0;d<HSV_per_thread/4;++d) for (uint lane=0;lane<4;++lane)
            strata_words[23040+col_tid*256+4*(d*D_split+d_tid)+lane]=floatBitsToUint(float(Of[r][d][lane]));
'''+marker)


def patch_native(text):
    text=replace_once(text,'#include "native_q8_quant_trace.hpp"','#include "native_q8_quant_trace.hpp"\n#include "native_attention_math_trace.hpp"')
    marker='''        ggml_vk_create_pipeline(device, fa.second, name, spv_size, spv_data, "main", 8,
                                sizeof(vk_flash_attn_push_constants), {Br, 1, 1},
                                get_fa_spec_constants(fa.first), aligned ? Bc : 1, true,
                                !fa_ds, !fa_ds ? fa_sgs : 0);'''
    text=replace_once(text,marker,'''        if (strata_attention_math_trace_enabled() && use_mmq && device->fp16 && f32acc && fa.first.k_type==GGML_TYPE_Q8_0 && fa.first.v_type==GGML_TYPE_Q8_0) {
            spv_data=flash_attn_f32_f16_math_trace_data; spv_size=flash_attn_f32_f16_math_trace_len;
            name="flash_attn_f32_f16_math_trace";
        }
'''+marker)
    marker='    vk_subbuffer sinks_buf = sinks ? ggml_vk_tensor_subbuffer(ctx, sinks) : q_buf;'
    text=replace_once(text,marker,marker+'''
    if (strata_attention_math_trace_enabled()) {
        if (sinks || q->type!=GGML_TYPE_F32 || k->type!=GGML_TYPE_Q8_0 || v->type!=GGML_TYPE_Q8_0 ||
                q->ne[0]!=256 || q->ne[1]!=16 || q->ne[2]!=16 || split_k!=4 || split_kv!=64 ||
                pipeline->name!="flash_attn_f32_f16_math_trace") throw std::runtime_error("Unsupported declared attention arithmetic trace geometry");
        if (!ctx->strata_attention_math_trace) {
            ctx->strata_attention_math_trace=ggml_vk_create_buffer_device(ctx->device,128*1024);
            ggml_vk_buffer_memset(ctx->strata_attention_math_trace,0,0,128*1024);
        }
        sinks_buf=vk_subbuffer{ctx->strata_attention_math_trace,0,128*1024};
        ggml_vk_sync_buffers(ctx,subctx);
    }''')
    marker='static void * strata_workspace_get_proc(ggml_backend_reg_t, const char * name) {'
    return replace_once(text,marker,marker+'\n    if (name && std::strcmp(name, "strata_attention_math_read_v1") == 0) return reinterpret_cast<void *>(strata_attention_math_read_v1);')


def patch_fixture(text):
    marker='            capture_attention_tensor("attention-output-before-inverse-V",captured_attention);'
    return replace_once(text,marker,marker+'''
            if (std::getenv("STRATA_ATTN_MATH_TRACE")) {
                using read_fn=bool (*)(ggml_backend_t,void *,size_t);
                auto reg=ggml_backend_dev_backend_reg(ggml_backend_get_device(gpu));
                auto read=reinterpret_cast<read_fn>(ggml_backend_reg_get_proc_address(reg,"strata_attention_math_read_v1"));
                std::vector<uint8_t> data(128*1024);require(read && read(gpu,data.data(),data.size()),"Actual attention arithmetic capture unavailable");
                capture("attention-arithmetic",data.data(),data.size());
            }''')


def main():
    digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    old=json.loads((PRIOR/'build-receipt-partial-v2.json').read_text());declaration=json.loads((WORK/'declaration.json').read_text())
    assert all(digest(p)==h for p,h in old['protected_native_inputs'].items()) and all(digest(STAGE/'source'/p)==h for p,h in old['source_sha256'].items())
    assert all(digest(p)==h for p,h in declaration['source_inputs'].items())
    assert shutil.disk_usage('C:\\').free>=15*2**30 and shutil.disk_usage('D:\\').free>=15*2**30+declaration['peak_disk_estimate_bytes']
    sys.path.insert(0,str(REPO/'scripts/benchmarks'));from agentic9b_screen import ControllerAPI
    api=ControllerAPI();s=api.request('GET','/v1/status');b=api.request('GET','/v1/benchmarks')
    assert not s['loaded'] and not s['transition'] and not s['retiring'] and not s['activity']['in_flight'] and b['job'] is None and b['setup']['state']=='idle'
    base=STAGE/'source/ggml/src/ggml-vulkan';cpp=base/'ggml-vulkan.cpp';types=base/'ggml-vulkan-types.h';shader=base/'vulkan-shaders/flash_attn.comp';gen=shader.parent/'vulkan-shaders-gen.cpp';fixture=STAGE/'source/src/llama_rotation_cache_fixture.hpp'
    for p in (cpp,types,shader,gen,fixture,STAGE/'runtime/ggml-vulkan.dll',STAGE/'runtime/llama.dll'):
        backup=WORK/('before-'+p.name);assert not backup.exists();shutil.copy2(p,backup)
    spv=STAGE/'build/ggml/src/ggml-vulkan/vulkan-shaders.spv/flash_attn_f32_f16_int8.spv';shutil.copy2(spv,WORK/'before-flash_attn_f32_f16_int8.spv')
    receipt={'state':'preparing','model_loaded':False,'production_runtime_changed':False,'diagnostic_only':True}
    try:
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(STAGE/'tmp')
        os.environ['MSBUILDDISABLENODEREUSE']='1'
        cpp.write_text(patch_native(cpp.read_text()));types.write_text(replace_once(types.read_text(),'struct ggml_backend_vk_context {','struct ggml_backend_vk_context {\n    vk_buffer strata_attention_math_trace;'))
        shader.write_text(patch_shader(shader.read_text()));gen.write_text(patch_generator(gen.read_text()));fixture.write_text(patch_fixture(fixture.read_text()))
        extra=base/'native_attention_math_trace.hpp';shutil.copy2(REPO/'scripts/runtime/patches/native_attention_math_trace.hpp',extra)
        with (WORK/'build.log').open('x') as log:r=subprocess.run([str(CMAKE),'--build',str(STAGE/'build'),'--config','Release','--target','ggml-vulkan','llama','-j','2'],stdout=log,stderr=subprocess.STDOUT,timeout=900)
        if r.returncode:raise RuntimeError('Attention math trace build failed; source/log preserved')
        for name in ('ggml-vulkan.dll','llama.dll'):shutil.copy2(STAGE/'build/bin/Release'/name,STAGE/'runtime'/name)
        files={p:(digest(p) if Path(p).name in ('ggml-vulkan.dll','llama.dll') else h) for p,h in old['protected_native_inputs'].items()}
        sources={**old['source_sha256'],**{str(p.relative_to(STAGE/'source')).replace('\\','/'):digest(p) for p in (cpp,types,shader,gen,fixture,extra)}}
        assert all(digest(p)==h for p,h in files.items()) and all(digest(STAGE/'source'/p)==h for p,h in sources.items())
        assert digest(spv)==digest(WORK/'before-flash_attn_f32_f16_int8.spv'),'Ordinary attention compiled bytes changed'
        receipt={**old,**receipt,'state':'built_not_model_qualified','observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'protected_native_inputs':files,'source_sha256':sources,'recipe_path':str(WORK/'recipe.txt'),'recipe_sha256':digest(WORK/'recipe.txt'),
            'attention_math_trace':True,'ordinary_attention_SPIRV_unchanged':True}
    except BaseException as error:receipt.update(state='failed',error=str(error));raise
    finally:
        with (WORK/'build-receipt.json').open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('protected_native_inputs','source_sha256')},indent=2))


if __name__=='__main__':main()
