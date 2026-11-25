// Static GGML metadata and CPU control crossing the pinned dynamic backend ABI.
#include "ggml-cpp.h"
#include "ggml-cpu.h"
#include "vendor/nlohmann/json.hpp"
#include <array>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <vector>

using json = nlohmann::json;
static void require(bool ok, const char * message) { if (!ok) throw std::runtime_error(message); }
static constexpr int width = 64, rows = 256, batch = 4, heads = 2;
static constexpr double tolerance = 0.002;

struct graph_owner {
    ggml_context_ptr metadata;
    ggml_backend_buffer_ptr buffer;
    ggml_tensor * input, * projection, * k, * v, * indices, * mask, * attention, * logits;
    ggml_cgraph * graph;
    std::vector<float> inputs, weights;
    std::vector<int64_t> positions{0, 1, 2, 3};
    std::vector<ggml_fp16_t> masks;
    int operators = 0;

    explicit graph_owner(ggml_backend_t backend) {
        metadata.reset(ggml_init({4*1024*1024, nullptr, true}));
        require(bool(metadata), "Bridge graph metadata allocation failed");
        auto * ctx = metadata.get();
        input = ggml_new_tensor_2d(ctx, GGML_TYPE_F32, width*heads, batch);
        projection = ggml_new_tensor_2d(ctx, GGML_TYPE_F32, width*heads, 16);
        k = ggml_new_tensor_2d(ctx, GGML_TYPE_Q8_0, width, rows);
        v = ggml_new_tensor_2d(ctx, GGML_TYPE_Q8_0, width, rows);
        indices = ggml_new_tensor_1d(ctx, GGML_TYPE_I64, batch);
        mask = ggml_new_tensor_2d(ctx, GGML_TYPE_F16, rows, batch);
        auto * query = ggml_permute(ctx, ggml_reshape_3d(ctx, input, width, heads, batch), 0, 2, 1, 3);
        auto * keys = ggml_cont(ctx, ggml_view_2d(ctx, input, width, batch, input->nb[1], 0));
        auto * values = ggml_scale(ctx, keys, 0.5f);
        auto * kw = ggml_set_rows(ctx, k, keys, indices);
        auto * vw = ggml_set_rows(ctx, v, values, indices);
        attention = ggml_flash_attn_ext(ctx, query,
            ggml_reshape_3d(ctx, kw, width, rows, 1), ggml_reshape_3d(ctx, vw, width, rows, 1), mask, 0.125f, 0, 0);
        ggml_flash_attn_ext_set_prec(attention, GGML_PREC_F32);
        logits = ggml_mul_mat(ctx, projection, ggml_reshape_2d(ctx, attention, width*heads, batch));
        graph = ggml_new_graph_custom(ctx, 64, false);
        ggml_build_forward_expand(graph, logits);
        for (int i = 0; i < ggml_graph_n_nodes(graph); ++i) {
            auto * node = ggml_graph_node(graph, i);
            require(ggml_backend_supports_op(backend, node), "Bridge graph operator unsupported by explicit backend");
            if (node->op != GGML_OP_NONE && node->op != GGML_OP_VIEW && node->op != GGML_OP_RESHAPE && node->op != GGML_OP_PERMUTE) ++operators;
        }
        buffer.reset(ggml_backend_alloc_ctx_tensors(ctx, backend));
        require(bool(buffer) && ggml_backend_buffer_get_size(buffer.get()) <= 64*1024*1024, "Bridge buffer allocation refused");
        ggml_backend_buffer_clear(buffer.get(), 0);
        inputs.resize(width*heads*batch); weights.resize(width*heads*16); masks.resize(rows*batch);
        const std::array<int, batch> token_ids{0, 1, 5, 6};
        for (int r = 0; r < batch; ++r) for (int j = 0; j < width*heads; ++j) {
            const float token = float((token_ids[r]*7+j*3)%31-15)/64;
            const float hidden = float((r*5+j*7)%23-11)/128;
            inputs[r*width*heads+j] = token + 0.5f*hidden;
        }
        for (int id = 0; id < 16; ++id) for (int j = 0; j < width*heads; ++j) weights[id*width*heads+j] = float((id*11+j*5)%37-18)/128;
        for (int b = 0; b < batch; ++b) for (int r = 0; r < rows; ++r) masks[b*rows+r] = ggml_fp32_to_fp16(r <= b ? 0 : -std::numeric_limits<float>::infinity());
        ggml_backend_tensor_set(input, inputs.data(), 0, inputs.size()*sizeof(float));
        ggml_backend_tensor_set(projection, weights.data(), 0, weights.size()*sizeof(float));
        ggml_backend_tensor_set(indices, positions.data(), 0, positions.size()*sizeof(int64_t));
        ggml_backend_tensor_set(mask, masks.data(), 0, masks.size()*sizeof(ggml_fp16_t));
    }
    void verify_inputs() const {
        auto same = [](ggml_tensor * t, const void * expected, size_t bytes) {
            std::vector<uint8_t> actual(bytes); ggml_backend_tensor_get(t, actual.data(), 0, bytes);
            require(std::memcmp(actual.data(), expected, bytes) == 0, "Bridge read-only input changed");
        };
        same(input, inputs.data(), inputs.size()*sizeof(float)); same(projection, weights.data(), weights.size()*sizeof(float));
        same(indices, positions.data(), positions.size()*sizeof(int64_t)); same(mask, masks.data(), masks.size()*sizeof(ggml_fp16_t));
    }
    std::vector<float> read_f32(ggml_tensor * t) const {
        std::vector<float> data(ggml_nelements(t)); ggml_backend_tensor_get(t, data.data(), 0, data.size()*sizeof(float)); return data;
    }
    std::vector<uint8_t> read_bytes(ggml_tensor * t) const {
        std::vector<uint8_t> data(ggml_nbytes(t)); ggml_backend_tensor_get(t, data.data(), 0, data.size()); return data;
    }
};

int main(int argc, char ** argv) {
    const char * flag = std::getenv("STRATA_VULKAN_BRIDGE_FIXTURE");
    if (argc != 3 || !flag || std::strcmp(flag, "1")) return 2;
    ggml_backend_reg_t registry = nullptr;
    ggml_backend_ptr gpu, cpu;
    int exit = 1;
    try {
        registry = ggml_backend_load(argv[1]);
        require(registry && std::strcmp(ggml_backend_reg_name(registry), "Vulkan") == 0, "Explicit pinned Vulkan module load refused");
        ggml_backend_dev_t device = nullptr;
        for (size_t i = 0; i < ggml_backend_reg_dev_count(registry); ++i) {
            auto candidate = ggml_backend_reg_dev_get(registry, i);
            if (ggml_backend_dev_type(candidate) == GGML_BACKEND_DEVICE_TYPE_GPU && std::strcmp(ggml_backend_dev_description(candidate), argv[2]) == 0) {
                require(!device, "Ambiguous physical device description"); device = candidate;
            }
        }
        require(device, "Physical Vulkan device does not match guarded telemetry");
        gpu.reset(ggml_backend_dev_init(device, nullptr)); cpu.reset(ggml_backend_cpu_init());
        require(bool(gpu) && bool(cpu), "Bridge backend initialization failed");
        std::cout << json({{"phase", "initialized"}, {"registry", ggml_backend_reg_name(registry)}, {"device", ggml_backend_dev_description(device)}, {"backend", ggml_backend_name(gpu.get())}}).dump() << std::endl;
        std::string command; std::getline(std::cin, command); require(command == "compute", "Explicit bridge compute command required");
        {
            graph_owner actual(gpu.get()), control(cpu.get());
            auto buft = ggml_backend_buffer_get_type(actual.buffer.get());
            require(ggml_backend_buft_get_device(buft) == device, "Graph buffer is not owned by selected GPU");
            actual.verify_inputs(); control.verify_inputs();
            auto gpu_status = ggml_backend_graph_compute(gpu.get(), actual.graph);
            ggml_backend_synchronize(gpu.get());
            auto cpu_status = ggml_backend_graph_compute(cpu.get(), control.graph);
            ggml_backend_synchronize(cpu.get());
            require(gpu_status == GGML_STATUS_SUCCESS && cpu_status == GGML_STATUS_SUCCESS, "Bridge graph native compute failed");
            actual.verify_inputs(); control.verify_inputs();
            double maximum = 0; size_t checked = 0;
            for (auto pair : {std::make_pair(actual.attention, control.attention), std::make_pair(actual.logits, control.logits)}) {
                auto a = actual.read_f32(pair.first), b = control.read_f32(pair.second);
                require(a.size() == b.size(), "Bridge CPU/GPU output extent differs");
                for (size_t i = 0; i < a.size(); ++i) { maximum = std::max(maximum, double(std::fabs(a[i]-b[i]))); require(std::isfinite(a[i]) && std::isfinite(b[i]) && std::fabs(a[i]-b[i]) <= tolerance, "Bridge numeric reference failed"); ++checked; }
            }
            auto kb = actual.read_bytes(actual.k), vb = actual.read_bytes(actual.v);
            require(kb == control.read_bytes(control.k) && vb == control.read_bytes(control.v), "Bridge exact Q8 packed bytes differ from native CPU");
            std::cout << json({{"phase", "computed"}, {"fixture", "static-dynamic-vulkan-bridge-v1"}, {"state", "passed_operator_bridge_not_MTP_recovery"},
                {"absolute_tolerance", tolerance}, {"max_absolute_error_vs_CPU", maximum}, {"reference_checks", checked}, {"exact_packed_bytes", kb.size()+vb.size()},
                {"explicit_GPU_operator_count", actual.operators}, {"GPU_buffer_type", ggml_backend_buft_name(buft)}, {"GPU_buffer_device_matches", true},
                {"GPU_buffer_bytes", ggml_backend_buffer_get_size(actual.buffer.get())}, {"GPU_native_status", int(gpu_status)}, {"CPU_native_status", int(cpu_status)},
                {"read_only_inputs_unchanged", true}, {"inputs", actual.inputs}, {"attention", actual.read_f32(actual.attention)}, {"logits", actual.read_f32(actual.logits)},
                {"packed_k", kb}, {"packed_v", vb}, {"MTP_process_executed", false}, {"GPU_recovery_qualified", false}, {"runtime_retry_installed", false}, {"real_model_loaded", false}}).dump() << std::endl;
            std::getline(std::cin, command); require(command == "release", "Explicit bridge release command required");
        }
        ggml_backend_synchronize(gpu.get()); gpu.reset(); cpu.reset(); ggml_backend_unload(registry); registry = nullptr;
        std::cout << json({{"phase", "released"}, {"graph_buffers_and_backends_retired", true}, {"dynamic_registry_unloaded", true}}).dump() << std::endl;
        std::string quit; std::getline(std::cin, quit); require(quit == "quit", "Bridge quit command required"); exit = 0;
    } catch (const std::exception & error) { std::cerr << "VULKAN_BRIDGE_REFUSED " << error.what() << std::endl; }
    if (gpu) ggml_backend_synchronize(gpu.get()); gpu.reset(); cpu.reset();
    if (registry) ggml_backend_unload(registry);
    return exit;
}
