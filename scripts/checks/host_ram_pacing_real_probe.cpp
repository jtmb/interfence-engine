// Exercise the exact native host-RAM pacing gate against real Windows telemetry.
// No GPU allocation, model load or memory pressure source. Windows only.
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <stdexcept>
#include <string>
#include <thread>
#include "host-commit-admission.hpp"

static uint64_t available_physical() {
    MEMORYSTATUSEX memory = {};
    memory.dwLength = sizeof(memory);
    if (!GlobalMemoryStatusEx(&memory)) {
        return 0;
    }
    return memory.ullAvailPhys;
}

static uint64_t total_physical() {
    MEMORYSTATUSEX memory = {};
    memory.dwLength = sizeof(memory);
    if (!GlobalMemoryStatusEx(&memory)) {
        return 0;
    }
    return memory.ullTotalPhys;
}

// Verbatim ggml_vk_admit_host_commit; GlobalMemoryStatusEx stays the real API.
// Only the native logging macro is redirected to stderr.
#define GGML_LOG_INFO(...) std::fprintf(stderr, __VA_ARGS__)
#include "host-resource-admission-under-test.hpp"
#undef GGML_LOG_INFO

static void report(bool admitted, uint64_t before, uint64_t after, uint64_t elapsed,
        const std::string & error, uint64_t total = 0, uint64_t floor = 0) {
    std::printf("{\"admitted\":%s,\"measured_before\":%llu,\"measured_after\":%llu,"
                "\"elapsed_ms\":%llu,\"error\":\"%s\",\"total_physical\":%llu,"
                "\"floor_bytes\":%llu}\n",
            admitted ? "true" : "false", (unsigned long long) before,
            (unsigned long long) after, (unsigned long long) elapsed, error.c_str(),
            (unsigned long long) total, (unsigned long long) floor);
}

static int run_gate(uint64_t charge, uint64_t floor, uint64_t margin, uint64_t max_wait) {
    char commit[128];
    char ram[128];
    std::snprintf(commit, sizeof(commit), "1;0;0;%llu", (unsigned long long) max_wait);
    std::snprintf(ram, sizeof(ram), "1;%llu;%llu;%llu", (unsigned long long) floor,
            (unsigned long long) margin, (unsigned long long) max_wait);
    _putenv_s("STRATA_VK_HOST_COMMIT_ADMISSION", commit);
    _putenv_s("STRATA_VK_HOST_RAM_ADMISSION", ram);
    const uint64_t before = available_physical();
    const auto started = std::chrono::steady_clock::now();
    bool admitted = false;
    std::string error;
    try {
        auto lock = ggml_vk_admit_host_commit(charge);
        admitted = true;
    } catch (const std::exception & caught) {
        error = caught.what();
    }
    const uint64_t elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - started).count();
    report(admitted, before, available_physical(), elapsed, error);
    return 0;
}

int main(int argc, char ** argv) {
    if (argc == 2 && std::strcmp(argv[1], "measure") == 0) {
        std::printf("{\"measured_available_phys_bytes\":%llu,"
                    "\"measured_total_phys_bytes\":%llu}\n",
                (unsigned long long) available_physical(),
                (unsigned long long) total_physical());
        return 0;
    }
    if (argc == 2 && std::strcmp(argv[1], "disabled") == 0) {
        const uint64_t before = available_physical();
        const auto started = std::chrono::steady_clock::now();
        bool admitted = false;
        std::string error;
        try {
            auto lock = ggml_vk_admit_host_commit(64);
            admitted = true;
        } catch (const std::exception & caught) {
            error = caught.what();
        }
        const uint64_t elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
                std::chrono::steady_clock::now() - started).count();
        report(admitted, before, available_physical(), elapsed, error);
        return 0;
    }
    if (argc == 4 && std::strcmp(argv[1], "pace") == 0) {
        // Floor = total physical RAM + margin. ullAvailPhys can never exceed
        // ullTotalPhys, so no amount of free-RAM drift during the wait can make
        // the charge obtainable: the refusal is deterministic by construction.
        const uint64_t margin = std::strtoull(argv[2], nullptr, 10);
        const uint64_t max_wait = std::strtoull(argv[3], nullptr, 10);
        const uint64_t total = total_physical();
        if (total == 0) {
            return 3;
        }
        const uint64_t floor = total + margin;
        char commit[128];
        char ram[128];
        std::snprintf(commit, sizeof(commit), "1;0;0;%llu", (unsigned long long) max_wait);
        std::snprintf(ram, sizeof(ram), "1;%llu;0;%llu", (unsigned long long) floor,
                (unsigned long long) max_wait);
        _putenv_s("STRATA_VK_HOST_COMMIT_ADMISSION", commit);
        _putenv_s("STRATA_VK_HOST_RAM_ADMISSION", ram);
        const uint64_t before = available_physical();
        const auto started = std::chrono::steady_clock::now();
        bool admitted = false;
        std::string error;
        try {
            auto lock = ggml_vk_admit_host_commit(64);
            admitted = true;
        } catch (const std::exception & caught) {
            error = caught.what();
        }
        const uint64_t elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
                std::chrono::steady_clock::now() - started).count();
        report(admitted, before, available_physical(), elapsed, error, total, floor);
        return 0;
    }
    if (argc != 5) {
        return 2;
    }
    return run_gate(std::strtoull(argv[1], nullptr, 10), std::strtoull(argv[2], nullptr, 10),
            std::strtoull(argv[3], nullptr, 10), std::strtoull(argv[4], nullptr, 10));
}
