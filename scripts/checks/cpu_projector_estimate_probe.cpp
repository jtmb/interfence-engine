// Exercise the exact metadata-only API used before server model loading.
#include "projector_fixture_working_set.hpp"
#include "mtmd.h"
#include "ggml-backend.h"
#include <cstdio>
#include <cstring>

int main(int argc, char ** argv) {
    if (argc != 5) { return 2; }
    try {
        fixture_working_set limits;
        limits.bound();
        fixture_working_set::require(ggml_backend_load(argv[3]) != nullptr, "Estimator CPU backend unavailable");
        const HMODULE module = LoadLibraryA(argv[1]);
        fixture_working_set::require(module != nullptr, "Estimator DLL load failed");
        const auto defaults = reinterpret_cast<decltype(&mtmd_context_params_default)>(GetProcAddress(module, "mtmd_context_params_default"));
        const auto estimate = reinterpret_cast<decltype(&mtmd_get_memory_usage)>(GetProcAddress(module, "?mtmd_get_memory_usage@@YA?AUmtmd_memory_usage@@PEBDUmtmd_context_params@@@Z"));
        fixture_working_set::require(defaults && estimate, "Original estimator ABI unavailable");
        auto params = defaults();
        params.use_gpu = false;
        params.n_threads = 10;
        params.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_ENABLED;
        params.image_min_tokens = 1024;
        const auto usage = estimate(argv[2], params);
        const bool refused = std::strcmp(argv[4], "refusal") == 0;
        if (refused) {
            fixture_working_set::require(usage.backend_mem_usage.empty() && usage.image_max_tokens == -1, "Invalid metadata selector was not refused");
        } else {
            fixture_working_set::require(std::strcmp(argv[4], "estimate") == 0 && !usage.backend_mem_usage.empty() && usage.backend_mem_usage.size() <= 32 && usage.image_max_tokens > 0, "Actual metadata estimate failed");
        }
        size_t bytes = 0;
        for (const auto & entry : usage.backend_mem_usage) {
            fixture_working_set::require(entry.first && ggml_backend_dev_type(entry.first) == GGML_BACKEND_DEVICE_TYPE_CPU && entry.second <= 8ULL*1024*1024*1024 - bytes, "Unexpected metadata backend or unbounded extent");
            bytes += entry.second;
        }
        limits.restore();
        std::printf("{\"passed\":true,\"expected_refusal\":%s,\"backend_count\":%zu,\"logical_cpu_bytes\":%zu,\"image_max_tokens\":%d,\"use_non_causal\":%s,\"original_limits_restored\":true,\"language_model_loaded\":false,\"gpu_used\":false}\n",
                refused ? "true" : "false", usage.backend_mem_usage.size(), bytes, usage.image_max_tokens, usage.use_non_causal ? "true" : "false");
        return 0;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "CPU projector estimate fixture failed: %s\n", error.what());
        return 1;
    }
}
