#pragma once
#include "native_mtp_processing_model.hpp"
#include "native_context_partial_probe.hpp"
#include "native_speculative_group_checkpoint.hpp"

namespace strata_mtp_processing_test {
struct fixture {
    strata_context_partial_probe probe;
    std::unique_ptr<llama_context> target,draft;
    std::array<llama_tokens,2> prompts,results;
    std::array<std::vector<std::vector<llama_token_data>>,2> distributions;
    common_speculative spec;
    common_speculative_impl_draft_mtp * driver=nullptr;
    fixture(model & model) {
        auto cp=llama_context_default_params();cp.n_ctx=256;cp.n_batch=32;cp.n_ubatch=4;cp.n_seq_max=2;cp.n_rs_seq=2;
        cp.embeddings=true;cp.pooling_type=LLAMA_POOLING_TYPE_NONE;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_ENABLED;cp.type_k=cp.type_v=GGML_TYPE_Q8_0;cp.offload_kqv=false;cp.kv_unified=true;cp.n_threads=cp.n_threads_batch=1;
        cp.abort_callback=strata_context_partial_probe::abort;cp.abort_callback_data=&probe;
        target=std::make_unique<llama_context>(model,cp);cp.ctx_type=LLAMA_CONTEXT_TYPE_MTP;draft=std::make_unique<llama_context>(model,cp);
        common_params_speculative params;params.draft.ctx_tgt=target.get();params.draft.ctx_dft=draft.get();params.draft.backend_sampling=false;params.draft.probabilistic=true;params.draft.n_max=3;params.draft.p_min=0;
        spec.impls.push_back(std::make_unique<common_speculative_impl_draft_mtp>(params,2));driver=static_cast<common_speculative_impl_draft_mtp *>(spec.impls[0].get());spec.impl_last.resize(2,nullptr);spec.dparams.resize(2);
        for (int seq=0;seq<2;++seq) spec.dparams[seq]={false,3,0,0,&prompts[seq],&results[seq],&distributions[seq],0.8f,uint32_t(42+seq)};
    }
    common_batch input(int first,int rows) {
        common_batch batch(target.get());for (int seq=0;seq<2;++seq) for (int p=first;p<first+rows;++p) batch.add((seq*5+p)%16,p,seq,true);return batch;
    }
    void initial() {
        auto batch=input(0,4);require(llama_process(target.get(),LLAMA_PROCESS_TYPE_DECODE,batch.get())==0 && common_speculative_process(&spec,batch),"Actual initial MTP process failed");
        target->synchronize();draft->synchronize();
        for (int seq=0;seq<2;++seq) {for (int p=0;p<4;++p) prompts[seq].push_back((seq*5+p)%16);common_speculative_begin(&spec,seq,prompts[seq]);}
    }
    void arm() {probe.context=draft.get();probe.armed=true;probe.stop=false;probe.successful=0;probe.aborted_returns=0;strata_context_partial_probe_select(&probe);}
    void clear_owned_fault() {strata_context_partial_probe_select(nullptr);probe.stop=false;probe.armed=false;}
    void configure_draft() {
        for (int seq=0;seq<2;++seq) {
            for (int p=4;p<8;++p) prompts[seq].push_back((seq*5+p)%16);
            spec.dparams[seq]={true,3,8,llama_token((seq*5+7)%16),&prompts[seq],&results[seq],&distributions[seq],0.8f,uint32_t(42+seq)};
        }
    }
};
static uint64_t same_outputs(llama_context & a,llama_context & b,int rows) {
    a.synchronize();b.synchronize();uint64_t count=0;
    for (auto pair:{std::make_pair(a.get_embeddings(),b.get_embeddings()),std::make_pair(a.get_embeddings_nextn(),b.get_embeddings_nextn())}) {
        require(pair.first && pair.second,"Missing real synthetic MTP hidden output");for (int i=0;i<rows*128;++i) {require(pair.first[i]==pair.second[i],"Actual MTP continuation hidden output differs");++count;}
    }
    const auto * left=a.get_logits();const auto * right=b.get_logits();require(left && right,"Missing native logits output");
    for (int i=0;i<rows*16;++i) {require(left[i]==right[i],"Actual MTP continuation logits differ");++count;}return count;
}
static uint64_t same_distributions(const fixture & a,const fixture & b) {
    uint64_t count=0;for (int seq=0;seq<2;++seq) {
        require(a.results[seq]==b.results[seq] && a.distributions[seq].size()==b.distributions[seq].size(),"Actual MTP token/distribution extent differs");
        for (size_t i=0;i<a.distributions[seq].size();++i) {const auto & left=a.distributions[seq][i];const auto & right=b.distributions[seq][i];require(left.size()==right.size(),"Actual MTP candidate extent differs");for (size_t j=0;j<left.size();++j) {require(left[j].id==right[j].id && left[j].logit==right[j].logit && left[j].p==right[j].p,"Actual MTP candidate distribution differs");count+=3;}}
    }return count;
}
}

extern "C" bool strata_test_mtp_processing(uint64_t * out,size_t count) {
    using namespace strata_mtp_processing_test;
    if (!out || count<16) return false;std::fill(out,out+count,0);
    try {
        model model;fixture candidate(model),control(model);candidate.initial();control.initial();out[0]=1;
        require(state(*candidate.target)==state(*control.target) && state(*candidate.draft)==state(*control.draft),"Actual initial MTP state differs");
        std::string error;auto checkpoint=strata_speculative_group_checkpoint::capture(candidate.spec,501,4*1024*1024,error);if (!checkpoint) throw std::runtime_error(error);out[12]=checkpoint->tracked_visible_bytes();
        const auto target_before=state(*candidate.target),draft_before=state(*candidate.draft);const auto pending_before=candidate.driver->pending_h;
        auto incoming=candidate.input(4,4);require(llama_process(candidate.target.get(),LLAMA_PROCESS_TYPE_DECODE,incoming.get())==0,"Actual target verification decode failed");candidate.arm();
        require(!common_speculative_process(&candidate.spec,incoming),"Actual MTP process did not propagate native failure");candidate.draft->synchronize();strata_context_partial_probe_select(nullptr);
        require(candidate.probe.successful==1 && candidate.probe.aborted_returns==1 && state(*candidate.target)!=target_before && state(*candidate.draft)!=draft_before,"Actual MTP process partial-compute witness absent");out[1]=candidate.probe.successful;out[2]=candidate.probe.aborted_returns;
        require(!checkpoint->restore(candidate.spec,501,error),"Active MTP process cancellation accepted restore");++out[13];candidate.clear_owned_fault();
        if (!checkpoint->restore(candidate.spec,501,error)) throw std::runtime_error(error);
        require(checkpoint->raw_tensor_bytes_restored() && checkpoint->complete_output_bytes_restored() && state(*candidate.target)==target_before && state(*candidate.draft)==draft_before && candidate.driver->pending_h==pending_before,"Actual MTP process transaction did not restore full backing/owners");out[3]=1;
        require(!checkpoint->restore(candidate.spec,501,error),"Consumed process checkpoint replay accepted");++out[14];checkpoint.reset();
        for (auto * f:{&candidate,&control}) {auto input=f->input(4,4);require(llama_process(f->target.get(),LLAMA_PROCESS_TYPE_DECODE,input.get())==0 && common_speculative_process(&f->spec,input),"Actual restored MTP process continuation failed");}
        require(state(*candidate.target)==state(*control.target) && state(*candidate.draft)==state(*control.draft) && candidate.driver->pending_h==control.driver->pending_h && candidate.driver->verify_h==control.driver->verify_h && candidate.driver->verify_h_rows==control.driver->verify_h_rows,"Actual MTP process continuation state differs");
        out[4]=same_outputs(*candidate.target,*control.target,8)+same_outputs(*candidate.draft,*control.draft,8);
        candidate.configure_draft();control.configure_draft();checkpoint=strata_speculative_group_checkpoint::capture(candidate.spec,502,4*1024*1024,error);if (!checkpoint) throw std::runtime_error(error);out[12]=std::max(out[12],uint64_t(checkpoint->tracked_visible_bytes()));
        const auto draft_before_drafting=state(*candidate.draft);candidate.arm();common_speculative_draft(&candidate.spec);candidate.draft->synchronize();strata_context_partial_probe_select(nullptr);
        require(candidate.probe.successful==1 && candidate.probe.aborted_returns==1 && state(*candidate.draft)!=draft_before_drafting && candidate.results[0].size()==1 && candidate.results[1].size()==1 && candidate.distributions[0].size()==1 && candidate.distributions[1].size()==1,"Actual MTP draft partial-result/abort witness absent");out[5]=candidate.probe.successful;out[6]=candidate.probe.aborted_returns;out[7]=candidate.results[0].size()+candidate.results[1].size();
        require(!checkpoint->restore(candidate.spec,502,error),"Active MTP draft cancellation accepted restore");++out[13];candidate.clear_owned_fault();
        if (!checkpoint->restore(candidate.spec,502,error)) throw std::runtime_error(error);
        require(checkpoint->raw_tensor_bytes_restored() && checkpoint->complete_output_bytes_restored() && state(*candidate.draft)==draft_before_drafting && candidate.results[0].empty() && candidate.results[1].empty() && candidate.distributions[0].empty() && candidate.distributions[1].empty() && candidate.spec.dparams[0].drafting && candidate.spec.dparams[1].drafting && candidate.driver->n_call_draft==0,"Actual MTP draft result/RNG/control rollback failed");out[8]=1;
        require(!checkpoint->restore(candidate.spec,502,error),"Consumed draft checkpoint replay accepted");++out[14];checkpoint.reset();
        common_speculative_draft(&candidate.spec);common_speculative_draft(&control.spec);
        require(candidate.results[0].size()==3 && candidate.results[1].size()==3,"Actual restored MTP draft did not complete requested proposals");out[10]=candidate.results[0].size()+candidate.results[1].size();out[9]=same_distributions(candidate,control);
        require(state(*candidate.draft)==state(*control.draft) && candidate.driver->n_gen_tokens==control.driver->n_gen_tokens && candidate.spec.impl_last[0]==candidate.driver && candidate.spec.impl_last[1]==candidate.driver,"Actual MTP wrapper selection/counter continuation differs");
        for (auto * f:{&candidate,&control}) {
            // Match the caller's normal speculative-tail retirement before re-evaluating proposals.
            for (int seq=0;seq<2;++seq) require(llama_memory_seq_rm(llama_get_memory(f->draft.get()),seq,8,-1),"Native speculative-tail retirement refused");
            require(state(*f->draft)==draft_before_drafting,"Speculative-tail retirement changed the accepted draft prefix");
            common_batch verify(f->target.get());for (int seq=0;seq<2;++seq) {verify.add(f->spec.dparams[seq].id_last,8,seq,true);for (int i=0;i<3;++i) verify.add(f->results[seq][i],9+i,seq,true);}
            require(llama_process(f->target.get(),LLAMA_PROCESS_TYPE_DECODE,verify.get())==0 && common_speculative_process(&f->spec,verify),"Actual target proposal verification/MTP catch-up failed");
            common_speculative_accept(&f->spec,0,1);common_speculative_accept(&f->spec,1,2);
            for (int seq=0;seq<2;++seq) for (int j=0;j<128;++j) {require(f->driver->pending_h[seq][j]==f->driver->verify_h[seq][(seq+1)*128+j],"Actual MTP accept used wrong verification owner/row");if (f==&candidate) ++out[11];}
        }
        require(state(*candidate.target)==state(*control.target) && state(*candidate.draft)==state(*control.draft) && candidate.driver->pending_h==control.driver->pending_h && candidate.driver->n_acc_tokens==3 && candidate.driver->n_call_accept==2,"Actual MTP accepted continuation state/counters differ");out[15]=1;return true;
    } catch (const std::exception & e) {strata_context_partial_probe_select(nullptr);std::fprintf(stderr,"MTP_PROCESSING_REFUSED %s\n",e.what());return false;}
}
