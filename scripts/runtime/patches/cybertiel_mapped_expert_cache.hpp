#pragma once
// Isolated Windows benchmark experiment: LRU of completed read-only mapped expert slices.
// No weight, tensor, mapping, permission or numerical kernel is modified.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <list>
#include <unordered_map>

class cybertiel_mapped_expert_cache {
    struct entry { uintptr_t first; size_t bytes; };
    using queue = std::list<entry>;
    queue lru;
    std::unordered_map<uintptr_t, queue::iterator> index;
    size_t budget, resident = 0, page;
    uint64_t trims = 0, released = 0;
public:
    explicit cybertiel_mapped_expert_cache(size_t bytes) : budget(bytes) {
        SYSTEM_INFO info; GetSystemInfo(&info); page = info.dwPageSize;
    }
    size_t tracked_bytes() const { return resident; }
    uint64_t trim_calls() const { return trims; }
    uint64_t trimmed_bytes() const { return released; }
    bool touch(const void * data, size_t bytes) {
        if (!budget || !data || bytes < page) return false;
        const uintptr_t begin = reinterpret_cast<uintptr_t>(data);
        if (begin + bytes < begin) return false;
        const uintptr_t first = (begin + page - 1) / page * page;
        const uintptr_t end = (begin + bytes) / page * page;
        if (end <= first) return false;
        auto old = index.find(first);
        if (old != index.end()) {
            if (old->second->bytes != end-first) return false;
            lru.splice(lru.begin(), lru, old->second);
            return true;
        }
        MEMORY_BASIC_INFORMATION memory{};
        if (!VirtualQuery(reinterpret_cast<const void *>(first), &memory, sizeof(memory)) ||
                memory.Type != MEM_MAPPED || memory.State != MEM_COMMIT ||
                memory.Protect != PAGE_READONLY ||
                reinterpret_cast<uintptr_t>(memory.BaseAddress) + memory.RegionSize < end) return false;
        lru.push_front({first, end-first}); index[first] = lru.begin(); resident += end-first;
        while (resident > budget && !lru.empty()) {
            const entry cold = lru.back();
            // This executes only after the CPU graph has joined all of its workers.
            // ERROR_NOT_LOCKED is the documented result when unlocked mapped pages are trimmed.
            SetLastError(ERROR_SUCCESS);
            const BOOL ok = VirtualUnlock(reinterpret_cast<void *>(cold.first), cold.bytes);
            const DWORD error = GetLastError();
            if (ok || error == ERROR_NOT_LOCKED) { ++trims; released += cold.bytes; }
            else { std::fprintf(stderr,"cybertiel mapped expert page release unavailable: %lu\n",error); }
            resident -= cold.bytes; index.erase(cold.first); lru.pop_back();
            if (trims == 1 || (trims && trims % 4096 == 0))
                std::fprintf(stderr,"cybertiel mapped expert cache: tracked=%zu budget=%zu trims=%llu released=%llu\n",
                    resident,budget,(unsigned long long)trims,(unsigned long long)released);
        }
        return true;
    }
};
