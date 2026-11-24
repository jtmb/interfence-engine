#pragma once
// Opt-in synthetic-fixture diagnostics only. No model routing or default policy.
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <sstream>
#include <stdexcept>

static bool strata_attention_diagnostic() {
    const auto * diagnostic=std::getenv("STRATA_VK_ATTENTION_DIAGNOSTIC");
    const auto * fixture=std::getenv("STRATA_VK_SPARSE_KV_FIXTURE");
    return diagnostic && fixture && std::strcmp(diagnostic,"1")==0 && std::strcmp(fixture,"1")==0;
}
static bool strata_attention_wide_shuffle(const vk_device & device) {
    const auto * flag=std::getenv("STRATA_VK_ATTENTION_WIDE_SHUFFLE");
    if (!strata_attention_diagnostic() || !flag || std::strcmp(flag,"1")!=0) return false;
    if (device->vendor_id!=VK_VENDOR_ID_AMD || device->driver_id!=vk::DriverId::eAmdProprietary)
        throw std::runtime_error("Wide-shuffle diagnostic requires observed AMD proprietary backend");
    // Reuses the existing shader's exact widen-shuffle-narrow path. No dtype,
    // accumulator, tensor layout, inputs, sampling or capacity transformation.
    return true;
}
static bool strata_attention_pipeline(const vk_pipeline & pipeline) {
    return strata_attention_diagnostic() && pipeline->parameter_count==8 && pipeline->name.rfind("flash_attn",0)==0;
}
static void strata_attention_emit(const std::ostringstream & json) {
    const std::string line="STRATA_ATTN_DIAGNOSTIC "+json.str()+"\n";
    std::fwrite(line.data(),1,line.size(),stderr);std::fflush(stderr);
}
static void strata_attention_trace_shader(const vk_pipeline & pipeline,const uint32_t * code,size_t bytes,
        const std::vector<uint32_t> & constants,uint32_t required_subgroup,bool require_full) {
    if (!strata_attention_pipeline(pipeline)) return;
    if (!code || bytes<20 || bytes>8*1024*1024 || bytes%4 || code[0]!=0x07230203) throw std::runtime_error("Invalid bounded attention shader evidence");
    const auto * directory=std::getenv("STRATA_VK_ATTENTION_TRACE_DIR");
    if (!directory || !std::filesystem::is_directory(directory)) throw std::runtime_error("Owned attention trace directory required");
    uint64_t hash=1469598103934665603ULL;
    for (size_t i=0;i<bytes;++i) hash=(hash^reinterpret_cast<const uint8_t *>(code)[i])*1099511628211ULL;
    static std::atomic<uint64_t> sequence{0};
    const auto filename="shader-"+std::to_string(sequence.fetch_add(1))+"-"+std::to_string(hash)+".spv";
    const auto path=std::filesystem::path(directory)/filename;
    if (std::filesystem::exists(path)) throw std::runtime_error("Attention shader evidence already exists");
    std::ofstream stream(path,std::ios::binary);stream.write(reinterpret_cast<const char *>(code),bytes);
    if (!stream) throw std::runtime_error("Attention shader evidence write failed");stream.close();
    std::ostringstream json;json<<"{\"event\":\"shader\",\"pipeline_id\":"<<uint64_t(reinterpret_cast<uintptr_t>(pipeline.get()))
        <<",\"name\":\""<<pipeline->name<<"\",\"push_bytes\":"<<pipeline->push_constant_size
        <<",\"required_subgroup\":"<<required_subgroup<<",\"require_full\":"<<(require_full?"true":"false")
        <<",\"shader_file\":\""<<filename<<"\",\"shader_bytes\":"<<bytes<<",\"shader_hash\":"<<hash<<",\"specialization\":[";
    for (size_t i=0;i<constants.size();++i) {if (i) json<<",";json<<constants[i];}
    json<<"]}";strata_attention_emit(json);
}
static void strata_attention_trace_dispatch(const vk_pipeline & pipeline,
        std::initializer_list<vk::DescriptorBufferInfo> bindings,const void * data,size_t bytes,
        std::array<uint32_t,3> groups,uint32_t descriptor_index,bool reused) {
    if (!strata_attention_pipeline(pipeline)) return;
    if (bytes!=128 || bytes!=pipeline->push_constant_size) throw std::runtime_error("Attention push ABI differs from explicit128-byte diagnostic");
    uint32_t words[32];std::memcpy(words,data,128);
    std::ostringstream json;json<<"{\"event\":\"dispatch\",\"pipeline_id\":"<<uint64_t(reinterpret_cast<uintptr_t>(pipeline.get()))
        <<",\"name\":\""<<pipeline->name<<"\",\"descriptor_index\":"<<descriptor_index<<",\"descriptor_reused\":"<<(reused?"true":"false")
        <<",\"groups\":["<<groups[0]<<","<<groups[1]<<","<<groups[2]<<"],\"push_words\":[";
    for (size_t i=0;i<32;++i) {if (i) json<<",";json<<words[i];}
    json<<"],\"bindings\":[";size_t index=0;
    for (const auto & binding:bindings) {
        if (index++) json<<",";
        json<<"{\"buffer_id\":"<<uint64_t(std::hash<VkBuffer>{}(static_cast<VkBuffer>(binding.buffer)))
            <<",\"offset\":"<<binding.offset<<",\"range\":"<<binding.range<<"}";
    }
    json<<"]}";strata_attention_emit(json);
}
