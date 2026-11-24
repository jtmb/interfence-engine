#pragma once
#include "native_context_partial_model.hpp"
#include "native_context_partial_probe.hpp"

extern "C" bool strata_test_context_group(uint64_t * out,size_t count) {
    using namespace strata_context_partial_test;
    if (!out || count<16) return false;std::fill(out,out+count,0);
    try {
        model model;auto cp=llama_context_default_params();cp.n_ctx=256;cp.n_batch=16;cp.n_ubatch=4;cp.n_seq_max=2;cp.n_rs_seq=2;cp.embeddings=true;cp.pooling_type=LLAMA_POOLING_TYPE_NONE;
        cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_ENABLED;cp.type_k=cp.type_v=GGML_TYPE_Q8_0;cp.offload_kqv=false;cp.kv_unified=true;cp.n_threads=cp.n_threads_batch=1;
        strata_context_partial_probe probe;cp.abort_callback=strata_context_partial_probe::abort;cp.abort_callback_data=&probe;
        llama_context target(model,cp),target_control(model,cp);cp.ctx_type=LLAMA_CONTEXT_TYPE_MTP;llama_context draft(model,cp),draft_control(model,cp);
        common_params_speculative params;params.draft.ctx_tgt=&target;params.draft.ctx_dft=&draft;params.draft.backend_sampling=false;params.draft.n_max=3;
        common_speculative wrapper;wrapper.impls.push_back(std::make_unique<common_speculative_impl_draft_mtp>(params,2));auto & driver=*static_cast<common_speculative_impl_draft_mtp *>(wrapper.impls[0].get());
        target_control.set_embeddings_nextn(true,false);draft_control.set_embeddings_nextn(true,true);
        llama_tokens prompt0{1,2,3},prompt1{4,5},result0{6,7},result1{8};std::vector<std::vector<llama_token_data>> distribution0{{{1,0.5f,0.75f},{2,0.25f,0.25f}}},distribution1{{{3,1.0f,1.0f}}};
        wrapper.dparams={{true,3,4,3,&prompt0,&result0,&distribution0,0.8f,42},{false,2,4,5,&prompt1,&result1,&distribution1,0.7f,43}};wrapper.impl_last={&driver,nullptr};wrapper.synth_probs={0.5,0.25};
        common_sampler_accept(driver.smpls[0].get(),1,true);common_sampler_accept(driver.smpls[1].get(),2,true);
        for (auto * context:{&target,&draft,&target_control,&draft_control}) {for (int seq=0;seq<2;++seq) {auto data=embeddings(seq*20,4);auto input=batch(*context,data,0,seq);require(context->decode(*input)==0,"Group initial actual decode failed");context->synchronize();}}
        out[0]=1;const auto target_before=state(target),draft_before=state(draft);out[1]=target_before.size()+draft_before.size();
        const auto outputs_before=std::vector<float>(target.get_embeddings(),target.get_embeddings()+4*128);const auto nextn_before=std::vector<float>(target.get_embeddings_nextn(),target.get_embeddings_nextn()+4*128);
        const auto prompt_before=prompt0,result_before=result0;const auto pending_before=driver.pending_h;const auto q0_before=distribution0,q1_before=distribution1;
        auto same_distribution=[](const auto & a,const auto & b) {if (a.size()!=b.size()) return false;for (size_t i=0;i<a.size();++i) {if (a[i].size()!=b[i].size()) return false;for (size_t j=0;j<a[i].size();++j) if (a[i][j].id!=b[i][j].id || a[i][j].logit!=b[i][j].logit || a[i][j].p!=b[i][j].p) return false;}return true;};
        std::string error;auto checkpoint=strata_speculative_group_checkpoint::capture(wrapper,301,4*1024*1024,error);if (!checkpoint) throw std::runtime_error("Group capture refused: "+error);out[2]=checkpoint->tracked_visible_bytes();
        driver.backend_chains[0]=llama_sampler_chain_init(llama_sampler_chain_default_params());
        require(!strata_speculative_group_checkpoint::capture(wrapper,399,4*1024*1024,error) && error=="active backend sampler checkpoint unsupported","Late group capture did not refuse backend control owner");
        llama_sampler_free(driver.backend_chains[0]);driver.backend_chains[0]=nullptr;
        require(!strata_speculative_group_checkpoint::capture(wrapper,399,out[2]-1,error),"Late group budget refusal absent");out[14]=2;
        probe.context=&target;probe.armed=true;probe.stop=false;probe.successful=0;
        // The actual context TU owns the observer hook; the setter selects this caller-owned callback data.
        strata_context_partial_probe_select(&probe);
        auto more=embeddings(4,8);auto input=batch(target,more,4,0);const int status=target.decode(*input);target.synchronize();strata_context_partial_probe_select(nullptr);
        require(status==2 && probe.successful==1 && state(target)!=target_before && state(draft)==draft_before,"Actual partial group mutation witness absent");out[3]=1;out[4]=probe.successful;out[5]=status;
        probe.context=&draft;probe.stop=false;probe.successful=0;strata_context_partial_probe_select(&probe);input=batch(draft,more,4,0);
        const int draft_status=draft.decode(*input);draft.synchronize();strata_context_partial_probe_select(nullptr);
        require(draft_status==2 && probe.successful==1 && state(draft)!=draft_before,"Actual partial draft mutation witness absent");out[12]=probe.successful;out[13]=draft_status;
        result0={99,98};result1={97};distribution0={{{9,9,9}}};distribution1.clear();wrapper.dparams[0].n_max=1;wrapper.dparams[0].drafting=false;wrapper.impl_last={nullptr,&driver};wrapper.synth_probs={0.99};
        driver.pending_h[0].assign(128,99);driver.i_last[0]=99;driver.n_call_draft=99;common_sampler_accept(driver.smpls[0].get(),12,true);
        require(!checkpoint->restore(wrapper,301,error) && state(target)!=target_before && result0==llama_tokens({99,98}),"Cancelled owner restored partial work");++out[8];
        probe.stop=false;probe.armed=false;
        auto wrong_result=llama_tokens{77};wrapper.dparams[0].result=&wrong_result;require(!checkpoint->restore(wrapper,301,error) && wrong_result==llama_tokens({77}),"Reused caller result owner was overwritten");wrapper.dparams[0].result=&result0;++out[8];
        require(!checkpoint->restore(wrapper,302,error) && result0==llama_tokens({99,98}),"Wrong group lease restored");++out[8];
        if (!checkpoint->restore(wrapper,301,error)) throw std::runtime_error("Actual partial group restoration failed: "+error);
        require(checkpoint->raw_tensor_bytes_restored(),"Packed cache/recurrent raw tensor bytes not restored");require(checkpoint->complete_output_bytes_restored(),"Complete target/draft output backing not restored");out[6]=1;
        require(state(target)==target_before && state(draft)==draft_before && std::vector<float>(target.get_embeddings(),target.get_embeddings()+4*128)==outputs_before && std::vector<float>(target.get_embeddings_nextn(),target.get_embeddings_nextn()+4*128)==nextn_before,"Context canonical state or outputs not restored");
        require(prompt0==prompt_before && result0==result_before && result1==llama_tokens({8}) && same_distribution(distribution0,q0_before) && same_distribution(distribution1,q1_before) && wrapper.dparams[0].drafting && wrapper.dparams[0].n_max==3 && wrapper.impl_last[0]==&driver && wrapper.impl_last[1]==nullptr && wrapper.synth_probs==std::vector<double>({0.5,0.25}) && driver.pending_h==pending_before && driver.i_last[0]==-1 && driver.n_call_draft==0 && common_sampler_last(driver.smpls[0].get())==1 && common_sampler_last(driver.smpls[1].get())==2,"Wrapper/result/MTP control restoration failed");out[7]=1;
        require(!checkpoint->restore(wrapper,301,error),"Consumed group replay accepted");++out[8];checkpoint.reset();
        // Derived native graphs and allocator rebuild on the next real decode; compare untouched control contexts.
        for (auto pair:{std::make_pair(&target,&target_control),std::make_pair(&draft,&draft_control)}) {
            auto a=batch(*pair.first,more,4,0),b=batch(*pair.second,more,4,0);require(pair.first->decode(*a)==0 && pair.second->decode(*b)==0,"Actual restored continuation decode failed");pair.first->synchronize();pair.second->synchronize();
            require(state(*pair.first)==state(*pair.second),"Restored continuation memory differs from untouched native control");
            const auto * left=pair.first->get_embeddings();const auto * right=pair.second->get_embeddings();for (size_t i=0;i<8*128;++i) {require(left[i]==right[i],"Restored continuation output differs from untouched native control");++out[9];}
        }
        require(probe.stop==false && out[9]==2048,"Owned fault did not clear before explicit fixture continuation");out[10]=1;out[11]=1;return true;
    } catch (const std::exception & e) {strata_context_partial_probe_select(nullptr);std::fprintf(stderr,"CONTEXT_GROUP_REFUSED %s\n",e.what());return false;}
}
