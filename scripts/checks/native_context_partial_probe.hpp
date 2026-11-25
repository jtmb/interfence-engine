#pragma once
// CPU fixture observer arms the standard abort callback only after real compute succeeds.
struct strata_context_partial_probe {
    llama_context * context=nullptr;
    uint64_t successful=0,checks=0;
    uint64_t aborted_returns=0;
    bool armed=false,stop=false;
    static bool abort(void * data) {
        auto & self=*static_cast<strata_context_partial_probe *>(data);++self.checks;return self.stop;
    }
};
static thread_local strata_context_partial_probe * strata_partial_probe=nullptr;
void strata_context_partial_probe_select(strata_context_partial_probe *);
