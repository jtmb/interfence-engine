#include "vendor/nlohmann/json.hpp"
#include <array>
#include <cstdlib>
#include <cstring>
#include <iostream>
extern "C" bool strata_test_sampler_checkpoint(uint64_t *,size_t);
extern "C" bool strata_test_mtp_checkpoint(uint64_t *,size_t);
int main() {
    const char * flag=std::getenv("STRATA_MTP_CONTROL_CHECKPOINT_FIXTURE");if (!flag || std::strcmp(flag,"1")) return 2;
    std::array<uint64_t,6> sampler{};std::array<uint64_t,15> mtp{};const bool a=strata_test_sampler_checkpoint(sampler.data(),sampler.size()),b=strata_test_mtp_checkpoint(mtp.data(),mtp.size());
    std::cout<<nlohmann::json({{"state",a && b?"passed_MTP_host_control_checkpoint_not_context_recovery":"failed_MTP_host_control_checkpoint"},{"native_sampler_continuations",sampler[0]},{"unsupported_sampler_clone_refused",bool(sampler[1])},{"partial_clone_cleanup_cases",sampler[2]},{"sampler_budget_refused",bool(sampler[3])},{"unqualified_grammar_refused",bool(sampler[4])},{"backend_sampler_refused",bool(sampler[5])},{"MTP_control_snapshot",bool(mtp[0])},{"tracked_visible_payload_bytes",mtp[1]},{"MTP_control_restore",bool(mtp[2])},{"foreign_or_wrong_lease_refusals",mtp[3]},{"MTP_budget_refusal_preserves_owner",bool(mtp[4])},{"MTP_active_backend_refused",bool(mtp[5])},{"two_sequence_restored_sampler_steps",mtp[6]},{"borrowed_and_rendered_batch_deep_owned",bool(mtp[7])},{"begin_invalidates_stale_checkpoint",bool(mtp[8])},{"consumed_checkpoint_replay_refused",bool(mtp[9])},{"context_and_geometry_refusals",mtp[10]},{"new_capture_invalidates_previous",bool(mtp[11])},{"borrowed_configuration_pattern_deep_owned",bool(mtp[12])},{"invalid_batch_extent_refusals",mtp[13]},{"active_backend_restore_refused",bool(mtp[14])},{"target_draft_context_memory_restored",false},{"actual_partial_decode_recovered",false},{"MTP_device_checkpoint_qualified",false},{"runtime_retry_installed",false},{"opaque_native_allocation_bytes_attributed",false},{"real_model_loaded",false}}).dump()<<std::endl;
    std::string command;std::getline(std::cin,command);if (command!="quit") return 3;return a && b?0:1;
}
