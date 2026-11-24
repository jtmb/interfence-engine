// Bounded native Vulkan fixture: no GGUF, inference server, model or user files.
#include "ggml.h"
#include "ggml-backend.h"
#include "ggml-alloc.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <chrono>
#include <thread>
#include <string>
#include <vector>

using control_fn = bool (*)(ggml_backend_t, uint32_t, uint64_t *, size_t);
static void require(bool value, const char * message) {
    if (!value) throw std::runtime_error(message);
}
static uint64_t hash(const std::vector<float> & data) {
    uint64_t value = 1469598103934665603ULL;
    for (size_t i = 0; i < data.size()*sizeof(float); ++i) {
        value = (value ^ reinterpret_cast<const unsigned char *>(data.data())[i])*1099511628211ULL;
    }
    return value;
}
int main(int argc, char ** argv) {
    if (argc != 2 && argc != 3) return 2;
    ggml_backend_t backend = nullptr;
    ggml_context * ctx = nullptr;
    ggml_backend_buffer_t buffer = nullptr;
    int exit_code = 1;
    try {
        const uint64_t settle_ms = argc == 3 ? std::stoull(argv[2]) : 1000;
        require(settle_ms >= 1000 && settle_ms <= 10000, "Bounded1..10-second quiet interval required");
        ggml_backend_load_all_from_path(argv[1]);
        const auto reg = ggml_backend_reg_by_name("Vulkan");
        require(reg != nullptr, "Vulkan registry not loaded");
        auto control = reinterpret_cast<control_fn>(ggml_backend_reg_get_proc_address(reg, "strata_workspace_control_v1"));
        require(control != nullptr, "Workspace extension not present in the loaded DLL");
        const auto device = ggml_backend_dev_by_name("Vulkan0");
        require(device != nullptr, "Vulkan0 unavailable");
        require(std::strcmp(ggml_backend_dev_description(device), "AMD Radeon RX 7900 XT") == 0,
                "Synthetic fixture reached an unexpected physical adapter");
        backend = ggml_backend_dev_init(device, nullptr);
        require(backend != nullptr, "Backend init failed");
        ctx = ggml_init({1024*1024, nullptr, true});
        require(ctx != nullptr, "Metadata allocation failed");
        constexpr int k = 4096, m = 2048, n = 257;
        constexpr int stride = k+64;
        auto a_storage = ggml_new_tensor_2d(ctx, GGML_TYPE_F32, stride, m);
        auto b_storage = ggml_new_tensor_2d(ctx, GGML_TYPE_F32, stride, n);
        // Padded views are noncontiguous but NOT transposed (which ggml_mul_mat
        // explicitly forbids for src0). They exercise real x/y conversion scratch.
        auto a = ggml_view_2d(ctx, a_storage, k, m, stride*sizeof(float), 0);
        auto b = ggml_view_2d(ctx, b_storage, k, n, stride*sizeof(float), 0);
        auto out = ggml_mul_mat(ctx, a, b);
        ggml_set_input(a_storage);
        ggml_set_input(b_storage);
        ggml_set_output(out);
        auto graph = ggml_new_graph_custom(ctx, 16, false);
        ggml_build_forward_expand(graph, out);
        buffer = ggml_backend_alloc_ctx_tensors(ctx, backend);
        require(buffer != nullptr, "Synthetic data allocation failed");
        std::vector<float> av(stride*m), bv(stride*n), initial(m*n), current(m*n), check;
        for (size_t i = 0; i < av.size(); ++i) av[i] = (int(i%17)-8)/32.0f;
        for (size_t i = 0; i < bv.size(); ++i) bv[i] = (int(i%13)-6)/16.0f;
        ggml_backend_tensor_set(a_storage, av.data(), 0, av.size()*sizeof(float));
        ggml_backend_tensor_set(b_storage, bv.data(), 0, bv.size()*sizeof(float));
        uint64_t minimum_released = UINT64_MAX;
        for (unsigned round = 0; round < 3; ++round) {
            require(ggml_backend_graph_compute(backend, graph) == GGML_STATUS_SUCCESS, "Graph computation failed");
            ggml_backend_tensor_get(out, current.data(), 0, current.size()*sizeof(float));
            // Independent exact binary-rational CPU reference, not only agreement with a previous GPU run.
            for (unsigned sample = 0; sample < 64; ++sample) {
                const int row = (sample*97)%m, column = (sample*31)%n;
                double expected = 0;
                for (int inner = 0; inner < k; ++inner)
                    expected += double(av[row*stride+inner])*double(bv[column*stride+inner]);
                require(std::isfinite(current[column*m+row]) &&
                    std::fabs(current[column*m+row]-expected) <= 0.0001, "Independent numeric reference failed");
            }
            if (!round) initial = current;
            else require(std::memcmp(initial.data(), current.data(), current.size()*sizeof(float)) == 0,
                         "Rebuilt-workspace full output differs from pre-trim output");
            uint64_t measured[14]{}, trimmed[14]{};
            require(control(backend, 1, measured, 14), "Measurement failed");
            require(measured[8] == 1 && measured[1] > 0, "No measured retained scratch/staging");
            require(control(backend, 2, trimmed, 14), "Synchronized explicit reclamation failed");
            require(trimmed[8] == 1 && trimmed[7] > 0 && trimmed[2] < trimmed[1], "Reclamation did not release native buffers");
            require(trimmed[10] > 0 && trimmed[11] > 0, "System-wide commit metadata unavailable in this native bundle");
            uint64_t delayed[14]{};
            // A bounded measurement of delayed driver reclamation, with no graph,
            // new buffer allocation, input readback or changing working-set limit.
            std::this_thread::sleep_for(std::chrono::milliseconds(settle_ms));
            require(control(backend, 1, delayed, 14), "Delayed native measurement failed");
            require(delayed[10] > 0 && delayed[8] == 1, "Delayed system commit metadata unavailable");
            require(delayed[1] == trimmed[2], "Unexpected scratch growth during idle measurement");
            minimum_released = std::min(minimum_released, trimmed[1]-trimmed[2]);
            check.resize(av.size());
            ggml_backend_tensor_get(a_storage, check.data(), 0, check.size()*sizeof(float));
            require(std::memcmp(av.data(), check.data(), check.size()*sizeof(float)) == 0, "Persistent input A changed");
            check.resize(bv.size());
            ggml_backend_tensor_get(b_storage, check.data(), 0, check.size()*sizeof(float));
            require(std::memcmp(bv.data(), check.data(), check.size()*sizeof(float)) == 0, "Persistent input B changed");
            std::printf("{\"round\":%u,\"retained_before_bytes\":%llu,\"retained_after_bytes\":%llu,\"private_before_bytes\":%llu,\"private_after_bytes\":%llu,\"private_after_settle_bytes\":%llu,\"released_buffers\":%llu,\"full_output_hash\":%llu,\"independent_reference_samples\":64,\"persistent_inputs_unchanged\":true,\"settle_ms\":%llu,\"host_commit_before_bytes\":%llu,\"host_commit_after_bytes\":%llu,\"host_commit_after_settle_bytes\":%llu,\"host_limit_before_bytes\":%llu,\"host_limit_after_settle_bytes\":%llu}\n",
                round, (unsigned long long) trimmed[1], (unsigned long long) trimmed[2],
                (unsigned long long) trimmed[3], (unsigned long long) trimmed[4],
                (unsigned long long) delayed[3],
                (unsigned long long) trimmed[7], (unsigned long long) hash(current), (unsigned long long) settle_ms,
                (unsigned long long)(trimmed[10]-trimmed[5]),(unsigned long long)(trimmed[11]-trimmed[12]),
                (unsigned long long)(delayed[10]-delayed[5]),(unsigned long long)trimmed[10],(unsigned long long)delayed[10]);
            std::fflush(stdout);
        }
        std::printf("{\"passed\":true,\"rounds\":3,\"minimum_exact_released_bytes\":%llu,\"model_loaded\":false}\n",
                    (unsigned long long) minimum_released);
        exit_code = 0;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "Native workspace fixture failed: %s\n", error.what());
    }
    if (backend) ggml_backend_synchronize(backend);
    if (buffer) ggml_backend_buffer_free(buffer);
    if (ctx) ggml_free(ctx);
    if (backend) ggml_backend_free(backend);
    return exit_code;
}
