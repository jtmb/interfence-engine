#pragma once
// Actual server cancellation/release branch with seeded slots and vocab-only contexts.
extern "C" bool strata_test_actual_slot_owners(llama_context * target,llama_context * draft,uint64_t * out,size_t count) {
    if (!target || !draft || !out || count<4) return false;std::fill(out,out+count,0);
    auto require=[](bool ok,const char * message) {if (!ok) throw std::runtime_error(message);};
    try {
        server_context_impl server;server.ctx_tgt=target;server.ctx_dft=draft;server.slots.resize(2);
        int resets=0,releases=0;
        auto seed=[&](int index,int owner) {
            auto & slot=server.slots[index];slot.id=index;slot.ctx_tgt=target;slot.ctx_dft=draft;slot.spec=nullptr;
            auto task=std::make_unique<server_task>(SERVER_TASK_TYPE_COMPLETION);task->id=owner;task->id_slot=index;slot.task=std::move(task);
            slot.state=SLOT_STATE_GENERATING;slot.prompt.tokens=server_tokens(llama_tokens{1,2,3,4},false);
            slot.generated_tokens={5,6};slot.stats.n_gen=2;
            common_params_sampling p;p.samplers={COMMON_SAMPLER_TYPE_TOP_K};p.top_k=1;slot.smpl.reset(common_sampler_init(llama_get_model(target),p));common_sampler_accept(slot.smpl.get(),index+1,true);
            slot.callback_on_reset=[&](const server_slot & s) {require(bool(s.task),"Actual reset callback lost task ownership");++resets;};
            slot.callback_on_release=[&](int) {++releases;};
        };
        seed(0,100);seed(1,101);
        const auto peer_prompt=server.slots[1].prompt.tokens.get_tokens();auto * peer_sampler=server.slots[1].smpl.get();
        auto cancel=[&](int owner,bool yielding) {server_task task(SERVER_TASK_TYPE_CANCEL);task.id=200;task.id_target=owner;return server.process_single_task(std::move(task),yielding);};
        require(!cancel(100,true) && server.slots[0].is_processing() && resets==0 && releases==0,"In-flight yield accepted mutating cancellation");out[0]=1;
        llama_synchronize(target);llama_synchronize(draft);
        require(cancel(100,false) && !server.slots[0].is_processing() && !server.slots[0].task && resets==1 && releases==1,"Actual matching-owner cancellation did not retire once");
        require(server.slots[0].task_prev && server.slots[0].task_prev->id==100 && server.slots[0].prompt.tokens.get_tokens()==llama_tokens({1,2,3,4}),"Actual ordinary-slot cancellation discarded cached prompt/previous owner");
        require(server.slots[1].is_processing() && server.slots[1].task->id==101 && server.slots[1].prompt.tokens.get_tokens()==peer_prompt && server.slots[1].smpl.get()==peer_sampler && common_sampler_last(peer_sampler)==2 && server.slots[1].generated_tokens==llama_tokens({5,6}),"Actual cancellation changed peer slot/sampler/output");out[1]=1;
        seed(0,102);require(cancel(100,false) && server.slots[0].is_processing() && server.slots[0].task->id==102 && resets==1 && releases==1,"Stale actual cancellation retired reused slot");out[2]=1;
        require(cancel(102,false) && cancel(101,false) && resets==3 && releases==3 && !server.slots[0].is_processing() && !server.slots[1].is_processing(),"Actual slot owners leaked or retired twice");out[3]=1;return true;
    } catch (const std::exception & e) {std::fprintf(stderr,"ACTUAL_SLOT_OWNER_REFUSED %s\n",e.what());return false;}
}
