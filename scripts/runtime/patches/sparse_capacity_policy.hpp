#pragma once
#include <cstdint>
#include <stdexcept>

namespace sparse_capacity {
// Capacity and backing are distinct. Never evict a live prefix or silently cap
// capacity on allocation failure; the runtime adapter must guard before use.
inline uint64_t grow(uint64_t capacity, uint64_t backed, uint64_t required, uint64_t page) {
    if (!page || !capacity || capacity % page || backed % page || backed > capacity || required > capacity)
        throw std::invalid_argument("Invalid sparse capacity/coverage metadata");
    const uint64_t rounded = required / page + (required % page != 0);
    const uint64_t target = rounded * page;
    return target > backed ? target : backed;
}
}
