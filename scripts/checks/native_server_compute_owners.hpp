#pragma once
#include "llama-context.h"
#include "llama-io.h"
#include "native_context_boundary.hpp"
#include "native_cpu_context_checkpoint_api.hpp"
#include "native_context_partial_probe.hpp"
#include "native_context_partial_model.hpp"
#include <chrono>
#include <condition_variable>

namespace strata_server_owner_test {
inline void require(bool ok,const char * message) {if (!ok) throw std::runtime_error(message);}
inline std::vector<uint8_t> memory(llama_context * ctx) {
    return strata_context_partial_test::state(*ctx);
}
struct handshake {
    std::mutex mutex;
    std::condition_variable cv;
    bool ready=false,declined=false,finished=false;
    std::string error;
    strata_context_boundary * boundary=nullptr;
    static bool poll(void * data) {
        auto & self=*static_cast<handshake *>(data);
        if (!self.boundary || self.boundary->completed!=1) return false;
        std::unique_lock<std::mutex> lock(self.mutex);if (self.ready) return false;
        self.ready=true;self.cv.notify_all();
        if (!self.cv.wait_for(lock,std::chrono::seconds(10),[&] {return self.declined || !self.error.empty();})) self.error="Concurrent cancel was not observed by the real yield worker";
        return !self.error.empty();
    }
};
struct borrowed_spec_owner {
    common_speculative_ptr & pointer;
    ~borrowed_spec_owner() {pointer.release();}
};
inline void seed(server_slot & slot,int index,server_task && task,llama_context * target,llama_context * draft,int & resets,int & releases) {
    slot.id=index;slot.ctx_tgt=target;slot.ctx_dft=draft;slot.spec=nullptr;
    slot.task=std::make_unique<server_task>(std::move(task));slot.state=SLOT_STATE_GENERATING;slot.n_ctx=256;slot.n_predict_max=16;
    slot.stop=STOP_TYPE_NONE;slot.has_next_token=true;slot.prompt.tokens=server_tokens(llama_tokens{1,2,3,4},false);
    slot.stats.update_prompt_start();slot.stats.update_prompt_last();
    common_params_sampling sampling;sampling.samplers={COMMON_SAMPLER_TYPE_TOP_K};sampling.top_k=1;
    slot.smpl.reset(common_sampler_init(llama_get_model(target),sampling));require(bool(slot.smpl),"Native slot sampler allocation failed");
    slot.callback_on_reset=[&resets](const server_slot &) {++resets;};slot.callback_on_release=[&releases](int) {++releases;};
}
inline void prepare(server_batch & batch,std::vector<server_slot> & slots,int first) {
    batch.clear();
    for (int seq=0;seq<2;++seq) for (int p=first;p<first+4;++p) require(batch.add(seq,(seq*5+p)%16,p,true,false),"Server native batch add failed");
    for (int seq=0;seq<2;++seq) slots[seq].i_batch=seq*4+3;
    batch.render(0,8);
}
}

extern "C" bool strata_test_server_compute_owners(llama_context * target,llama_context * draft,common_speculative * source,llama_context * reference,uint64_t * out,size_t count) {
    using namespace strata_server_owner_test;
    if (!out || count<20 || !target || !draft || !source || !reference) return false;
    try {
        server_context_impl server;server.ctx_tgt=target;server.ctx_dft=draft;server.model_tgt=const_cast<llama_model *>(llama_get_model(target));server.vocab=llama_model_get_vocab(server.model_tgt);
        server.spec.reset(source);borrowed_spec_owner spec_owner{server.spec};server.slots.resize(2);server.batch.init(target,32,128);
        auto first=server.get_response_reader(),peer=server.get_response_reader(),replacement=server.get_response_reader();
        int id_first=first.get_new_id(),id_peer=peer.get_new_id(),id_replacement=replacement.get_new_id();int resets=0,releases=0,phase=0;std::atomic<int> declines{0};handshake latch;
        auto task=[&](int id,int slot) {server_task t(SERVER_TASK_TYPE_COMPLETION);t.id=id;t.id_slot=slot;t.params.stream=true;t.params.return_tokens=true;t.params.sampling.ignore_eos=true;t.tokens=server_tokens(llama_tokens{1,2,3,4},false);return t;};
        first.post_task(task(id_first,0));peer.post_task(task(id_peer,1));
        std::thread client([&] {
            std::unique_lock<std::mutex> lock(latch.mutex);
            if (!latch.cv.wait_for(lock,std::chrono::seconds(10),[&] {return latch.ready || latch.finished;})) {latch.error="Native decode never reached cancel handoff";latch.cv.notify_all();return;}
            if (latch.finished) return;lock.unlock();first.stop();
        });
        struct join_guard {handshake & latch;std::thread & thread;~join_guard() {{std::lock_guard<std::mutex> lock(latch.mutex);latch.finished=true;latch.cv.notify_all();}if (thread.joinable()) thread.join();}} join{latch,client};
        server_task_result_ptr delayed;
        std::vector<llama_token> peer_tokens;llama_token peer_last=LLAMA_TOKEN_NULL;
        server.queue_tasks.on_new_task([&](server_task && t,bool yielding) {
            if (t.type==SERVER_TASK_TYPE_COMPLETION && !yielding) {seed(server.slots[t.id_slot],t.id_slot,std::move(t),target,draft,resets,releases);return true;}
            bool handled=server.process_single_task(std::move(t),yielding);
            if (!handled && t.type==SERVER_TASK_TYPE_CANCEL) {++declines;std::lock_guard<std::mutex> lock(latch.mutex);latch.declined=true;latch.cv.notify_all();}
            return handled;
        });
        server.queue_tasks.on_update_slots([&] {
            if (phase==0) {
                prepare(server.batch,server.slots,4);int n_batch=8;require(server.decode(n_batch,0),"Actual server target/MTP decode failed");
                const float * a=llama_get_logits(target),*b=llama_get_logits(reference);require(a && b && !std::memcmp(a,b,8*16*sizeof(float)),"Actual server logits differ from native CPU control");out[0]=128;
                server.post_decode(8,0);
                auto one=first.next([] {return true;});auto two=peer.next([] {return true;});
                require(one && two && one->id==id_first && two->id==id_peer && !one->is_stop() && !two->is_stop(),"Actual partial responses have wrong request identity");
                delayed=std::move(one);out[1]=2;
                target->set_abort_callback(handshake::poll,&latch);std::string error;
                std::unique_ptr<strata_cpu_context_checkpoint,decltype(&strata_cpu_context_checkpoint_free)> checkpoint(strata_cpu_context_capture(target,901,4*1024*1024,error),strata_cpu_context_checkpoint_free);if (!checkpoint) throw std::runtime_error(error);
                strata_context_boundary boundary(*target,901);latch.boundary=&boundary;strata_active_context_boundary=&boundary;
                prepare(server.batch,server.slots,8);require(server.decode(n_batch,0),"Actual server concurrent-cancel decode failed");strata_active_context_boundary=nullptr;latch.boundary=nullptr;
                require(latch.error.empty() && boundary.completed==2 && boundary.accounting_changes==0 && declines>0,"Real cancel handoff or native microbatch provenance missing");out[2]=boundary.completed;out[3]=declines;
                require(server.slots[0].is_processing() && releases==0,"Yield worker mutated a live slot");server.post_decode(8,0);
                require(!server.queue_results.recv_with_timeout({id_first},0),"Cancelled reader retained newly published output");out[4]=1;
                auto two_next=peer.next([] {return true;});require(two_next && two_next->id==id_peer && !two_next->is_stop(),"Concurrent cancel changed peer publication");
                peer_tokens=server.slots[1].generated_tokens;require(peer_tokens.size()==2,"Actual peer generated-token evidence missing");peer_last=common_sampler_last(server.slots[1].smpl.get());replacement.post_task(task(id_replacement,0));phase=1;
            } else if (phase==1) {
                require(resets==1 && releases==1 && server.slots[0].task && server.slots[0].task->id==id_replacement && server.slots[0].task_prev && server.slots[0].task_prev->id==id_first,"Matched cancellation/reused slot identity differs");
                require(server.slots[1].task->id==id_peer && server.slots[1].generated_tokens==peer_tokens && common_sampler_last(server.slots[1].smpl.get())==peer_last,"Cancellation mutated peer sampler/output");out[5]=1;
                server_task stale(SERVER_TASK_TYPE_CANCEL);stale.id=server.queue_tasks.get_new_id();stale.id_target=id_first;require(server.process_single_task(std::move(stale),false) && server.slots[0].task->id==id_replacement && releases==1,"Stale cancellation retired replacement owner");out[6]=1;
                server.queue_results.send(std::move(delayed));require(!server.queue_results.recv_with_timeout({id_replacement},0) && !server.queue_results.recv_with_timeout({id_first},0),"Delayed result crossed a reused slot/request boundary");out[7]=1;
                server.slots[1].stop=STOP_TYPE_LIMIT;server.send_final_response(server.slots[1]);auto final=peer.next([] {return true;});require(final && final->id==id_peer && final->is_stop() && !peer.has_next(),"Actual peer final result not delivered exactly once");out[8]=1;server.slots[1].release();replacement.stop();phase=2;
            } else {
                require(resets==3 && releases==3 && !server.slots[0].task && !server.slots[1].task,"Actual request owners did not retire once");out[9]=releases;server.queue_tasks.terminate();
            }
        });
        try {server.queue_tasks.start_loop();} catch (...) {strata_active_context_boundary=nullptr;server.queue_tasks.terminate();throw;}
        out[10]=1;return true;
    } catch (const std::exception & e) {strata_active_context_boundary=nullptr;std::fprintf(stderr,"SERVER_COMPUTE_OWNER_REFUSED %s\n",e.what());return false;}
}

extern "C" bool strata_test_server_partial_abort(llama_context * target,llama_context * draft,common_speculative * source,strata_context_partial_probe * probe,uint64_t * out,size_t count) {
    using namespace strata_server_owner_test;
    if (!out || count<20 || !probe) return false;
    try {
        server_context_impl server;server.ctx_tgt=target;server.ctx_dft=draft;server.model_tgt=const_cast<llama_model *>(llama_get_model(target));server.spec.reset(source);borrowed_spec_owner spec_owner{server.spec};server.slots.resize(2);server.batch.init(target,32,128);
        int resets=0,releases=0;for (int i=0;i<2;++i) {server_task t(SERVER_TASK_TYPE_COMPLETION);t.id=100+i;t.id_slot=i;seed(server.slots[i],i,std::move(t),target,draft,resets,releases);}
        auto before=memory(target),draft_before=memory(draft);server.queue_tasks.on_new_task([&](server_task && t,bool yielding) {return server.process_single_task(std::move(t),yielding);});
        server.queue_tasks.on_update_slots([&] {
            prepare(server.batch,server.slots,4);probe->context=target;probe->armed=true;probe->stop=false;probe->successful=0;probe->aborted_returns=0;strata_context_partial_probe_select(probe);
            int n_batch=8;bool ok=server.decode(n_batch,0);strata_context_partial_probe_select(nullptr);
            require(!ok && probe->successful==1 && probe->aborted_returns==1 && n_batch==4,"Legacy server abort2 did not reach unsafe smaller-batch retry boundary");
            require(memory(target)!=before && memory(draft)==draft_before && releases==0 && server.slots[0].stats.n_gen==0 && server.slots[1].stats.n_gen==0,"Server partial-abort ownership/publication evidence differs");
            require(!server.queue_results.recv_with_timeout({100,101},0),"Partial server decode unexpectedly published a result");out[11]=1;out[12]=2;out[13]=n_batch;out[14]=1;out[15]=1;
            // Observe the existing unsafe retry outcome, but do not execute that retry.
            for (int i=0;i<2;++i) {server_task cancel(SERVER_TASK_TYPE_CANCEL);cancel.id=200+i;cancel.id_target=100+i;require(server.process_single_task(std::move(cancel),false),"Partial server request cancellation refused");}
            require(releases==2 && resets==2,"Partial request owners leaked");out[16]=releases;server.queue_tasks.terminate();
        });
        try {server.queue_tasks.start_loop();} catch (...) {strata_context_partial_probe_select(nullptr);server.queue_tasks.terminate();throw;}
        out[17]=1;return true;
    } catch (const std::exception & e) {strata_context_partial_probe_select(nullptr);std::fprintf(stderr,"SERVER_PARTIAL_ABORT_REFUSED %s\n",e.what());return false;}
}
