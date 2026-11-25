#pragma once
#include "llama-context.h"
#include <stdexcept>

// Serialized owner boundary, not in-flight GPU command cancellation.
struct strata_context_boundary {
    llama_context * context;
    uint64_t lease;
    std::shared_ptr<int> identity;
    ggml_abort_callback callback;
    void * data;
    uint64_t completed=0,admissions=0,cancelled=0,accounting_changes=0;
    strata_context_boundary(llama_context & ctx,uint64_t owner):context(&ctx),lease(owner),identity(ctx.strata_checkpoint_identity),callback(ctx.abort_callback),data(ctx.abort_callback_data) {
        if (!identity || !owner || ctx.strata_checkpoint_lease!=owner || !callback) throw std::runtime_error("quiescent boundary requires exact checkpoint/cancellation owner");
    }
    ggml_status admit(llama_context & ctx) {
        ++admissions;quiesce(ctx);
        if (ctx.strata_checkpoint_identity!=identity || ctx.strata_checkpoint_lease!=lease || ctx.abort_callback!=callback || ctx.abort_callback_data!=data) return GGML_STATUS_FAILED;
        if (callback(data)) {++cancelled;return GGML_STATUS_ABORTED;}
        return GGML_STATUS_SUCCESS;
    }
    void quiesce(llama_context & ctx) {
        const auto prompt=ctx.n_p_eval,eval=ctx.n_eval;const auto queued=ctx.n_queued_tokens;
        ggml_backend_sched_synchronize(ctx.sched.get());
        if (ctx.n_p_eval!=prompt || ctx.n_eval!=eval || ctx.n_queued_tokens!=queued) ++accounting_changes;
    }
    void success(llama_context & ctx) {quiesce(ctx);++completed;}
};
extern thread_local strata_context_boundary * strata_active_context_boundary;
