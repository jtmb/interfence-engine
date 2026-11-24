#include "host-commit-admission.hpp"

#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <cstdint>
#include <iostream>
#include <limits>
#include <string>

int main() {
    using namespace ggml_vk_host_commit;
    assert(parse(nullptr).check(UINT64_MAX, 0, UINT64_MAX) == decision::proceed);
    const auto p = parse("1;200000000;200000000;30000");
    assert(p.enabled && p.floor_bytes == 200000000 && p.margin_bytes == 200000000 && p.maximum_wait_ms == 30000);
    assert(p.check(1073741824, 1473741824, 0) == decision::proceed);
    assert(p.check(1073741824, 1473741823, 0) == decision::wait);
    assert(p.check(1073741824, 1473741823, 29999) == decision::wait);
    assert(p.check(1073741824, 1473741823, 30000) == decision::expired);
    assert(p.check(1073741824, 1473741824, 30000) == decision::proceed);
    assert(p.check(UINT64_MAX, UINT64_MAX, 0) == decision::wait);
    assert(p.check(UINT64_MAX - 199999999, UINT64_MAX, 0) == decision::wait);
    assert(parse("1;0;0;0").check(64, 64, 0) == decision::proceed);
    assert(parse("1;0;0;0").check(65, 64, 0) == decision::expired);
    assert(parse_number("18446744073709551615") == UINT64_MAX);
    unsigned refused = 0;
    const char * invalid[] = {"", "0;1;2;3", "2;1;2;3", "1;1;2", "1;1;2;3;4", "1;;2;3", "1;-1;2;3",
        "1;1.0;2;3", "1;1; 2;3", "1;1;2;NaN", "1;1099511627777;2;3", "1;1;1099511627777;3",
        "1;1;2;300001", "1;18446744073709551616;2;3"};
    for (const char * value : invalid) {
        try {
            parse(value);
        } catch (const std::invalid_argument &) {
            ++refused;
        }
    }
    assert(refused == sizeof(invalid) / sizeof(invalid[0]));
    // Replayed allocation-sized bursts must wait before consuming the last reserve.
    uint64_t available = 16390791168;
    unsigned allocations = 0;
    for (; allocations < 20 && p.check(1073741824, available, 0) == decision::proceed; ++allocations) {
        available -= 1073741824;
        assert(available >= p.floor_bytes + p.margin_bytes);
    }
    assert(allocations == 14 && available == 1358405632);
    assert(p.check(1073741824, available, 200) == decision::wait);
    available += 548986880;
    assert(p.check(1073741824, available, 1000) == decision::proceed);
    std::cout << "host_commit_admission_policy_passed refusals=" << refused << " admitted_bursts=" << allocations << "\n";
}
