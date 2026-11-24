#pragma once
// Real MTP object and vocab-only contexts; no scheduler, cache, weights or decode.
#include "llama-context.h"
#include "llama-model.h"
#include "server_request_pressure.hpp"

namespace strata_mtp_owner_test {
static void require(bool value,const char * message) {if (!value) throw std::runtime_error(message);}
struct metadata_model : llama_model {
    metadata_model():llama_model(llama_model_default_params()) {
        arch=LLM_ARCH_LLAMA;attn_rot=false;hparams={};auto & h=hparams;
        h.vocab_only=true;h.n_embd=128;h.n_layer_all=3;h.n_layer_nextn=1;h.n_ctx_train=256;
        h.n_embd_head_k_full=h.n_embd_head_v_full=64;h.n_head_arr.fill(2);h.n_head_kv_arr.fill(1);
        h.rope_freq_base_train=10000;h.rope_freq_scale_train=1;h.rope_attn_factor=1;h.causal_attn=true;
    }
    void load_stats(llama_model_loader &) override {throw std::runtime_error("MTP owner fixture refuses weights");}
    void load_hparams(llama_model_loader &) override {throw std::runtime_error("MTP owner fixture refuses weights");}
    void load_vocab(llama_model_loader &) override {throw std::runtime_error("MTP owner fixture refuses weights");}
    bool load_tensors(llama_model_loader &) override {throw std::runtime_error("MTP owner fixture refuses weights");}
    void load_arch_hparams(llama_model_loader &) override {throw std::runtime_error("MTP owner fixture refuses weights");}
    void load_arch_tensors(llama_model_loader &) override {throw std::runtime_error("MTP owner fixture refuses weights");}
    std::unique_ptr<llm_graph_context> build_arch_graph(const llm_graph_params &) const override {throw std::runtime_error("MTP owner fixture refuses inference");}
};
}
#if defined(STRATA_NATIVE_SLOT_OWNER_FIXTURE)
extern "C" bool strata_test_actual_slot_owners(llama_context *,llama_context *,uint64_t *,size_t);
#endif
extern "C" bool strata_test_mtp_owner(uint64_t * out,size_t count) {
    using namespace strata_mtp_owner_test;
    if (!out || count<6) return false;std::fill(out,out+count,0);out[0]=1;
    try {
        metadata_model model;auto cp=llama_context_default_params();cp.n_ctx=256;cp.n_batch=8;cp.n_ubatch=4;cp.n_seq_max=2;cp.kv_unified=true;
        llama_context target(model,cp);cp.ctx_type=LLAMA_CONTEXT_TYPE_MTP;llama_context draft(model,cp);
        require(target.get_memory()==nullptr && draft.get_memory()==nullptr && target.get_sched()==nullptr && draft.get_sched()==nullptr,"Vocab-only fixture unexpectedly has compute ownership");
        common_params_speculative params;params.draft.ctx_tgt=&target;params.draft.ctx_dft=&draft;params.draft.n_max=3;params.draft.backend_sampling=false;
        common_speculative_impl_draft_mtp mtp(params,2);
        require(mtp.n_embd==128 && mtp.smpls.size()==2 && mtp.backend_chains.size()==2,"Actual MTP constructor geometry differs");
        for (int seq=0;seq<2;++seq) {
            mtp.verify_h_rows[seq]=3;mtp.verify_h[seq].resize(3*128);
            for (size_t i=0;i<mtp.verify_h[seq].size();++i) mtp.verify_h[seq][i]=float(seq*1024+i)/64;
            mtp.i_batch_beg[seq]=seq*3;mtp.i_batch_end[seq]=seq*3+2;mtp.i_last[seq]=seq;
            mtp.chain_h.resize(2);mtp.chain_h[seq].assign(128,float(seq+1));common_sampler_accept(mtp.smpls[seq].get(),seq+1,true);
        }
        const auto pending=mtp.pending_h,verify=mtp.verify_h,chain=mtp.chain_h;
        const auto rows=mtp.verify_h_rows,beg=mtp.i_batch_beg,end=mtp.i_batch_end,last=mtp.i_last;
        server_request_pressure gate;uint64_t syncs=0,waits=0,requeues=0;
        require(gate.defer(true,{true,1,8ULL*1024*1024*1024},[&]() {target.synchronize();draft.synchronize();++syncs;},[&]() {++waits;},[&]() {++requeues;}),"MTP pressure boundary did not refuse");
        require(syncs==1 && waits==1 && requeues==1 && pending==mtp.pending_h && verify==mtp.verify_h && chain==mtp.chain_h && rows==mtp.verify_h_rows && beg==mtp.i_batch_beg && end==mtp.i_batch_end && last==mtp.i_last,"Pressure changed actual MTP control state");out[1]=1;
        mtp.accept(0,1,false);
        require(std::equal(mtp.pending_h[0].begin(),mtp.pending_h[0].end(),verify[0].begin()+128) && mtp.pending_h[1]==pending[1],"Actual MTP accept changed wrong carryover owner");out[2]=1;
        const auto before=mtp.pending_h;mtp.accept(-1,0,false);mtp.accept(2,0,false);require(mtp.pending_h==before,"Invalid MTP sequence modified carryover");out[3]=1;
        mtp.accept(1,65535,false);require(std::equal(mtp.pending_h[1].begin(),mtp.pending_h[1].end(),verify[1].begin()+256) && mtp.pending_h[0]==before[0],"MTP accepted-row clamp changed peer carryover");
        std::vector<uint8_t> disk_state;require(!mtp.get_state(0,disk_state) && disk_state.empty(),"MTP unexpectedly claims serializable checkpoint support");out[4]=1;
        require(common_sampler_last(mtp.smpls[0].get())==1 && common_sampler_last(mtp.smpls[1].get())==2,"MTP sampler owner history changed");out[5]=1;
#if defined(STRATA_NATIVE_SLOT_OWNER_FIXTURE)
        require(count>=7,"Actual slot owner result extent too small");uint64_t slot_checks[4]{};
        require(strata_test_actual_slot_owners(&target,&draft,slot_checks,4) && std::all_of(slot_checks,slot_checks+4,[](uint64_t x) {return x==1;}),"Actual server slot ownership failed");out[6]=1;
#endif
        return true;
    } catch (const std::exception & e) {std::fprintf(stderr,"MTP_OWNER_REFUSED %s\n",e.what());return false;}
}
