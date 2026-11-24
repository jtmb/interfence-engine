// Exercise the actual original/candidate DLL image API, not an embedded clip.cpp.
#include "projector_fixture_working_set.hpp"
#include "clip.h"
#include "clip-impl.h"
#include "ggml-backend.h"
#include <psapi.h>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <limits>

static void require(bool value, const char * message) {
    if (!value) { throw std::runtime_error(message); }
}

static size_t private_bytes() {
    PROCESS_MEMORY_COUNTERS_EX value{};
    value.cb = sizeof(value);
    require(GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS *>(&value), sizeof(value)), "Actual DLL private counter unavailable");
    return value.PrivateUsage;
}

int main(int argc, char ** argv) {
    if (argc != 5) { return 2; }
    try {
        require(!std::ifstream(argv[4]).good(), "Preserve actual DLL embedding evidence");
        fixture_working_set limits;
        limits.bound();
        require(ggml_backend_load(argv[3]) != nullptr, "Exact CPU backend unavailable");
        const HMODULE module = LoadLibraryA(argv[1]);
        require(module != nullptr, "Actual projector DLL load failed");
        const auto init = reinterpret_cast<decltype(&clip_init)>(GetProcAddress(module, "?clip_init@@YA?AUclip_init_result@@PEBDUclip_context_params@@@Z"));
        const auto free_ctx = reinterpret_cast<decltype(&clip_free)>(GetProcAddress(module, "?clip_free@@YAXPEAUclip_ctx@@@Z"));
        const auto encode = reinterpret_cast<decltype(&clip_image_encode)>(GetProcAddress(module, "?clip_image_encode@@YA_NPEAUclip_ctx@@HPEBUclip_image_f32@@AEAV?$vector@MV?$allocator@M@std@@@std@@@Z"));
        const auto width_fn = reinterpret_cast<decltype(&clip_n_mmproj_embd)>(GetProcAddress(module, "?clip_n_mmproj_embd@@YAHPEBUclip_ctx@@@Z"));
        const auto tokens_fn = reinterpret_cast<decltype(&clip_n_output_tokens)>(GetProcAddress(module, "?clip_n_output_tokens@@YAHPEBUclip_ctx@@PEBUclip_image_f32@@@Z"));
        require(init && free_ctx && encode && width_fn && tokens_fn, "Actual original image ABI incomplete");
        clip_context_params params{};
        params.use_gpu = false;
        params.flash_attn_type = CLIP_FLASH_ATTN_TYPE_AUTO;
        params.warmup = true;
        const size_t before = private_bytes();
        const auto contexts = init(argv[2], params);
        std::unique_ptr<clip_ctx, decltype(free_ctx)> context(contexts.ctx_v, free_ctx);
        require(contexts.ctx_v && !contexts.ctx_a && !contexts.ctx_gen_a, "Expected actual CPU vision context");
        const size_t loaded = private_bytes();
        {
            clip_image_f32 image;
            image.set_size({448, 448}, false, false);
            std::vector<float> pixels(image.n_elements());
            for (size_t i = 0; i < pixels.size(); ++i) { pixels[i] = float((i*17+23)%251)/250.0f; }
            image.cpy_buf(pixels);
            const int width = width_fn(contexts.ctx_v);
            const int tokens = tokens_fn(contexts.ctx_v, &image);
            require(width > 0 && tokens > 0 && size_t(width) <= 4*1024*1024/size_t(tokens), "Actual DLL output shape exceeds finite bound");
            std::vector<float> output(size_t(width)*size_t(tokens), std::numeric_limits<float>::quiet_NaN());
            require(encode(contexts.ctx_v, 10, &image, output), "Actual DLL CPU encoding failed");
            for (float value : output) { require(std::isfinite(value), "Actual DLL did not fill complete finite image output"); }
            {
                std::ofstream stream(argv[4], std::ios::binary);
                stream.write(reinterpret_cast<const char *>(output.data()), output.size()*sizeof(float));
                require(stream.good(), "Actual DLL complete embedding write failed");
            }
            const size_t encoded = private_bytes();
            context.reset();
            limits.restore();
            std::printf("{\"passed\":true,\"actual_dll_api\":true,\"embedding_floats\":%zu,\"private_before\":%zu,\"private_loaded\":%zu,\"private_encoded\":%zu,\"working_set_bound_bytes\":536870912,\"original_limits_restored\":true,\"gpu_used\":false,\"language_model_loaded\":false}\n", output.size(), before, loaded, encoded);
            return 0;
        }
    } catch (const std::exception & error) {
        std::fprintf(stderr, "Actual CPU projector DLL fixture failed: %s\n", error.what());
        return 1;
    }
}
