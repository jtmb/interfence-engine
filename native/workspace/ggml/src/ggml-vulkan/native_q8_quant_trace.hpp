#pragma once
#include <filesystem>
#include <fstream>

static bool strata_q8_trace_enabled() {
    const auto * flag=std::getenv("STRATA_Q8_QUANT_TRACE");const auto * fixture=std::getenv("STRATA_VK_SPARSE_KV_FIXTURE");
    return flag && fixture && std::strcmp(flag,"1")==0 && std::strcmp(fixture,"1")==0;
}
static bool strata_q8_trace_prepare(ggml_backend_vk_context * ctx,const ggml_tensor * src0,const ggml_tensor * src1,const ggml_tensor * dst,vk_op_binary_push_constants & pc) {
    if (!strata_q8_trace_enabled() || ctx->strata_q8_trace_buffer || src0->type!=GGML_TYPE_F32 || dst->type!=GGML_TYPE_Q8_0 || src1->type!=GGML_TYPE_I64) return false;
    if (!ctx->device->buffer_device_address || !ctx->device->strata_q8_trace_pipeline || !ggml_is_contiguous(src0)) throw std::runtime_error("Q8 trace requires supported BDA and contiguous F32 input");
    const auto * text=std::getenv("STRATA_Q8_TRACE_SOURCE_BLOCK");char * end=nullptr;
    const auto selected=text?std::strtoull(text,&end,10):UINT64_MAX;
    if (!text || !end || *end || selected>1024*1024 || selected%32 || selected+32>uint64_t(ggml_nelements(src0))) throw std::runtime_error("Explicit bounded Q8 source block required");
    ctx->strata_q8_trace_buffer=ggml_vk_create_buffer_device(ctx->device,4096);
    ggml_vk_buffer_memset(ctx->strata_q8_trace_buffer,0,0,4096);
    const uint64_t address=uint64_t(ctx->strata_q8_trace_buffer->bda_addr);if (!address) throw std::runtime_error("Q8 trace BDA unavailable");
    const uint32_t words[]={uint32_t(address),uint32_t(address>>32)};
    std::memcpy(&pc.param1,words,8);pc.param3=int32_t(selected);return true;
}
static bool strata_q8_quant_trace_read_v1(ggml_backend_t backend,uint32_t * out,size_t count) {
    if (!strata_q8_trace_enabled() || !ggml_backend_is_vk(backend) || !out || count!=1024) return false;
    ggml_backend_synchronize(backend);auto * ctx=static_cast<ggml_backend_vk_context *>(backend->context);
    if (!ctx->strata_q8_trace_buffer) return false;
    ggml_vk_buffer_read(ctx->strata_q8_trace_buffer,0,out,4096);return out[0]==0x51543831;
}
static void strata_q8_trace_shader(const vk_pipeline & pipeline,const uint32_t * code,size_t bytes) {
    if (!strata_q8_trace_enabled() || (pipeline->name!="set_rows_f32_q8_0_i64" && pipeline->name!="set_rows_f32_q8_0_i64_trace")) return;
    const auto * directory=std::getenv("STRATA_Q8_TRACE_DIR");
    if (!directory || !std::filesystem::is_directory(directory) || !code || bytes<20 || bytes>1024*1024 || bytes%4) throw std::runtime_error("Bounded owned Q8 shader evidence directory required");
    auto path=std::filesystem::path(directory)/(pipeline->name+".spv");if (std::filesystem::exists(path)) throw std::runtime_error("Preserve prior Q8 shader capture");
    std::ofstream out(path,std::ios::binary);out.write(reinterpret_cast<const char *>(code),bytes);if (!out) throw std::runtime_error("Q8 shader evidence write failed");
}
