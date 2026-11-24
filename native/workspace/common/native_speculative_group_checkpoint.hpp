#pragma once
#include "native_cpu_context_checkpoint_api.hpp"

// Serialized CPU context/driver/wrapper transaction. No automatic runtime retry uses it.
class strata_speculative_group_checkpoint {
    using context_ptr=std::unique_ptr<strata_cpu_context_checkpoint,decltype(&strata_cpu_context_checkpoint_free)>;
    common_speculative * original=nullptr;
    common_speculative_impl_draft_mtp * driver=nullptr;
    uint64_t lease=0;
    std::shared_ptr<int> identity;
    bool consumed=false;
    std::shared_ptr<strata_context_transport> transport;
    context_ptr target{nullptr,strata_cpu_context_checkpoint_free},draft{nullptr,strata_cpu_context_checkpoint_free};
    std::unique_ptr<strata_mtp_control_checkpoint> control;
    std::vector<common_speculative_draft_params> parameters;
    std::vector<common_speculative_impl *> last;
    std::vector<double> probabilities;
    struct external_owner {
        const llama_tokens * prompt;
        llama_tokens * result;
        std::vector<std::vector<llama_token_data>> * distribution;
        llama_tokens prompt_copy,result_copy;
        std::vector<std::vector<llama_token_data>> distribution_copy;
    };
    std::vector<external_owner> owners;
    size_t payload=0;
public:
    static std::unique_ptr<strata_speculative_group_checkpoint> capture(common_speculative & source,uint64_t owner,size_t limit,std::string & error,const std::shared_ptr<strata_context_transport> & transport={}) {
        auto refuse=[&](const char * why) {error=why;return std::unique_ptr<strata_speculative_group_checkpoint>{};};
        if (!owner || !limit || limit>64ULL*1024*1024 || source.impls.size()!=1 || source.dparams.empty() || source.dparams.size()>64) return refuse("unsupported speculative group or budget");
        auto * driver=dynamic_cast<common_speculative_impl_draft_mtp *>(source.impls[0].get());if (!driver || source.dparams.size()!=driver->n_seq || source.impl_last.size()!=driver->n_seq) return refuse("unsupported speculative implementation ownership");
        if (!driver->params.ctx_tgt || !driver->params.ctx_dft || driver->params.ctx_tgt==driver->params.ctx_dft) return refuse("distinct target/draft contexts required");
        for (auto * selected:source.impl_last) if (selected && selected!=driver) return refuse("foreign speculative selection owner");
        try {
            auto result=std::make_unique<strata_speculative_group_checkpoint>();result->original=&source;result->driver=driver;result->lease=owner;result->identity=std::make_shared<int>(0);
            result->transport=transport;
            size_t remaining=limit;auto charge=[&](size_t count,size_t width) {if (width && count>remaining/width) throw std::runtime_error("speculative group visible budget refused");remaining-=count*width;};
            charge(1,sizeof(strata_speculative_group_checkpoint));charge(source.dparams.size(),sizeof(common_speculative_draft_params)+sizeof(external_owner));charge(source.impl_last.size(),sizeof(void *));charge(source.synth_probs.size(),sizeof(double));
            for (const auto & item:source.dparams) {
                if (!item.prompt || !item.result || item.prompt==item.result || item.result->size()>4096) return refuse("unsupported caller prompt/result owner");
                for (const auto & prior:result->owners) if (prior.result==item.result || (item.result_q && prior.distribution==item.result_q) || prior.prompt==item.result || item.prompt==prior.result) return refuse("aliased caller result ownership");
                charge(item.prompt->size(),sizeof(llama_token));charge(item.result->size(),sizeof(llama_token));
                external_owner owned{item.prompt,item.result,item.result_q,*item.prompt,*item.result,{}};
                if (item.result_q) {if (item.result_q->size()>4096) return refuse("caller distribution row bound refused");charge(item.result_q->size(),sizeof(std::vector<llama_token_data>));for (const auto & row:*item.result_q) {if (row.size()>4096) return refuse("caller distribution extent refused");charge(row.size(),sizeof(llama_token_data));}owned.distribution_copy=*item.result_q;}
                result->owners.push_back(std::move(owned));
            }
            result->parameters=source.dparams;result->last=source.impl_last;result->probabilities=source.synth_probs;
            result->target.reset(transport?strata_context_capture_transport(driver->params.ctx_tgt,owner,remaining,error,transport,false):strata_cpu_context_capture(driver->params.ctx_tgt,owner,remaining,error,false));if (!result->target) return {};charge(strata_cpu_context_payload(result->target.get()),1);
            result->draft.reset(transport?strata_context_capture_transport(driver->params.ctx_dft,owner,remaining,error,transport,false):strata_cpu_context_capture(driver->params.ctx_dft,owner,remaining,error,false));if (!result->draft) return {};charge(strata_cpu_context_payload(result->draft.get()),1);
            result->control=strata_mtp_control_checkpoint::capture(*driver,owner,remaining,error,false);if (!result->control) return {};charge(result->control->tracked_visible_bytes(),1);
            strata_cpu_context_publish(result->target.get());strata_cpu_context_publish(result->draft.get());result->control->publish_identity();
            source.strata_checkpoint_identity=result->identity;source.strata_checkpoint_lease=owner;result->payload=limit-remaining;error.clear();return result;
        } catch (const std::exception & e) {error=e.what();return {};}
    }
    bool restore(common_speculative & source,uint64_t owner,std::string & error) {
        auto refuse=[&](const char * why) {error=why;return false;};
        if (consumed || original!=&source || owner!=lease || source.strata_checkpoint_identity!=identity || source.strata_checkpoint_lease!=lease || source.impls.size()!=1 || source.impls[0].get()!=driver || source.dparams.size()!=owners.size()) return refuse("stale or different speculative owner");
        for (size_t i=0;i<owners.size();++i) {const auto & a=owners[i];const auto & b=source.dparams[i];if (b.prompt!=a.prompt || b.result!=a.result || b.result_q!=a.distribution || *a.prompt!=a.prompt_copy) return refuse("caller result lease or prompt changed");}
        if (transport) {strata_context_quiesce(target.get());strata_context_quiesce(draft.get());}
        else {llama_synchronize(driver->params.ctx_tgt);llama_synchronize(driver->params.ctx_dft);}
        if (!control->can_restore(*driver,owner,error) || !strata_cpu_context_can_restore(target.get(),driver->params.ctx_tgt,owner,error) || !strata_cpu_context_can_restore(draft.get(),driver->params.ctx_dft,owner,error)) return false;
        if (transport && (!strata_context_restore_payload(target.get(),error) || !strata_context_restore_payload(draft.get(),error))) {
            strata_context_poison(target.get());strata_context_poison(draft.get());consumed=true;
            source.strata_checkpoint_identity.reset();source.strata_checkpoint_lease=0;
            return false;
        }
        consumed=true;source.strata_checkpoint_identity.reset();source.strata_checkpoint_lease=0;
        // Caller holds the serialized owner boundary; no cancellation callbacks run during commit.
        strata_cpu_context_commit_preflighted(target.get());strata_cpu_context_commit_preflighted(draft.get());control->commit_preflighted();
        for (auto & item:owners) {item.result->swap(item.result_copy);if (item.distribution) item.distribution->swap(item.distribution_copy);}
        source.dparams.swap(parameters);source.impl_last.swap(last);source.synth_probs.swap(probabilities);error.clear();return true;
    }
    bool raw_tensor_bytes_restored() const {return strata_cpu_context_tensor_bytes_match(target.get()) && strata_cpu_context_tensor_bytes_match(draft.get());}
    bool complete_output_bytes_restored() const {return strata_cpu_context_output_bytes_match(target.get()) && strata_cpu_context_output_bytes_match(draft.get());}
    size_t tracked_visible_bytes() const {return payload;}
};
