#include "vendor/nlohmann/json.hpp"
#include <array>
#include <cstdlib>
#include <cstring>
#include <iostream>
extern "C" bool strata_test_server_owner_suite(uint64_t *,size_t);
int main() {
    const char * flag=std::getenv("STRATA_SERVER_COMPUTE_OWNER_FIXTURE");if (!flag || std::strcmp(flag,"1")) return 2;
    std::array<uint64_t,20> values{};bool ok=strata_test_server_owner_suite(values.data(),values.size());
    std::cout<<nlohmann::json({{"state",ok?"passed_actual_server_compute_owner_probe_recovery_still_refused":"failed"},
        {"exact_server_CPU_logit_components",values[0]},{"initial_actual_partial_responses",values[1]},{"microbatches_during_concurrent_cancel",values[2]},{"yield_worker_cancel_deferrals",values[3]},
        {"cancelled_reader_late_output_refusals",values[4]},{"peer_sampler_output_preserved",values[5]},{"stale_cancel_reused_slot_refusals",values[6]},{"stale_result_reused_slot_refusals",values[7]},
        {"peer_final_delivered_once",values[8]},{"actual_request_owner_releases",values[9]},{"real_queue_threads_retired",values[10]},
        {"partial_target_successful_microbatches",values[11]},{"partial_target_native_abort",values[12]},{"legacy_retry_batch_size",values[13]},{"legacy_abort2_KV_retry_boundary_observed",values[14]},
        {"partial_target_mutation_draft_preserved_no_publication",values[15]},{"partial_abort_request_releases",values[16]},{"partial_abort_queue_retired",values[17]},
        {"actual_server_decode_MTP_sampling_postdecode_publication",true},{"synthetic_model_and_seeded_slots",true},{"native_launch_HTTP_tokenization_qualified",false},{"GPU_server_execution_qualified",false},
        {"server_recovery_qualified",false},{"unsafe_retry_executed",false},{"runtime_retry_installed",false},{"real_registered_model_loaded",false}}).dump()<<std::endl;
    std::string command;std::getline(std::cin,command);return ok && command=="quit"?0:1;
}
