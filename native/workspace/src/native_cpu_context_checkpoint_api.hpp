#pragma once
#include "llama.h"
#include <string>
#include "native_context_transport.hpp"
struct strata_cpu_context_checkpoint;
strata_cpu_context_checkpoint * strata_cpu_context_capture(llama_context *,uint64_t,size_t,std::string &,bool publish=true);
strata_cpu_context_checkpoint * strata_context_capture_transport(llama_context *,uint64_t,size_t,std::string &,const std::shared_ptr<strata_context_transport> &,bool publish=false);
// Caller holds synchronized exclusive owners and has completed every group preflight.
bool strata_context_restore_payload(strata_cpu_context_checkpoint *,std::string &);
void strata_context_poison(strata_cpu_context_checkpoint *) noexcept;
void strata_context_quiesce(strata_cpu_context_checkpoint *);
void strata_cpu_context_publish(strata_cpu_context_checkpoint *) noexcept;
void strata_cpu_context_commit_preflighted(strata_cpu_context_checkpoint *) noexcept;
bool strata_cpu_context_can_restore(strata_cpu_context_checkpoint *,llama_context *,uint64_t,std::string &);
bool strata_cpu_context_restore(strata_cpu_context_checkpoint *,llama_context *,uint64_t,std::string &);
void strata_cpu_context_checkpoint_free(strata_cpu_context_checkpoint *);
size_t strata_cpu_context_payload(const strata_cpu_context_checkpoint *);
bool strata_cpu_context_tensor_bytes_match(const strata_cpu_context_checkpoint *);
bool strata_cpu_context_output_bytes_match(const strata_cpu_context_checkpoint *);
