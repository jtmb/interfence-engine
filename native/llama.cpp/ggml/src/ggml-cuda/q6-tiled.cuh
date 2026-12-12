#pragma once

// Per-tensor Q6_K tile layout for MMVQ weight reads.
//
// A converted tensor keeps one resident copy. Each 64-block tile is 13440
// bytes: ql (8192), qh (4096), scales (1024), half factors (128).

#include "common.cuh"

#include <mutex>
#include <unordered_set>

static std::mutex & q6_tiled_mutex() {
    static std::mutex value;
    return value;
}

static std::unordered_set<const void *> & q6_tiled_registry() {
    static std::unordered_set<const void *> value;
    return value;
}

static bool q6_tiled_contains(const void * data) {
    std::lock_guard<std::mutex> lock(q6_tiled_mutex());
    return q6_tiled_registry().count(data) != 0;
}

// One CTA owns one complete tile. No cross-CTA reads.
static __global__ void q6_k_transpose_tiles(unsigned short * data) {
    constexpr int words = 64*105;
    __shared__ unsigned short tile[words];
    data += blockIdx.x*words;
    for (int i = threadIdx.x; i < words; i += blockDim.x) {
        tile[i] = data[i];
    }
    __syncthreads();
    for (int i = threadIdx.x; i < words; i += blockDim.x) {
        const int b = i/105, j = i%105;
        const int dst = j < 64 ? b*64 + j :
                        j < 96 ? 4096 + b*32 + j - 64 :
                        j < 104 ? 6144 + b*8 + j - 96 : 6656 + b;
        data[dst] = tile[i];
    }
}

// Convert a weight tensor once the loader delivered it whole.
static bool q6_tiled_convert(const ggml_tensor * tensor, size_t offset, size_t size, cudaStream_t stream) {
    if (tensor->type != GGML_TYPE_Q6_K || offset != 0 || size != ggml_nbytes(tensor)) {
        return false;
    }
    if (tensor->buffer == nullptr ||
        ggml_backend_buffer_get_usage(tensor->buffer) != GGML_BACKEND_BUFFER_USAGE_WEIGHTS) {
        return false;
    }
    const size_t blocks = size / sizeof(block_q6_K);
    if (blocks == 0 || blocks % 64 != 0) {
        return false;
    }
    q6_k_transpose_tiles<<<blocks/64, 256, 0, stream>>>((unsigned short *) tensor->data);
    CUDA_CHECK(cudaGetLastError());
    std::lock_guard<std::mutex> lock(q6_tiled_mutex());
    q6_tiled_registry().insert(tensor->data);
    return true;
}
