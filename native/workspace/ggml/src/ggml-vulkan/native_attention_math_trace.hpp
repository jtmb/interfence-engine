#pragma once
static bool strata_attention_math_trace_enabled() {
    const auto * fixture=std::getenv("STRATA_VK_SPARSE_KV_FIXTURE");const auto * trace=std::getenv("STRATA_ATTN_MATH_TRACE");
    return fixture && trace && !std::strcmp(fixture,"1") && !std::strcmp(trace,"1");
}
static bool strata_attention_math_read_v1(ggml_backend_t backend,void * out,size_t bytes) {
    if (!strata_attention_math_trace_enabled() || !ggml_backend_is_vk(backend) || !out || bytes!=128*1024) return false;
    ggml_backend_synchronize(backend);auto * ctx=static_cast<ggml_backend_vk_context *>(backend->context);
    if (!ctx->strata_attention_math_trace) return false;
    ggml_vk_buffer_read(ctx->strata_attention_math_trace,0,out,bytes);return true;
}
