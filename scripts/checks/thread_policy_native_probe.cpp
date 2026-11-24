#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include "ggml.h"
#include "ggml-cpu.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <stdexcept>

#define GGML_LOG_DEBUG(...) std::fprintf(stderr, __VA_ARGS__)
#include "priority-functions.inc"

static void require(bool ok) {
    if (!ok) {
        throw std::runtime_error("Owned CPU/thread-policy probe check failed");
    }
}

template<typename T> static T symbol(HMODULE module, const char * name) {
    auto value = GetProcAddress(module, name);
    require(value != nullptr);
    return reinterpret_cast<T>(value);
}

static THREAD_POWER_THROTTLING_STATE read_policy() {
    THREAD_POWER_THROTTLING_STATE state{};
    state.Version = THREAD_POWER_THROTTLING_CURRENT_VERSION;
    require(GetThreadInformation(GetCurrentThread(), ThreadPowerThrottling, &state, sizeof(state)) != 0);
    return state;
}

static bool same_policy(const THREAD_POWER_THROTTLING_STATE & a, const THREAD_POWER_THROTTLING_STATE & b) {
    return a.Version == b.Version && a.ControlMask == b.ControlMask && a.StateMask == b.StateMask;
}

static void print_module(HMODULE module, const char * name) {
    wchar_t path[32768];
    require(GetModuleFileNameW(module, path, 32768) > 0);
    std::printf("MODULE %s ", name);
    std::printf("%ls\n", path);
}

int wmain(int argc, wchar_t ** argv) {
    try {
        require(argc == 2);
        require(SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS) != 0);
        auto cookie = AddDllDirectory(argv[1]);
        require(cookie != nullptr);
        auto base = LoadLibraryExW(L"ggml-base.dll", nullptr, LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
        auto cpu = LoadLibraryExW(L"ggml-cpu-haswell.dll", nullptr, LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
        require(base != nullptr && cpu != nullptr && GetModuleHandleW(L"ggml-vulkan.dll") == nullptr);
        print_module(base, "base");
        print_module(cpu, "cpu");
        print_module(GetModuleHandleW(L"libomp.dll"), "openmp");
        auto init = symbol<decltype(&ggml_init)>(base, "ggml_init");
        auto tensor = symbol<decltype(&ggml_new_tensor_1d)>(base, "ggml_new_tensor_1d");
        auto add = symbol<decltype(&ggml_add)>(base, "ggml_add");
        auto data = symbol<decltype(&ggml_get_data_f32)>(base, "ggml_get_data_f32");
        auto graph = symbol<decltype(&ggml_new_graph_custom)>(base, "ggml_new_graph_custom");
        auto expand = symbol<decltype(&ggml_build_forward_expand)>(base, "ggml_build_forward_expand");
        auto compute = symbol<decltype(&ggml_graph_compute_with_ctx)>(cpu, "ggml_graph_compute_with_ctx");
        auto release = symbol<decltype(&ggml_free)>(base, "ggml_free");
        auto ctx = init({1024*1024, nullptr, false});
        require(ctx != nullptr);
        auto x = tensor(ctx, GGML_TYPE_F32, 256);
        auto y = tensor(ctx, GGML_TYPE_F32, 256);
        for (int i = 0; i < 256; ++i) {
            data(x)[i] = i*0.25f;
            data(y)[i] = -i*0.5f;
        }
        auto z = add(ctx, x, y);
        auto gf = graph(ctx, 128, false);
        expand(gf, z);
        // Only the unchanged CPU backend applies its normal policy during graph setup.
        require(compute(ctx, gf, 10) == GGML_STATUS_SUCCESS);
        for (int i = 0; i < 256; ++i) {
            require(data(z)[i] == -i*0.25f);
        }
        const auto expected = read_policy();
        const int priority = GetThreadPriority(GetCurrentThread());
        const DWORD process_priority = GetPriorityClass(GetCurrentProcess());
        std::printf("ORIGINAL_GRAPH_PASSED numeric=256 threads=10 policy=%lu,%lu,%lu priority=%d process_priority=%lu\n",
            expected.Version, expected.ControlMask, expected.StateMask, priority, process_priority);
        if (expected.Version != THREAD_POWER_THROTTLING_CURRENT_VERSION ||
                expected.ControlMask != THREAD_POWER_THROTTLING_EXECUTION_SPEED || expected.StateMask != 0) {
            std::printf("READBACK_NOT_EXACT No policy setter benchmark dispatched\n");
            release(ctx);
            return 0;
        }
        require(_putenv_s("GGML_CPU_SKIP_REDUNDANT_THREAD_POLICY", "1") == 0);
        const int iterations = 20000;
        for (int position = 0; position < 4; ++position) {
            const bool candidate = position == 0 || position == 3;
            require(same_policy(read_policy(), expected));
            FILETIME created, exited, kernel_before, user_before, kernel_after, user_after;
            require(GetThreadTimes(GetCurrentThread(), &created, &exited, &kernel_before, &user_before) != 0);
            const auto started = std::chrono::steady_clock::now();
            for (int i = 0; i < iterations; ++i) {
                require(candidate ? candidate_priority(GGML_SCHED_PRIO_NORMAL) : baseline_priority(GGML_SCHED_PRIO_NORMAL));
                if (i % 1000 == 0) {
                    require(same_policy(read_policy(), expected));
                    require(std::chrono::steady_clock::now() - started < std::chrono::seconds(30));
                }
            }
            const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - started).count();
            require(GetThreadTimes(GetCurrentThread(), &created, &exited, &kernel_after, &user_after) != 0);
            const auto ticks = [](FILETIME value) { return (uint64_t(value.dwHighDateTime) << 32) | value.dwLowDateTime; };
            require(same_policy(read_policy(), expected) && GetThreadPriority(GetCurrentThread()) == priority &&
                GetPriorityClass(GetCurrentProcess()) == process_priority);
            std::printf("POLICY_COST position=%d candidate=%d calls=%d seconds=%.9f user_seconds=%.7f system_seconds=%.7f exact_readback=1\n",
                position, int(candidate), iterations, seconds, (ticks(user_after)-ticks(user_before))*1e-7,
                (ticks(kernel_after)-ticks(kernel_before))*1e-7);
        }
        release(ctx);
        require(GetModuleHandleW(L"ggml-vulkan.dll") == nullptr);
        std::printf("THREAD_POLICY_NATIVE_PROBE_PASSED no_global_power_setting_or_priority_change=1\n");
        return 0;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "%s\n", error.what());
        return 1;
    }
}
