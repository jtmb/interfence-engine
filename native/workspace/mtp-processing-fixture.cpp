#include "vendor/nlohmann/json.hpp"
#include <array>
#include <cstdlib>
#include <cstring>
#include <iostream>
extern "C" bool strata_test_mtp_processing(uint64_t *,size_t);
int main() {
    const char * flag=std::getenv("STRATA_MTP_PROCESS_FIXTURE");if (!flag || std::strcmp(flag,"1")) return 2;
    std::array<uint64_t,16> v{};const bool ok=strata_test_mtp_processing(v.data(),v.size());
    std::cout<<nlohmann::json({{"state",ok?"passed_actual_CPU_MTP_processing_restore_synthetic_graph":"failed_actual_MTP_processing_fixture"},{"actual_initial_MTP_process",bool(v[0])},{"process_completed_microbatches_before_abort",v[1]},{"process_native_abort_returns",v[2]},{"actual_MTP_process_group_restore",bool(v[3])},{"exact_process_continuation_output_components",v[4]},{"draft_completed_microbatches_before_abort",v[5]},{"draft_native_abort_returns",v[6]},{"partial_draft_tokens_before_restore",v[7]},{"actual_MTP_draft_group_restore",bool(v[8])},{"exact_candidate_distribution_components",v[9]},{"restored_native_draft_tokens",v[10]},{"actual_accept_verification_components",v[11]},{"tracked_visible_payload_bytes",v[12]},{"active_cancellation_restore_refusals",v[13]},{"consumed_group_replay_refusals",v[14]},{"actual_verified_accept_continuation",bool(v[15])},{"synthetic_graph_not_learned_weights",true},{"GPU_recovery_qualified",false},{"server_request_recovery_qualified",false},{"runtime_retry_installed",false},{"real_registered_model_loaded",false}}).dump()<<std::endl;
    std::string command;std::getline(std::cin,command);if (command!="quit") return 3;return ok?0:1;
}
