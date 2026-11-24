// Execute the exact native gate with synthetic telemetry, without GPU or pressure.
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
#include <vector>
#include "host-commit-admission.hpp"

struct sample {
    uint64_t commit;
    uint64_t ram;
};

static std::vector<sample> samples;
static size_t queries = 0;
static bool telemetry_ok = true;

static BOOL fixture_memory_status(MEMORYSTATUSEX * memory) {
    if (queries >= samples.size()) {
        throw std::runtime_error("Unexpected telemetry call");
    }
    const auto & value = samples[queries++];
    memory->ullAvailPageFile = value.commit;
    memory->ullAvailPhys = value.ram;
    return telemetry_ok ? TRUE : FALSE;
}

#define GlobalMemoryStatusEx fixture_memory_status
#define GGML_LOG_INFO(...) std::fprintf(stderr, __VA_ARGS__)
#include "host-resource-admission-under-test.hpp"
#undef GGML_LOG_INFO
#undef GlobalMemoryStatusEx

int main(int argc, char ** argv) {
    if (argc != 2) {
        return 2;
    }
    const std::string name(argv[1]);
    const char * commit = "1;200000000;200000000;2000";
    const char * ram = "1;200000000;200000000;2000";
    size_t expected_queries = 1;
    const char * expected_error = nullptr;
    constexpr uint64_t charge = 64;
    constexpr uint64_t boundary = 400000000 + charge;
    samples = {{boundary, boundary}};
    if (name == "disabled") {
        commit = ""; ram = ""; samples.clear(); expected_queries = 0;
    } else if (name == "legacy-physical-low") {
        ram = ""; samples = {{boundary, 0}};
    } else if (name == "legacy-commit-recovery") {
        ram = ""; samples = {{boundary - 1, 0}, {boundary, 0}}; expected_queries = 2;
    } else if (name == "both-boundary") {
        commit = "1;200000000;200000000;0"; ram = commit;
    } else if (name == "ram-recovery") {
        samples = {{boundary, boundary - 1}, {boundary, boundary}}; expected_queries = 2;
    } else if (name == "both-recovery") {
        samples = {{boundary - 1, boundary}, {boundary, boundary - 1}, {boundary, boundary}};
        expected_queries = 3;
    } else if (name == "ram-expired") {
        ram = "1;200000000;200000000;0"; samples = {{boundary, boundary - 1}};
        expected_error = "Host RAM allocation admission wait expired before native allocation";
    } else if (name == "commit-expired") {
        commit = "1;200000000;200000000;0"; samples = {{boundary - 1, boundary}};
        expected_error = "Host commit allocation admission wait expired before native allocation";
    } else if (name == "ram-without-commit") {
        commit = ""; expected_queries = 0;
        expected_error = "Host RAM admission requires host commit admission";
    } else if (name == "invalid-ram") {
        ram = "1;200000000;200000000;300001"; expected_queries = 0;
        expected_error = "Host commit admission settings exceed bounds";
    } else if (name == "telemetry-failure") {
        telemetry_ok = false;
        expected_error = "Required host commit admission telemetry failed";
    } else if (name == "overflow-refusal") {
        samples = {{UINT64_MAX, UINT64_MAX}}; commit = "1;200000000;200000000;0"; ram = commit;
    } else {
        return 2;
    }
    _putenv_s("STRATA_VK_HOST_COMMIT_ADMISSION", commit);
    _putenv_s("STRATA_VK_HOST_RAM_ADMISSION", ram);
    size_t allocations = 0;
    std::string error;
    try {
        auto lock = ggml_vk_admit_host_commit(name == "overflow-refusal" ? UINT64_MAX : charge);
        ++allocations;
    } catch (const std::exception & caught) {
        error = caught.what();
    }
    if (name == "overflow-refusal") {
        expected_error = "Host commit allocation admission wait expired before native allocation";
    }
    const bool passed = queries == expected_queries && allocations == (expected_error ? 0u : 1u) &&
            error == (expected_error ? expected_error : "");
    std::printf("{\"case\":\"%s\",\"passed\":%s,\"queries\":%zu,\"allocations_admitted\":%zu,\"gpu_used\":false,\"model_loaded\":false}\n",
            name.c_str(), passed ? "true" : "false", queries, allocations);
    if (!passed) {
        std::fprintf(stderr, "Unexpected gate outcome: %s\n", error.c_str());
    }
    return passed ? 0 : 1;
}
