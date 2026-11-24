#pragma once

#include <cstddef>
#include <cstdint>

// Backend-independent decisions; no model identity, OS calls, or GPU ownership.
namespace native_workspace {
enum class mode { disabled, measure, adaptive };
struct observation {
    bool valid = false;
    uint64_t available_ram = 0;
    uint64_t commit_headroom = 0;
    uint64_t private_commit = 0;
    uint64_t commit_limit = 0;
};
struct config {
    mode operation = mode::disabled;
    uint64_t ram_target = 2ULL << 30;
    uint64_t commit_target = 2ULL << 30;
    uint64_t minimum_release = 16ULL << 20;
    uint64_t cooldown_ms = 2000;
};
struct state {
    bool trimmed = false;
    uint64_t last_trim_ms = 0;
    uint64_t last_log_ms = 0;
    uint64_t last_retained = UINT64_MAX;
    uint64_t context_id = 0;
    uint64_t events = 0;
};
inline bool should_trim(const config & cfg, const state & s, const observation & o,
                        uint64_t retained, uint64_t now_ms, bool explicit_request = false) {
    if (cfg.operation == mode::disabled || !o.valid || retained == 0) {
        return false;
    }
    if (explicit_request) {
        return true; // Still requires the adapter's synchronized/exclusive ownership checks.
    }
    if (cfg.operation != mode::adaptive || retained < cfg.minimum_release) {
        return false;
    }
    if (s.trimmed && (now_ms < s.last_trim_ms || now_ms-s.last_trim_ms < cfg.cooldown_ms)) {
        return false;
    }
    return o.available_ram < cfg.ram_target || o.commit_headroom < cfg.commit_target;
}
template<class Buffer, class Release>
bool release_exclusive(Buffer & buffer, Release release) {
    // Imported/persistent allocations must never be passed to this helper.
    // Do not claim freed memory if another native owner retains the allocation.
    if (!buffer || buffer.use_count() != 1) {
        return false;
    }
    release(buffer);
    return !buffer;
}
} // namespace native_workspace
