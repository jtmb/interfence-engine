// Allocation and complete byte preservation only; no model or inference server.
#include "ggml.h"
#include "ggml-backend.h"
#include "ggml-alloc.h"
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>

int main(int argc, char ** argv) {
    if (argc != 3) {
        return 2;
    }
    const bool refuse = std::strcmp(argv[2], "refuse") == 0;
    if (!refuse && std::strcmp(argv[2], "preserve") != 0) {
        return 2;
    }
    ggml_backend_t backend = nullptr;
    ggml_context * ctx = nullptr;
    ggml_backend_buffer_t buffer = nullptr;
    int result = 1;
    try {
        ggml_backend_load_all_from_path(argv[1]);
        auto device = ggml_backend_dev_by_name("Vulkan0");
        if (!device || std::strcmp(ggml_backend_dev_description(device), "AMD Radeon RX 7900 XT") != 0) {
            throw std::runtime_error("Expected physical Vulkan adapter is unavailable");
        }
        backend = ggml_backend_dev_init(device, nullptr);
        if (!backend) {
            throw std::runtime_error("Vulkan backend initialization failed");
        }
        ctx = ggml_init({1024 * 1024, nullptr, true});
        if (!ctx) {
            throw std::runtime_error("Metadata allocation failed");
        }
        constexpr size_t count = 65536;
        auto tensor = ggml_new_tensor_1d(ctx, GGML_TYPE_F32, count);
        buffer = ggml_backend_alloc_ctx_tensors(ctx, backend);
        if (refuse) {
            if (buffer) {
                throw std::runtime_error("Expected pre-allocation refusal did not occur");
            }
            std::puts("{\"passed\":true,\"expected_allocation_refusal\":true,\"model_loaded\":false}");
        } else {
            if (!buffer) {
                throw std::runtime_error("Admitted native allocation failed");
            }
            std::vector<float> input(count), output(count);
            for (size_t i = 0; i < count; ++i) {
                input[i] = (int(i % 1021) - 510) / 16.0f;
            }
            ggml_backend_tensor_set(tensor, input.data(), 0, input.size() * sizeof(float));
            ggml_backend_tensor_get(tensor, output.data(), 0, output.size() * sizeof(float));
            if (std::memcmp(input.data(), output.data(), input.size() * sizeof(float)) != 0) {
                throw std::runtime_error("Complete uploaded tensor bytes changed");
            }
            std::printf("{\"passed\":true,\"preserved_bytes\":%llu,\"model_loaded\":false}\n",
                    (unsigned long long) (count * sizeof(float)));
        }
        result = 0;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "Native allocation fixture failed: %s\n", error.what());
    }
    if (backend) {
        ggml_backend_synchronize(backend);
    }
    if (buffer) {
        ggml_backend_buffer_free(buffer);
    }
    if (ctx) {
        ggml_free(ctx);
    }
    if (backend) {
        ggml_backend_free(backend);
    }
    return result;
}
