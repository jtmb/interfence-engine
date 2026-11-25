#pragma once
#include "native_mtp_processing_fixture.hpp"
extern "C" bool strata_test_server_compute_owners(llama_context *,llama_context *,common_speculative *,llama_context *,uint64_t *,size_t);
extern "C" bool strata_test_server_partial_abort(llama_context *,llama_context *,common_speculative *,strata_context_partial_probe *,uint64_t *,size_t);

extern "C" bool strata_test_server_owner_suite(uint64_t * out,size_t count) {
    using namespace strata_mtp_processing_test;
    if (!out || count<20) return false;std::fill(out,out+count,0);
    try {
        model model;fixture subject(model),control(model);subject.initial();control.initial();
        auto batch=control.input(4,4);
        require(llama_process(control.target.get(),LLAMA_PROCESS_TYPE_DECODE,batch.get())==0 && common_speculative_process(&control.spec,batch),"Server CPU reference failed");
        require(strata_test_server_compute_owners(subject.target.get(),subject.draft.get(),&subject.spec,control.target.get(),out,count),"Actual server compute/queue/publication owner probe failed");
        fixture partial(model);partial.initial();
        require(strata_test_server_partial_abort(partial.target.get(),partial.draft.get(),&partial.spec,&partial.probe,out,count),"Actual server partial-abort probe failed");
        return true;
    } catch (const std::exception & e) {strata_context_partial_probe_select(nullptr);std::fprintf(stderr,"SERVER_OWNER_COMMON_REFUSED %s\n",e.what());return false;}
}
