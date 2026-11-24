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
        throw std::runtime_error("OpenMP wait probe check failed");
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
        auto omp = GetModuleHandleW(L"libomp.dll");
        require(base != nullptr && cpu != nullptr && omp != nullptr && GetModuleHandleW(L"ggml-vulkan.dll") == nullptr);
        auto init = symbol<decltype(&ggml_init)>(base, "ggml_init");
        auto tensor = symbol<decltype(&ggml_new_tensor_1d)>(base, "ggml_new_tensor_1d");
        auto add = symbol<decltype(&ggml_add)>(base, "ggml_add");
        auto data = symbol<decltype(&ggml_get_data_f32)>(base, "ggml_get_data_f32");
        auto graph = symbol<decltype(&ggml_new_graph_custom)>(base, "ggml_new_graph_custom");
        auto expand = symbol<decltype(&ggml_build_forward_expand)>(base, "ggml_build_forward_expand");
        auto compute = symbol<decltype(&ggml_graph_compute_with_ctx)>(cpu, "ggml_graph_compute_with_ctx");
        auto release = symbol<decltype(&ggml_free)>(base, "ggml_free");
        auto blocktime = symbol<int (*)()>(omp, "kmp_get_blocktime");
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
        for (int i = 0; i < 10; ++i) {
            require(compute(ctx, gf, 10) == GGML_STATUS_SUCCESS);
            verify();
        }
        const int original_blocktime = blocktime();
        const int priority = GetThreadPriority(GetCurrentThread());
        const DWORD process_priority = GetPriorityClass(GetCurrentProcess());
        FILETIME created, exited, kernel_before, user_before, kernel_after, user_after;
        require(GetProcessTimes(GetCurrentProcess(), &created, &exited, &kernel_before, &user_before) != 0);
        const auto started = std::chrono::steady_clock::now();
        const int graphs = 200;
        for (int i = 0; i < graphs; ++i) {
            require(compute(ctx, gf, 10) == GGML_STATUS_SUCCESS);
            verify();
            Sleep(1);
        }
        const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - started).count();
        require(GetProcessTimes(GetCurrentProcess(), &created, &exited, &kernel_after, &user_after) != 0);
        require(blocktime() == original_blocktime && GetThreadPriority(GetCurrentThread()) == priority &&
            GetPriorityClass(GetCurrentProcess()) == process_priority);
        std::printf("OPENMP_WAIT_COST blocktime_ms=%d graphs=%d threads=10 synthetic_gap_ms=1 seconds=%.9f user_seconds=%.7f system_seconds=%.7f numeric=256\n",
            original_blocktime, graphs, seconds, (ticks(user_after)-ticks(user_before))*1e-7,
            (ticks(kernel_after)-ticks(kernel_before))*1e-7);
        release(ctx);
        require(GetModuleHandleW(L"ggml-vulkan.dll") == nullptr);
        std::printf("OPENMP_WAIT_PROBE_PASSED no_power_or_priority_change=1\n");
        return 0;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "%s\n", error.what());
        return 1;
    }
}
