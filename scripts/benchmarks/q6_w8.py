"""Width-eight MMVQ from an original or resident tiled Q6_K bank."""
from paired_planes import pinned

DENSE_PIN = "fd438b9722968c81d4edfc673b1446f927af067c2c1a8fce64d8763a57e05e40"


def tiled_dot():
    # Same block interpretation as vecdotq.cuh, addressed through the
    # reviewed 64-block tile: ql, qh, scales, then half factors.
    return r"""
__device__ int bench_use_tiled = 0;

static __device__ __forceinline__ float vec_dot_q6_K_q8_1_tiled(
    const void * __restrict__ vbq, const block_q8_1 * __restrict__ bq8_1, const int & kbx, const int & iqs) {
    const char * tile = (const char *) vbq + (kbx/64)*13440;
    const int local = kbx%64;

    const int bq8_offset = 2 * QR6_K * (iqs / (QI6_K/2)) + (iqs % (QI6_K/2)) / (QI6_K/4);
    const int scale_offset = (QI6_K/4) * (iqs / (QI6_K/2)) + (iqs % (QI6_K/2)) / (QI6_K/8);
    const int vh_shift = 2 * ((iqs % (QI6_K/2)) / (QI6_K/4));

    int vl[VDR_Q6_K_Q8_1_MMVQ];
    int vh[VDR_Q6_K_Q8_1_MMVQ];
#pragma unroll
    for (int j = 0; j < VDR_Q6_K_Q8_1_MMVQ; ++j) {
        vl[j] = get_int_b2(tile + local*128, iqs + j);
        vh[j] = get_int_b2(tile + 8192 + local*64,
                    (QI6_K/4) * (iqs / (QI6_K/2)) + iqs % (QI6_K/4) + j) >> vh_shift;
    }

    const int8_t * scales = (const int8_t *)(tile + 12288 + local*16) + scale_offset;

    int    u[VDR_Q6_K_Q8_1_MMVQ*QR6_K];
    float d8[QR6_K];

#pragma unroll
    for (int i = 0; i < QR6_K; ++i) {
#pragma unroll
        for (int j = 0; j < VDR_Q6_K_Q8_1_MMVQ; ++j) {
            u[VDR_Q6_K_Q8_1_MMVQ*i + j] = get_int_b4(bq8_1[bq8_offset + 2*i].qs, iqs % QI8_1 + j);
        }
        d8[i] = __low2float(bq8_1[bq8_offset + 2*i].ds);
    }

    return vec_dot_q6_K_q8_1_impl_mmvq(vl, vh, u, scales,
        ((const half *)(tile + 13312))[local], d8);
}

static __device__ __forceinline__ float vec_dot_q6_K_q8_1_switch(
    const void * __restrict__ vbq, const block_q8_1 * __restrict__ bq8_1, const int & kbx, const int & iqs) {
    if (bench_use_tiled) return vec_dot_q6_K_q8_1_tiled(vbq, bq8_1, kbx, iqs);
    return vec_dot_q6_K_q8_1(vbq, bq8_1, kbx, iqs);
}
"""


def dense(dense_source):
    text = pinned(dense_source, DENSE_PIN)
    anchor = "typedef float (*vec_dot_q_cuda_t)"
    assert text.count(anchor) == 1
    text = text.replace(anchor, tiled_dot() + anchor)
    original = "case GGML_TYPE_Q6_K:    return vec_dot_q6_K_q8_1;"
    assert text.count(original) == 1
    return text.replace(original, "case GGML_TYPE_Q6_K:    return vec_dot_q6_K_q8_1_switch;")


def generate(bank_source):
    src = pinned(bank_source, "1bd9d896079078fc34f7c17dcb3c1bb2975815b1f8188726b8885326ce8bf754")
    boiler = src[:src.index("// Synthetic paired Q6_K")]
    kernels = src[src.index("// One CTA owns"):src.index("int main(")]
    # The boilerplate already includes the patched mmvq-dense.inc.
    return boiler + kernels + r"""
constexpr int k = 4096;

template<ggml_type type, int width>
static void run_graph(ggml_backend_cuda_context & ctx, const char * weights, const float * activation,
                      int * scratch, float * output, int rows, cudaStream_t stream) {
    constexpr int row_blocks = k / QK_K;
    const auto & device = ggml_cuda_info().devices[0];
    (void) ctx;
    quantize_row_q8_1_cuda(activation, nullptr, scratch, type, k, k, k * width, k * width,
                          k, width, 1, 1, stream);
    CUDA_CHECK(cudaGetLastError());
    const auto dims = calc_launch_params<type>(width, rows, 1, 1, device.warp_size, get_device_table_id(device.cc));
    const uint3 one = init_fastdiv_values(1);
    mul_mat_vec_q_switch_fusion<type, width>(
        weights, scratch, nullptr, {}, output, k, make_uint3(0, 0, 0), row_blocks, k/QK8_1, rows,
        one, row_blocks * rows, k/QK8_1 * width, rows * width,
        one, row_blocks * rows, k/QK8_1 * width, rows * width, dims.first, dims.second, 0, 0, stream);
    CUDA_CHECK(cudaGetLastError());
}

static void fill(std::vector<float> & values, uint32_t seed) {
    for (float & value : values) {
        seed = 1664525u * seed + 1013904223u;
        value = float(int(seed >> 16) - 32768) / 32768.0f;
    }
}

int main(int argc, char ** argv) {
    GGML_ASSERT(argc == 2);
    constexpr int rows = 32768, width = 8;
    GGML_ASSERT(ggml_cuda_highest_compiled_arch(ggml_cuda_info().devices[0].cc) == 610);
    ggml_backend_cuda_context ctx(0);
    auto st = ctx.stream();
    auto memory = []() {
        size_t free_bytes, capacity;
        CUDA_CHECK(cudaMemGetInfo(&free_bytes, &capacity));
        GGML_ASSERT(free_bytes >= (1ull << 30));
        return free_bytes;
    };
    const int blocks = rows * (k / QK_K);
    const size_t bytes = size_t(blocks) * 210;
    GGML_ASSERT(blocks % 64 == 0);
    const size_t before = memory();
    char * bank = nullptr;
    CUDA_CHECK(cudaMalloc(&bank, bytes));
    std::printf("bank %zu %zu %zu\n", bytes, before, memory());

    // Host truth: the 210-byte block transposed into 64-block tiles.
    std::vector<unsigned char> original(bytes), expected(bytes);
    {
        HMODULE library = LoadLibraryExA(argv[1], nullptr,
            LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
        GGML_ASSERT(library != nullptr);
        auto quantize = reinterpret_cast<decltype(&ggml_quantize_chunk)>(
            GetProcAddress(library, "ggml_quantize_chunk"));
        auto traits = reinterpret_cast<decltype(&ggml_get_type_traits)>(
            GetProcAddress(library, "ggml_get_type_traits"))(GGML_TYPE_Q6_K);
        GGML_ASSERT(quantize && traits && traits->blck_size == QK_K && traits->type_size == 210);
        std::vector<float> weights(k * rows);
        fill(weights, 1949);
        GGML_ASSERT(quantize(GGML_TYPE_Q6_K, weights.data(), original.data(), 0, rows, k, nullptr)
                    == original.size());
    }
    for (int tile = 0; tile < blocks / 64; ++tile) {
        for (int b = 0; b < 64; ++b) {
            const unsigned char * src = original.data() + (tile * 64 + b) * 210;
            unsigned char * dst = expected.data() + tile * 64 * 210;
            int offset = 0;
            for (int len : {128, 64, 16, 2}) {
                for (int j = 0; j < len; ++j) {
                    int to;
                    if (len == 128)      to = b * 128 + j;
                    else if (len == 64)  to = 8192 + b * 64 + j;
                    else if (len == 16)  to = 12288 + b * 16 + j;
                    else                 to = 13312 + 2 * b + j;
                    dst[to] = src[offset + j];
                }
                offset += len;
            }
        }
    }
    // Upload in pages so pageable copies are ordered before reuse.
    for (int first = 0; first < blocks; first += 4096) {
        const int count = std::min(4096, blocks - first);
        CUDA_CHECK(cudaMemcpyAsync(bank + size_t(first) * 210, original.data() + size_t(first) * 210,
                                   size_t(count) * 210, cudaMemcpyHostToDevice, st));
        CUDA_CHECK(cudaStreamSynchronize(st));
    }
    original.shrink_to_fit();
    auto compare_bank = [&](int mode) {
        std::vector<unsigned char> got(bytes);
        CUDA_CHECK(cudaMemcpyAsync(got.data(), bank, bytes, cudaMemcpyDeviceToHost, st));
        CUDA_CHECK(cudaStreamSynchronize(st));
        GGML_ASSERT(!memcmp(got.data(), mode ? expected.data() : original.data(), bytes));
        std::printf("checked %d %zu %zu\n", mode, bytes, memory());
        std::fflush(stdout);
    };
    compare_bank(0);
    auto convert = [&](bool restore) {
        const auto begin = std::chrono::steady_clock::now();
        if (restore) transpose_tiles<true><<<blocks / 64, 256, 0, st>>>(reinterpret_cast<unsigned short *>(bank));
        else transpose_tiles<false><<<blocks / 64, 256, 0, st>>>(reinterpret_cast<unsigned short *>(bank));
        CUDA_CHECK(cudaGetLastError());
        CUDA_CHECK(cudaStreamSynchronize(st));
        std::printf("convert %d %.6f %zu\n", int(restore),
            std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - begin).count(), memory());
    };
    convert(false);
    compare_bank(1);
    // Start the matched rounds from the original layout.
    convert(true);
    compare_bank(0);

    std::vector<float> activation(k * width), ref, out(rows * width);
    fill(activation, 2017);
    float * y = nullptr;
    float * z = nullptr;
    int * scratch = nullptr;
    CUDA_CHECK(cudaMalloc(&y, activation.size() * sizeof(float)));
    CUDA_CHECK(cudaMalloc(&z, out.size() * sizeof(float)));
    CUDA_CHECK(cudaMalloc(&scratch, width * (k / QK8_1) * sizeof(block_q8_1) + 4096));
    CUDA_CHECK(cudaMemcpyAsync(y, activation.data(), activation.size() * sizeof(float), cudaMemcpyHostToDevice, st));
    CUDA_CHECK(cudaMemsetAsync(scratch, 0, width * (k / QK8_1) * sizeof(block_q8_1) + 4096, st));
    CUDA_CHECK(cudaStreamSynchronize(st));
    auto measure = [&](int tiled, int round, int slot) {
        CUDA_CHECK(cudaMemsetAsync(z, 255, out.size() * sizeof(float), st));
        CUDA_CHECK(cudaMemcpyToSymbol(bench_use_tiled, &tiled, sizeof(int)));
        CUDA_CHECK(cudaStreamSynchronize(st));
        const auto begin = std::chrono::steady_clock::now();
        run_graph<GGML_TYPE_Q6_K, width>(ctx, bank, y, scratch, z, rows, st);
        CUDA_CHECK(cudaStreamSynchronize(st));
        const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - begin).count();
        CUDA_CHECK(cudaMemcpy(out.data(), z, out.size() * sizeof(float), cudaMemcpyDeviceToHost));
        for (size_t i = 0; i < out.size(); ++i) {
            const float value = out[i];
            if (!(value == value && value < std::numeric_limits<float>::max() && value > -std::numeric_limits<float>::max())) {
                std::printf("nonfinite %zu %a\n", i, value);
                std::fflush(stdout);
                GGML_ASSERT(false);
            }
        }
        if (ref.empty()) {
            GGML_ASSERT(!tiled);
            ref = out;
        }
        GGML_ASSERT(!memcmp(ref.data(), out.data(), out.size() * sizeof(float)));
        std::printf("width8 %d %d %d %.6f %zu\n", round, slot, tiled, ms, memory());
        std::fflush(stdout);
    };
    for (int round = 0; round <= 8; ++round) {
        measure(0, round, 0);
        convert(false);
        measure(1, round, 1);
        measure(1, round, 2);
        convert(true);
        measure(0, round, 3);
    }
    compare_bank(0);
    CUDA_CHECK(cudaFree(scratch));
    CUDA_CHECK(cudaFree(z));
    CUDA_CHECK(cudaFree(y));
    CUDA_CHECK(cudaFree(bank));
    std::printf("released %zu\n", memory());
}
"""
