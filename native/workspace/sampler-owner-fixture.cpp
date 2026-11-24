#include "vendor/nlohmann/json.hpp"
#include <array>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>

extern "C" bool strata_test_sampler_owner(uint64_t *,size_t);
extern "C" bool strata_test_mtp_owner(uint64_t *,size_t);
int main() {
    const char * flag=std::getenv("STRATA_NATIVE_SAMPLER_OWNER_FIXTURE");if (!flag || std::strcmp(flag,"1")) return 2;
    std::array<uint64_t,12> sampler{};std::array<uint64_t,7> mtp{};
    const bool sampler_ok=strata_test_sampler_owner(sampler.data(),sampler.size()),mtp_ok=strata_test_mtp_owner(mtp.data(),mtp.size());
    std::cout<<nlohmann::json({{"state",sampler_ok && mtp_ok?"passed_native_sampler_and_MTP_control_owners_not_inference":"failed_native_sampler_or_MTP_owner"},{"sampler_clone_candidates_owned",bool(sampler[3])},{"sampler_clone_candidate_alias_observed",bool(sampler[2])},{"native_continuation_checks",sampler[4]},{"source_retirement_and_clone_sort_independent",bool(sampler[5])},{"empty_and_recursive_clone_owned",bool(sampler[6])},{"sampler_shifted_slice_offset",sampler[8]},{"sampler_shifted_clone_copy_preserved",bool(sampler[9])},{"sampler_shifted_source_retirement_preserved",bool(sampler[10])},{"invalid_candidate_views_refused",sampler[11]},{"MTP_actual_class_and_vocab_only_contexts",mtp_ok},{"MTP_pressure_preserves_control_state",bool(mtp[1])},{"MTP_accept_exact_owner",bool(mtp[2])},{"MTP_invalid_ID_preserves_carryover",bool(mtp[3])},{"MTP_checkpoint_unsupported_confirmed",bool(mtp[4])},{"MTP_common_sampler_history_preserved",bool(mtp[5])},{"actual_server_slot_cancel_ownership",bool(mtp[6])},{"actual_server_slot_partial_decode",false},{"MTP_draft_process_or_backend_execution",false},{"post_submit_rollback_qualified",false},{"real_model_loaded",false}}).dump()<<std::endl;
    std::string command;std::getline(std::cin,command);if (command!="quit") return 3;return sampler_ok && mtp_ok?0:1;
}
