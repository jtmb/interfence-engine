#include "sparse_kv_ranges.hpp"
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
int main() {
    using namespace sparse_kv;
    assert((missing(1024,64,{},{{0,1},{1023,1}})==std::vector<uint64_t>{0,15}));
    assert((missing(1024,64,{0},{{1,128},{64,64}})==std::vector<uint64_t>{1,2}));
    assert(missing(1024,64,{0},{{0,64},{1024,0}}).empty());
    assert((missing(1024,64,{0},{{256,1}})==std::vector<uint64_t>{4}));
    for (auto r:std::vector<range>{{1024,1},{1025,0},{1023,2},{UINT64_MAX,2}}) {
        bool refused=false;try {missing(1024,64,{}, {r});} catch (const std::exception &) {refused=true;}assert(refused);
    }
    assert(object_limit(4096)==256 && object_limit(512)==128 && object_limit(3)==0);
    auto plan=plan_backing(65536,{0,1,400,999},0,1);
    assert(plan.allocation_bytes==std::vector<uint64_t>{4*65536});
    assert(plan.bindings.size()==4 && plan.bindings[3].page==999 && plan.bindings[3].offset==3*65536);
    assert(plan.zero_ranges.size()==3 && plan.zero_ranges[0].bytes==2*65536);
    std::vector<uint64_t> distant;for (uint64_t i=0;i<4096;++i) distant.push_back(i+1);
    plan=plan_backing(65536,distant,240,256);
    assert(plan.allocation_bytes.size()==16 && plan.zero_ranges.size()==1 && plan.zero_ranges[0].bytes==256ULL*1024*1024);
    for (size_t i=0;i<plan.bindings.size();++i) {
        const auto & b=plan.bindings[i];assert(b.page==i+1 && b.offset<plan.allocation_bytes[b.allocation] && b.offset%65536==0);
    }
    // Plan exactly the missing pages. Existing data never enters a zero range.
    std::set<uint64_t> live{0,3};plan=plan_backing(64,missing(1024,64,live,{{0,320}}),0,1);
    assert(plan.bindings.size()==3 && plan.zero_ranges.size()==2);
    assert(plan.zero_ranges[0].offset==64 && plan.zero_ranges[0].bytes==128 && plan.zero_ranges[1].offset==256);
    for (auto pages:std::vector<std::vector<uint64_t>>{{2,1},{1,1},{UINT64_MAX}}) {
        bool refused=false;try {plan_backing(64,pages,0,1);} catch (const std::exception &) {refused=true;}assert(refused);
    }
    for (auto pair:std::vector<std::pair<uint64_t,uint64_t>>{{241,256},{257,256},{0,0}}) {
        bool refused=false;try {plan_backing(65536,distant,pair.first,pair.second);} catch (const std::exception &) {refused=true;}assert(refused);
    }
    bool refused=false;try {plan_backing(3,{0},0,1);} catch (const std::exception &) {refused=true;}assert(refused);
}
