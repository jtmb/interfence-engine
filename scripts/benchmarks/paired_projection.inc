// Append to the synthetic dense MMVQ fixture with its projection manifest.
// Each chunk is stored column-major, including the final partial head chunk.
int main(int argc, char ** argv) {
    GGML_ASSERT(argc == 2 && sizeof(ops)/sizeof(ops[0]) == 249);
    auto lib = LoadLibraryExA(argv[1], nullptr,
        LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    GGML_ASSERT(lib && ggml_cuda_highest_compiled_arch(ggml_cuda_info().devices[0].cc) == 610);
    ggml_backend_cuda_context ctx(0);
    auto st = ctx.stream();
    int total = 0;
    for (auto op : ops) {
        GGML_ASSERT((op.type == 12 || op.type == 14) && (op.cols == D || op.cols == 3*D));
        GGML_ASSERT(op.rows > 0 && op.rows % 4 == 0);
        GGML_ASSERT(std::min(32768, op.rows)*op.cols <= D*(op.type == 12 ? 12288 : 32768));
        total += 2*op.rows;
    }
    auto w4 = weights(lib, GGML_TYPE_Q4_K, 12288);
    auto w6 = weights(lib, GGML_TYPE_Q6_K, 32768);
    auto y = device<float>(2*12288), out = device<float>(total);
    auto scratch = device<int>(2*12288);
    std::vector<float> host(2*12288);
    fill(host, 2017);
    CUDA_CHECK(cudaMemcpy(y, host.data(), host.size()*sizeof(float), cudaMemcpyHostToDevice));
    auto memory = [&]() {
        size_t available, capacity;
        CUDA_CHECK(cudaMemGetInfo(&available, &capacity));
        GGML_ASSERT(available >= (1ull << 30));
        return available;
    };
    std::printf("admission %zu %d\n", memory(), total);
    std::vector<float> reference;
    for (int arm = 0; arm < 4; ++arm) {
        const int width = arm == 1 || arm == 2 ? 2 : 1;
        for (int trial = 0; trial <= 15; ++trial) {
            // Missing writes must fail the finite check, not reuse a prior answer.
            CUDA_CHECK(cudaMemsetAsync(out, 0xff, total*sizeof(float), st));
            CUDA_CHECK(cudaStreamSynchronize(st));
            auto start = std::chrono::steady_clock::now();
            for (int t = 0; t < 2; t += width) {
                int offset = 0;
                for (auto op : ops) {
                    auto a = y + t*op.cols;
                    for (int low = 0; low < op.rows; low += 32768) {
                        const int rows = std::min(32768, op.rows-low);
                        auto z = out + offset + 2*low + t*rows;
                        auto run = [&](auto type, auto k, const char * weights_ptr) {
                            if (width == 2)
                                run_graph<decltype(type)::value,2,decltype(k)::value>(
                                    ctx, weights_ptr, a, scratch, z, rows, st);
                            else
                                run_graph<decltype(type)::value,1,decltype(k)::value>(
                                    ctx, weights_ptr, a, scratch, z, rows, st);
                        };
                        auto project = [&](auto type, const char * ptr) {
                            if (op.cols == D) run(type, std::integral_constant<int,D>{}, ptr);
                            else run(type, std::integral_constant<int,3*D>{}, ptr);
                        };
                        if (op.type == 12)
                            project(std::integral_constant<ggml_type,GGML_TYPE_Q4_K>{}, w4);
                        else
                            project(std::integral_constant<ggml_type,GGML_TYPE_Q6_K>{}, w6);
                    }
                    offset += 2*op.rows;
                }
            }
            CUDA_CHECK(cudaStreamSynchronize(st));
            double ms = std::chrono::duration<double,std::milli>(
                std::chrono::steady_clock::now()-start).count();
            auto result = readback(out, total);
            if (reference.empty()) reference = result;
            if (trial == 15) write("arm-" + std::to_string(arm) + ".f32", result);
            GGML_ASSERT(std::memcmp(reference.data(), result.data(), total*sizeof(float)) == 0);
            std::printf("%d %d %d %.6f %zu\n", arm, width, trial, ms, memory());
            std::fflush(stdout);
        }
    }
}
