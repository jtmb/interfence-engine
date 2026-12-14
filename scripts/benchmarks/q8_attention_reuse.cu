// Synthetic attention only. Compile against the vendored ggml CUDA headers.
#include "fattn-vec.cuh"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <initializer_list>

// Standalone fixture: keep ggml's host assertion failures fatal.
void ggml_abort(const char * file, int line, const char * message, ...) {
    std::fprintf(stderr, "%s:%d: %s\n", file, line, message);
    std::abort();
}

namespace {
constexpr int D = 256, H = 16, G = 4, W = 8, N = 131072;
constexpr int row = D/32 * sizeof(block_q8_0);
constexpr int count = W*H*D;
static_assert(row == 272);

void check(cudaError_t rc) {
    if (rc != cudaSuccess) {
        std::fprintf(stderr, "%s\n", cudaGetErrorString(rc));
        std::exit(1);
    }
}

// Match the non-stream-K launcher's wave search for a single query.
// Recomputing occupancy for the wider kernel would reorder the reduction.
int serial_splits(int sms) {
    int active = 0;
    check(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&active,
        flash_attn_ext_vec<D, 1, GGML_TYPE_Q8_0, GGML_TYPE_Q8_0, false>, 128, 0));
    if (active < 1) std::exit(2);
    const int capacity = sms*active;
    int splits = active, best = 0, waves = 0;
    for (int s = active; s <= N/D; ++s) {
        const int nw = (H*s + capacity-1)/capacity;
        if (best >= 95 && nw > waves) break;
        const int efficiency = 100*H*s/(nw*capacity);
        if (efficiency > best) {
            best = efficiency;
            waves = nw;
            splits = s;
        }
    }
    return splits;
}

template<typename T>
T * alloc(size_t n, const void * host = nullptr) {
    T * ptr = nullptr;
    check(cudaMalloc(&ptr, n*sizeof(T)));
    if (host) check(cudaMemcpy(ptr, host, n*sizeof(T), cudaMemcpyHostToDevice));
    return ptr;
}

struct Buffers {
    const char * q;
    const char * k;
    const char * v;
    const char * mask;
    float * parts;
    float2 * meta;
    float * output;
    int splits;
    float * logits;
};

// Each warp scores 32 keys against all eight queries. Keep the serial
// Q8_1 quantizer, two DP4A terms per lane and warp reduction unchanged.
__global__ void score_keys(const float * q, const char * keys, const half * mask, float * logits) {
    const int lane = threadIdx.x, warp = threadIdx.y, head = blockIdx.y;
    const int first = (blockIdx.x*W + warp)*32;
    __shared__ int packed[W][64];
    __shared__ float2 scales[W][8];
    for (int i = 0; i < 2; ++i) {
        quantize_q8_1_to_shared<float2, 32>(q + (head*W+warp)*D + i*128,
            1.f/16, packed[warp]+i*32, scales[warp]+i*4);
    }
    __syncthreads();
    int query[W][2];
    float2 ds[W][2];
    __shared__ float result[W][W][33];
#pragma unroll
    for (int j = 0; j < W; ++j) {
#pragma unroll
        for (int i = 0; i < 2; ++i) {
            query[j][i] = packed[j][lane+i*32];
            ds[j][i] = scales[j][lane/8+i*4];
        }
    }
#pragma unroll 2
    for (int i = 0; i < 32; ++i) {
        const char * key = keys + ((head/(H/G))*N + first+i)*row;
        const auto * blocks = reinterpret_cast<const block_q8_0 *>(key);
        int vals[2];
        float d[2];
#pragma unroll
        for (int t = 0; t < 2; ++t) {
            const auto & b = blocks[lane/8+t*4];
            ggml_cuda_memcpy_1<4, 2>(&vals[t], b.qs+4*(lane%8));
            d[t] = b.d;
        }
        float sums[W];
#pragma unroll
        for (int j = 0; j < W; ++j) {
            float sum = 0;
#pragma unroll
            for (int t = 0; t < 2; ++t) {
                sum += vec_dot_q8_0_q8_1_impl<float, 1>(&vals[t], &query[j][t], d[t], ds[j][t].x);
            }
            sums[j] = sum;
        }
        // Same butterfly offsets as warp_reduce_sum, but assign the
        // two halves of each query group to opposite lanes. After three
        // stages each group of four lanes owns one query.
#pragma unroll
        for (int half = 4; half > 0; half >>= 1) {
            const bool upper = (lane & (half*4)) != 0;
#pragma unroll
            for (int j = 0; j < half; ++j) {
                float keep = upper ? sums[j+half] : sums[j];
                float send = upper ? sums[j] : sums[j+half];
                sums[j] = keep + __shfl_xor_sync(0xffffffff, send, half*4);
            }
        }
        float total = sums[0] + __shfl_xor_sync(0xffffffff, sums[0], 2);
        total += __shfl_xor_sync(0xffffffff, total, 1);
        if (lane%4 == 0) result[warp][lane/4][i] = total;
    }
    __syncwarp();
#pragma unroll
    for (int j = 0; j < W; ++j) {
        logits[(head*W+j)*N + first+lane] = result[warp][j][lane] + __half2float(mask[j*N+first+lane]);
    }
}

// Divide the 256 independent output dimensions into four slices. Splitting
// the KV axis instead would change the floating-point accumulation order.
__global__ void accumulate_values(const float * logits, const char * values, float * parts, float2 * meta) {
    const int lane = threadIdx.x, warp = threadIdx.y, head = blockIdx.z;
    const int col = blockIdx.x*64 + lane*2;
    __shared__ float weights[4][W][32];
    __shared__ float2 partial[4][32];
    __shared__ float2 stats[4];
    float peak[W], den[W] = {};
    float2 acc[W] = {};
#pragma unroll
    for (int j = 0; j < W; ++j) peak[j] = -FLT_MAX/2;
    for (int first = blockIdx.y*128+warp*32; first < N; first += gridDim.y*128) {
        float2 first_value;
        dequantize_V_q8_0<float, 2>(values+((head/(H/G))*N+first)*row, &first_value, col);
#pragma unroll
        for (int j = 0; j < W; ++j) {
            const float s = logits[(head*W+j)*N+first+lane];
            float next = fmaxf(peak[j], warp_reduce_max(s+FATTN_KQ_MAX_OFFSET));
            float rescale = expf(peak[j]-next);
            peak[j] = next;
            float w = expf(s-next);
            den[j] = den[j]*rescale+w;
            weights[warp][j][lane] = w;
            // Serial PTX rounds the first weighted value before fusing
            // the rescale with its addition. Reversing the FMA drifts.
            float w0 = __shfl_sync(0xffffffff, w, 0);
            acc[j].x = __fmaf_rn(acc[j].x, rescale, __fmul_rn(first_value.x, w0));
            acc[j].y = __fmaf_rn(acc[j].y, rescale, __fmul_rn(first_value.y, w0));
        }
        __syncwarp();
#pragma unroll
        for (int i = 1; i < 32; ++i) {
            float2 value;
            dequantize_V_q8_0<float, 2>(values+((head/(H/G))*N+first+i)*row, &value, col);
#pragma unroll
            for (int j = 0; j < W; ++j) {
                float w = weights[warp][j][i];
                acc[j].x += value.x*w;
                acc[j].y += value.y*w;
            }
        }
        __syncwarp();
    }
#pragma unroll
    for (int j = 0; j < W; ++j) {
        if (lane == 0) stats[warp].x = peak[j];
        __syncthreads();
        float m = warp_reduce_max(lane < 4 ? stats[lane].x : -FLT_MAX/2);
        float factor = expf(peak[j]-m);
        partial[warp][lane] = make_float2(acc[j].x*factor, acc[j].y*factor);
        float normalizer = warp_reduce_sum(den[j]*factor);
        if (lane == 0) stats[warp].y = normalizer;
        __syncthreads();
        if (warp == 0) {
            int idx = (j*H+head)*gridDim.y+blockIdx.y;
            float2 sum = {};
#pragma unroll
            for (int i = 0; i < 4; ++i) {
                sum.x += partial[i][lane].x;
                sum.y += partial[i][lane].y;
            }
            parts[idx*D+col] = sum.x;
            parts[idx*D+col+1] = sum.y;
            float z = warp_reduce_sum(lane < 4 ? stats[lane].y : 0.f);
            if (blockIdx.x == 0 && lane == 0) meta[idx] = make_float2(m,z);
        }
        __syncthreads();
    }
}

void staged(const Buffers & b) {
    score_keys<<<dim3(N/(W*32), H), dim3(32, W)>>>(
        reinterpret_cast<const float *>(b.q), b.k, reinterpret_cast<const half *>(b.mask), b.logits);
    check(cudaGetLastError());
    accumulate_values<<<dim3(4, b.splits, H), dim3(32, 4)>>>(b.logits, b.v, b.parts, b.meta);
    check(cudaGetLastError());
    flash_attn_combine_results<D><<<dim3(W, H), D, b.splits*sizeof(float2)>>>(
        b.parts, b.meta, b.output, b.splits);
    check(cudaGetLastError());
    check(cudaDeviceSynchronize());
}

template<int columns>
void launch(const Buffers & b) {
    // Each block spans all columns in its group. The vector kernel loops
    // over queries inside the key loop and dequantizes V once per group.
    for (int c = 0; c < W; c += columns) {
        flash_attn_ext_vec<D, columns, GGML_TYPE_Q8_0, GGML_TYPE_Q8_0, false>
            <<<dim3(1, b.splits, H), dim3(32, 4)>>>(
                b.q + c*D*4, b.k, b.v, b.mask + c*N*2, nullptr, nullptr,
                b.parts, b.meta, 1.f/16, 0.f, 1.f, 1.f, H, 0.f,
                D, init_fastdiv_values(columns), H, 1, D*4, D*W*4, D*W*H*4,
                D, N, G, 1, row, row*N, row*N*G, row, row*N, row*N*G,
                columns, 1, 1, N*2, N*columns*2, N*columns*2);
        check(cudaGetLastError());
        flash_attn_combine_results<D><<<dim3(columns, H), D, b.splits*sizeof(float2)>>>(
            b.parts, b.meta, b.output + c*D*H, b.splits);
        check(cudaGetLastError());
    }
    check(cudaDeviceSynchronize());
}
} // namespace

#ifdef _WIN32
#define PROBE_EXPORT __declspec(dllexport)
#else
#define PROBE_EXPORT
#endif

// Host inputs: F32 [16,8,256], packed Q8_0 [4,131072,256] twice,
// F16 [8,131072]. Return first/last F32 results and ten times per arm.
extern "C" PROBE_EXPORT int measure(const void * q, const void * k, const void * v,
                                  const void * mask, float * outputs, double * ms) {
    cudaDeviceProp prop{};
    check(cudaGetDeviceProperties(&prop, 0));
    size_t free_bytes, total;
    check(cudaMemGetInfo(&free_bytes, &total));
    if (prop.major != 7 || prop.minor != 5 || free_bytes < (size_t(2)<<30)) return -1;
    const int splits = serial_splits(prop.multiProcessorCount);
    if (splits <= 1) return -2;
    const Buffers b{alloc<char>(count*4, q), alloc<char>(G*N*row, k), alloc<char>(G*N*row, v),
        alloc<char>(W*N*2, mask), alloc<float>(count*splits), alloc<float2>(H*W*splits),
        alloc<float>(count), splits, alloc<float>(H*W*N)};
    for (int pos = 0; pos < 4; ++pos) {
        check(cudaMemset(b.output, 0xff, count*4));
        check(cudaDeviceSynchronize());
        for (int r = 0; r < 10; ++r) {
            const auto start = std::chrono::steady_clock::now();
            if (pos == 0 || pos == 3) launch<W>(b);
            else staged(b);
            ms[pos*10+r] = std::chrono::duration<double, std::milli>(
                std::chrono::steady_clock::now()-start).count();
            if (r == 0 || r == 9) {
                check(cudaMemcpy(outputs + (pos*2 + (r == 9))*count, b.output,
                                 count*4, cudaMemcpyDeviceToHost));
            }
        }
    }
    for (auto ptr : {b.q, b.k, b.v, b.mask}) check(cudaFree(const_cast<char *>(ptr)));
    check(cudaFree(b.parts));
    check(cudaFree(b.meta));
    check(cudaFree(b.output));
    check(cudaFree(b.logits));
    return splits;
}
