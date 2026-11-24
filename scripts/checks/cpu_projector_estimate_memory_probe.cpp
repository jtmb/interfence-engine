// Measure the estimator's private-charge peak and retention, not another model run.
#define main metadata_estimate_main
#include "cpu_projector_estimate_probe.cpp"
#undef main
#include <psapi.h>

static PROCESS_MEMORY_COUNTERS_EX memory_counters() {
    PROCESS_MEMORY_COUNTERS_EX value{};
    value.cb = sizeof(value);
    fixture_working_set::require(GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS *>(&value), sizeof(value)), "Estimator memory counters unavailable");
    return value;
}

int main(int argc, char ** argv) {
    try {
        const auto before = memory_counters();
        const int code = metadata_estimate_main(argc, argv);
        const auto after = memory_counters();
        std::printf("{\"estimator_exit\":%d,\"private_before_bytes\":%zu,\"private_after_bytes\":%zu,\"peak_private_bytes\":%zu,\"language_model_loaded\":false,\"gpu_used\":false}\n",
                code, size_t(before.PrivateUsage), size_t(after.PrivateUsage), size_t(after.PeakPagefileUsage));
        return code;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "Estimator private-charge measurement failed: %s\n", error.what());
        return 1;
    }
}
