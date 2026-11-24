#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include "ggml.h"
#include "ggml-cpu.h"
#include <chrono>
#include <cstdio>
#include <cstdint>
#include <stdexcept>

static void require(bool ok) {
    if (!ok) {
        throw std::runtime_error("CPU graph setup probe check failed");
    }
}

template<typename T> static T symbol(HMODULE module, const char * name) {
    auto value = GetProcAddress(module, name);
    require(value != nullptr);
    return reinterpret_cast<T>(value);
}

static uint64_t ticks(FILETIME value) {
    return (uint64_t(value.dwHighDateTime) << 32) | value.dwLowDateTime;
}

int wmain(int argc, wchar_t ** argv) {
    try {
        require(argc == 2);
        require(SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS) != 0);
        require(AddDllDirectory(argv[1]) != nullptr);
        auto base = LoadLibraryExW(L"ggml-base.dll", nullptr, LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
        auto cpu = LoadLibraryExW(L"ggml-cpu-haswell.dll", nullptr, LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
        require(base != nullptr && cpu != nullptr && GetModuleHandleW(L"ggml-vulkan.dll") == nullptr);
        auto init = symbol<decltype(&ggml_init)>(base, "ggml_init");
        auto tensor = symbol<decltype(&ggml_new_tensor_1d)>(base, "ggml_new_tensor_1d");
        auto add = symbol<decltype(&ggml_add)>(base, "ggml_add");
        auto data = symbol<decltype(&ggml_get_data_f32)>(base, "ggml_get_data_f32");
        auto graph = symbol<decltype(&ggml_new_graph_custom)>(base, "ggml_new_graph_custom");
        auto expand = symbol<decltype(&ggml_build_forward_expand)>(base, "ggml_build_forward_expand");
        auto plan = symbol<decltype(&ggml_graph_plan)>(cpu, "ggml_graph_plan");
        auto compute = symbol<decltype(&ggml_graph_compute)>(cpu, "ggml_graph_compute");
        auto params_default = symbol<decltype(&ggml_threadpool_params_default)>(base, "ggml_threadpool_params_default");
        auto pool_new = symbol<decltype(&ggml_threadpool_new)>(cpu, "ggml_threadpool_new");
        auto pool_free = symbol<decltype(&ggml_threadpool_free)>(cpu, "ggml_threadpool_free");
        auto release = symbol<decltype(&ggml_free)>(base, "ggml_free");
        auto ctx = init({1024*1024, nullptr, false});
        require(ctx != nullptr);
        auto x = tensor(ctx, GGML_TYPE_F32, 256);
        auto y = tensor(ctx, GGML_TYPE_F32, 256);
        auto z = add(ctx, x, y);
        auto gf = graph(ctx, 128, false);
        expand(gf, z);
        for (int i = 0; i < 256; ++i) {
            data(x)[i] = i*0.25f;
            data(y)[i] = -i*0.5f;
        }
        const auto verify = [&]() {
            for (int i = 0; i < 256; ++i) {
                require(data(x)[i] == i*0.25f && data(y)[i] == -i*0.5f && data(z)[i] == -i*0.25f);
            }
        };
        auto params = params_default(10);
        auto persistent = pool_new(&params);
        require(persistent != nullptr);
        const int graphs = 2000;
        for (int position = 0; position < 4; ++position) {
            const bool reuse = position == 0 || position == 3;
            auto warm = plan(gf, 10, reuse ? persistent : nullptr);
            require(warm.work_size == 0 && warm.n_threads == 10);
            require(compute(gf, &warm) == GGML_STATUS_SUCCESS);
            verify();
            FILETIME created, exited, kernel_before, user_before, kernel_after, user_after;
            require(GetProcessTimes(GetCurrentProcess(), &created, &exited, &kernel_before, &user_before) != 0);
            const auto started = std::chrono::steady_clock::now();
            for (int i = 0; i < graphs; ++i) {
                auto current = plan(gf, 10, reuse ? persistent : nullptr);
                require(current.work_size == 0 && current.n_threads == 10);
                require(compute(gf, &current) == GGML_STATUS_SUCCESS);
                if (i % 100 == 0) {
                    verify();
                    require(std::chrono::steady_clock::now() - started < std::chrono::seconds(45));
                }
            }
            const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - started).count();
            require(GetProcessTimes(GetCurrentProcess(), &created, &exited, &kernel_after, &user_after) != 0);
            verify();
            std::printf("GRAPH_SETUP position=%d reuse=%d graphs=%d threads=10 seconds=%.9f user_seconds=%.7f system_seconds=%.7f numeric=256\n",
                position, int(reuse), graphs, seconds, (ticks(user_after)-ticks(user_before))*1e-7,
                (ticks(kernel_after)-ticks(kernel_before))*1e-7);
            std::fflush(stdout);
        }
        pool_free(persistent);
        release(ctx);
        require(GetModuleHandleW(L"ggml-vulkan.dll") == nullptr);
        std::printf("CPU_GRAPH_SETUP_PROBE_PASSED original_dll_and_default_thread_policy=1\n");
        return 0;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "%s\n", error.what());
        return 1;
    }
}
