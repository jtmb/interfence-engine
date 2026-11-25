#pragma once
// Actual CPU memory and sampler owners. No weights, inference graph or MTP driver.
#include "llama-model.h"
#include "llama-memory-hybrid.h"
#include "llama-io.h"
#include "ggml-backend.h"
#include <array>
#include <cstring>
#include <memory>
#include <vector>

namespace request_native_state {
struct metadata_model : llama_model {
    metadata_model():llama_model(llama_model_default_params()) {
        attn_rot=false;hparams={};auto & h=hparams;
        h.n_embd=128;h.n_layer_all=2;h.n_embd_head_k_full=64;h.n_embd_head_v_full=64;
        h.n_head_arr.fill(2);h.n_head_kv_arr.fill(1);h.is_recr_impl[1]=true;
        h.ssm_d_conv=4;h.ssm_d_inner=8;h.ssm_d_state=4;h.ssm_n_group=1;
    }
    void load_stats(llama_model_loader &) override {throw std::runtime_error("Native state fixture refuses weights");}
    void load_hparams(llama_model_loader &) override {throw std::runtime_error("Native state fixture refuses weights");}
    void load_vocab(llama_model_loader &) override {throw std::runtime_error("Native state fixture refuses weights");}
    bool load_tensors(llama_model_loader &) override {throw std::runtime_error("Native state fixture refuses weights");}
    void load_arch_hparams(llama_model_loader &) override {throw std::runtime_error("Native state fixture refuses weights");}
    void load_arch_tensors(llama_model_loader &) override {throw std::runtime_error("Native state fixture refuses weights");}
    std::unique_ptr<llm_graph_context> build_arch_graph(const llm_graph_params &) const override {throw std::runtime_error("Native state fixture refuses inference");}
};
struct writer : llama_io_write_i {
    std::vector<uint8_t> bytes;
    void write(const void * p,size_t n) override {
        require(n<=1024*1024 && bytes.size()<=1024*1024-n,"Bounded native state exceeded");
        if (n) bytes.insert(bytes.end(),static_cast<const uint8_t *>(p),static_cast<const uint8_t *>(p)+n);
    }
    template<class T> void field(const T & value) {write(&value,sizeof(value));}
    void write_tensor(ggml_tensor * tensor,size_t offset,size_t n) override {
        require(n<=1024*1024,"Bounded tensor state exceeded");std::vector<uint8_t> data(n);
        ggml_backend_tensor_get(tensor,data.data(),offset,n);write(data.data(),n);
    }
    size_t n_bytes() override {return bytes.size();}
};
struct sampler_delete {void operator()(llama_sampler * p) const {if (p) llama_sampler_free(p);}};
using sampler=std::unique_ptr<llama_sampler,sampler_delete>;
struct fixture {
    metadata_model model,draft_model;
    std::unique_ptr<llama_memory_hybrid> hybrid;
    std::unique_ptr<llama_kv_cache> draft;
    std::array<sampler,2> samplers;
    uint64_t checks=0;
    std::vector<uint8_t> original;
    static llama_ubatch batch(int sequence) {
        llama_ubatch b{};b.data=std::make_shared<llama_ubatch::data_t>();
        b.b_equal_seqs=1;b.n_tokens=b.n_seq_tokens=4;b.n_seqs=b.n_seqs_unq=1;b.n_pos=1;
        b.data->pos={0,1,2,3};b.data->seq_id_data={sequence};b.data->seq_id.assign(4,b.data->seq_id_data.data());
        b.data->n_seq_id.assign(4,1);b.data->seq_id_unq={sequence};
        b.pos=b.data->pos.data();b.seq_id=b.data->seq_id.data();b.n_seq_id=b.data->n_seq_id.data();b.seq_id_unq=b.data->seq_id_unq.data();return b;
    }
    static void fill(ggml_tensor * tensor,int salt) {
        require(tensor && ggml_nbytes(tensor)<=1024*1024,"Bounded seeded tensor required");
        if (tensor->type==GGML_TYPE_F32) {
            std::vector<float> data(ggml_nelements(tensor));for (size_t i=0;i<data.size();++i) data[i]=float(int((i+salt)%67)-33)/64;
            ggml_backend_tensor_set(tensor,data.data(),0,data.size()*sizeof(float));
        } else {
            require(tensor->type==GGML_TYPE_Q8_0 && ggml_nbytes(tensor)%34==0,"Expected packed Q8 storage");
            std::vector<uint8_t> data(ggml_nbytes(tensor));
            const ggml_fp16_t scale=ggml_fp32_to_fp16(1.0f/64);
            for (size_t i=0;i<data.size();i+=34) {std::memcpy(data.data()+i,&scale,2);for (size_t j=2;j<34;++j) data[i+j]=uint8_t(int((i+j+salt)%255)-127);}
            ggml_backend_tensor_set(tensor,data.data(),0,data.size());
        }
    }
    static void seed_cache(llama_kv_cache & cache) {
        for (int seq=0;seq<2;++seq) {auto b=batch(seq);auto s=cache.find_slot(b,true);require(!s.empty(),"Native attention owner preparation failed");cache.apply_ubatch(s,b);}
        auto b=batch(0);auto s=cache.find_slot(b,true);require(!s.empty(),"Native attention view layout failed");
        std::unique_ptr<ggml_context,decltype(&ggml_free)> meta(ggml_init({1024*1024,nullptr,true}),ggml_free);require(bool(meta),"Native state view metadata failed");
        for (auto layer:cache.get_layer_ids()) {
            fill(cache.get_k_storage(layer),layer+1);
            auto * view=cache.get_v(meta.get(),layer,256,s);require(view && view->view_src,"Native value storage view missing");fill(view->view_src,layer+2);
        }
    }
    static std::vector<llama_token> continuation(const llama_sampler * source) {
        sampler clone(llama_sampler_clone(source));require(bool(clone),"Native sampler clone unavailable");std::vector<llama_token> output;
        for (int step=0;step<64;++step) {
            std::array<llama_token_data,16> logits{};
            for (int i=0;i<16;++i) logits[i]={i,float((i*13+step*7)%31)/17,0};
            llama_token_data_array data{logits.data(),logits.size(),-1,false};llama_sampler_apply(clone.get(),&data);
            require(data.selected>=0 && size_t(data.selected)<data.size,"Native sampler selected invalid entry");
            auto token=data.data[data.selected].id;output.push_back(token);llama_sampler_accept(clone.get(),token);
        }
        return output;
    }
    fixture() {
        hybrid=std::make_unique<llama_memory_hybrid>(model,false,GGML_TYPE_Q8_0,GGML_TYPE_Q8_0,false,256,0,LLAMA_SWA_TYPE_NONE,GGML_TYPE_F32,GGML_TYPE_F32,8,2,2,false,true);
        draft_model.hparams.n_layer_all=1;draft_model.hparams.is_recr_impl.fill(0);
        draft=std::make_unique<llama_kv_cache>(draft_model,false,draft_model.hparams,GGML_TYPE_Q8_0,GGML_TYPE_Q8_0,false,false,true,256,2,0,LLAMA_SWA_TYPE_NONE,nullptr,llama_kv_cache::layer_filter_cb{},llama_kv_cache::layer_reuse_cb{},llama_kv_cache::layer_share_cb{});
        seed_cache(*hybrid->get_mem_attn());seed_cache(*draft);
        auto * recurrent=hybrid->get_mem_recr();
        for (int seq=0;seq<2;++seq) {auto b=batch(seq);require(recurrent->find_slot(b),"Native recurrent owner preparation failed");recurrent->set_rs_idx(seq,1);}
        for (auto * tensor:recurrent->r_l) if (tensor) fill(tensor,7);
        for (auto * tensor:recurrent->s_l) if (tensor) fill(tensor,11);
        for (int seq=0;seq<2;++seq) {
            samplers[seq].reset(llama_sampler_chain_init(llama_sampler_chain_default_params()));require(bool(samplers[seq]),"Native sampler owner allocation failed");
            llama_sampler_chain_add(samplers[seq].get(),llama_sampler_init_penalties(16,64,1.1f,0.1f,0.1f));
            llama_sampler_chain_add(samplers[seq].get(),llama_sampler_init_dist(42+seq));
            for (auto token:{1,4,2}) llama_sampler_accept(samplers[seq].get(),token);
        }
        original=capture();require(!original.empty(),"Native owners unexpectedly empty");
    }
    std::vector<uint8_t> capture() const {
        writer w;hybrid->state_write(w);draft->state_write(w);
        auto * r=hybrid->get_mem_recr();
        for (auto v:{r->head,r->size,r->used,r->n_rs_seq,r->n}) w.field(v);w.field(r->rs_z);
        for (auto v:r->rs_idx) w.field(v);
        for (const auto & cell:r->cells) {w.field(cell.pos);w.field(cell.src);w.field(cell.src0);w.field(cell.tail);w.field(cell.seq_id.size());for (auto seq:cell.seq_id) w.field(seq);}
        for (auto * tensor:r->r_l) if (tensor) w.write_tensor(tensor,0,ggml_nbytes(tensor));
        for (auto * tensor:r->s_l) if (tensor) w.write_tensor(tensor,0,ggml_nbytes(tensor));
        for (const auto & source:samplers) {auto tokens=continuation(source.get());w.write(tokens.data(),tokens.size()*sizeof(llama_token));}
        return w.bytes;
    }
    void unchanged() {require(capture()==original,"Pressure or cancellation changed actual native owner state");++checks;}
    void qualify_sequence_retirement() {
        unchanged();
        require(!hybrid->seq_rm(1,1,-1),"Unsupported native recurrent rollback was accepted");
        unchanged();
        writer before;hybrid->state_write(before,1);draft->state_write(before,1);
        auto sampler_before=continuation(samplers[1].get());
        require(hybrid->seq_rm(0,0,-1) && draft->seq_rm(0,0,-1),"Native sequence retirement failed");
        samplers[0].reset();
        require(hybrid->seq_pos_max(0)==-1 && draft->seq_pos_max(0)==-1,"Native sequence ownership remained after removal");
        writer after;hybrid->state_write(after,1);draft->state_write(after,1);
        require(before.bytes==after.bytes && sampler_before==continuation(samplers[1].get()) && hybrid->seq_pos_max(1)==3 && draft->seq_pos_max(1)==3,"Native sequence retirement changed peer cache/recurrent/sampler state");
    }
};
}
