#pragma once

// Per-tensor Q6_K tile layout for MMVQ weight reads.
//
// A converted tensor keeps one resident copy. Each 64-block tile is 13440
// bytes: ql (8192), qh (4096), scales (1024), half factors (128).
// Conversion runs only when q6_tiled_convert is called, and a reader must
// select the tiled dot for the same tensor.

#include "common.cuh"

#include <atomic>
#include <cstring>
#include <mutex>
#include <unordered_set>

// Inline variables keep one registry per program, not one per TU.
inline std::mutex q6_tiled_mutex;
inline std::unordered_set<const void *> q6_tiled_registry;

static bool q6_tiled_contains(const void * data) {
    std::lock_guard<std::mutex> lock(q6_tiled_mutex);
    return q6_tiled_registry.count(data) != 0;
}

static void q6_tiled_unregister(const void * data) {
    std::lock_guard<std::mutex> lock(q6_tiled_mutex);
    q6_tiled_registry.erase(data);
}

// Only dense MUL_MAT consumers may be converted: the embedding table is read
// by GET_ROWS, ffn_gate/ffn_up by the fused GLU kernels, and *_exps tensors
// by the MoE id kernel. None of those readers is tiled-aware.
static bool q6_tiled_name_eligible(const char * name) {
    return std::strstr(name, "token_embd") == nullptr &&
           std::strstr(name, "ffn_gate.") == nullptr &&
           std::strstr(name, "ffn_up.") == nullptr &&
           std::strstr(name, "_exps") == nullptr;
}

// One CTA owns one complete tile. No cross-CTA reads.
static __global__ void q6_k_transpose_tiles(unsigned short * data) {
    static_assert(sizeof(block_q6_K) == 210, "Q6_K tile layout assumes 210-byte blocks");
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

static __global__ void q6_k_verify_tile(const unsigned short * orig, const unsigned short * tiled, int * bad) {
    for (int i = threadIdx.x; i < 64*105; i += blockDim.x) {
        const int b = i/105, j = i%105;
        const int dst = j < 64 ? b*64 + j :
                        j < 96 ? 4096 + b*32 + j - 64 :
                        j < 104 ? 6144 + b*8 + j - 96 : 6656 + b;
        if (tiled[dst] != orig[i]) {
            bad[0] = 1;
        }
    }
}

inline std::atomic<bool> q6_tiled_checked{false};

// Verify the transpose kernel against the documented tile layout on scratch
// copies of the first tile. Runs once, before the first real conversion.
static void q6_tiled_self_check(const void * data, cudaStream_t stream) {
    if (q6_tiled_checked.exchange(true)) {
        return;
    }
    constexpr size_t bytes = 64*105*sizeof(unsigned short);
    unsigned short * orig = nullptr;
    unsigned short * test = nullptr;
    int * bad = nullptr;
    CUDA_CHECK(cudaMalloc(&orig, bytes));
    CUDA_CHECK(cudaMalloc(&test, bytes));
    CUDA_CHECK(cudaMalloc(&bad, sizeof(int)));
    CUDA_CHECK(cudaMemsetAsync(bad, 0, sizeof(int), stream));
    CUDA_CHECK(cudaMemcpyAsync(orig, data, bytes, cudaMemcpyDeviceToDevice, stream));
    CUDA_CHECK(cudaMemcpyAsync(test, data, bytes, cudaMemcpyDeviceToDevice, stream));
    q6_k_transpose_tiles<<<1, 256, 0, stream>>>(test);
    q6_k_verify_tile<<<1, 256, 0, stream>>>(orig, test, bad);
    CUDA_CHECK(cudaGetLastError());
    int flag = 0;
    CUDA_CHECK(cudaMemcpyAsync(&flag, bad, sizeof(int), cudaMemcpyDeviceToHost, stream));
    CUDA_CHECK(cudaStreamSynchronize(stream));
    CUDA_CHECK(cudaFree(orig));
    CUDA_CHECK(cudaFree(test));
    CUDA_CHECK(cudaFree(bad));
    if (flag != 0) {
        GGML_ABORT("Q6_K tile self-check failed");
    }
}

// Convert a weight tensor once the loader delivered it whole. The caller
// must order the stream before any reader runs, and must route every
// reader of this tensor through the tiled dot.
static bool q6_tiled_convert(const ggml_tensor * tensor, size_t offset, size_t size, cudaStream_t stream) {
    if (tensor->type != GGML_TYPE_Q6_K || tensor->view_src != nullptr ||
        offset != 0 || size != ggml_nbytes(tensor) ||
        !q6_tiled_name_eligible(tensor->name)) {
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
    // A whole-tensor upload always carries original-layout bytes, so an
    // already-registered tensor is transposed again (idempotent re-upload).
    q6_tiled_self_check(tensor->data, stream);
    q6_k_transpose_tiles<<<blocks/64, 256, 0, stream>>>((unsigned short *) tensor->data);
    CUDA_CHECK(cudaGetLastError());
    CUDA_CHECK(cudaStreamSynchronize(stream));
    std::lock_guard<std::mutex> lock(q6_tiled_mutex);
    q6_tiled_registry.insert(tensor->data);
    return true;
}

// Convert after a _2d upload only when it delivered the whole tensor as one
// contiguous span. Partial or strided deliveries stay original-layout.
static void q6_tiled_convert_2d(const ggml_tensor * tensor, size_t offset, size_t size,
                                size_t n_copies, size_t stride_tensor, cudaStream_t stream) {
    if (offset == 0 && stride_tensor == size && size * n_copies == ggml_nbytes(tensor)) {
        q6_tiled_convert(tensor, 0, size * n_copies, stream);
    }
}
