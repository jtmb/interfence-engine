#pragma once
#include <cstdint>
#include <set>
#include <stdexcept>
#include <vector>

namespace sparse_kv {
struct range { uint64_t offset, bytes; };
constexpr uint64_t backing_chunk_bytes=16ULL*1024*1024;
constexpr uint64_t backing_object_cap=256;
struct page_binding { uint64_t page, allocation, offset; };
struct backing_plan {
    std::vector<uint64_t> allocation_bytes;
    std::vector<page_binding> bindings;
    std::vector<range> zero_ranges;
};
inline uint64_t object_limit(uint64_t device_limit) {
    // Sparse ownership only; this does not count other native/driver allocations.
    return device_limit/4<backing_object_cap?device_limit/4:backing_object_cap;
}
inline backing_plan plan_backing(uint64_t page,const std::vector<uint64_t> & pages,uint64_t owned,uint64_t limit) {
    if (!page || page>backing_chunk_bytes || backing_chunk_bytes%page) throw std::invalid_argument("Unsupported sparse allocation alignment");
    const uint64_t per_object=backing_chunk_bytes/page;
    const uint64_t objects=pages.size()/per_object+(pages.size()%per_object!=0);
    if (owned>limit || objects>limit-owned) throw std::runtime_error("Sparse allocation-object budget refused before mutation");
    backing_plan result;
    for (size_t i=0;i<pages.size();++i) {
        if (pages[i]>=UINT64_MAX/page || (i && pages[i]<=pages[i-1])) throw std::invalid_argument("Sparse pages must be ordered and unique");
        if (i%per_object==0) {
            const uint64_t remaining=pages.size()-i;
            result.allocation_bytes.push_back((remaining<per_object?remaining:per_object)*page);
        }
        result.bindings.push_back({pages[i],i/per_object,(i%per_object)*page});
        if (i && pages[i]==pages[i-1]+1) result.zero_ranges.back().bytes+=page;
        else result.zero_ranges.push_back({pages[i]*page,page});
    }
    return result;
}
inline std::vector<uint64_t> missing(uint64_t capacity,uint64_t page,const std::set<uint64_t> & live,
                                     const std::vector<range> & ranges) {
    if (!page || !capacity || capacity%page) throw std::invalid_argument("Invalid sparse layout");
    std::set<uint64_t> wanted;
    for (const auto & r:ranges) {
        if (r.offset>capacity || r.bytes>capacity-r.offset) throw std::out_of_range("Sparse KV access exceeds capacity");
        if (!r.bytes) continue;
        const auto end=(r.offset+r.bytes-1)/page;
        for (auto p=r.offset/page;p<=end;++p) if (!live.count(p)) wanted.insert(p);
    }
    return {wanted.begin(),wanted.end()};
}
}
