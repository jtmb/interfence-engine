#pragma once
#include "llama-context.h"
#include "llama-cpp.h"
#include "llama-model.h"
#include "llama-memory-hybrid.h"
#include "llama-io.h"
#include "ggml-cpu.h"
#include <cstring>

namespace strata_context_partial_test {
inline void require(bool ok,const char * message) {if (!ok) throw std::runtime_error(message);}
struct graph : llm_graph_context {
    graph(const llm_graph_params & p):llm_graph_context(p) {
        auto input=std::make_unique<llm_graph_input_embd>(n_embd);
        auto * embedding=ggml_new_tensor_2d(ctx0,GGML_TYPE_F32,n_embd,n_tokens);input->embd=embedding;ggml_set_input(embedding);
        res->add_input(std::move(input));
        auto * q=ggml_reshape_3d(ctx0,embedding,64,2,n_tokens);
        auto * k=ggml_cont(ctx0,ggml_view_3d(ctx0,embedding,64,1,n_tokens,64*sizeof(float),n_embd*sizeof(float),0));
        auto * v=ggml_scale(ctx0,k,0.5f);
        ggml_tensor * attention=nullptr;
        if (cparams.ctx_type==LLAMA_CONTEXT_TYPE_MTP) {
            auto * memory=build_attn_inp_kv();attention=build_attn(memory,nullptr,nullptr,nullptr,q,k,v,nullptr,nullptr,nullptr,0.125f,2);
        } else {
            auto * memory=build_inp_mem_hybrid();attention=build_attn(memory->get_attn(),nullptr,nullptr,nullptr,q,k,v,nullptr,nullptr,nullptr,0.125f,0);
            auto * recurrent=memory->get_recr();const auto * context=static_cast<const llama_memory_hybrid_context *>(mctx)->get_recr();
            for (auto * storage:{context->get_r_l(1),context->get_s_l(1)}) {
                const int64_t width=storage->ne[0];auto * previous=build_rs(recurrent,storage,width,ubatch.n_seqs);
                auto * mean=ggml_mean(ctx0,ggml_sum_rows(ctx0,embedding));mean=ggml_mean(ctx0,ggml_transpose(ctx0,mean));
                auto * updated=ggml_scale(ctx0,ggml_add1(ctx0,previous,mean),0.5f);
                auto * destination=ggml_view_2d(ctx0,storage,width,ubatch.n_seqs,storage->nb[1],context->get_head()*storage->nb[1]);
                ggml_build_forward_expand(gf,ggml_cpy(ctx0,updated,destination));
            }
        }
        res->t_embd=attention;res->t_h_nextn=attention;res->t_layer_inp[0]=embedding;
        ggml_build_forward_expand(gf,attention);
    }
};
struct model : llama_model {
    static llama_model_params cpu_params() {auto p=llama_model_default_params();p.n_gpu_layers=0;return p;}
    model():llama_model(cpu_params()) {
        arch=LLM_ARCH_QWEN35;attn_rot=false;hparams={};auto & h=hparams;
        h.n_embd=128;h.n_layer_all=3;h.n_layer_nextn=1;h.n_ctx_train=256;
        h.n_embd_head_k_full=h.n_embd_head_v_full=64;h.n_head_arr.fill(2);h.n_head_kv_arr.fill(1);h.n_rot_full=h.n_rot_swa=64;h.is_recr_impl[1]=true;
        h.ssm_d_conv=4;h.ssm_d_inner=8;h.ssm_d_state=4;h.ssm_n_group=1;
        h.rope_freq_base_train=10000;h.rope_freq_scale_train=1;h.rope_attn_factor=1;h.causal_attn=true;
    }
    void load_stats(llama_model_loader &) override {throw std::runtime_error("Partial fixture refuses weight files");}
    void load_hparams(llama_model_loader &) override {throw std::runtime_error("Partial fixture refuses weight files");}
    void load_vocab(llama_model_loader &) override {throw std::runtime_error("Partial fixture refuses weight files");}
    bool load_tensors(llama_model_loader &) override {throw std::runtime_error("Partial fixture refuses weight files");}
    void load_arch_hparams(llama_model_loader &) override {throw std::runtime_error("Partial fixture refuses weight files");}
    void load_arch_tensors(llama_model_loader &) override {throw std::runtime_error("Partial fixture refuses weight files");}
    std::unique_ptr<llm_graph_context> build_arch_graph(const llm_graph_params & p) const override {return std::make_unique<graph>(p);}
};
struct writer : llama_io_write_i {
    std::vector<uint8_t> bytes;
    void write(const void * p,size_t n) override {require(n<=1024*1024 && bytes.size()<=1024*1024-n,"Partial fixture state bound");if (n) bytes.insert(bytes.end(),static_cast<const uint8_t *>(p),static_cast<const uint8_t *>(p)+n);}
    void write_tensor(ggml_tensor * tensor,size_t offset,size_t n) override {std::vector<uint8_t> data(n);ggml_backend_tensor_get(tensor,data.data(),offset,n);write(data.data(),n);}
    size_t n_bytes() override {return bytes.size();}
};
inline std::vector<uint8_t> state(llama_context & context) {context.synchronize();writer w;context.get_memory()->state_write(w);return w.bytes;}
inline std::vector<float> embeddings(int first,int count) {
    std::vector<float> data(count*128);for (int i=0;i<count;++i) for (int j=0;j<128;++j) data[i*128+j]=float(((first+i)*7+j*3)%31-15)/64;return data;
}
inline llama_batch_ext_ptr batch(llama_context & context,const std::vector<float> & data,int first,int sequence) {
    llama_batch_ext_ptr result(llama_batch_ext_init(&context));
    for (size_t i=0;i<data.size()/128;++i) {const auto row=llama_batch_ext_add_embd(result.get(),sequence,{data.data()+128*i,1,128});require(row>=0,"Partial fixture embedding batch refused");llama_pos pos=first+i;require(llama_batch_ext_set_pos(result.get(),row,&pos),"Partial fixture position refused");llama_batch_ext_set_output_logits(result.get(),row,true);}
    return result;
}
}
