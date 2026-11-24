#pragma once
// Read existing split results only after the fixture has synchronized.
static bool strata_attention_partial_read_v1(ggml_backend_t backend,void * out,size_t bytes,uint64_t * extent) {
    const auto * fixture=std::getenv("STRATA_VK_SPARSE_KV_FIXTURE");const auto * capture=std::getenv("STRATA_ROTATION_ATTN_CAPTURE");
    if (!fixture || !capture || std::strcmp(fixture,"1") || std::strcmp(capture,"1") || !extent || !ggml_backend_is_vk(backend)) return false;
    ggml_backend_synchronize(backend);auto * ctx=static_cast<ggml_backend_vk_context *>(backend->context);
    if (!ctx->prealloc_split_k || !ctx->prealloc_size_split_k || ctx->prealloc_size_split_k>4*1024*1024) return false;
    *extent=ctx->prealloc_size_split_k;
    if (!out) return bytes==0;
    if (bytes!=*extent) return false;
    ggml_vk_buffer_read(ctx->prealloc_split_k,0,out,bytes);return true;
}
