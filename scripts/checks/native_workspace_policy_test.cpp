#include "native_workspace_policy.hpp"
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <memory>

int main() {
    using namespace native_workspace;
    config cfg;
    state s;
    observation o{true, 8ULL << 30, 8ULL << 30, 1ULL << 30};
    const uint64_t retained = 64ULL << 20;
    assert(!should_trim(cfg, s, o, retained, 100));
    cfg.operation = mode::measure;
    assert(!should_trim(cfg, s, o, retained, 100));
    assert(should_trim(cfg, s, o, retained, 100, true));
    cfg.operation = mode::adaptive;
    assert(!should_trim(cfg, s, o, retained, 100));
    o.available_ram = 1ULL << 30;
    assert(should_trim(cfg, s, o, retained, 100));
    o.available_ram = 8ULL << 30;
    o.commit_headroom = 1ULL << 30;
    assert(should_trim(cfg, s, o, retained, 100));
    o.valid = false;
    assert(!should_trim(cfg, s, o, retained, 100));
    assert(!should_trim(cfg, s, o, retained, 100, true));
    o.valid = true;
    assert(!should_trim(cfg, s, o, 0, 100, true));
    assert(!should_trim(cfg, s, o, 1, 100));
    s.trimmed = true;
    s.last_trim_ms = 1000;
    assert(!should_trim(cfg, s, o, retained, 500));
    assert(!should_trim(cfg, s, o, retained, 2999));
    assert(should_trim(cfg, s, o, retained, 3000));
    auto owned = std::make_shared<int>(42);
    auto alias = owned;
    unsigned releases = 0;
    auto release = [&](std::shared_ptr<int> & p) { ++releases; p.reset(); };
    assert(!release_exclusive(owned, release));
    assert(*owned == 42 && *alias == 42 && releases == 0);
    alias.reset();
    assert(release_exclusive(owned, release));
    assert(!owned && releases == 1);
    assert(!release_exclusive(owned, release));
}
