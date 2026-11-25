#include "vendor/nlohmann/json.hpp"
#include <array>
#include <cstdlib>
#include <cstring>
#include <iostream>
extern "C" bool strata_test_context_partial(uint64_t *,size_t);
extern "C" bool strata_test_context_group(uint64_t *,size_t);
int main() {
    const char * flag=std::getenv("STRATA_CONTEXT_PARTIAL_FIXTURE");if (!flag || std::strcmp(flag,"1")) return 2;
    std::array<uint64_t,8> values{};const bool ok=strata_test_context_partial(values.data(),values.size());
    std::array<uint64_t,16> group{};const bool recovered=strata_test_context_group(group.data(),group.size());
    std::cout<<nlohmann::json({{"state",ok && recovered?"passed_real_CPU_partial_context_group_restore_not_live_acceptance":"failed_context_partial_fixture"},{"actual_target_hybrid_and_draft_KV_contexts",bool(values[0])},{"actual_initial_target_and_draft_decode",bool(values[1])},{"completed_microbatches_before_abort",values[2]},{"native_abort_return_code",values[3]},{"native_abort_callback_checks",values[4]},{"partial_target_mutation_and_draft_preservation",bool(values[5])},{"target_canonical_state_bytes",values[6]},{"draft_canonical_state_bytes",values[7]},{"synthetic_graph_not_learned_model",true},{"context_restoration_qualified",bool(group[6])},{"wrapper_result_restoration_qualified",bool(group[7])},{"group_tracked_visible_bytes",group[2]},{"group_completed_microbatches_before_abort",group[4]},{"group_native_abort_return_code",group[5]},{"draft_completed_microbatches_before_abort",group[12]},{"draft_native_abort_return_code",group[13]},{"group_owner_cancellation_consumed_refusals",group[8]},{"exact_native_continuation_output_components",group[9]},{"derived_graph_allocator_rebuild_verified",bool(group[10])},{"GPU_or_trained_model_recovery_qualified",false},{"runtime_retry_installed",false},{"real_registered_model_loaded",false}}).dump()<<std::endl;
    std::string command;std::getline(std::cin,command);if (command!="quit") return 3;return ok && recovered?0:1;
}
