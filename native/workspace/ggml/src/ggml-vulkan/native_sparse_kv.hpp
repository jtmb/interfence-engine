#pragma once
// Included inside the owned Vulkan backend; no external private-object casts.
// Explicit single-threaded fixture API only. No automatic model/profile routing.
#include "sparse_kv_ranges.hpp"
#include <map>
#include <functional>

struct strata_sparse_kv_context : ggml_backend_vk_buffer_context {
    uint64_t page=0;
    uint32_t memory_type=0;
    std::set<uint64_t> live;
    std::vector<vk::DeviceMemory> allocations;
    bool poisoned=false;
    bool (*cancel)(void *)=nullptr;
    void * cancel_data=nullptr;
    uint64_t extra_reserve=0;
    uint64_t allocated_bytes=0;
    uint64_t test_object_limit=UINT64_MAX;
    uint64_t test_fault=0,test_after=0;
    std::function<void()> released;
    strata_sparse_kv_context(vk_device dev,vk_buffer buffer,std::string & name) :
        ggml_backend_vk_buffer_context(dev,std::move(buffer),name) {}
};
static void strata_sparse_free(ggml_backend_buffer_t buffer);
static bool strata_sparse_is(ggml_backend_buffer_t buffer) {
    return buffer && buffer->iface.free_buffer==strata_sparse_free;
}
static strata_sparse_kv_context * strata_sparse_context(ggml_backend_buffer_t buffer) {
    if (!strata_sparse_is(buffer)) throw std::invalid_argument("Not an owned sparse cache buffer");
    return static_cast<strata_sparse_kv_context *>(static_cast<ggml_backend_vk_buffer_context *>(buffer->context));
}
static bool strata_sparse_fixture_enabled() {
    const char * flag=std::getenv("STRATA_VK_SPARSE_KV_FIXTURE");
    return flag && std::strcmp(flag,"1")==0;
}
static void strata_sparse_free(ggml_backend_buffer_t buffer) {
    auto * ctx=strata_sparse_context(buffer);auto dev=ctx->dev_buffer->device;
    std::lock_guard<std::recursive_mutex> lock(dev->mutex);
    dev->device.waitIdle();
    dev->buffer_destroy_count.fetch_add(1,std::memory_order_release);
    dev->device.destroyBuffer(ctx->dev_buffer->buffer);ctx->dev_buffer->buffer=nullptr;
    for (auto memory:ctx->allocations) dev->device.freeMemory(memory);
    dev->strata_sparse_memory_objects-=ctx->allocations.size();
    std::fprintf(stderr,"STRATA_SPARSE_BACKING event=retire freed_objects=%zu device_objects=%llu allocated_bytes=%llu\n",ctx->allocations.size(),
        (unsigned long long)dev->strata_sparse_memory_objects,(unsigned long long)ctx->allocated_bytes);
    // Custom owner performed retirement; suppress the ordinary single-allocation destructor.
    ctx->dev_buffer->size=0;if (ctx->released) ctx->released();delete ctx;
}
static void strata_sparse_prepare(strata_sparse_kv_context * ctx,const std::vector<sparse_kv::range> & ranges) {
    auto dev=ctx->dev_buffer->device;
    if (ctx->poisoned) throw std::runtime_error("Unknown sparse growth outcome; retire before retry");
    const auto pages=sparse_kv::missing(ctx->dev_buffer->size,ctx->page,ctx->live,ranges);
    if (pages.empty()) return;
    if (ctx->cancel && ctx->cancel(ctx->cancel_data)) throw std::runtime_error("Sparse growth cancelled before allocation");
    if (pages.size()>4096 || pages.size()*ctx->page>256ULL*1024*1024)
        throw std::runtime_error("Explicit sparse growth transaction safety bound exceeded");
    const auto observation=strata_workspace_observe();
    const uint64_t demand=pages.size()*ctx->page;
    const uint64_t floor=demand+2ULL*1024*1024*1024;
    if (ctx->extra_reserve>UINT64_MAX-floor || !observation.valid ||
            observation.commit_headroom<floor+ctx->extra_reserve || observation.available_ram<floor+ctx->extra_reserve)
        throw std::runtime_error("Sparse growth refused before submission: conservative host headroom unavailable");
    // Fixture adapter is serialized and synchronized before preparation. The
    // normal model path must provide its own lifecycle/admission integration.
    std::lock_guard<std::recursive_mutex> device_lock(dev->mutex);
    const uint64_t device_max=dev->physical_device.getProperties().limits.maxMemoryAllocationCount;
    const uint64_t limit=std::min(sparse_kv::object_limit(device_max),ctx->test_object_limit);
    const auto plan=sparse_kv::plan_backing(ctx->page,pages,dev->strata_sparse_memory_objects,limit);
    auto next_live=ctx->live;next_live.insert(pages.begin(),pages.end());
    ctx->allocations.reserve(ctx->allocations.size()+plan.allocation_bytes.size());
    dev->device.waitIdle();
    if (ctx->cancel && ctx->cancel(ctx->cancel_data)) throw std::runtime_error("Sparse growth cancelled before submission");
    auto handle=dev->compute_queue->handle;
    std::vector<vk::SparseMemoryBind> binds;
    std::vector<vk::DeviceMemory> allocated;
    allocated.reserve(plan.allocation_bytes.size());binds.reserve(pages.size());
    ctx->poisoned=true;
    try {
        for (auto bytes:plan.allocation_bytes) {
            if (ctx->test_fault==1 && allocated.size()==ctx->test_after) throw std::runtime_error("Injected sparse allocation failure");
            vk::MemoryAllocateFlagsInfo flags{vk::MemoryAllocateFlagBits::eDeviceAddress};
            auto memory=dev->device.allocateMemory({bytes,ctx->memory_type,&flags});
            allocated.push_back(memory);ctx->allocations.push_back(memory);ctx->allocated_bytes+=bytes;
            ++dev->strata_sparse_memory_objects;
        }
        for (const auto & b:plan.bindings) binds.push_back({b.page*ctx->page,ctx->page,allocated.at(b.allocation),b.offset,{}});
        vk::SparseBufferMemoryBindInfo bi{ctx->dev_buffer->buffer,uint32_t(binds.size()),binds.data()};
        vk::BindSparseInfo info{};info.bufferBindCount=1;info.pBufferBinds=&bi;
        {
            std::unique_lock<std::mutex> submit_lock;
            if (handle->device_submit_mutex) submit_lock=std::unique_lock<std::mutex>(*handle->device_submit_mutex);
            std::lock_guard<vk_queue_handle> queue_lock(*handle);
            handle->queue.bindSparse(info,{});handle->queue.waitIdle();
        }
        if (ctx->test_fault==2) throw std::runtime_error("Injected sparse post-bind failure");
        // Clear only the new page bindings, never a previously live page.
        uint64_t cleared=0;
        for (const auto & range:plan.zero_ranges) {
            if (ctx->test_fault==3 && cleared==ctx->test_after) throw std::runtime_error("Injected sparse page-zero failure");
            ggml_vk_buffer_memset(ctx->dev_buffer,range.offset,0,range.bytes);++cleared;
        }
    } catch (...) {
        std::fprintf(stderr,"STRATA_SPARSE_BACKING event=poison device_objects=%llu retained_objects=%zu allocated_bytes=%llu\n",
            (unsigned long long)dev->strata_sparse_memory_objects,ctx->allocations.size(),(unsigned long long)ctx->allocated_bytes);
        // Retain all owned allocations after any possibly submitted mutation.
        throw;
    }
    ctx->live.swap(next_live);
    ctx->poisoned=false;
    std::fprintf(stderr,"STRATA_SPARSE_BACKING event=grow new_pages=%zu new_objects=%zu device_objects=%llu object_limit=%llu device_max=%llu backed_bytes=%llu\n",
        pages.size(),allocated.size(),(unsigned long long)dev->strata_sparse_memory_objects,(unsigned long long)limit,
        (unsigned long long)device_max,(unsigned long long)ctx->allocated_bytes);
}
static bool strata_sparse_kv_backing_stats_v1(ggml_backend_t backend,ggml_backend_buffer_t buffer,uint64_t * out,size_t count) {
    if (!strata_sparse_fixture_enabled() || !ggml_backend_is_vk(backend) || !out || count<9) return false;
    auto dev=static_cast<ggml_backend_vk_context *>(backend->context)->device;
    std::lock_guard<std::recursive_mutex> lock(dev->mutex);const uint64_t maximum=dev->physical_device.getProperties().limits.maxMemoryAllocationCount;
    std::fill(out,out+count,0);out[0]=1;out[1]=dev->strata_sparse_memory_objects;out[2]=sparse_kv::object_limit(maximum);out[3]=maximum;out[8]=sparse_kv::backing_chunk_bytes;
    if (buffer) {
        if (!strata_sparse_is(buffer)) return false;auto * ctx=strata_sparse_context(buffer);
        if (ctx->dev_buffer->device!=dev) return false;
        out[4]=ctx->allocations.size();out[5]=ctx->live.size()*ctx->page;out[6]=ctx->allocated_bytes;out[7]=ctx->poisoned;
    }
    return true;
}
static bool strata_sparse_kv_test_policy_v1(ggml_backend_buffer_t buffer,uint64_t limit,uint64_t fault,uint64_t after) {
    const char * flag=std::getenv("STRATA_VK_SPARSE_BATCH_TEST");
    if (!strata_sparse_fixture_enabled() || !flag || std::strcmp(flag,"1") || !strata_sparse_is(buffer) || fault>3 || after>4096) return false;
    auto * ctx=strata_sparse_context(buffer);std::lock_guard<std::recursive_mutex> lock(ctx->dev_buffer->device->mutex);
    if (ctx->poisoned) return false;
    ctx->test_object_limit=limit;ctx->test_fault=fault;ctx->test_after=after;return true;
}
static uint64_t strata_sparse_offset(const ggml_tensor * tensor) {
    return vk_tensor_offset(tensor)+tensor->view_offs;
}
static void strata_sparse_set(ggml_backend_buffer_t buffer,ggml_tensor * tensor,const void * data,size_t offset,size_t bytes) {
    auto * ctx=strata_sparse_context(buffer);strata_sparse_prepare(ctx,{{strata_sparse_offset(tensor)+offset,bytes}});
    ggml_backend_vk_buffer_set_tensor(buffer,tensor,data,offset,bytes);
}
static void strata_sparse_get(ggml_backend_buffer_t buffer,const ggml_tensor * tensor,void * data,size_t offset,size_t bytes) {
    auto * ctx=strata_sparse_context(buffer);strata_sparse_prepare(ctx,{{strata_sparse_offset(tensor)+offset,bytes}});
    ggml_backend_vk_buffer_get_tensor(buffer,tensor,data,offset,bytes);
}
static void strata_sparse_memset(ggml_backend_buffer_t buffer,ggml_tensor * tensor,uint8_t value,size_t offset,size_t bytes) {
    auto * ctx=strata_sparse_context(buffer);strata_sparse_prepare(ctx,{{strata_sparse_offset(tensor)+offset,bytes}});
    ggml_backend_vk_buffer_memset_tensor(buffer,tensor,value,offset,bytes);
}
static void strata_sparse_clear(ggml_backend_buffer_t buffer,uint8_t value) {
    if (value) throw std::invalid_argument("Nonzero lazy cache clear unsupported");
    auto * ctx=strata_sparse_context(buffer);
    if (ctx->poisoned) throw std::runtime_error("Unknown sparse growth outcome; retire before clear");
    ctx->dev_buffer->device->device.waitIdle();
    for (auto page:ctx->live) ggml_vk_buffer_memset(ctx->dev_buffer,page*ctx->page,0,ctx->page);
}
static ggml_backend_buffer_t strata_sparse_kv_create_v1(ggml_backend_t backend,uint64_t capacity) {
    if (!strata_sparse_fixture_enabled() || !ggml_backend_is_vk(backend) || !capacity || capacity>256ULL*1024*1024) return nullptr;
    ggml_backend_synchronize(backend);auto * native=static_cast<ggml_backend_vk_context *>(backend->context);auto dev=native->device;
    const auto features=dev->physical_device.getFeatures();
    const auto queues=dev->physical_device.getQueueFamilyProperties();
    if (!features.sparseBinding || !features.sparseResidencyBuffer || !dev->buffer_device_address ||
        !(queues.at(dev->compute_queue->queue_family_index).queueFlags&vk::QueueFlagBits::eSparseBinding)) return nullptr;
    std::lock_guard<std::recursive_mutex> lock(dev->mutex);
    auto b=std::make_shared<vk_buffer_struct>();
    b->buffer=dev->device.createBuffer({vk::BufferCreateFlagBits::eSparseBinding|vk::BufferCreateFlagBits::eSparseResidency,
        capacity,vk::BufferUsageFlagBits::eStorageBuffer|vk::BufferUsageFlagBits::eTransferSrc|vk::BufferUsageFlagBits::eTransferDst|vk::BufferUsageFlagBits::eShaderDeviceAddress,vk::SharingMode::eExclusive});
    const auto req=dev->device.getBufferMemoryRequirements(b->buffer);
    if (req.size!=capacity || capacity%req.alignment) {dev->device.destroyBuffer(b->buffer);return nullptr;}
    const auto properties=dev->physical_device.getMemoryProperties();uint32_t type=UINT32_MAX;
    for (uint32_t i=0;i<properties.memoryTypeCount;++i) if ((req.memoryTypeBits&(1u<<i)) &&
        (properties.memoryTypes[i].propertyFlags&vk::MemoryPropertyFlagBits::eDeviceLocal) &&
        !(properties.memoryTypes[i].propertyFlags&vk::MemoryPropertyFlagBits::eHostVisible)) {type=i;break;}
    if (type==UINT32_MAX) {dev->device.destroyBuffer(b->buffer);return nullptr;}
    // Device-local non-host-visible allocation keeps GPU placement but avoids a
    // fictitious contiguous CPU mapping of separate sparse allocations.
    b->device=dev;b->size=capacity;b->ptr=nullptr;b->memory_property_flags=properties.memoryTypes[type].propertyFlags;
    b->bda_addr=dev->device.getBufferAddress({b->buffer});
    auto name=dev->name;auto * context=new strata_sparse_kv_context(dev,b,name);context->page=req.alignment;context->memory_type=type;
    auto iface=ggml_backend_vk_buffer_interface;iface.free_buffer=strata_sparse_free;iface.set_tensor=strata_sparse_set;
    iface.get_tensor=strata_sparse_get;iface.memset_tensor=strata_sparse_memset;iface.clear=strata_sparse_clear;
    // No unimplemented I/O route may bypass sparse coverage.
    iface.set_tensor_2d=nullptr;iface.get_tensor_2d=nullptr;iface.cpy_tensor=nullptr;
    return ggml_backend_buffer_init(&dev->buffer_type,iface,static_cast<ggml_backend_vk_buffer_context *>(context),capacity);
}
static bool strata_sparse_kv_stats_v1(ggml_backend_buffer_t buffer,uint64_t * values,size_t count) {
    if (!buffer || !ggml_backend_buffer_is_vk(buffer) || !values || count<6) return false;
    auto * base=static_cast<ggml_backend_vk_buffer_context *>(buffer->context);
    values[0]=buffer->size;values[1]=buffer->size;values[2]=65536;
    if (strata_sparse_is(buffer)) {auto * ctx=strata_sparse_context(buffer);values[1]=ctx->live.size()*ctx->page;values[2]=ctx->page;}
    values[3]=uint64_t(base->dev_buffer->bda_addr);values[4]=uint32_t(base->dev_buffer->memory_property_flags);
    values[5]=strata_sparse_is(buffer);return true;
}
static bool strata_sparse_kv_cover_v1(ggml_backend_t backend,ggml_backend_buffer_t buffer,uint64_t offset,uint64_t bytes) {
    if (!strata_sparse_fixture_enabled() || !ggml_backend_is_vk(backend) || !buffer) return false;
    try {
        if (offset>buffer->size || bytes>buffer->size-offset) return false;
        if (strata_sparse_is(buffer)) {
            auto * ctx=strata_sparse_context(buffer);
            if (ctx->dev_buffer->device!=static_cast<ggml_backend_vk_context *>(backend->context)->device) return false;
            ggml_backend_synchronize(backend);strata_sparse_prepare(ctx,{{offset,bytes}});
        }
        return true;
    } catch (const std::exception & error) {std::fprintf(stderr,"STRATA_SPARSE_KV_COVER_REFUSED %s\n",error.what());return false;}
}
static bool strata_sparse_graph_prepare(ggml_backend_t backend,ggml_cgraph * graph) {
    if (!strata_sparse_fixture_enabled() || !ggml_backend_is_vk(backend) || !graph) return false;
    ggml_backend_synchronize(backend);
    try {
        std::map<strata_sparse_kv_context *,std::vector<sparse_kv::range>> requests;
        auto cover=[&](const ggml_tensor * t) {
            if (t && strata_sparse_is(t->buffer)) requests[strata_sparse_context(t->buffer)].push_back({strata_sparse_offset(t),ggml_nbytes(t)});
        };
        for (int i=0;i<graph->n_nodes;++i) {
            auto * node=graph->nodes[i];
            if (node->op==GGML_OP_VIEW || node->op==GGML_OP_RESHAPE || node->op==GGML_OP_PERMUTE || node->op==GGML_OP_TRANSPOSE || node->op==GGML_OP_NONE) continue;
            if ((node->op==GGML_OP_SET_ROWS || node->op==GGML_OP_GET_ROWS)) {
                auto * cache=node->op==GGML_OP_SET_ROWS?node->src[2]:node->src[0];auto * ids=node->src[1];
                if (cache) {
                    if (cache->ne[2]!=1 || cache->ne[3]!=1 || ids->op!=GGML_OP_NONE ||
                            (ids->type!=GGML_TYPE_I64 && ids->type!=GGML_TYPE_I32) || ggml_nbytes(ids)>1024*1024 || !ggml_is_contiguous(ids)) return false;
                    std::vector<int64_t> rows(ggml_nelements(ids));
                    if (ids->type==GGML_TYPE_I64) ggml_backend_tensor_get(ids,rows.data(),0,ggml_nbytes(ids));
                    else {std::vector<int32_t> narrow(rows.size());ggml_backend_tensor_get(ids,narrow.data(),0,ggml_nbytes(ids));std::copy(narrow.begin(),narrow.end(),rows.begin());}
                    auto * ctx=strata_sparse_is(cache->buffer)?strata_sparse_context(cache->buffer):nullptr;
                    for (auto row:rows) {
                        if (row<0 || row>=cache->ne[1]) return false;
                        if (ctx) requests[ctx].push_back({strata_sparse_offset(cache)+uint64_t(row)*cache->nb[1],ggml_row_size(cache->type,cache->ne[0])});
                    }
                    if (node->op==GGML_OP_SET_ROWS) cover(node->src[0]);else cover(node);
                    continue;
                }
            }
            cover(node);for (auto * src:node->src) cover(src);
        }
        // Validate ALL ranges before any backing mutation, then admit/zero each
        // context's growth. The fixture supports one owned backend/stream only.
        for (const auto & r:requests) {
            if (r.first->dev_buffer->device!=static_cast<ggml_backend_vk_context *>(backend->context)->device) return false;
            sparse_kv::missing(r.first->dev_buffer->size,r.first->page,r.first->live,r.second);
        }
        for (auto & r:requests) strata_sparse_prepare(r.first,r.second);
        return true;
    } catch (const std::exception & error) {std::fprintf(stderr,"STRATA_SPARSE_KV_REFUSED %s\n",error.what());return false;}
}
static bool strata_sparse_kv_graph_v1(ggml_backend_t backend,ggml_cgraph * graph) {
    return strata_sparse_graph_prepare(backend,graph) && ggml_backend_graph_compute(backend,graph)==GGML_STATUS_SUCCESS;
}
