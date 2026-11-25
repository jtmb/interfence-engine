// Exact captured inputs, one attention node/graph: isolates prior graph batching.
#include "ggml.h"
#include "ggml-backend.h"
#include "native_attention_capture.hpp"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
#include <utility>

static void require(bool value,const char * message) {if (!value) throw std::runtime_error(message);}
static void set_checked(ggml_tensor * t,const std::vector<uint8_t> & bytes) {
    ggml_backend_tensor_set(t,bytes.data(),0,bytes.size());
    std::vector<uint8_t> read(bytes.size());ggml_backend_tensor_get(t,read.data(),0,read.size());
    require(read==bytes,"Single-op GPU input readback mismatch");
}
int main(int argc,char ** argv) {
    if (argc!=4) return 2;
    ggml_backend_t backend=nullptr;ggml_context * ctx=nullptr;ggml_backend_buffer_t work=nullptr;
    int result=1;
    try {
        ggml_backend_load_all_from_path(argv[1]);auto device=ggml_backend_dev_by_name("Vulkan0");
        require(device && std::strcmp(ggml_backend_dev_description(device),argv[2])==0,"Exact physical GPU identity required");
        backend=ggml_backend_dev_init(device,nullptr);require(backend,"GPU backend unavailable");
        const auto dir=std::filesystem::path(argv[3]);
        constexpr int width=64,tokens=32,batch=4,heads=2;
        unsigned total_failed=0;
        for (int path=0;path<3;++path) {
            const auto type=path==2?GGML_TYPE_F32:GGML_TYPE_Q8_0;const bool padded=path==0;
            const char * name=padded?"padded-q8":(path==1?"materialized-q8":"materialized-f32");
            ctx=ggml_init({4*1024*1024,nullptr,true});require(ctx,"Single-op metadata unavailable");
            auto kbase=ggml_new_tensor_3d(ctx,type,width,tokens*(padded?2:1),1);
            auto vbase=ggml_new_tensor_3d(ctx,type,width,tokens*(padded?2:1),1);
            const auto stride=ggml_row_size(type,width)*(padded?2:1);
            auto k=padded?ggml_view_3d(ctx,kbase,width,tokens,1,stride,stride*tokens,0):kbase;
            auto v=padded?ggml_view_3d(ctx,vbase,width,tokens,1,stride,stride*tokens,0):vbase;
            auto q=ggml_new_tensor_4d(ctx,GGML_TYPE_F32,width,batch,heads,1);
            auto mask=ggml_new_tensor_2d(ctx,GGML_TYPE_F16,tokens,batch);
            auto out=ggml_flash_attn_ext(ctx,q,k,v,mask,0.125f,0,0);
            auto graph=ggml_new_graph_custom(ctx,16,false);ggml_build_forward_expand(graph,out);
            require(ggml_backend_supports_op(backend,out),"Single-op attention unsupported");
            work=ggml_backend_alloc_ctx_tensors(ctx,backend);require(work,"Single-op GPU allocation failed");
            ggml_backend_buffer_clear(work,0);
            const std::string stem=padded?"step-0-after-padded-":"step-0-before-materialized-";
            const std::string suffix=type==GGML_TYPE_Q8_0?"-q8.bin":"-f32.bin";
            auto kb=attention_capture::load(dir/(stem+"k"+suffix),ggml_nbytes(k));
            auto vb=attention_capture::load(dir/(stem+"v"+suffix),ggml_nbytes(v));
            auto qb=attention_capture::load(dir/"step-0-before-query.bin",ggml_nbytes(q));
            auto mb=attention_capture::load(dir/"step-0-before-mask.bin",ggml_nbytes(mask));
            set_checked(kbase,kb);set_checked(vbase,vb);set_checked(q,qb);set_checked(mask,mb);
            require(ggml_backend_graph_compute(backend,graph)==GGML_STATUS_SUCCESS,"Single-op graph compute failed");
            ggml_backend_synchronize(backend);
            for (auto item:std::vector<std::pair<ggml_tensor *,const std::vector<uint8_t> *>>{{kbase,&kb},{vbase,&vb},{q,&qb},{mask,&mb}}) {
                std::vector<uint8_t> read(item.second->size());ggml_backend_tensor_get(item.first,read.data(),0,read.size());
                require(read==*item.second,"Single-op read-only input changed after attention");
            }
            std::vector<float> kval(width*tokens),vval(kval.size()),query(width*batch*heads),actual(query.size());
            std::memcpy(query.data(),qb.data(),qb.size());
            for (int r=0;r<tokens;++r) {
                if (type==GGML_TYPE_Q8_0) {
                    ggml_get_type_traits(type)->to_float(kb.data()+r*stride,kval.data()+r*width,width);
                    ggml_get_type_traits(type)->to_float(vb.data()+r*stride,vval.data()+r*width,width);
                } else {
                    std::memcpy(kval.data()+r*width,kb.data()+r*stride,width*4);
                    std::memcpy(vval.data()+r*width,vb.data()+r*stride,width*4);
                }
            }
            ggml_backend_tensor_get(out,actual.data(),0,actual.size()*4);
            unsigned failed=0,checked=0;double maximum=0;
            for (int b=0;b<batch;++b) for (int h=0;h<heads;++h) {
                std::vector<double> weights(12+b);double high=-std::numeric_limits<double>::infinity(),sum=0;
                for (size_t r=0;r<weights.size();++r) {
                    double score=0;for (size_t c=0;c<width;++c) score+=double(kval[r*width+c])*query[(h*batch+b)*width+c];
                    weights[r]=score*0.125;high=std::max(high,weights[r]);
                }
                for (auto & w:weights) {w=std::exp(w-high);sum+=w;}
                for (size_t c=0;c<width;++c) {
                    double reference=0;for (size_t r=0;r<weights.size();++r) reference+=weights[r]*vval[r*width+c]/sum;
                    const auto observed=actual[(b*heads+h)*width+c];const auto error=std::fabs(observed-reference);
                    if (!std::isfinite(observed) || error>0.002) ++failed;++checked;maximum=std::max(maximum,error);
                    std::fprintf(stderr,"SINGLE_ATTN_REFERENCE path=%s b=%d h=%d c=%zu actual=%.9g expected=%.12g\n",name,b,h,c,observed,reference);
                }
            }
            std::printf("{\"path\":\"%s\",\"reference_checks\":%u,\"failed\":%u,\"max_absolute_error\":%.12g,\"absolute_tolerance\":0.002,\"all_GPU_inputs_unchanged\":true,\"attention_nodes\":1,\"cache_writes_or_gather\":false}\n",name,checked,failed,maximum);std::fflush(stdout);
            total_failed+=failed;ggml_backend_buffer_free(work);work=nullptr;ggml_free(ctx);ctx=nullptr;
        }
        result=total_failed?1:0;
    } catch (const std::exception & error) {std::fprintf(stderr,"Single-op GPU attention replay failed: %s\n",error.what());}
    if (backend) ggml_backend_synchronize(backend);if (work) ggml_backend_buffer_free(work);
    if (ctx) ggml_free(ctx);if (backend) ggml_backend_free(backend);return result;
}
