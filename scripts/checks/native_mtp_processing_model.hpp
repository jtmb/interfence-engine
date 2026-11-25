#pragma once
#include "native_context_partial_model.hpp"
#include <array>

void strata_mtp_fixture_vocab_init(llama_vocab &);

namespace strata_mtp_processing_test {
using strata_context_partial_test::require;
using strata_context_partial_test::state;
struct graph;
struct model : strata_context_partial_test::model {
    ggml_context_ptr constants;
    ggml_backend_buffer_ptr storage;
    ggml_tensor * projection=nullptr;
    model() {
        strata_mtp_fixture_vocab_init(vocab);
        constants.reset(ggml_init({ggml_tensor_overhead()*4,nullptr,true}));require(bool(constants),"Synthetic MTP tensor metadata allocation failed");
        tok_embd=ggml_new_tensor_2d(constants.get(),GGML_TYPE_F32,128,16);projection=ggml_new_tensor_2d(constants.get(),GGML_TYPE_F32,128,16);
        ggml_set_name(tok_embd,"synthetic_token_table");ggml_set_name(projection,"synthetic_output_table");
        storage.reset(ggml_backend_alloc_ctx_tensors_from_buft(constants.get(),ggml_backend_cpu_buffer_type()));require(bool(storage),"Synthetic MTP constants allocation failed");
        std::array<float,128*16> values{};
        for (int id=0;id<16;++id) for (int j=0;j<128;++j) values[id*128+j]=float((id*7+j*3)%31-15)/64;
        ggml_backend_tensor_set(tok_embd,values.data(),0,sizeof(values));
        for (int id=0;id<16;++id) for (int j=0;j<128;++j) values[id*128+j]=float((id*11+j*5)%37-18)/128;
        ggml_backend_tensor_set(projection,values.data(),0,sizeof(values));
    }
    std::unique_ptr<llm_graph_context> build_arch_graph(const llm_graph_params &) const override;
};
struct graph : llm_graph_context {
    graph(const llm_graph_params & p,const model & fixture):llm_graph_context(p) {
        ggml_tensor * embedding=nullptr;
        if (cparams.ctx_type==LLAMA_CONTEXT_TYPE_MTP) {
            auto input=std::make_unique<llm_graph_input_embd_h>(128,128);
            input->tokens=ggml_new_tensor_1d(ctx0,GGML_TYPE_I32,n_tokens);ggml_set_input(input->tokens);
            input->embd=ggml_new_tensor_2d(ctx0,GGML_TYPE_F32,128,n_tokens);ggml_set_input(input->embd);
            input->h=ggml_new_tensor_2d(ctx0,GGML_TYPE_F32,128,n_tokens);ggml_set_input(input->h);
            auto * token_rows=ubatch.token?ggml_get_rows(ctx0,fixture.tok_embd,input->tokens):input->embd;
            embedding=ggml_add(ctx0,token_rows,ggml_scale(ctx0,input->h,0.5f));res->add_input(std::move(input));
        } else embedding=build_inp_embd(fixture.tok_embd);
        auto * q=ggml_reshape_3d(ctx0,embedding,64,2,n_tokens);
        auto * k=ggml_cont(ctx0,ggml_view_3d(ctx0,embedding,64,1,n_tokens,64*sizeof(float),128*sizeof(float),0));auto * v=ggml_scale(ctx0,k,0.5f);
        ggml_tensor * attention=nullptr;
        if (cparams.ctx_type==LLAMA_CONTEXT_TYPE_MTP) attention=build_attn(build_attn_inp_kv(),nullptr,nullptr,nullptr,q,k,v,nullptr,nullptr,nullptr,0.125f,2);
        else {
            auto * memory=build_inp_mem_hybrid();attention=build_attn(memory->get_attn(),nullptr,nullptr,nullptr,q,k,v,nullptr,nullptr,nullptr,0.125f,0);
            const auto * recurrent=static_cast<const llama_memory_hybrid_context *>(mctx)->get_recr();
            for (auto * tensor:{recurrent->get_r_l(1),recurrent->get_s_l(1)}) {
                const int64_t width=tensor->ne[0];auto * previous=build_rs(memory->get_recr(),tensor,width,ubatch.n_seqs);
                auto * mean=ggml_mean(ctx0,ggml_transpose(ctx0,ggml_mean(ctx0,ggml_sum_rows(ctx0,embedding))));
                auto * updated=ggml_scale(ctx0,ggml_add1(ctx0,previous,mean),0.5f);
                auto * destination=ggml_view_2d(ctx0,tensor,width,ubatch.n_seqs,tensor->nb[1],recurrent->get_head()*tensor->nb[1]);
                ggml_build_forward_expand(gf,ggml_cpy(ctx0,updated,destination));
            }
        }
        auto * selected=ggml_get_rows(ctx0,attention,build_inp_out_ids());
        res->t_embd=selected;res->t_h_nextn=cparams.embeddings_nextn_masked?selected:attention;
        res->t_logits=ggml_mul_mat(ctx0,fixture.projection,selected);res->t_layer_inp[0]=embedding;
        ggml_build_forward_expand(gf,res->t_h_nextn);ggml_build_forward_expand(gf,selected);
    }
};
inline std::unique_ptr<llm_graph_context> model::build_arch_graph(const llm_graph_params & p) const {return std::make_unique<graph>(p,*this);}
}
