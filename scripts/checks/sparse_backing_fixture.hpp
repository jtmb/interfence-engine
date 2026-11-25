#pragma once
#include <array>

static void strata_sparse_batch_checks(ggml_backend_t backend,ggml_backend_reg_t registry,create_fn create,cover_fn cover,stats_fn stats) {
    using backing_fn=bool (*)(ggml_backend_t,ggml_backend_buffer_t,uint64_t *,size_t);
    using test_fn=bool (*)(ggml_backend_buffer_t,uint64_t,uint64_t,uint64_t);
    using policy_fn=bool (*)(ggml_backend_buffer_t,bool (*)(void *),void *,uint64_t);
    auto backing=reinterpret_cast<backing_fn>(ggml_backend_reg_get_proc_address(registry,"strata_sparse_kv_backing_stats_v1"));
    auto test=reinterpret_cast<test_fn>(ggml_backend_reg_get_proc_address(registry,"strata_sparse_kv_test_policy_v1"));
    auto policy=reinterpret_cast<policy_fn>(ggml_backend_reg_get_proc_address(registry,"strata_sparse_kv_policy_v1"));
    require(backing && test && policy,"Batched backing fixture APIs unavailable");
    struct owned {
        std::vector<ggml_backend_buffer_t> buffers;
        ggml_context * meta=nullptr;
        ~owned() {for (auto b:buffers) if (b) ggml_backend_buffer_free(b);if (meta) ggml_free(meta);}
    } own;
    own.buffers.reserve(4);
    auto snapshot=[&](ggml_backend_buffer_t b) {std::array<uint64_t,9> v{};require(backing(backend,b,v.data(),v.size()),"Backing ledger unavailable");return v;};
    const auto initial=snapshot(nullptr);require(initial[0]==1 && initial[8]==16*1024*1024,"Backing policy ABI differs");
    constexpr uint64_t capacity=256ULL*1024*1024,growth=36ULL*1024*1024;
    auto make=[&]() {auto b=create(backend,capacity);require(b,"Batch test sparse create failed");own.buffers.push_back(b);return b;};
    auto primary=make();uint64_t info[6]{};require(stats(primary,info,6) && info[2]==65536,"Batch test page geometry differs");
    require(cover(backend,primary,0,info[2]),"Initial page bind failed");const auto first=snapshot(primary);
    own.meta=ggml_init({1024*1024,nullptr,true});require(own.meta,"Batch test tensor metadata failed");
    auto tensor=ggml_new_tensor_1d(own.meta,GGML_TYPE_F32,capacity/4);
    require(ggml_backend_tensor_alloc(primary,tensor,ggml_backend_buffer_get_base(primary))==GGML_STATUS_SUCCESS,"Batch test tensor bind failed");
    std::vector<float> marker(256);for (size_t i=0;i<marker.size();++i) marker[i]=float(int(i%31)-15)/64;
    ggml_backend_tensor_set(tensor,marker.data(),0,marker.size()*4);
    require(cover(backend,primary,0,growth),"Batched contiguous growth failed");auto grown=snapshot(primary);
    require(grown[4]==first[4]+3 && grown[5]==growth && grown[6]==growth && !grown[7],"Batched exact backing/object count differs");
    std::vector<float> data(1024*1024);
    for (uint64_t offset=0;offset<growth;offset+=data.size()*4) {
        const size_t bytes=std::min<uint64_t>(data.size()*4,growth-offset);ggml_backend_tensor_get(tensor,data.data(),offset,bytes);
        for (size_t i=0;i<bytes/4;++i) require(data[i]==(offset==0 && i<marker.size()?marker[i]:0),"Growth erased live bytes or new pages not zero");
    }
    require(cover(backend,primary,123,65536) && snapshot(primary)==grown,"Overlap allocated or rewrote backing");
    require(test(primary,grown[1],0,0),"Lower-only object test policy failed");
    require(!cover(backend,primary,48*1024*1024,65536) && snapshot(primary)==grown,"Object admission refusal mutated state/ledger");
    require(test(primary,UINT64_MAX,0,0),"Object policy reset failed");
    require(policy(primary,[](void *) {return true;},nullptr,0),"Cancel policy installation failed");
    require(!cover(backend,primary,80*1024*1024,65536) && snapshot(primary)==grown,"Cancellation mutated backing/poison/objects");
    require(policy(primary,nullptr,nullptr,0) && cover(backend,primary,80*1024*1024,65536),"Clean owner did not grow after cancellation");
    require(cover(backend,primary,capacity-65536,65536),"Disjoint page-offset binding failed");
    std::vector<float> tail(16384,1);ggml_backend_tensor_get(tensor,tail.data(),capacity-65536,65536);
    require(std::all_of(tail.begin(),tail.end(),[](float x) {return x==0;}),"Disjoint new page not zero");
    for (uint64_t fault=1;fault<=3;++fault) {
        const auto before=snapshot(nullptr);auto b=make();
        require(cover(backend,b,8*1024*1024,65536),"Fault-test live page preparation failed");const auto live=snapshot(b);
        require(test(b,UINT64_MAX,fault,1),"Fault injection not installed");
        require(!cover(backend,b,0,growth),"Injected failure was not refused");const auto poisoned=snapshot(b);
        require(poisoned[7] && poisoned[5]==live[5] && poisoned[4]>live[4] && poisoned[6]>live[6],"Failure lost retained allocation/poison/live-page evidence");
        require(!cover(backend,b,8*1024*1024,65536) && snapshot(b)==poisoned,"Poisoned owner retried or mutated");
        require(!test(b,UINT64_MAX,0,0),"Poisoned owner test reset accepted");
        bool clear_refused=false;try {ggml_backend_buffer_clear(b,0);} catch (const std::exception &) {clear_refused=true;}
        require(clear_refused,"Poisoned owner cleared state");
        ggml_backend_buffer_free(b);own.buffers.back()=nullptr;
        require(snapshot(nullptr)[1]==before[1],"Exact buffer retirement did not return owned object count");
        std::fprintf(stderr,"SPARSE_BATCH_TEST fault=%llu retained_objects=%llu retained_bytes=%llu poison_retry_refused=1 retirement_count_restored=1\n",
            (unsigned long long)fault,(unsigned long long)poisoned[4],(unsigned long long)poisoned[6]);
    }
    ggml_backend_buffer_free(primary);own.buffers[0]=nullptr;
    require(snapshot(nullptr)[1]==initial[1],"Aggregate sparse object ledger did not retire exactly");
    std::fprintf(stderr,"SPARSE_BATCH_TEST passed=1 exact_growth_bytes=%llu allocation_objects=4 live_data_preserved=1 new_pages_zero=1 cancellation_refused=1 object_budget_refused=1 poison_cases=3 aggregate_retirement_verified=1\n",(unsigned long long)growth);
}
