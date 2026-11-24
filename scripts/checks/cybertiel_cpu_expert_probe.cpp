#include "ggml.h"
#include "ggml-backend.h"
#include "ggml-cpu.h"
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

int main(int argc,char **argv) {
    ggml_init_params init{384*1024*1024,nullptr,false};
    ggml_context * ctx=ggml_init(init);
    ggml_backend_t cpu=ggml_backend_cpu_init();
    ggml_backend_cpu_set_n_threads(cpu,12);
    ggml_threadpool_t pool=nullptr;
    if (argc>1) {
        auto params=ggml_threadpool_params_default(12);
        pool=ggml_threadpool_new(&params);
        ggml_backend_cpu_set_threadpool(cpu,pool);
    }
    const int k=2048,m=512,experts=256,used=8,tokens=128;
    const ggml_type type=GGML_TYPE_Q5_K;
    auto weights=ggml_new_tensor_3d(ctx,type,k,m,experts);
    ggml_set_name(weights,"blk.0.ffn_gate_exps.weight");
    std::vector<float> row(k);
    for(int i=0;i<k;++i)row[i]=float(i%37-18)/19.f;
    std::vector<unsigned char> quant(ggml_row_size(type,k));
    ggml_quantize_chunk(type,row.data(),quant.data(),0,1,k,nullptr);
    for(int i=0;i<m*experts;++i)std::memcpy((char *)weights->data+i*quant.size(),quant.data(),quant.size());
    auto ids=ggml_new_tensor_2d(ctx,GGML_TYPE_I32,used,tokens);
    for(int i=0;i<used*tokens;++i)((int32_t *)ids->data)[i]=i%experts;
    auto input=ggml_new_tensor_3d(ctx,GGML_TYPE_F32,k,used,tokens);
    for(int i=0;i<k*used*tokens;++i)((float *)input->data)[i]=float(i%17-8)/13.f;
    auto out=ggml_mul_mat_id(ctx,weights,input,ids);
    auto graph=ggml_new_graph(ctx);ggml_build_forward_expand(graph,out);
    auto start=std::chrono::steady_clock::now();
    for(int repeat=0;repeat<3;++repeat)if(ggml_backend_graph_compute(cpu,graph)!=GGML_STATUS_SUCCESS)return 2;
    double seconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
    double sum=0;for(int i=0;i<m*used*tokens;++i){float value=((float *)out->data)[i];if(!std::isfinite(value))return 3;sum+=value;}
    std::printf("{\"seconds_three_graphs\":%.9f,\"sum\":%.9f,\"threads\":12,\"quant\":\"Q5_K\",\"experts\":256,\"tokens\":128,\"model_loaded\":false}\n",seconds,sum);
    ggml_backend_free(cpu);if(pool)ggml_threadpool_free(pool);ggml_free(ctx);return 0;
}
