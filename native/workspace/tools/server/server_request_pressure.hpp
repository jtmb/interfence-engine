#pragma once
#include <cstdint>
#include <cstdlib>
#include <cstring>
#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <winsock2.h>
#include <windows.h>
#include <psapi.h>
#endif

struct server_pressure_observation {
    bool valid=false;
    uint64_t available_ram=0,commit_headroom=0;
};
struct server_request_pressure {
    static constexpr uint64_t pause_bytes=2ULL*1024*1024*1024;
    static constexpr uint64_t resume_bytes=pause_bytes+256ULL*1024*1024;
    bool blocked=false;
    uint64_t waits=0;
    static bool enabled() {
        const auto * flag=std::getenv("STRATA_NATIVE_REQUEST_PRESSURE");return flag && !std::strcmp(flag,"1");
    }
    bool admit(server_pressure_observation observation) {
        const auto required=blocked?resume_bytes:pause_bytes;
        blocked=!observation.valid || observation.available_ram<required || observation.commit_headroom<required;
        if (blocked) ++waits;
        return !blocked;
    }
    // The caller is before batch preparation, not handling a compute return code.
    template<class Synchronize,class Wait,class Requeue>
    bool defer(bool active,server_pressure_observation observation,Synchronize synchronize,Wait wait,Requeue requeue) {
        if (!active) return false;
        if (admit(observation)) return false;
        synchronize();wait();requeue();return true;
    }
};
inline server_pressure_observation server_observe_pressure() {
    server_pressure_observation out;
#if defined(_WIN32)
    MEMORYSTATUSEX memory{};memory.dwLength=sizeof(memory);PERFORMANCE_INFORMATION performance{};performance.cb=sizeof(performance);
    if (!GlobalMemoryStatusEx(&memory) || !GetPerformanceInfo(&performance,sizeof(performance)) || !performance.PageSize ||
            performance.CommitTotal>performance.CommitLimit || performance.CommitLimit>UINT64_MAX/performance.PageSize) return out;
    out.valid=true;out.available_ram=memory.ullAvailPhys;
    out.commit_headroom=uint64_t(performance.CommitLimit-performance.CommitTotal)*performance.PageSize;
#endif
    return out;
}
