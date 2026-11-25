#pragma once
// Owned buffer-type handle; buffers retain the backend's normal type identity.
struct strata_sparse_type_owner {
    ggml_backend_t backend;
    ggml_backend_buffer_type_t original;
    ggml_backend_buffer_type type{};
    size_t live=0;
    size_t virtual_bytes=0;
    size_t virtual_limit=256ULL*1024*1024;
    std::string name;
};
static bool strata_sparse_kv_capabilities_v1(ggml_backend_t backend,uint64_t * out,size_t count) {
    if (!strata_sparse_fixture_enabled() || !ggml_backend_is_vk(backend) || !out || count<6) return false;
    auto dev=static_cast<ggml_backend_vk_context *>(backend->context)->device;
    const auto features=dev->physical_device.getFeatures();const auto queues=dev->physical_device.getQueueFamilyProperties();
    if (!features.sparseBinding || !features.sparseResidencyBuffer || !dev->buffer_device_address ||
            !(queues.at(dev->compute_queue->queue_family_index).queueFlags&vk::QueueFlagBits::eSparseBinding)) return false;
    const auto memory=dev->physical_device.getMemoryProperties();bool supported=false;
    for (uint32_t i=0;i<memory.memoryTypeCount;++i) {
        auto flags=memory.memoryTypes[i].propertyFlags;
        if ((flags&vk::MemoryPropertyFlagBits::eDeviceLocal) && !(flags&vk::MemoryPropertyFlagBits::eHostVisible)) supported=true;
    }
    if (!supported) return false;
    out[0]=1;out[1]=256ULL*1024*1024;out[2]=2ULL*1024*1024*1024;out[3]=out[2];out[4]=7;out[5]=1;
    return true;
}
static strata_sparse_type_owner * strata_sparse_type(ggml_backend_buffer_type_t type) {
    return static_cast<strata_sparse_type_owner *>(type->context);
}
static ggml_backend_buffer_t strata_sparse_type_alloc(ggml_backend_buffer_type_t type,size_t bytes) {
    auto * owner=strata_sparse_type(type);
    if (!bytes || bytes>256ULL*1024*1024 || bytes>owner->virtual_limit-owner->virtual_bytes) return nullptr;
    const size_t size=(bytes+65535)/65536*65536;
    if (size>owner->virtual_limit-owner->virtual_bytes) return nullptr;
    auto buffer=strata_sparse_kv_create_v1(owner->backend,size);
    if (buffer) {
        strata_sparse_context(buffer)->released=[owner,size]() {--owner->live;owner->virtual_bytes-=size;};
        ++owner->live;owner->virtual_bytes+=size;
    }
    return buffer;
}
static ggml_backend_buffer_type_t strata_sparse_make_type(ggml_backend_t backend,size_t limit) {
    uint64_t caps[6];if (!strata_sparse_kv_capabilities_v1(backend,caps,6)) return nullptr;
    auto * owner=new strata_sparse_type_owner();owner->backend=backend;owner->virtual_limit=limit;
    owner->original=ggml_backend_get_default_buffer_type(backend);owner->name=std::string(ggml_backend_buft_name(owner->original))+"-SparseCache";
    owner->type.device=ggml_backend_buft_get_device(owner->original);owner->type.context=owner;
    auto & iface=owner->type.iface;
    iface.get_name=[](ggml_backend_buffer_type_t t) {return strata_sparse_type(t)->name.c_str();};
    iface.alloc_buffer=strata_sparse_type_alloc;
    iface.get_alignment=[](ggml_backend_buffer_type_t t) {return ggml_backend_buft_get_alignment(strata_sparse_type(t)->original);};
    iface.get_max_size=[](ggml_backend_buffer_type_t) {return size_t(256ULL*1024*1024);};
    iface.get_alloc_size=[](ggml_backend_buffer_type_t t,const ggml_tensor * tensor) {return ggml_backend_buft_get_alloc_size(strata_sparse_type(t)->original,tensor);};
    iface.is_host=[](ggml_backend_buffer_type_t) {return false;};
    return &owner->type;
}
static ggml_backend_buffer_type_t strata_sparse_kv_buffer_type_v1(ggml_backend_t backend) {
    return strata_sparse_make_type(backend,256ULL*1024*1024);
}
static bool strata_sparse_kv_capabilities_v2(ggml_backend_t backend,uint64_t * out,size_t count) {
    if (count<7 || !strata_sparse_kv_capabilities_v1(backend,out,count)) return false;
    out[0]=2;out[1]=2ULL*1024*1024*1024;out[6]=256ULL*1024*1024;return true;
}
static ggml_backend_buffer_type_t strata_sparse_kv_buffer_type_v2(ggml_backend_t backend,uint64_t limit) {
    const char * flag=std::getenv("STRATA_VK_SPARSE_LARGE_FIXTURE");uint64_t caps[7];
    if (!flag || std::strcmp(flag,"1")!=0 || !strata_sparse_kv_capabilities_v2(backend,caps,7) || !limit || limit>caps[1]) return nullptr;
    return strata_sparse_make_type(backend,size_t(limit));
}
static void strata_sparse_set_abort_callback(ggml_backend_t backend,bool (*cancel)(void *),void * data) {
    if (!strata_sparse_fixture_enabled() || !ggml_backend_is_vk(backend)) return;
    auto * ctx=static_cast<ggml_backend_vk_context *>(backend->context);
    ctx->strata_abort_callback=cancel;ctx->strata_abort_data=data;
}
static bool strata_sparse_kv_buffer_type_free_v1(ggml_backend_buffer_type_t type) {
    if (!strata_sparse_fixture_enabled() || !type || type->iface.alloc_buffer!=strata_sparse_type_alloc) return false;
    auto * owner=strata_sparse_type(type);if (owner->live) return false;delete owner;return true;
}
static bool strata_sparse_kv_policy_v1(ggml_backend_buffer_t buffer,bool (*cancel)(void *),void * data,uint64_t extra_reserve) {
    if (!strata_sparse_fixture_enabled() || !strata_sparse_is(buffer)) return false;
    auto * ctx=strata_sparse_context(buffer);if (ctx->poisoned) return false;
    ctx->cancel=cancel;ctx->cancel_data=data;ctx->extra_reserve=extra_reserve;return true;
}
static ggml_status strata_sparse_cache_admit(ggml_backend_t backend,ggml_cgraph * graph) {
    std::set<strata_sparse_kv_context *> caches;
    auto collect=[&](const ggml_tensor * t) {if (t && strata_sparse_is(t->buffer)) caches.insert(strata_sparse_context(t->buffer));};
    for (int i=0;i<graph->n_nodes;++i) {collect(graph->nodes[i]);for (auto * t:graph->nodes[i]->src) collect(t);}
    if (caches.empty()) return GGML_STATUS_SUCCESS;
    if (!strata_sparse_fixture_enabled()) return GGML_STATUS_FAILED;
    auto * backend_ctx=static_cast<ggml_backend_vk_context *>(backend->context);
    if (backend_ctx->strata_abort_callback && backend_ctx->strata_abort_callback(backend_ctx->strata_abort_data)) return GGML_STATUS_ABORTED;
    for (auto * ctx:caches) if (ctx->cancel && ctx->cancel(ctx->cancel_data)) return GGML_STATUS_ABORTED;
    if (!strata_sparse_graph_prepare(backend,graph)) return GGML_STATUS_ALLOC_FAILED;
    for (auto * ctx:caches) if (ctx->cancel && ctx->cancel(ctx->cancel_data)) return GGML_STATUS_ABORTED;
    if (backend_ctx->strata_abort_callback && backend_ctx->strata_abort_callback(backend_ctx->strata_abort_data)) return GGML_STATUS_ABORTED;
    return GGML_STATUS_SUCCESS;
}
