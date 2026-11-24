#pragma once
#include "native_context_partial_model.hpp"
void strata_context_partial_probe_select(strata_context_partial_probe * value) {strata_partial_probe=value;}
extern "C" bool strata_test_context_partial(uint64_t * out,size_t count) {
    using namespace strata_context_partial_test;
    if (!out || count<8) return false;std::fill(out,out+count,0);
    try {
        model model;auto cp=llama_context_default_params();cp.n_ctx=256;cp.n_batch=16;cp.n_ubatch=4;cp.n_seq_max=2;cp.n_rs_seq=2;
        cp.embeddings=true;cp.pooling_type=LLAMA_POOLING_TYPE_NONE;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_ENABLED;cp.type_k=cp.type_v=GGML_TYPE_Q8_0;cp.offload_kqv=false;cp.kv_unified=true;cp.n_threads=cp.n_threads_batch=1;
        strata_context_partial_probe probe;cp.abort_callback=strata_context_partial_probe::abort;cp.abort_callback_data=&probe;
        llama_context target(model,cp);cp.ctx_type=LLAMA_CONTEXT_TYPE_MTP;llama_context draft(model,cp);
        require(target.get_sched() && draft.get_sched() && dynamic_cast<llama_memory_hybrid *>(target.get_memory()) && dynamic_cast<llama_kv_cache *>(draft.get_memory()),"Actual native context memory/scheduler absent");out[0]=1;
        target.set_embeddings_nextn(true,false);draft.set_embeddings_nextn(true,true);
        auto initial=embeddings(0,4);auto a=batch(target,initial,0,0),b=batch(draft,initial,0,0);
        require(target.decode(*a)==0 && draft.decode(*b)==0,"Actual target/draft initial decode failed");target.synchronize();draft.synchronize();out[1]=1;
        const auto before_target=state(target),before_draft=state(draft);out[6]=before_target.size();out[7]=before_draft.size();
        probe.context=&target;probe.armed=true;strata_partial_probe=&probe;
        auto more=embeddings(4,8);a=batch(target,more,4,0);const int status=target.decode(*a);target.synchronize();strata_partial_probe=nullptr;
        out[2]=probe.successful;out[3]=status;out[4]=probe.checks;
        require(status==2 && probe.successful==1 && probe.checks>0,"Actual CPU abort did not follow exactly one completed microbatch");
        require(state(target)!=before_target && state(draft)==before_draft,"Partial decode did not leave target-only state mutation");out[5]=1;
        return true;
    } catch (const std::exception & e) {strata_partial_probe=nullptr;std::fprintf(stderr,"CONTEXT_PARTIAL_REFUSED %s\n",e.what());return false;}
}
