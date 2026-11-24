#pragma once
#include "llama-batch.h"
#include <type_traits>

// Driver-control adapter only. Context memory/outputs, caller results and GPU state are not restored.
class strata_mtp_control_checkpoint {
    using driver=common_speculative_impl_draft_mtp;
    driver * original=nullptr;
    std::shared_ptr<int> identity;
    uint64_t lease=0;
    bool consumed=false;
    uint32_t sequences=0;
    int32_t width=0,heads=0,maximum=0;
    bool shared=false,chained=false;
    common_params_speculative_draft params;
    std::shared_ptr<std::vector<std::string>> patterns;
    common_batch batch;
    std::shared_ptr<std::vector<std::vector<float>>> inputs;
    std::vector<common_sampler_ptr> samplers;
    std::vector<common_params_sampling> sampler_configs;
    std::vector<std::vector<float>> pending,verification,chain;
    std::vector<int32_t> begin,end,verification_rows;
    std::vector<int> last;
    size_t calls_begin=0,calls_draft=0,calls_accept=0,generated_drafts=0,accepted_drafts=0,generated_tokens=0,accepted_tokens=0;
    std::vector<size_t> accepted_positions;
    int64_t time_begin=0,time_draft=0,time_accept=0;
    size_t visible_bytes=0;

    static bool backend_active(const driver & source) {
        return std::any_of(source.backend_chains.begin(),source.backend_chains.end(),[](llama_sampler * p) {return p!=nullptr;});
    }
    static common_batch copy_batch(const common_batch & source,size_t & remaining,
            std::shared_ptr<std::vector<std::vector<float>>> & storage) {
        common_batch out;out.n_pos=source.n_pos;
        auto charge=[&](size_t count,size_t width) {if (width && count>remaining/width) throw std::runtime_error("batch visible payload budget refused");remaining-=count*width;};
        charge(source.tokens.size(),sizeof(common_batch::token));
        if (source.tokens.size()>4096) throw std::runtime_error("batch token safety bound refused");
        charge(1,sizeof(std::vector<std::vector<float>>));charge(source.tokens.size()*2,sizeof(std::vector<float>));
        storage=std::make_shared<std::vector<std::vector<float>>>();storage->reserve(source.tokens.size()*2);
        out.tokens.reserve(source.tokens.size());
        for (const auto & token:source.tokens) {
            charge(token.seq_ids_extra.size(),sizeof(llama_seq_id));out.tokens.push_back(token);auto & copied=out.tokens.back();
            for (auto * view:{&copied.embd,&copied.state}) {
                if (!view->data) {
                    if (view->n_rows || view->n_embd) throw std::runtime_error("null batch embedding has dimensions");
                    continue;
                }
                if (!view->n_rows || !view->n_embd || view->n_rows>remaining/sizeof(float)/view->n_embd) throw std::runtime_error("batch embedding extent refused");
                const size_t n=view->n_rows*view->n_embd;charge(n,sizeof(float));
                storage->emplace_back(view->data,view->data+n);view->data=storage->back().data();
            }
        }
        if (source.batch) {
            if (source.batch->tokens.size()>4096) throw std::runtime_error("rendered batch token safety bound refused");
            charge(1,sizeof(llama_batch_ext));
            charge(source.batch->tokens.size(),sizeof(llama_batch_ext::token));
            for (const auto & token:source.batch->tokens) charge(token.seq_ids.size(),sizeof(llama_seq_id));
            charge(source.batch->embd.size(),sizeof(float));charge(source.batch->state.size(),sizeof(float));
            out.batch.reset(new llama_batch_ext(*source.batch));
        }
        return out;
    }
public:
    static constexpr size_t max_visible_bytes=64ULL*1024*1024;
    static std::unique_ptr<strata_mtp_control_checkpoint> capture(driver & source,uint64_t owner,size_t limit,std::string & error,bool publish=true) {
        auto refuse=[&](const char * why) {error=why;return std::unique_ptr<strata_mtp_control_checkpoint>{};};
        if (!owner || !limit || limit>max_visible_bytes) return refuse("invalid checkpoint owner or visible budget");
        if (backend_active(source)) return refuse("active backend sampler checkpoint unsupported");
        if (!source.params.ctx_tgt || !source.params.ctx_dft || !source.n_seq || source.n_seq>64 || source.n_embd<=0 || source.n_embd>65536) return refuse("invalid checkpoint geometry or context ownership");
        if (source.smpls.size()!=source.n_seq || source.backend_chains.size()!=source.n_seq) return refuse("sampler ownership extent differs");
        try {
            llama_synchronize(source.params.ctx_tgt);llama_synchronize(source.params.ctx_dft);
            auto result=std::unique_ptr<strata_mtp_control_checkpoint>(new strata_mtp_control_checkpoint());size_t remaining=limit;
            auto charge=[&](size_t count,size_t width) {if (width && count>remaining/width) throw std::runtime_error("MTP visible payload budget refused");remaining-=count*width;};
            auto rows=[&](const std::vector<std::vector<float>> & values) {charge(values.size(),sizeof(std::vector<float>));for (const auto & row:values) charge(row.size(),sizeof(float));};
            charge(1,sizeof(strata_mtp_control_checkpoint));rows(source.pending_h);rows(source.verify_h);rows(source.chain_h);
            for (const auto * values:{&source.i_batch_beg,&source.i_batch_end,&source.verify_h_rows}) charge(values->size(),sizeof(int32_t));
            charge(source.i_last.size(),sizeof(int));charge(source.n_acc_tokens_per_pos.size(),sizeof(size_t));charge(source.smpls_cfg.size(),sizeof(common_params_sampling));
            charge(source.smpls.size(),sizeof(common_sampler_ptr));
            result->params=source.params;
            charge(source.params.tensor_buft_overrides.size(),sizeof(llama_model_tensor_buft_override)+sizeof(std::string));
            result->patterns=std::make_shared<std::vector<std::string>>();result->patterns->reserve(source.params.tensor_buft_overrides.size());
            for (auto & override:result->params.tensor_buft_overrides) {
                if (!override.pattern) continue;
                size_t n=0;while (n<remaining && override.pattern[n]) ++n;
                if (n==remaining) throw std::runtime_error("configuration pattern visible budget refused");
                charge(n+1,1);result->patterns->emplace_back(override.pattern,n);override.pattern=result->patterns->back().c_str();
            }
            result->batch=copy_batch(source.batch,remaining,result->inputs);
            result->samplers.reserve(source.n_seq);
            for (const auto & sampler:source.smpls) {
                size_t sampler_bytes=0;auto cloned=common_sampler_checkpoint_clone(sampler.get(),remaining,error,&sampler_bytes);
                if (!cloned) return {};
                charge(sampler_bytes,1);
                result->samplers.push_back(std::move(cloned));
            }
            result->original=&source;result->lease=owner;result->sequences=source.n_seq;result->width=source.n_embd;result->heads=source.n_mtp_layers;result->maximum=source.n_max;
            result->shared=source.is_mem_shared;result->chained=source.chain_heads;result->sampler_configs=source.smpls_cfg;
            result->pending=source.pending_h;result->verification=source.verify_h;result->chain=source.chain_h;
            result->begin=source.i_batch_beg;result->end=source.i_batch_end;result->verification_rows=source.verify_h_rows;result->last=source.i_last;
            result->calls_begin=source.n_call_begin;result->calls_draft=source.n_call_draft;result->calls_accept=source.n_call_accept;
            result->generated_drafts=source.n_gen_drafts;result->accepted_drafts=source.n_acc_drafts;result->generated_tokens=source.n_gen_tokens;result->accepted_tokens=source.n_acc_tokens;
            result->accepted_positions=source.n_acc_tokens_per_pos;result->time_begin=source.t_begin_us;result->time_draft=source.t_draft_us;result->time_accept=source.t_accept_us;
            result->identity=std::make_shared<int>(0);if (publish) result->publish_identity();
            result->visible_bytes=limit-remaining;error.clear();return result;
        } catch (const std::exception & e) {error=e.what();return {};}
    }
    bool can_restore(driver & target,uint64_t owner,std::string & error) const {
        auto refuse=[&](const char * why) {error=why;return false;};
        auto token=identity;
        if (consumed || !token || original!=&target || target.checkpoint_identity!=token || owner!=lease || target.checkpoint_lease!=lease) return refuse("stale or different checkpoint owner");
        if (target.params.ctx_tgt!=params.ctx_tgt || target.params.ctx_dft!=params.ctx_dft || target.n_seq!=sequences || target.n_embd!=width || target.n_mtp_layers!=heads || target.n_max!=maximum || target.is_mem_shared!=shared || target.chain_heads!=chained) return refuse("checkpoint context or geometry changed");
        if (backend_active(target)) return refuse("active backend sampler restore unsupported");
        error.clear();return true;
    }
    bool restore(driver & target,uint64_t owner,std::string & error) {
        llama_synchronize(target.params.ctx_tgt);llama_synchronize(target.params.ctx_dft);
        if (!can_restore(target,owner,error)) return false;
        commit_preflighted();error.clear();return true;
    }
    void publish_identity() noexcept {original->checkpoint_identity=identity;original->checkpoint_lease=lease;}
    void commit_preflighted() noexcept {
        auto & target=*original;
        // All allocations happened during capture. Commit uses only non-throwing moves/swaps.
        static_assert(std::is_nothrow_swappable<common_params_speculative_draft>::value,"checkpoint configuration swap must not throw");
        std::swap(target.params,params);std::swap(target.batch.n_pos,batch.n_pos);target.batch.tokens.swap(batch.tokens);target.batch.batch.swap(batch.batch);
        target.checkpoint_batch_inputs.swap(inputs);target.smpls.swap(samplers);target.smpls_cfg.swap(sampler_configs);
        target.checkpoint_config_patterns.swap(patterns);
        target.pending_h.swap(pending);target.verify_h.swap(verification);target.chain_h.swap(chain);
        target.i_batch_beg.swap(begin);target.i_batch_end.swap(end);target.verify_h_rows.swap(verification_rows);target.i_last.swap(last);
        std::swap(target.n_call_begin,calls_begin);std::swap(target.n_call_draft,calls_draft);std::swap(target.n_call_accept,calls_accept);
        std::swap(target.n_gen_drafts,generated_drafts);std::swap(target.n_acc_drafts,accepted_drafts);std::swap(target.n_gen_tokens,generated_tokens);std::swap(target.n_acc_tokens,accepted_tokens);
        target.n_acc_tokens_per_pos.swap(accepted_positions);std::swap(target.t_begin_us,time_begin);std::swap(target.t_draft_us,time_draft);std::swap(target.t_accept_us,time_accept);
        target.checkpoint_identity.reset();target.checkpoint_lease=0;consumed=true;
    }
    size_t tracked_visible_bytes() const {return visible_bytes;}
};
