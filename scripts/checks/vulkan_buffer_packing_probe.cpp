// Real allocator packing and complete tensor bytes; no learned model or server.
#include "ggml.h"
#include "ggml-backend.h"
#include "ggml-alloc.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <vector>

static void require(bool value) {
    if (!value) {
        throw std::runtime_error("Vulkan buffer packing fixture failed");
    }
}

int main(int argc, char ** argv) {
    if (argc != 3) {
        return 2;
    }
    char * end = nullptr;
    const auto requested = std::strtoull(argv[2], &end, 10);
    if (!end || *end || requested < 65536 || requested > 4294967296ULL) {
        return 2;
    }
    ggml_backend_t backend = nullptr;
    ggml_context * ctx = nullptr;
    ggml_backend_buffer_t buffer = nullptr;
    int status = 1;
    try {
        ggml_backend_load_all_from_path(argv[1]);
        auto * device = ggml_backend_dev_by_name("Vulkan0");
        require(device != nullptr);
        backend = ggml_backend_dev_init(device, nullptr);
        require(backend != nullptr);
        auto * buft = ggml_backend_get_default_buffer_type(backend);
        const size_t cap = ggml_backend_buft_get_max_size(buft);
        require(cap == requested);
        ctx = ggml_init({1024 * 1024, nullptr, true});
        require(ctx != nullptr);
        constexpr size_t tensors_count = 64;
        constexpr size_t count = 4096;
        std::vector<ggml_tensor *> tensors;
        for (size_t i = 0; i < tensors_count; ++i) {
            tensors.push_back(ggml_new_tensor_1d(ctx, GGML_TYPE_F32, count));
        }
        const size_t alignment = ggml_backend_buft_get_alignment(buft);
        require(alignment > 0 && alignment <= 65536);
        const size_t extent = ggml_backend_buft_get_alloc_size(buft, tensors[0]);
        require(extent > 0 && extent <= 65536);
        const size_t padded = (extent + alignment - 1) / alignment * alignment;
        const size_t per_buffer = cap / padded;
        require(per_buffer > 0);
        const size_t expected_owners = (tensors_count + per_buffer - 1) / per_buffer;
        buffer = ggml_backend_alloc_ctx_tensors(ctx, backend);
        require(buffer != nullptr);
        std::vector<ggml_backend_buffer_t> owners;
        for (auto * tensor : tensors) {
            require(tensor->buffer != nullptr && ggml_backend_buffer_get_type(tensor->buffer) == buft);
            if (std::find(owners.begin(), owners.end(), tensor->buffer) == owners.end()) {
                owners.push_back(tensor->buffer);
            }
        }
        require(owners.size() == expected_owners);
        require(ggml_backend_buffer_get_size(buffer) == padded * tensors_count);
        std::vector<float> expected(count), actual(count);
        for (int pass = 0; pass < 8; ++pass) {
            for (size_t i = 0; i < tensors.size(); ++i) {
                for (size_t j = 0; j < count; ++j) {
                    expected[j] = float(int((i * 97 + j + pass * 13) % 1021) - 510) / 16.0f;
                }
                ggml_backend_tensor_set(tensors[i], expected.data(), 0, count * sizeof(float));
                ggml_backend_tensor_get(tensors[i], actual.data(), 0, count * sizeof(float));
                require(std::memcmp(expected.data(), actual.data(), count * sizeof(float)) == 0);
            }
        }
        ggml_backend_buffer_clear(buffer, 0);
        std::fill(expected.begin(), expected.end(), 0.0f);
        for (auto * tensor : tensors) {
            ggml_backend_tensor_get(tensor, actual.data(), 0, count * sizeof(float));
            require(std::memcmp(expected.data(), actual.data(), count * sizeof(float)) == 0);
        }
        std::printf("{\"passed\":true,\"effective_max_buffer_bytes\":%llu,\"tensors\":%llu,\"backing_owners\":%llu,\"total_buffer_bytes\":%llu,\"complete_byte_checks\":9,\"model_loaded\":false,\"speed_claim\":false}\n",
                (unsigned long long) cap, (unsigned long long) tensors_count,
                (unsigned long long) owners.size(), (unsigned long long) ggml_backend_buffer_get_size(buffer));
        status = 0;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "%s\n", error.what());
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
    return status;
}
