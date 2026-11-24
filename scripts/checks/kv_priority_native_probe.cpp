// Complete tensor-byte checks across owned Vulkan priority changes; no model.
#include "ggml.h"
#include "ggml-backend.h"
#include "ggml-alloc.h"
#include "ggml-backend-impl.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

static void require(bool value) {
    if (!value) {
        throw std::runtime_error("KV priority fixture contract failed");
    }
}

int main(int argc, char ** argv) {
    if (argc != 3) {
        return 2;
    }
    const bool enabled = std::strcmp(argv[2], "enabled") == 0;
    const bool observe = std::strcmp(argv[2], "observed") == 0;
    if (!enabled && !observe && std::strcmp(argv[2], "disabled") != 0) {
        return 2;
    }
    ggml_backend_t backend = nullptr;
    ggml_context * ctx = nullptr;
    ggml_backend_buffer_t buffer = nullptr;
    ggml_backend_buffer_t roots[2] = {};
    int status = 1;
    try {
        ggml_backend_load_all_from_path(argv[1]);
        auto * dev = ggml_backend_dev_by_name("Vulkan0");
        require(dev != nullptr);
        backend = ggml_backend_dev_init(dev, nullptr);
        require(backend != nullptr);
        auto * reg = ggml_backend_dev_backend_reg(dev);
        using priority_fn = bool (*)(ggml_backend_buffer_t, float);
        auto priority = reinterpret_cast<priority_fn>(ggml_backend_reg_get_proc_address(
                reg, "ggml_backend_buffer_set_memory_priority_v1"));
        require(priority != nullptr);
        ctx = ggml_init({1024 * 1024, nullptr, true});
        require(ctx != nullptr);
        constexpr size_t count = 262144;
        auto * tensor = ggml_new_tensor_1d(ctx, GGML_TYPE_F32, count);
        auto * tensor_second = ggml_new_tensor_1d(ctx, GGML_TYPE_F32, count);
        auto * buft = ggml_backend_get_default_buffer_type(backend);
        ggml_tensor * tensors[2] = {tensor, tensor_second};
        for (size_t i = 0; i < 2; ++i) {
            roots[i] = ggml_backend_buft_alloc_buffer(buft, count * sizeof(float) + 4096);
            require(roots[i] != nullptr);
            auto alloc = ggml_tallocr_new(roots[i]);
            ggml_tallocr_alloc(&alloc, tensors[i]);
        }
        buffer = ggml_backend_multi_buffer_alloc_buffer(roots, 2);
        require(buffer != nullptr && ggml_backend_buffer_is_multi_buffer(buffer));
        std::vector<float> expected(count), actual(count);
        for (size_t i = 0; i < count; ++i) {
            expected[i] = (int(i % 1021) - 510) / 16.0f;
        }
        ggml_backend_tensor_set(tensor, expected.data(), 0, count * sizeof(float));
        ggml_backend_tensor_set(tensor_second, expected.data(), 0, count * sizeof(float));
        require(!priority(buffer, 0.0f));
        struct borrowed_context { ggml_context * value; ggml_context * get() const { return value; } };
        struct { std::vector<std::pair<borrowed_context, ggml_backend_buffer_t>> bufs; } ctxs_bufs;
        ctxs_bufs.bufs.push_back({{ctx}, buffer});
        const bool no_alloc = false;
        auto * buf = buffer;
        auto apply_hook = [&]() {
#include "kv-priority-policy.inc"
#define LLAMA_LOG_INFO(...) std::fprintf(stderr, __VA_ARGS__)
#include "kv-priority-hook.inc"
#undef LLAMA_LOG_INFO
        };
        apply_hook();
        int owner_refusals = 0;
        if (enabled || observe) {
            auto saved = tensor_second->buffer;
            tensor_second->buffer = nullptr;
            try { apply_hook(); } catch (const std::runtime_error &) { ++owner_refusals; }
            tensor_second->buffer = saved;
            require(owner_refusals == 1);
        }
        const char * observer = std::getenv("LLAMA_KV_OBSERVE_OWNERS");
        const std::string saved_observer = observer ? observer : "";
        _putenv_s("LLAMA_KV_OBSERVE_OWNERS", "0");
        bool invalid_observer_refused = false;
        try { apply_hook(); } catch (const std::runtime_error &) { invalid_observer_refused = true; }
        _putenv_s("LLAMA_KV_OBSERVE_OWNERS", saved_observer.c_str());
        require(invalid_observer_refused);
        require(!priority(nullptr, 0.0f));
        for (float invalid : {-1.0f, 2.0f, std::numeric_limits<float>::infinity(),
                std::numeric_limits<float>::quiet_NaN()}) {
            require(!priority(roots[0], invalid));
        }
        for (int i = 0; i < 8; ++i) {
            for (size_t owner = 0; owner < 2; ++owner) {
                require(priority(roots[owner], i % 2 ? 1.0f : 0.0f) == enabled);
                ggml_backend_tensor_get(tensors[owner], actual.data(), 0, count * sizeof(float));
                require(std::memcmp(expected.data(), actual.data(), count * sizeof(float)) == 0);
            }
        }
        std::printf("{\"passed\":true,\"priority_calls_accepted\":%d,\"verified_bytes\":%llu,\"checks\":8,\"owner_refusals\":%d,\"invalid_observer_refused\":true,\"model_loaded\":false,\"residency_or_speed_claim\":false}\n",
                enabled ? 16 : 0, (unsigned long long) (2 * count * sizeof(float)), owner_refusals);
        status = 0;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "KV priority fixture failed: %s\n", error.what());
    }
    if (backend) {
        ggml_backend_synchronize(backend);
    }
    if (buffer) {
        ggml_backend_buffer_free(buffer);
    } else {
        for (auto root : roots) {
            if (root) {
                ggml_backend_buffer_free(root);
            }
        }
    }
    if (ctx) {
        ggml_free(ctx);
    }
    if (backend) {
        ggml_backend_free(backend);
    }
    return status;
}
