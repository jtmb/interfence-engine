#pragma once

// Included only inside the reviewed Vulkan backend after its native declarations.
// Never reinterpret an installed DLL's private C++ objects from another module.
#include "native_workspace_policy.hpp"
#include <array>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#ifdef _WIN32
#include <windows.h>
#include <psapi.h>
#endif

static native_workspace::observation strata_workspace_observe() {
    native_workspace::observation out;
#ifdef _WIN32
    PERFORMANCE_INFORMATION perf{};
    perf.cb = sizeof(perf);
    PROCESS_MEMORY_COUNTERS_EX process{};
    process.cb = sizeof(process);
    MEMORYSTATUSEX memory{};
    memory.dwLength = sizeof(memory);
    const auto kernel = GetModuleHandleW(L"kernel32.dll");
    using get_perf_t = BOOL (WINAPI *)(PPERFORMANCE_INFORMATION, DWORD);
    using get_process_t = BOOL (WINAPI *)(HANDLE, PPROCESS_MEMORY_COUNTERS, DWORD);
    const auto get_perf = reinterpret_cast<get_perf_t>(GetProcAddress(kernel, "K32GetPerformanceInfo"));
    const auto get_process = reinterpret_cast<get_process_t>(GetProcAddress(kernel, "K32GetProcessMemoryInfo"));
    if (get_perf && get_process && GlobalMemoryStatusEx(&memory) &&
        get_perf(&perf, sizeof(perf)) && perf.CommitLimit >= perf.CommitTotal && perf.PageSize &&
        get_process(GetCurrentProcess(), reinterpret_cast<PPROCESS_MEMORY_COUNTERS>(&process), sizeof(process))) {
        out.valid = true;
        out.available_ram = memory.ullAvailPhys;
        out.commit_headroom = (perf.CommitLimit-perf.CommitTotal)*perf.PageSize;
        out.commit_limit = perf.CommitLimit*perf.PageSize;
        out.private_commit = process.PrivateUsage;
    }
#endif
    return out;
}

static native_workspace::config strata_workspace_config() {
    native_workspace::config cfg;
    const char * text = std::getenv("STRATA_VK_WORKSPACE_MODE");
    if (text && std::strcmp(text, "measure") == 0) cfg.operation = native_workspace::mode::measure;
    if (text && std::strcmp(text, "adaptive") == 0) cfg.operation = native_workspace::mode::adaptive;
    return cfg;
}

static uint64_t strata_workspace_clock_ms() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}

static uint64_t strata_workspace_bytes(ggml_backend_vk_context * ctx) {
    const vk_buffer * buffers[] = {&ctx->prealloc_x, &ctx->prealloc_y, &ctx->prealloc_split_k,
        &ctx->prealloc_add_rms_partials, &ctx->sync_staging, &ctx->device->sync_staging};
    uint64_t total = 0;
    std::array<uint64_t, 6> seen{};
    size_t count = 0;
    for (const auto slot : buffers) {
        if (!*slot) continue;
        bool duplicate = false;
        for (size_t i = 0; i < count; ++i) duplicate |= seen[i] == (*slot)->workspace_allocation_id;
        if (!duplicate) {
            seen[count++] = (*slot)->workspace_allocation_id;
            total += (*slot)->workspace_allocation_bytes;
        }
    }
    return total;
}

// Caller is the backend's serialized synchronize wrapper, after graph cleanup.
// The device lock excludes synchronous device-staging reads/uploads in other contexts.
static bool strata_workspace_checkpoint(ggml_backend_vk_context * ctx, bool explicit_request,
                                        uint64_t * output = nullptr, size_t output_count = 0) {
    static const auto cfg = strata_workspace_config();
    if (cfg.operation == native_workspace::mode::disabled) return false;
    if (!ctx->compute_ctx.expired() || !ctx->transfer_ctx.expired() || ctx->submit_pending) return false;
    std::lock_guard<std::recursive_mutex> lock(ctx->device->mutex);
    auto & state = ctx->workspace_control_state;
    static std::atomic<uint64_t> next_context{1};
    if (!state.context_id) state.context_id = next_context.fetch_add(1);
    const auto before = strata_workspace_observe();
    const auto now = strata_workspace_clock_ms();
    const uint64_t retained = strata_workspace_bytes(ctx);
    const bool trim = native_workspace::should_trim(cfg, state, before, retained, now, explicit_request);
    const bool log = trim || retained != state.last_retained || !state.events || now-state.last_log_ms >= 1000;
    // Bounded per-context diagnostics, not an inference/log-size kill policy.
    const bool emit = log && state.events < 4096;
    if (emit) {
        const char * names[] = {"scratch_x", "scratch_y", "scratch_split_k", "scratch_partials", "context_staging", "device_staging"};
        const vk_buffer * slots[] = {&ctx->prealloc_x, &ctx->prealloc_y, &ctx->prealloc_split_k,
            &ctx->prealloc_add_rms_partials, &ctx->sync_staging, &ctx->device->sync_staging};
        for (size_t i = 0; i < 6; ++i) {
            const auto & b = *slots[i];
            if (!b || !b->workspace_allocation_bytes) continue;
            std::fprintf(stderr, "STRATA_WORKSPACE_V1 {\"event\":\"retained\",\"context\":%llu,\"kind\":\"%s\",\"allocation_id\":%llu,\"requested_bytes\":%llu,\"allocation_bytes\":%llu,\"memory_type\":%u,\"heap\":%u,\"flags\":%u,\"imported\":%s,\"owners\":%ld}\n",
                (unsigned long long) state.context_id, names[i], (unsigned long long) b->workspace_allocation_id,
                (unsigned long long) b->size, (unsigned long long) b->workspace_allocation_bytes,
                b->workspace_memory_type, b->workspace_heap,
                (unsigned) static_cast<VkMemoryPropertyFlags>(b->memory_property_flags),
                b->workspace_imported ? "true" : "false", (long) b.use_count());
        }
    }
    unsigned released = 0;
    bool deferred_flush_attempted = false;
    bool deferred_flush_completed = false;
    bool descriptor_reset_attempted = false;
    bool descriptor_reset_completed = false;
    uint64_t retired_descriptor_sets = 0;
    if (trim) {
        auto release = [&](vk_buffer & b) {
            if (b && b->workspace_allocation_bytes && !b->workspace_imported && native_workspace::release_exclusive(b,
                    [](vk_buffer & value) { ggml_vk_destroy_buffer(value); })) ++released;
        };
        release(ctx->prealloc_x);
        release(ctx->prealloc_y);
        release(ctx->prealloc_split_k);
        release(ctx->prealloc_add_rms_partials);
        release(ctx->sync_staging);
        release(ctx->device->sync_staging);
        if (!ctx->prealloc_x) ctx->prealloc_size_x = 0;
        if (!ctx->prealloc_y) ctx->prealloc_size_y = 0;
        if (!ctx->prealloc_split_k) ctx->prealloc_size_split_k = 0;
        // Preserve partials' required size so next graph's normal allocation rebuilds it.
        ctx->prealloc_y_last_pipeline_used = nullptr;
        ctx->prealloc_y_last_tensor_used = nullptr;
        ctx->prealloc_y_last_k_padded = false;
        for (auto & bindings : ctx->descriptor_set_bindings) bindings.clear();
        if (released) {
            state.trimmed = true;
            state.last_trim_ms = now;
            const char * reset_descriptors = std::getenv("STRATA_VK_WORKSPACE_RESET_DESCRIPTORS");
            if (reset_descriptors && std::strcmp(reset_descriptors, "1") == 0 &&
                ctx->descriptor_set_idx == 0 && ctx->pipeline_descriptor_set_requirements == 0 &&
                ctx->tensor_ctxs.empty() && ctx->gc.contexts.empty()) {
                // Graph cleanup has reset this context's command buffers and
                // synchronization has completed its submissions. Drop only its
                // reusable descriptor allocations, retaining pools/layouts/fences
                // and every persistent tensor. The ordinary allocator rebuilds
                // sets and bindings on the next graph; no full backend cleanup.
                descriptor_reset_attempted = true;
                retired_descriptor_sets = ctx->descriptor_sets.size();
                for (const auto & pool : ctx->descriptor_pools) {
                    ctx->device->device.resetDescriptorPool(pool, {});
                }
                ctx->descriptor_sets.clear();
                ctx->descriptor_set_bindings.clear();
                ctx->descriptor_set_idx = 0;
                ctx->pipeline_descriptor_set_requirements = 0;
                ctx->descriptor_set_bindings_destroy_count = ctx->device->buffer_destroy_count.load(std::memory_order_acquire);
                descriptor_reset_completed = true;
            }
            const char * flush = std::getenv("STRATA_VK_WORKSPACE_FLUSH_DEFERRED");
            if (flush && std::strcmp(flush, "1") == 0) {
                // Opt-in adapter for observed deferred driver frees. This runs
                // only after quiescent/exclusive workspace release under the
                // native device mutex. No VkDeviceMemory or model data changes.
                deferred_flush_attempted = true;
                try {
                    const auto temporary = ctx->device->device.createBuffer(
                        {{}, 256, vk::BufferUsageFlagBits::eTransferDst, vk::SharingMode::eExclusive});
                    ctx->device->device.destroyBuffer(temporary);
                    deferred_flush_completed = true;
                } catch (const std::exception &) {
                    // Nonessential progress hint; report failure without changing
                    // emergency guards or destroying/restarting the backend.
                }
            }
        }
    }
    const uint64_t after_bytes = strata_workspace_bytes(ctx);
    const auto after = strata_workspace_observe();
    if (emit) {
        std::fprintf(stderr, "STRATA_WORKSPACE_V1 {\"event\":\"checkpoint\",\"context\":%llu,\"at_ms\":%llu,\"explicit_request\":%s,\"trim_requested\":%s,\"released_buffers\":%u,\"retained_before_bytes\":%llu,\"retained_after_bytes\":%llu,\"windows_valid\":%s,\"private_before_bytes\":%llu,\"private_after_bytes\":%llu,\"commit_headroom_bytes\":%llu,\"available_ram_bytes\":%llu,\"deferred_flush_attempted\":%s,\"deferred_flush_completed\":%s,\"descriptor_reset_attempted\":%s,\"descriptor_reset_completed\":%s,\"retired_descriptor_sets\":%llu,\"commit_headroom_after_bytes\":%llu,\"commit_limit_before_bytes\":%llu,\"commit_limit_after_bytes\":%llu}\n",
            (unsigned long long) state.context_id, (unsigned long long) now,
            explicit_request ? "true" : "false", trim ? "true" : "false", released,
            (unsigned long long) retained, (unsigned long long) after_bytes,
            before.valid && after.valid ? "true" : "false",
            (unsigned long long) before.private_commit, (unsigned long long) after.private_commit,
            (unsigned long long) before.commit_headroom, (unsigned long long) before.available_ram,
            deferred_flush_attempted ? "true" : "false", deferred_flush_completed ? "true" : "false",
            descriptor_reset_attempted ? "true" : "false", descriptor_reset_completed ? "true" : "false",
            (unsigned long long) retired_descriptor_sets,
            (unsigned long long) after.commit_headroom,(unsigned long long) before.commit_limit,
            (unsigned long long) after.commit_limit);
        ++state.events;
        state.last_log_ms = now;
        state.last_retained = after_bytes;
    }
    if (output && output_count >= 10) {
        const uint64_t values[] = {1, retained, after_bytes, before.private_commit, after.private_commit,
            before.commit_headroom, before.available_ram, released, uint64_t(before.valid && after.valid), state.context_id};
        for (size_t i = 0; i < 10; ++i) output[i] = values[i];
        if (output_count >= 14) {
            output[10] = before.commit_limit;
            output[11] = after.commit_limit;
            output[12] = after.commit_headroom;
            output[13] = after.available_ram;
        }
    }
    return true;
}

// Extension is called only by an owned single-threaded native fixture/operator.
// It synchronizes normally first; it does not cancel/discard a graph or unload.
static bool strata_workspace_control_v1(ggml_backend_t backend, uint32_t operation,
                                        uint64_t * output, size_t output_count) {
    if (!backend || !ggml_backend_is_vk(backend) || !output || output_count < 10 ||
        (operation != 1 && operation != 2)) return false;
    ggml_backend_synchronize(backend);
    return strata_workspace_checkpoint(static_cast<ggml_backend_vk_context *>(backend->context),
                                        operation == 2, output, output_count);
}
