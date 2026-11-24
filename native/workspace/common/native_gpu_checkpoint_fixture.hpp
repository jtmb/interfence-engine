#pragma once
#include "native_gpu_mtp_fixture.hpp"
#include "native_context_boundary.hpp"
#include "native_vulkan_checkpoint_transport.hpp"

namespace strata_gpu_checkpoint_test {
using namespace strata_gpu_mtp_test;
struct cancel_probe {
    strata_context_boundary * boundary=nullptr;
    bool armed=false;
    static bool poll(void * data) {auto & self=*static_cast<cancel_probe *>(data);return self.armed && self.boundary && self.boundary->completed>=1;}
};
struct boundary_scope {
    cancel_probe & probe;
    strata_context_boundary boundary;
    boundary_scope(llama_context & context,uint64_t lease,cancel_probe & probe):probe(probe),boundary(context,lease) {
        require(!strata_active_context_boundary,"Concurrent fixture owner boundary refused");probe.boundary=&boundary;probe.armed=true;strata_active_context_boundary=&boundary;
    }
    ~boundary_scope() {strata_active_context_boundary=nullptr;probe.armed=false;probe.boundary=nullptr;}
};
struct failing_transport : strata_vulkan_checkpoint_transport {
    unsigned writes=0,fail_at=0;
    explicit failing_transport(ggml_backend_dev_t device):strata_vulkan_checkpoint_transport(device) {}
    void write(ggml_tensor * t,const void * data,size_t bytes) override {
        ++writes;if (fail_at && writes==fail_at) throw std::runtime_error("injected device transfer failure after earlier actual write");
        strata_vulkan_checkpoint_transport::write(t,data,bytes);
    }
};
inline common_batch incoming(fixture & f,int start=4) {
    common_batch batch(f.target.get());for (int seq=0;seq<2;++seq) for (int pos=start;pos<start+4;++pos) batch.add((seq*5+pos)%16,pos,seq,true);return batch;
}
inline void begin(fixture & f) {f.process(0,4);for (int seq=0;seq<2;++seq) common_speculative_begin(&f.spec,seq,f.prompts[seq]);}
inline void configure(fixture & f) {
    for (int seq=0;seq<2;++seq) f.spec.dparams[seq]={true,3,8,llama_token((seq*5+7)%16),&f.prompts[seq],&f.results[seq],&f.distributions[seq],0.8f,uint32_t(42+seq)};
}
inline uint64_t exact_outputs(llama_context & a,llama_context & b,int rows) {
    a.synchronize();b.synchronize();uint64_t checked=0;
    for (auto item:{std::make_tuple(a.get_embeddings(),b.get_embeddings(),rows*128),std::make_tuple(a.get_embeddings_nextn(),b.get_embeddings_nextn(),rows*128),std::make_tuple(a.get_logits(),b.get_logits(),rows*16)}) {
        require(std::get<0>(item) && std::get<1>(item),"Missing exact GPU continuation outputs");
        require(!std::memcmp(std::get<0>(item),std::get<1>(item),std::get<2>(item)*sizeof(float)),"GPU continuation differs bitwise from untouched GPU control");checked+=std::get<2>(item);
    }return checked;
}
}

extern "C" bool strata_test_gpu_checkpoint() {
    using namespace strata_gpu_checkpoint_test;
    try {
        const char * path=std::getenv("STRATA_GPU_MTP_DLL");const char * description=std::getenv("STRATA_GPU_MTP_DEVICE");require(path && description,"Explicit GPU module/device required");
        auto registry=ggml_backend_load(path);require(registry,"Pinned Vulkan module load failed");ggml_backend_dev_t device=nullptr;
        for (size_t i=0;i<ggml_backend_reg_dev_count(registry);++i) {auto candidate=ggml_backend_reg_dev_get(registry,i);if (ggml_backend_dev_type(candidate)==GGML_BACKEND_DEVICE_TYPE_GPU && std::strcmp(ggml_backend_dev_description(candidate),description)==0) {require(!device,"Ambiguous device");device=candidate;}}
        require(device,"GPU identity differs");std::cout<<gpu_mtp_json({{"phase","initialized"},{"device",description}}).dump()<<std::endl;
        std::string command;std::getline(std::cin,command);require(command=="compute","Explicit checkpoint compute required");
        {
            model gpu_model(device);strata_mtp_processing_test::model cpu_model;fixture candidate(gpu_model,device),control(gpu_model,device),cpu(cpu_model);
            cancel_probe target_cancel,draft_cancel;candidate.target->set_abort_callback(cancel_probe::poll,&target_cancel);candidate.draft->set_abort_callback(cancel_probe::poll,&draft_cancel);
            for (auto * f:{&candidate,&control,&cpu}) begin(*f);
            auto transport=std::make_shared<strata_vulkan_checkpoint_transport>(device);auto tensors=storage(candidate);
            for (auto * tensor:tensors) require(device_tensor(tensor,device),"Checkpoint state is not GPU-backed");
            std::string error;uint64_t restored=0,cancel_refusals=0,replay_refusals=0,owner_refusals=0,late_refusals=0,visible=0,checked_bytes=0,completed=0,cancelled=0,exact=0,numeric=0;
            double maximum=0;
            auto compare_all=[&]() {
                exact+=exact_outputs(*candidate.target,*control.target,8)+exact_outputs(*candidate.draft,*control.draft,8);
                numeric+=compare(*candidate.target,*cpu.target,8,maximum)+compare(*candidate.draft,*cpu.draft,8,maximum);
                require(state(*candidate.target)==state(*control.target) && state(*candidate.draft)==state(*control.draft),"GPU continuation canonical state differs");
            };compare_all();
            for (int stage=0;stage<2;++stage) {
                auto checkpoint=strata_speculative_group_checkpoint::capture(candidate.spec,701+stage,4*1024*1024,error,transport);if (!checkpoint) throw std::runtime_error(error);
                visible=std::max(visible,uint64_t(checkpoint->tracked_visible_bytes()));auto before=owned_bytes(candidate,tensors);checked_bytes=before.size();
                require(!strata_speculative_group_checkpoint::capture(candidate.spec,799,checkpoint->tracked_visible_bytes()-1,error,transport),"Late device budget capture refusal absent");++late_refusals;
                {
                    auto & ctx=stage==0?*candidate.target:*candidate.draft;auto & cancel=stage==0?target_cancel:draft_cancel;
                    boundary_scope scope(ctx,701+stage,cancel);auto batch=incoming(candidate);
                    if (stage==0) require(llama_process(candidate.target.get(),LLAMA_PROCESS_TYPE_DECODE,batch.get())==2,"Target quiescent cancellation did not return native2");
                    else {
                        require(llama_process(candidate.target.get(),LLAMA_PROCESS_TYPE_DECODE,batch.get())==0,"Target processing before draft cancellation failed");
                        require(!common_speculative_process(&candidate.spec,batch),"Actual MTP process did not propagate owned boundary cancellation");
                    }
                    require(scope.boundary.completed==1 && scope.boundary.cancelled==1 && scope.boundary.admissions==2 && scope.boundary.accounting_changes==0,"Missing success-then-owned-cancel provenance or token accounting changed");
                    completed+=scope.boundary.completed;cancelled+=scope.boundary.cancelled;
                    require(owned_bytes(candidate,tensors)!=before,"No actual partial GPU mutation witnessed");auto partial=owned_bytes(candidate,tensors);
                    require(!checkpoint->restore(candidate.spec,701+stage,error),"Active actual cancellation accepted restore");++cancel_refusals;
                    require(!checkpoint->restore(candidate.spec,799,error),"Wrong request lease accepted restore");++owner_refusals;
                    llama_tokens foreign;auto * saved=candidate.spec.dparams[0].result;candidate.spec.dparams[0].result=&foreign;
                    require(!checkpoint->restore(candidate.spec,701+stage,error),"Foreign result owner accepted restore");++owner_refusals;candidate.spec.dparams[0].result=saved;
                    require(owned_bytes(candidate,tensors)==partial,"Preflight refusal mutated device state");
                }
                if (!checkpoint->restore(candidate.spec,701+stage,error)) throw std::runtime_error(error);
                auto after=owned_bytes(candidate,tensors);size_t difference=0;while (difference<std::min(before.size(),after.size()) && before[difference]==after[difference]) ++difference;
                std::cerr<<"GPU_CHECKPOINT_RESTORE_DIAGNOSTIC "<<gpu_mtp_json({{"stage",stage},{"raw_tensor_match",checkpoint->raw_tensor_bytes_restored()},{"complete_output_match",checkpoint->complete_output_bytes_restored()},{"before_bytes",before.size()},{"after_bytes",after.size()},{"first_difference",difference},{"target_output_bytes",strata_gpu_mtp_inspector::output(*candidate.target).size()},{"draft_output_bytes",strata_gpu_mtp_inspector::output(*candidate.draft).size()}}).dump()<<std::endl;
                require(checkpoint->raw_tensor_bytes_restored() && checkpoint->complete_output_bytes_restored() && owned_bytes(candidate,tensors)==before,"Complete GPU group restore mismatch");++restored;
                require(!checkpoint->restore(candidate.spec,701+stage,error),"Consumed device checkpoint replay accepted");++replay_refusals;
            }
            for (auto * f:{&candidate,&control,&cpu}) f->process(4,4);compare_all();
            for (auto * f:{&candidate,&control,&cpu}) configure(*f);
            auto checkpoint=strata_speculative_group_checkpoint::capture(candidate.spec,703,4*1024*1024,error,transport);if (!checkpoint) throw std::runtime_error(error);
            visible=std::max(visible,uint64_t(checkpoint->tracked_visible_bytes()));auto before=owned_bytes(candidate,tensors);uint64_t partial_tokens=0;
            {
                boundary_scope scope(*candidate.draft,703,draft_cancel);common_speculative_draft(&candidate.spec);candidate.draft->synchronize();
                require(scope.boundary.completed==1 && scope.boundary.cancelled==1 && scope.boundary.admissions==2 && scope.boundary.accounting_changes==0,"Actual GPU draft boundary cancellation not witnessed or token accounting changed");
                completed+=scope.boundary.completed;cancelled+=scope.boundary.cancelled;
                partial_tokens=candidate.results[0].size()+candidate.results[1].size();require(partial_tokens==2 && owned_bytes(candidate,tensors)!=before,"Partial actual GPU proposals/mutation absent");
                require(!checkpoint->restore(candidate.spec,703,error),"Active draft cancellation accepted restore");++cancel_refusals;
            }
            if (!checkpoint->restore(candidate.spec,703,error)) throw std::runtime_error(error);
            require(checkpoint->raw_tensor_bytes_restored() && checkpoint->complete_output_bytes_restored() && owned_bytes(candidate,tensors)==before && candidate.results[0].empty() && candidate.results[1].empty() && candidate.distributions[0].empty() && candidate.distributions[1].empty(),"GPU partial proposals/state were not removed by restore");++restored;
            require(!checkpoint->restore(candidate.spec,703,error),"Consumed draft checkpoint replay accepted");++replay_refusals;checkpoint.reset();
            for (auto * f:{&candidate,&control,&cpu}) {common_speculative_draft(&f->spec);f->draft->synchronize();f->draft_observer.check();}
            uint64_t candidates=0;
            for (int seq=0;seq<2;++seq) {
                require(candidate.results[seq].size()==3 && candidate.results[seq]==control.results[seq] && candidate.results[seq]==cpu.results[seq],"Restored GPU draft tokens differ");
                for (size_t row=0;row<3;++row) {auto & a=candidate.distributions[seq][row];auto & b=control.distributions[seq][row];auto & c=cpu.distributions[seq][row];require(a.size()==b.size() && a.size()==c.size(),"Restored candidate extent differs");
                    for (size_t j=0;j<a.size();++j) {require(a[j].id==b[j].id && a[j].logit==b[j].logit && a[j].p==b[j].p && a[j].id==c[j].id && std::fabs(a[j].logit-c[j].logit)<=0.002 && std::fabs(a[j].p-c[j].p)<=0.002,"Restored GPU candidate/RNG continuation differs");candidates+=3;}
                }
            }
            uint64_t accepted=0;
            for (auto * f:{&candidate,&control,&cpu}) {
                for (int seq=0;seq<2;++seq) require(llama_memory_seq_rm(f->draft->get_memory(),seq,8,-1),"Native speculative-tail retirement refused");
                common_batch verify(f->target.get());for (int seq=0;seq<2;++seq) {verify.add(f->spec.dparams[seq].id_last,8,seq,true);for (int i=0;i<3;++i) verify.add(f->results[seq][i],9+i,seq,true);}
                require(llama_process(f->target.get(),LLAMA_PROCESS_TYPE_DECODE,verify.get())==0 && common_speculative_process(&f->spec,verify),"Actual restored GPU verification/catch-up failed");
                common_speculative_accept(&f->spec,0,1);common_speculative_accept(&f->spec,1,2);
                for (int seq=0;seq<2;++seq) for (int j=0;j<128;++j) {require(f->driver->pending_h[seq][j]==f->driver->verify_h[seq][(seq+1)*128+j],"Accepted GPU row ownership differs");if (f==&candidate) ++accepted;}
            }compare_all();
            candidate.target_observer.check();candidate.draft_observer.check();
            require(candidate.driver->pending_h==control.driver->pending_h,"Restored GPU MTP carryover differs");
            // Real first transfer succeeds; the next injected failure must quarantine both owners.
            fixture victim(gpu_model,device);begin(victim);auto fault=std::make_shared<failing_transport>(device);
            auto doomed=strata_speculative_group_checkpoint::capture(victim.spec,704,4*1024*1024,error,fault);if (!doomed) throw std::runtime_error(error);
            auto protected_prompts=victim.prompts;auto mutation=incoming(victim);
            require(llama_process(victim.target.get(),LLAMA_PROCESS_TYPE_DECODE,mutation.get())==0 && common_speculative_process(&victim.spec,mutation),"Fault fixture native partial processing failed");
            victim.target->synchronize();victim.draft->synchronize();require(victim.prompts==protected_prompts,"Fault fixture changed caller prompt owner");fault->fail_at=2;
            require(!doomed->restore(victim.spec,704,error) && fault->writes==2 && !fault->healthy() && victim.target->strata_checkpoint_poisoned && victim.draft->strata_checkpoint_poisoned,"Unknown device transfer did not poison both owners");
            auto nodes=victim.target_observer.gpu_nodes+victim.draft_observer.gpu_nodes;auto attempt=incoming(victim,8);
            require(llama_process(victim.target.get(),LLAMA_PROCESS_TYPE_DECODE,attempt.get())==-3 && llama_process(victim.draft.get(),LLAMA_PROCESS_TYPE_DECODE,attempt.get())==-3,"Poisoned context accepted new decode");
            require(!doomed->restore(victim.spec,704,error) && fault->writes==2 && nodes==victim.target_observer.gpu_nodes+victim.draft_observer.gpu_nodes,"Poisoned owner retried compute or transfer");
            std::cout<<gpu_mtp_json({{"phase","computed"},{"state","passed_GPU_quiescent_checkpoint_synthetic_not_server_recovery"},{"absolute_tolerance",0.002},{"max_absolute_error",maximum},
                {"exact_GPU_continuation_components",exact},{"CPU_numeric_components",numeric},{"candidate_components",candidates},{"accepted_row_components",accepted},{"resumed_draft_tokens",6},{"partial_draft_tokens_removed",partial_tokens},
                {"restored_groups",restored},{"successful_microbatches_before_cancel",completed},{"owned_quiescent_cancel_returns",cancelled},{"boundary_accounting_changes",0},{"active_cancel_restore_refusals",cancel_refusals},{"consumed_replay_refusals",replay_refusals},{"wrong_owner_refusals",owner_refusals},{"late_capture_refusals",late_refusals},
                {"checked_initial_owned_bytes",checked_bytes},{"tracked_visible_payload_bytes",visible},{"injected_partial_transfer_poisoned_contexts",2},{"poisoned_decode_refusals",2},{"default_CPU_device_support_enabled",false},
                {"target_GPU_nodes",candidate.target_observer.gpu_nodes},{"draft_GPU_nodes",candidate.draft_observer.gpu_nodes},{"exact_packed_bytes",candidate.target_observer.packed_bytes+candidate.draft_observer.packed_bytes},
                {"target_packed_records",candidate.target_observer.rows},{"draft_packed_records",candidate.draft_observer.rows},{"inflight_Vulkan_cancellation_qualified",false},{"unknown_transfer_recovery_qualified",false},{"server_request_recovery_qualified",false},{"runtime_retry_installed",false},{"real_registered_model_loaded",false}}).dump()<<std::endl;
            std::getline(std::cin,command);require(command=="release","Explicit checkpoint release required");
        }
        ggml_backend_unload(registry);std::cout<<gpu_mtp_json({{"phase","released"},{"all_context_checkpoint_and_model_owners_retired",true}}).dump()<<std::endl;
        std::getline(std::cin,command);require(command=="quit","Explicit checkpoint quit required");return true;
    } catch (const std::exception & e) {strata_active_context_boundary=nullptr;std::cerr<<"GPU_CHECKPOINT_REFUSED "<<e.what()<<std::endl;return false;}
}
