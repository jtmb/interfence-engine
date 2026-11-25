// Native CPU-only attention control: load one exact CPU DLL, never Vulkan/ggml.dll.
#include "ggml.h"
#include "ggml-backend.h"
#include "native_attention_capture.hpp"
#define NOMINMAX
#include <windows.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <vector>

static void require(bool value,const char * message) {if (!value) throw std::runtime_error(message);}
static float value(int which,size_t row,size_t col) {
    return col%32==0?127.0f/64:float(int((row*31+col*7+which*19)%253)-126)/64;
}
int main(int argc,char ** argv) {
    if (argc!=2 && argc!=3) return 2;
    HMODULE library=nullptr;ggml_backend_t backend=nullptr;ggml_context * ctx=nullptr;
    ggml_backend_buffer_t work=nullptr;int result=1;
    try {
        require(!GetModuleHandleW(L"ggml-vulkan.dll") && !GetModuleHandleW(L"ggml.dll"),"Non-CPU runtime already loaded");
        library=LoadLibraryA(argv[1]);require(library,"Exact native CPU DLL could not load");
        using reg_fn=ggml_backend_reg_t (*)();
        auto init=reinterpret_cast<reg_fn>(GetProcAddress(library,"ggml_backend_init"));require(init,"CPU registration export missing");
        auto reg=init();auto dev=ggml_backend_reg_dev_get(reg,0);
        require(ggml_backend_dev_type(dev)==GGML_BACKEND_DEVICE_TYPE_CPU,"Only CPU control authorized");
        backend=ggml_backend_dev_init(dev,nullptr);require(backend,"CPU backend unavailable");
        constexpr int width=64,tokens=32,batch=4,heads=2;
        const bool replay=argc==3;
        for (int path=replay?0:1;path<3;++path) {
            const auto type=path==2?GGML_TYPE_F32:GGML_TYPE_Q8_0;const bool padded=path==0;
            const char * path_name=padded?"padded-q8":(path==1?"materialized-q8":"materialized-f32");
            ctx=ggml_init({4*1024*1024,nullptr,true});require(ctx,"CPU metadata allocation failed");
            auto kbase=ggml_new_tensor_3d(ctx,type,width,tokens*(padded?2:1),1);
            auto vbase=ggml_new_tensor_3d(ctx,type,width,tokens*(padded?2:1),1);
            const auto row_bytes=ggml_row_size(type,width),stride=row_bytes*(padded?2:1);
            auto k=padded?ggml_view_3d(ctx,kbase,width,tokens,1,stride,stride*tokens,0):kbase;
            auto v=padded?ggml_view_3d(ctx,vbase,width,tokens,1,stride,stride*tokens,0):vbase;
            auto q=ggml_new_tensor_4d(ctx,GGML_TYPE_F32,width,batch,heads,1);
            auto mask=ggml_new_tensor_2d(ctx,GGML_TYPE_F16,tokens,batch);
            auto out=ggml_flash_attn_ext(ctx,q,k,v,mask,0.125f,0,0);
            auto graph=ggml_new_graph_custom(ctx,16,false);ggml_build_forward_expand(graph,out);
            require(ggml_backend_supports_op(backend,out),"CPU attention type unsupported");
            work=ggml_backend_alloc_ctx_tensors(ctx,backend);require(work,"CPU tensor allocation failed");
            ggml_backend_buffer_clear(work,0);
            std::vector<float> kv(width*tokens,0),vv(kv.size(),0),query(width*batch*heads),actual(query.size());
            std::vector<ggml_fp16_t> masks(tokens*batch);
            for (size_t r=0;r<16;++r) for (size_t c=0;c<width;++c) {kv[r*width+c]=value(0,r,c);vv[r*width+c]=value(1,r,c);}
            for (size_t i=0;i<query.size();++i) query[i]=float(int((i*3)%29)-14)/128;
            for (int b=0;b<batch;++b) for (int r=0;r<tokens;++r) masks[b*tokens+r]=ggml_fp32_to_fp16(r<12+b?0:-std::numeric_limits<float>::infinity());
            std::vector<uint8_t> replay_k,replay_v,replay_q,replay_mask;
            std::vector<float> gpu_output(actual.size());
            if (replay) {
                const auto dir=std::filesystem::path(argv[2]);
                replay_q=attention_capture::load(dir/"step-0-before-query.bin",query.size()*4);
                replay_mask=attention_capture::load(dir/"step-0-before-mask.bin",masks.size()*2);
                require(std::memcmp(replay_q.data(),query.data(),replay_q.size())==0 &&
                    std::memcmp(replay_mask.data(),masks.data(),replay_mask.size())==0,"Captured Q/mask differ from passing logical control");
                const std::string stem=padded?"step-0-after-padded-":"step-0-before-materialized-";
                const std::string suffix=type==GGML_TYPE_Q8_0?"-q8.bin":"-f32.bin";
                replay_k=attention_capture::load(dir/(stem+"k"+suffix),ggml_nbytes(k));
                replay_v=attention_capture::load(dir/(stem+"v"+suffix),ggml_nbytes(v));
                const auto gpu=attention_capture::load(dir/(std::string("step-0-after-output-")+path_name+".bin"),actual.size()*4);
                std::memcpy(gpu_output.data(),gpu.data(),gpu.size());
                for (int r=0;r<tokens;++r) {
                    if (type==GGML_TYPE_Q8_0) {
                        ggml_get_type_traits(type)->to_float(replay_k.data()+r*stride,kv.data()+r*width,width);
                        ggml_get_type_traits(type)->to_float(replay_v.data()+r*stride,vv.data()+r*width,width);
                    } else {
                        std::memcpy(kv.data()+r*width,replay_k.data()+r*stride,width*4);
                        std::memcpy(vv.data()+r*width,replay_v.data()+r*stride,width*4);
                    }
                    for (int c=0;c<width;++c) {
                        const float ek=r<16?value(0,r,c):0,ev=r<16?value(1,r,c):0;
                        require(kv[r*width+c]==ek && vv[r*width+c]==ev,"Captured K/V differs from passing logical control");
                    }
                }
                ggml_backend_tensor_set(kbase,replay_k.data(),0,replay_k.size());
                ggml_backend_tensor_set(vbase,replay_v.data(),0,replay_v.size());
                std::memcpy(query.data(),replay_q.data(),replay_q.size());std::memcpy(masks.data(),replay_mask.data(),replay_mask.size());
            } else if (type==GGML_TYPE_Q8_0) {
                std::vector<uint8_t> kp(ggml_nbytes(k)),vp(ggml_nbytes(v));
                require(ggml_quantize_chunk(type,kv.data(),kp.data(),0,tokens,width,nullptr)==kp.size(),"Q8 K packing failed");
                require(ggml_quantize_chunk(type,vv.data(),vp.data(),0,tokens,width,nullptr)==vp.size(),"Q8 V packing failed");
                ggml_backend_tensor_set(k,kp.data(),0,kp.size());ggml_backend_tensor_set(v,vp.data(),0,vp.size());
            } else {ggml_backend_tensor_set(k,kv.data(),0,kv.size()*4);ggml_backend_tensor_set(v,vv.data(),0,vv.size()*4);}
            ggml_backend_tensor_set(q,query.data(),0,query.size()*4);ggml_backend_tensor_set(mask,masks.data(),0,masks.size()*2);
            require(ggml_backend_graph_compute(backend,graph)==GGML_STATUS_SUCCESS,"CPU attention compute failed");
            ggml_backend_tensor_get(out,actual.data(),0,actual.size()*4);
            double maximum=0,gpu_difference=0;unsigned failed=0,checked=0,gpu_divergent=0;
            for (int b=0;b<batch;++b) for (int h=0;h<heads;++h) {
                std::vector<double> weights(12+b);double high=-std::numeric_limits<double>::infinity(),sum=0;
                for (size_t r=0;r<weights.size();++r) {
                    double score=0;for (size_t c=0;c<width;++c) score+=double(kv[r*width+c])*query[(h*batch+b)*width+c];
                    weights[r]=score*0.125;high=std::max(high,weights[r]);
                }
                for (auto & w:weights) {w=std::exp(w-high);sum+=w;}
                for (size_t c=0;c<width;++c) {
                    double reference=0;for (size_t r=0;r<weights.size();++r) reference+=weights[r]*vv[r*width+c]/sum;
                    const auto observed=actual[(b*heads+h)*width+c];double error=std::fabs(observed-reference);
                    maximum=std::max(maximum,error);if (!std::isfinite(observed) || error>0.002) ++failed;++checked;
                    if (replay) {const auto delta=std::fabs(double(gpu_output[(b*heads+h)*width+c])-observed);gpu_difference=std::max(gpu_difference,delta);if (delta>0.002) ++gpu_divergent;}
                }
            }
            std::printf("{\"type\":\"%s\",\"path\":\"%s\",\"reference_checks\":%u,\"failed\":%u,\"max_absolute_error\":%.12g,\"absolute_tolerance\":0.002,\"CPU_only\":true,\"captured_GPU_inputs_replayed\":%s,\"GPU_divergent_scalars\":%u,\"max_GPU_CPU_difference\":%.12g,\"captured_k_hash\":%llu,\"captured_v_hash\":%llu,\"captured_q_hash\":%llu,\"captured_mask_hash\":%llu}\n",
                ggml_type_name(type),path_name,checked,failed,maximum,replay?"true":"false",gpu_divergent,gpu_difference,
                (unsigned long long)attention_capture::hash(replay_k.data(),replay_k.size()),(unsigned long long)attention_capture::hash(replay_v.data(),replay_v.size()),
                (unsigned long long)attention_capture::hash(replay_q.data(),replay_q.size()),(unsigned long long)attention_capture::hash(replay_mask.data(),replay_mask.size()));std::fflush(stdout);
            require(!failed,"Native CPU attention also failed the oracle");
            ggml_backend_buffer_free(work);work=nullptr;ggml_free(ctx);ctx=nullptr;
        }
        require(!GetModuleHandleW(L"ggml-vulkan.dll") && !GetModuleHandleW(L"ggml.dll"),"CPU control initialized another backend");
        result=0;
    } catch (const std::exception & error) {std::fprintf(stderr,"Native CPU control failed: %s\n",error.what());}
    if (work) ggml_backend_buffer_free(work);if (ctx) ggml_free(ctx);if (backend) ggml_backend_free(backend);
    ggml_quantize_free();if (library) FreeLibrary(library);return result;
}
