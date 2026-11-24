// Exact GPU copy bytes across an owned synthetic working-set bound. No model.
#include "ggml.h"
#include "ggml-backend.h"
#include "ggml-alloc.h"
#include <windows.h>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

static void require(bool value, const char * message) {
    if (!value) { throw std::runtime_error(message); }
}

static void phase(const char * name) {
    std::printf("{\"phase\":\"%s\",\"at_millis\":%llu}\n", name, (unsigned long long) GetTickCount64());
    std::string command;
    require(bool(std::getline(std::cin, command)) && command == "continue", "Owned fixture continuation missing");
}

struct limits_owner {
    SIZE_T minimum = 0, maximum = 0;
    DWORD flags = 0;
    bool changed = false;
    limits_owner() {
        require(GetProcessWorkingSetSizeEx(GetCurrentProcess(), &minimum, &maximum, &flags), "Original limits unavailable");
    }
    void bound() {
        require(SetProcessWorkingSetSizeEx(GetCurrentProcess(), 1024 * 1024, 32 * 1024 * 1024, 4), "Synthetic32MiB cap refused");
        changed = true;
        SIZE_T low = 0, high = 0;
        DWORD actual = 0;
        require(GetProcessWorkingSetSizeEx(GetCurrentProcess(), &low, &high, &actual), "Cap readback unavailable");
        require(high == 32 * 1024 * 1024 && (actual & 4), "Synthetic hard maximum not verified");
    }
    void restore() {
        if (!changed) { return; }
        require(SetProcessWorkingSetSizeEx(GetCurrentProcess(), minimum, maximum, flags), "Original limits restore refused");
        SIZE_T low = 0, high = 0;
        DWORD actual = 0;
        require(GetProcessWorkingSetSizeEx(GetCurrentProcess(), &low, &high, &actual), "Restored limits unavailable");
        require(low == minimum && high == maximum && actual == flags, "Restored limits differ");
        changed = false;
    }
    ~limits_owner() {
        if (changed) { SetProcessWorkingSetSizeEx(GetCurrentProcess(), minimum, maximum, flags); }
    }
};

int main(int argc, char ** argv) {
    if (argc != 3 || (std::strcmp(argv[2], "bounded") && std::strcmp(argv[2], "ordinary"))) { return 2; }
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    ggml_backend_t backend = nullptr;
    ggml_context * ctx = nullptr;
    ggml_backend_buffer_t buffer = nullptr;
    int status = 1;
    try {
        limits_owner limits;
        ggml_backend_load_all_from_path(argv[1]);
        auto * device = ggml_backend_dev_by_name("Vulkan0");
        require(device != nullptr, "Vulkan device unavailable");
        backend = ggml_backend_dev_init(device, nullptr);
        require(backend != nullptr, "Backend initialization failed");
        phase("device_ready");
        ctx = ggml_init({1024 * 1024, nullptr, true});
        require(ctx != nullptr, "Graph metadata unavailable");
        constexpr size_t bytes = 256ULL * 1024 * 1024;
        constexpr size_t values = bytes / sizeof(float);
        constexpr size_t chunk = 256 * 1024;
        auto * input = ggml_new_tensor_1d(ctx, GGML_TYPE_F32, values);
        ggml_set_input(input);
        auto * output = ggml_dup(ctx, input);
        ggml_set_output(output);
        auto * graph = ggml_new_graph_custom(ctx, 16, false);
        ggml_build_forward_expand(graph, output);
        buffer = ggml_backend_alloc_ctx_tensors(ctx, backend);
        require(buffer != nullptr, "Bounded512MiB payload allocation failed");
        require(ggml_backend_buffer_get_size(buffer) == 2 * bytes, "Payload extent differs");
        std::vector<float> expected(chunk), actual(chunk);
        auto pattern = [&](size_t first) {
            for (size_t i = 0; i < chunk; ++i) { expected[i] = float(int(((first + i) * 7) % 1021) - 510) / 16.0f; }
        };
        ggml_backend_buffer_clear(buffer, 0);
        for (size_t first = 0; first < values; first += chunk) {
            pattern(first);
            ggml_backend_tensor_set(input, expected.data(), first * sizeof(float), chunk * sizeof(float));
        }
        ggml_backend_synchronize(backend);
        phase("payload_initialized");
        if (std::strcmp(argv[2], "bounded") == 0) { limits.bound(); }
        phase("working_set_policy_verified");
        for (int round = 0; round < 4; ++round) {
            require(ggml_backend_graph_compute(backend, graph) == GGML_STATUS_SUCCESS, "Actual GPU copy graph failed");
            ggml_backend_synchronize(backend);
            for (size_t first = 0; first < values; first += chunk) {
                pattern(first);
                ggml_backend_tensor_get(output, actual.data(), first * sizeof(float), chunk * sizeof(float));
                require(std::memcmp(expected.data(), actual.data(), chunk * sizeof(float)) == 0, "Complete GPU output bytes changed");
            }
            phase("complete_copy_round");
        }
        limits.restore();
        phase("original_limits_restored");
        ggml_backend_buffer_free(buffer); buffer = nullptr;
        ggml_free(ctx); ctx = nullptr;
        ggml_backend_free(backend); backend = nullptr;
        phase("owned_buffers_released");
        std::printf("{\"passed\":true,\"payload_bytes\":%llu,\"complete_gpu_byte_checks\":4,\"original_limits_restored\":true,\"model_loaded\":false,\"speed_claim\":false}\n", (unsigned long long) (2 * bytes));
        status = 0;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "Working-set Vulkan fixture failed: %s\n", error.what());
    }
    if (backend) { ggml_backend_synchronize(backend); }
    if (buffer) { ggml_backend_buffer_free(buffer); }
    if (ctx) { ggml_free(ctx); }
    if (backend) { ggml_backend_free(backend); }
    return status;
}
