// Actual projector weight bytes and CPU image embeddings. No language model or GPU.
#include "../../native/llama.cpp/tools/mtmd/clip.cpp"
#include <psapi.h>

static void require_probe(bool value, const char * message) {
    if (!value) { throw std::runtime_error(message); }
}

static size_t probe_private_bytes() {
    PROCESS_MEMORY_COUNTERS_EX value{};
    value.cb = sizeof(value);
    require_probe(GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS *>(&value), sizeof(value)), "Private memory query failed");
    return value.PrivateUsage;
}

int main(int argc, char ** argv) {
    if (argc != 5) { return 2; }
    const bool mapped = std::strcmp(argv[4], "mapped") == 0;
    if (!mapped && std::strcmp(argv[4], "private") != 0) { return 2; }
    clip_init_result result{};
    try {
        require_probe(!std::ifstream(argv[3]).good(), "Preserve existing embedding evidence");
        require_probe(ggml_backend_load(argv[2]) != nullptr, "Exact CPU backend load failed");
        const size_t before = probe_private_bytes();
        clip_context_params params{};
        params.use_gpu = false;
        params.flash_attn_type = CLIP_FLASH_ATTN_TYPE_AUTO;
        params.warmup = true;
        result = clip_init(argv[1], params);
        require_probe(result.ctx_v && !result.ctx_a && !result.ctx_gen_a, "Expected explicit CPU vision-only fixture");
        auto * ctx = result.ctx_v;
        require_probe((ctx->mapped_weights != nullptr) == mapped, "Actual mapped policy differs");
        const size_t loaded = probe_private_bytes();
        gguf_context_ptr metadata(gguf_init_from_file(argv[1], {true, nullptr}));
        require_probe(metadata != nullptr, "Independent GGUF metadata read failed");
        std::ifstream file = open_ifstream_binary(argv[1]);
        std::vector<uint8_t> expected(256*1024), actual(256*1024);
        size_t total = 0, count = 0;
        for (auto * tensor = ggml_get_first_tensor(ctx->ctx_data.get()); tensor; tensor = ggml_get_next_tensor(ctx->ctx_data.get(), tensor)) {
            const int64_t id = gguf_find_tensor(metadata.get(), tensor->name);
            require_probe(id >= 0 && tensor->buffer && tensor->data && ggml_is_contiguous(tensor), "Typed weight owner missing");
            const size_t offset = gguf_get_data_offset(metadata.get()) + gguf_get_tensor_offset(metadata.get(), id);
            const size_t bytes = ggml_nbytes(tensor);
            if (mapped) {
                require_probe(tensor->data == ctx->mapped_weights->range(offset, bytes), "Weight is not the exact mapped file range");
            }
            file.seekg(offset, std::ios::beg);
            for (size_t pos = 0; pos < bytes;) {
                const size_t n = std::min(bytes-pos, expected.size());
                file.read(reinterpret_cast<char *>(expected.data()), n);
                require_probe(size_t(file.gcount()) == n, "Independent file weight read incomplete");
                ggml_backend_tensor_get(tensor, actual.data(), pos, n);
                require_probe(std::memcmp(expected.data(), actual.data(), n) == 0, "Complete stored weight bytes differ");
                pos += n;
            }
            total += bytes;
            ++count;
            require_probe(count <= 65536 && total <= 8ULL*1024*1024*1024, "Finite projector fixture bound exceeded");
        }
        require_probe(count == size_t(gguf_get_n_tensors(metadata.get())), "Fixture did not check every stored tensor");
        clip_image_f32 image;
        image.set_size({448, 448}, false, false);
        std::vector<float> pixels(image.n_elements());
        for (size_t i = 0; i < pixels.size(); ++i) { pixels[i] = float((i*17+23)%251)/250.0f; }
        image.cpy_buf(pixels);
        const int width = clip_n_mmproj_embd(ctx);
        const int tokens = clip_n_output_tokens(ctx, &image);
        require_probe(width > 0 && tokens > 0 && size_t(width) <= 4*1024*1024/size_t(tokens), "Finite declared image embedding shape required");
        std::vector<float> embeddings(size_t(width)*size_t(tokens), std::numeric_limits<float>::quiet_NaN());
        require_probe(clip_image_encode(ctx, 10, &image, embeddings), "Actual CPU image encoding failed");
        require_probe(!embeddings.empty() && embeddings.size() <= 4*1024*1024, "Finite complete image embedding extent required");
        for (const float value : embeddings) { require_probe(std::isfinite(value), "Nonfinite image embedding"); }
        {
            auto output = std::ofstream(argv[3], std::ios::binary);
            output.write(reinterpret_cast<const char *>(embeddings.data()), embeddings.size()*sizeof(float));
            require_probe(output.good(), "Complete embedding evidence write failed");
        }
        const size_t encoded = probe_private_bytes();
        clip_free(result.ctx_v); result.ctx_v = nullptr;
        std::printf("{\"passed\":true,\"mapped\":%s,\"verified_tensors\":%zu,\"verified_weight_bytes\":%zu,\"embedding_floats\":%zu,\"private_before\":%zu,\"private_loaded\":%zu,\"private_encoded\":%zu,\"language_model_loaded\":false,\"gpu_used\":false}\n",
                mapped ? "true" : "false", count, total, embeddings.size(), before, loaded, encoded);
        return 0;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "CPU projector fixture failed: %s\n", error.what());
    }
    if (result.ctx_v) { clip_free(result.ctx_v); }
    if (result.ctx_a) { clip_free(result.ctx_a); }
    if (result.ctx_gen_a) { clip_free(result.ctx_gen_a); }
    return 1;
}
