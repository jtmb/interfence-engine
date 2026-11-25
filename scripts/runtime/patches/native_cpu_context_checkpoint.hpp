#pragma once
#include "native_cpu_context_checkpoint_api.hpp"
#include "llama-memory-hybrid.h"
#include "ggml-cpu.h"
#include <cstring>

// CPU by default. Device access requires an explicit, owned transport capability.
struct strata_cpu_context_checkpoint {
    llama_context * original=nullptr;
    llama_memory_i * memory=nullptr;
    std::shared_ptr<int> identity;
    uint64_t lease=0;
    bool consumed=false;
    std::shared_ptr<strata_context_transport> transport;
    llama_cparams config{};
    ggml_abort_callback abort_callback=nullptr;
    void * abort_data=nullptr;
    size_t payload=0;
    struct tensor_copy {ggml_tensor * tensor;void * data;size_t bytes;std::vector<uint8_t> content;ggml_backend_buffer_t buffer;mutable std::vector<uint8_t> verification;};
    std::vector<tensor_copy> tensors;
    llama_kv_cache * kv=nullptr;
    std::vector<uint32_t> heads,streams;
    llama_kv_cells_vec cells;
    llama_kv_cache::stream_copy_info stream_copies;
    llama_memory_recurrent * recurrent=nullptr;
    uint32_t head=0,size=0,used=0,n_rs_seq=0,n=0;
    int32_t rs_z=-1;
    std::vector<uint32_t> rs_idx;
    std::vector<llama_memory_recurrent::mem_cell> recurrent_cells;
    ggml_backend_buffer_ptr output;
    ggml_backend_buffer_t output_owner=nullptr;
    ggml_backend_buffer_type_t output_type=nullptr;
    void * output_data=nullptr;
    std::vector<uint8_t> output_reference;
    buffer_view<float> logits{},embd{},nextn{};
    std::vector<buffer_view<float>> layer_inputs;
    std::vector<int32_t> embedding_indices,output_ids;
    std::vector<llama_token> fallback_token_ids;
    std::vector<llama_context::swap_info> output_swaps;
    std::map<llama_seq_id,std::vector<float>> sequence_embeddings;
    std::unique_ptr<llama_batch_allocr> allocator;
    uint32_t n_outputs=0,n_inputs=0;
    bool graph_has_logits=false,evaluated=false,hadamard=false;
    int64_t t_start=0,t_load=0,t_prompt=0,t_eval=0,t_compute=0,queued=0;
    int32_t prompt_count=0,eval_count=0,reused=0,realloc_same=0,realloc_diff=0;

    static bool same_config(const llama_cparams & a,const llama_cparams & b) {
#define STRATA_CFG(name) if (a.name!=b.name) return false
        STRATA_CFG(n_ctx);STRATA_CFG(n_ctx_seq);STRATA_CFG(n_batch);STRATA_CFG(n_ubatch);STRATA_CFG(n_seq_max);STRATA_CFG(n_rs_seq);
        STRATA_CFG(n_outputs_max);STRATA_CFG(n_outputs_max_per_seq);STRATA_CFG(n_threads);STRATA_CFG(n_threads_batch);STRATA_CFG(nextn_layer_offset);
        STRATA_CFG(rope_freq_base);STRATA_CFG(rope_freq_scale);STRATA_CFG(n_ctx_orig_yarn);STRATA_CFG(yarn_ext_factor);STRATA_CFG(yarn_attn_factor);STRATA_CFG(yarn_beta_fast);STRATA_CFG(yarn_beta_slow);
        STRATA_CFG(embeddings);STRATA_CFG(embeddings_nextn);STRATA_CFG(embeddings_nextn_masked);STRATA_CFG(causal_attn);STRATA_CFG(offload_kqv);STRATA_CFG(flash_attn);STRATA_CFG(auto_fa);
        STRATA_CFG(fused_gdn_ar);STRATA_CFG(fused_gdn_ch);STRATA_CFG(auto_fgdn);STRATA_CFG(fused_lid);STRATA_CFG(auto_flid);STRATA_CFG(fused_dsv4_hc_pre);STRATA_CFG(fused_dsv4_hc_comb);STRATA_CFG(fused_dsv4_hc_post);STRATA_CFG(auto_fhc);STRATA_CFG(fused_top_k_mask);STRATA_CFG(auto_ftkm);
        STRATA_CFG(no_perf);STRATA_CFG(warmup);STRATA_CFG(op_offload);STRATA_CFG(kv_unified);STRATA_CFG(pipeline_parallel);STRATA_CFG(training);STRATA_CFG(moe_cache_size);STRATA_CFG(embeddings_layer_inp);
        STRATA_CFG(ctx_type);STRATA_CFG(rope_scaling_type);STRATA_CFG(pooling_type);STRATA_CFG(cb_eval);STRATA_CFG(cb_eval_user_data);STRATA_CFG(ctx_other);
#undef STRATA_CFG
        return true;
    }
    static bool supported(llama_context & context,std::string & error,const std::shared_ptr<strata_context_transport> & transport={}) {
        auto refuse=[&](const char * why) {error=why;return false;};
        if (context.strata_checkpoint_poisoned || (transport && !transport->healthy())) return refuse("poisoned checkpoint owner requires retirement");
        if (!context.memory || !context.sched || context.cparams.ctx_other || context.cparams.training || context.opt_ctx || context.moe_cache || !context.mem_storage.empty()) return refuse("unsupported context memory/training/shared owner");
        if (context.cparams.n_ctx>262144 || context.cparams.n_seq_max>64 || context.model.hparams.n_layer_all>128) return refuse("context structural safety bound refused");
        const auto & s=context.sampling;
        if (!s.samplers.empty() || s.logits.data || s.sampled.data || s.probs.data || s.candidates.data || !s.logits_count.empty() || !s.probs_count.empty() || !s.candidates_count.empty()) return refuse("backend sampling state checkpoint unsupported");
        if (s.token_ids_full_vocab.size()!=context.model.vocab.n_tokens()) return refuse("CPU fallback token table extent changed");
        for (size_t i=0;i<s.token_ids_full_vocab.size();++i) if (s.token_ids_full_vocab[i]!=llama_token(i)) return refuse("CPU fallback token table is not canonical");
        if (!context.loras->empty() || context.cross.n_embd || context.cross.n_enc || !context.cross.v_embd.empty() || !context.cross.seq_ids_enc.empty()) return refuse("unsupported adapter/cross owner");
        for (uint32_t il=0;il<context.model.hparams.n_layer_all;++il) if (context.cvec->tensor_for(il)) return refuse("active control-vector checkpoint unsupported");
        if (context.cparams.pipeline_parallel || context.backend_ptrs.empty()) return refuse("parallel or missing backend checkpoint unsupported");
        for (auto * backend:context.backend_ptrs) {
            if (transport) {if (!transport->backend_supported(backend)) return refuse("checkpoint transport backend unsupported");}
            else if (ggml_backend_dev_type(ggml_backend_get_device(backend))!=GGML_BACKEND_DEVICE_TYPE_CPU) return refuse("device context checkpoint unsupported");
        }
        return true;
    }
    static std::unique_ptr<strata_cpu_context_checkpoint> capture(llama_context & source,uint64_t owner,size_t limit,std::string & error,bool publish=true,const std::shared_ptr<strata_context_transport> & transport={}) {
        auto refuse=[&](const char * why) {error=why;return std::unique_ptr<strata_cpu_context_checkpoint>{};};
        if (!owner || !limit || limit>64ULL*1024*1024) return refuse("invalid checkpoint budget or lease");
        if (!supported(source,error,transport)) return {};
        try {
            source.synchronize();auto result=std::make_unique<strata_cpu_context_checkpoint>();result->transport=transport;result->original=&source;result->memory=source.memory.get();result->lease=owner;result->config=source.cparams;
            result->abort_callback=source.abort_callback;result->abort_data=source.abort_callback_data;
            if (source.abort_callback && source.abort_callback(source.abort_callback_data)) return refuse("cancelled context capture refused");
            size_t remaining=limit;auto charge=[&](size_t count,size_t width) {if (width && count>remaining/width) throw std::runtime_error("CPU context visible budget refused");remaining-=count*width;};
            charge(1,sizeof(strata_cpu_context_checkpoint));
            auto tensor=[&](ggml_tensor * t) {
                if (!t) return;
                if (!t->buffer || !t->data || (transport ? !transport->tensor_supported(t) : !ggml_backend_buffer_is_host(t->buffer))) throw std::runtime_error("non-host tensor checkpoint refused");
                for (const auto & old:result->tensors) if (old.data==t->data && (!transport || old.buffer==t->buffer)) {if (old.bytes!=ggml_nbytes(t)) throw std::runtime_error("aliased tensor extent unsupported");return;}
                const size_t bytes=ggml_nbytes(t);charge(1,sizeof(tensor_copy));charge(bytes,1);
                if (transport) charge(bytes,1);
                result->tensors.push_back({t,t->data,bytes,std::vector<uint8_t>(bytes),t->buffer,transport?std::vector<uint8_t>(bytes):std::vector<uint8_t>{}});
                if (transport) transport->read(t,result->tensors.back().content.data(),bytes);
                else std::memcpy(result->tensors.back().content.data(),t->data,bytes);
            };
            if (typeid(*source.memory)==typeid(llama_memory_hybrid)) {auto * hybrid=static_cast<llama_memory_hybrid *>(source.memory.get());result->kv=hybrid->get_mem_attn();result->recurrent=hybrid->get_mem_recr();}
            else if (typeid(*source.memory)==typeid(llama_kv_cache)) result->kv=static_cast<llama_kv_cache *>(source.memory.get());
            if (!result->kv || result->kv->other || result->kv->v_cells_impl.use_count()!=1) return refuse("unsupported or shared cache checkpoint");
            charge(result->kv->v_cells.size(),sizeof(llama_kv_cells));
            for (const auto & stream:result->kv->v_cells) {
                charge(stream.size(),sizeof(llama_pos)*2+sizeof(llama_kv_cell_ext)+sizeof(llama_kv_cells::seq_set_t));
                for (int seq=0;seq<LLAMA_MAX_SEQ;++seq) charge(stream.seq_pos_get(seq).size(),sizeof(std::pair<llama_pos,uint32_t>));
            }
            for (const auto * v:{&result->kv->v_heads,&result->kv->seq_to_stream,&result->kv->sc_info.ssrc,&result->kv->sc_info.sdst}) charge(v->size(),sizeof(uint32_t));
            result->heads=result->kv->v_heads;result->streams=result->kv->seq_to_stream;result->cells=result->kv->v_cells;result->stream_copies=result->kv->sc_info;
            for (const auto & layer:result->kv->layers) {tensor(layer.k);tensor(layer.v);}
            if (auto * r=result->recurrent) {
                charge(r->rs_idx.size(),sizeof(uint32_t));charge(r->cells.size(),sizeof(llama_memory_recurrent::mem_cell));
                for (const auto & cell:r->cells) charge(cell.seq_id.size(),sizeof(llama_seq_id));
                result->head=r->head;result->size=r->size;result->used=r->used;result->n_rs_seq=r->n_rs_seq;result->n=r->n;result->rs_z=r->rs_z;result->rs_idx=r->rs_idx;result->recurrent_cells=r->cells;
                for (const auto * list:{&r->r_l,&r->s_l,&r->p_l}) for (auto * t:*list) tensor(t);
            }
            if (!source.buf_output || !ggml_backend_buffer_is_host(source.buf_output.get())) return refuse("unsupported output storage");
            const size_t bytes=ggml_backend_buffer_get_size(source.buf_output.get());
            auto * old_base=static_cast<uint8_t *>(ggml_backend_buffer_get_base(source.buf_output.get()));auto * new_base=old_base;
            if (transport) {
                // Host allocators may add padding. Retain the exact admitted output owner.
                result->output_owner=source.buf_output.get();result->output_data=old_base;result->output_type=ggml_backend_buffer_get_type(source.buf_output.get());
            } else {
                charge(bytes,1);result->output.reset(ggml_backend_buft_alloc_buffer(ggml_backend_cpu_buffer_type(),bytes));if (!result->output) return refuse("output checkpoint allocation refused");
                new_base=static_cast<uint8_t *>(ggml_backend_buffer_get_base(result->output.get()));std::memcpy(new_base,old_base,bytes);
            }
            charge(bytes,1);result->output_reference.assign(old_base,old_base+bytes);
            auto view=[&](buffer_view<float> value) {
                if (!value.data) {if (value.size) throw std::runtime_error("invalid output view");return value;}
                const auto data=reinterpret_cast<uintptr_t>(value.data),base=reinterpret_cast<uintptr_t>(old_base);
                if (data<base || data-base>bytes || value.size>(bytes-(data-base))/sizeof(float)) throw std::runtime_error("output view extent refused");
                return buffer_view<float>{reinterpret_cast<float *>(new_base+(data-base)),value.size};
            };
            result->logits=view(source.logits);result->embd=view(source.embd);result->nextn=view(source.embd_nextn);
            charge(source.embd_layer_inp.size(),sizeof(buffer_view<float>));
            for (auto value:source.embd_layer_inp) result->layer_inputs.push_back(view(value));
            charge(source.embd_batch_idxs.size(),sizeof(int32_t));charge(source.output_ids.size(),sizeof(int32_t));charge(source.output_swaps.size(),sizeof(llama_context::swap_info));
            for (const auto & item:source.embd_seq) {charge(1,sizeof(item));charge(item.second.size(),sizeof(float));}
            result->embedding_indices=source.embd_batch_idxs;result->output_ids=source.output_ids;result->output_swaps=source.output_swaps;result->sequence_embeddings=source.embd_seq;
            charge(source.sampling.token_ids_full_vocab.size(),sizeof(llama_token));result->fallback_token_ids=source.sampling.token_ids_full_vocab;
            result->allocator=std::make_unique<llama_batch_allocr>(source.model.hparams.n_pos_per_embd(),llm_arch_supports_mixed_batch(source.model.arch) && source.cparams.ctx_type==LLAMA_CONTEXT_TYPE_DEFAULT);
            result->n_outputs=source.n_outputs;result->n_inputs=source.n_input_tensors;result->graph_has_logits=source.graph_has_logits;result->evaluated=source.has_evaluated_once;result->hadamard=source.hadamard_verified;
            result->t_start=source.t_start_us;result->t_load=source.t_load_us;result->t_prompt=source.t_p_eval_us;result->t_eval=source.t_eval_us;result->t_compute=source.t_compute_start_us;result->queued=source.n_queued_tokens;
            result->prompt_count=source.n_p_eval;result->eval_count=source.n_eval;result->reused=source.n_reused;result->realloc_same=source.n_reallocs_same;result->realloc_diff=source.n_reallocs_diff;
            result->payload=limit-remaining;result->identity=std::make_shared<int>(0);if (publish) result->publish_identity();error.clear();return result;
        } catch (const std::exception & e) {error=e.what();return {};}
    }
    bool can_restore(llama_context & target,uint64_t owner,std::string & error) const {
        if (consumed || original!=&target || owner!=lease || target.strata_checkpoint_lease!=lease || target.strata_checkpoint_identity!=identity || target.memory.get()!=memory) {error="stale or different context checkpoint owner";return false;}
        if (!same_config(config,target.cparams)) {error="context configuration changed";return false;}
        if (!supported(target,error,transport)) return false;
        if (kv->other || kv->v_cells_impl.use_count()!=1) {error="cache ownership became shared";return false;}
        if (target.abort_callback!=abort_callback || target.abort_callback_data!=abort_data || (target.abort_callback && target.abort_callback(target.abort_callback_data))) {error="context cancellation owner changed or remains cancelled";return false;}
        for (const auto & t:tensors) if (t.tensor->data!=t.data || t.tensor->buffer!=t.buffer || ggml_nbytes(t.tensor)!=t.bytes || (transport?!transport->tensor_supported(t.tensor):!ggml_backend_buffer_is_host(t.tensor->buffer))) {error="context storage geometry changed";return false;}
        if (transport && (!target.buf_output || target.buf_output.get()!=output_owner || ggml_backend_buffer_get_type(target.buf_output.get())!=output_type || ggml_backend_buffer_get_base(target.buf_output.get())!=output_data || ggml_backend_buffer_get_size(target.buf_output.get())!=output_reference.size())) {error="output placement changed";return false;}
        error.clear();return true;
    }
    bool restore(llama_context & target,uint64_t owner,std::string & error) {
        if (transport) ggml_backend_sched_synchronize(target.sched.get());else target.synchronize();
        if (!can_restore(target,owner,error)) return false;
        if (!restore_payload(error)) {mark_poisoned();return false;}
        commit_preflighted();error.clear();return true;
    }
    bool restore_payload(std::string & error) {
        if (!transport) return true;
        try {
            for (auto & t:tensors) {
                transport->write(t.tensor,t.content.data(),t.bytes);
                transport->read(t.tensor,t.verification.data(),t.bytes);
                if (t.verification!=t.content) throw std::runtime_error("device restore readback differs");
            }
            return true;
        } catch (const std::exception & e) {transport->poison();error=std::string("unknown device restore mutation; retire owner: ")+e.what();return false;}
        catch (...) {transport->poison();error="unknown device restore exception; retire owner";return false;}
    }
    void mark_poisoned() noexcept {original->strata_checkpoint_poisoned=true;original->strata_checkpoint_identity.reset();original->strata_checkpoint_lease=0;consumed=true;}
    void publish_identity() noexcept {original->strata_checkpoint_identity=identity;original->strata_checkpoint_lease=lease;}
    bool output_bytes_match() const {return consumed && ggml_backend_buffer_get_size(original->buf_output.get())==output_reference.size() && !std::memcmp(ggml_backend_buffer_get_base(original->buf_output.get()),output_reference.data(),output_reference.size());}
    void commit_preflighted() noexcept {
        auto & target=*original;
        // Derived graphs/allocator must not retain failed-batch pointers. CPU host commit allocates nothing.
        for (auto & graph:target.gf_res_prev) graph.reset();target.gf_res_prev_active=nullptr;target.gf_res_reserve.reset();ggml_backend_sched_reset(target.sched.get());
        if (!transport) for (const auto & t:tensors) std::memcpy(t.data,t.content.data(),t.bytes);
        kv->v_heads.swap(heads);kv->seq_to_stream.swap(streams);kv->v_cells.swap(cells);kv->sc_info.ssrc.swap(stream_copies.ssrc);kv->sc_info.sdst.swap(stream_copies.sdst);
        if (auto * r=recurrent) {r->head=head;r->size=size;r->used=used;r->n_rs_seq=n_rs_seq;r->n=n;r->rs_z=rs_z;r->rs_idx.swap(rs_idx);r->cells.swap(recurrent_cells);}
        if (transport) std::memcpy(output_data,output_reference.data(),output_reference.size());else target.buf_output.swap(output);
        target.logits=logits;target.embd=embd;target.embd_nextn=nextn;target.embd_layer_inp.swap(layer_inputs);target.embd_batch_idxs.swap(embedding_indices);target.output_ids.swap(output_ids);target.output_swaps.swap(output_swaps);target.embd_seq.swap(sequence_embeddings);target.balloc.swap(allocator);
        target.sampling.token_ids_full_vocab.swap(fallback_token_ids);
        target.n_outputs=n_outputs;target.n_input_tensors=n_inputs;target.graph_has_logits=graph_has_logits;target.has_evaluated_once=evaluated;target.hadamard_verified=hadamard;target.sched_need_reserve=true;target.copy_experts.reset();
        target.t_start_us=t_start;target.t_load_us=t_load;target.t_p_eval_us=t_prompt;target.t_eval_us=t_eval;target.t_compute_start_us=t_compute;target.n_queued_tokens=queued;
        target.n_p_eval=prompt_count;target.n_eval=eval_count;target.n_reused=reused;target.n_reallocs_same=realloc_same;target.n_reallocs_diff=realloc_diff;
        target.strata_checkpoint_identity.reset();target.strata_checkpoint_lease=0;consumed=true;
    }
};
strata_cpu_context_checkpoint * strata_cpu_context_capture(llama_context * ctx,uint64_t owner,size_t limit,std::string & error,bool publish) {if (!ctx) {error="missing context";return nullptr;}return strata_cpu_context_checkpoint::capture(*ctx,owner,limit,error,publish).release();}
strata_cpu_context_checkpoint * strata_context_capture_transport(llama_context * ctx,uint64_t owner,size_t limit,std::string & error,const std::shared_ptr<strata_context_transport> & transport,bool publish) {if (!ctx || !transport) {error="missing context transport";return nullptr;}return strata_cpu_context_checkpoint::capture(*ctx,owner,limit,error,publish,transport).release();}
bool strata_context_restore_payload(strata_cpu_context_checkpoint * cp,std::string & error) {return cp && cp->restore_payload(error);}
void strata_context_poison(strata_cpu_context_checkpoint * cp) noexcept {if (cp) cp->mark_poisoned();}
void strata_context_quiesce(strata_cpu_context_checkpoint * cp) {if (cp) ggml_backend_sched_synchronize(cp->original->get_sched());}
void strata_cpu_context_publish(strata_cpu_context_checkpoint * cp) noexcept {cp->publish_identity();}
void strata_cpu_context_commit_preflighted(strata_cpu_context_checkpoint * cp) noexcept {cp->commit_preflighted();}
bool strata_cpu_context_can_restore(strata_cpu_context_checkpoint * cp,llama_context * ctx,uint64_t owner,std::string & error) {return cp && ctx && cp->can_restore(*ctx,owner,error);}
bool strata_cpu_context_restore(strata_cpu_context_checkpoint * cp,llama_context * ctx,uint64_t owner,std::string & error) {return cp && ctx && cp->restore(*ctx,owner,error);}
void strata_cpu_context_checkpoint_free(strata_cpu_context_checkpoint * cp) {delete cp;}
size_t strata_cpu_context_payload(const strata_cpu_context_checkpoint * cp) {return cp?cp->payload:0;}
bool strata_cpu_context_tensor_bytes_match(const strata_cpu_context_checkpoint * cp) {if (!cp) return false;try {for (const auto & t:cp->tensors) {if (cp->transport) {cp->transport->read(t.tensor,t.verification.data(),t.bytes);if (t.verification!=t.content) return false;}else if (std::memcmp(t.data,t.content.data(),t.bytes)) return false;}return true;}catch (...) {return false;}}
bool strata_cpu_context_output_bytes_match(const strata_cpu_context_checkpoint * cp) {return cp && cp->output_bytes_match();}
