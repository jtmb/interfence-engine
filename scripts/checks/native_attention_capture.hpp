#pragma once
// Bounded synthetic tensor evidence only; exact owned output directory required.
#include "ggml.h"
#include "ggml-backend.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace attention_capture {
inline uint64_t hash(const void * data,size_t bytes) {
    uint64_t h=1469598103934665603ULL;
    for (size_t i=0;i<bytes;++i) h=(h^static_cast<const uint8_t *>(data)[i])*1099511628211ULL;
    return h;
}
inline void save(const std::filesystem::path & path,const void * data,size_t bytes) {
    if (bytes>1024*1024 || std::filesystem::exists(path)) throw std::runtime_error("Capture output exists or exceeds bound");
    std::ofstream file(path,std::ios::binary);file.write(static_cast<const char *>(data),bytes);
    if (!file) throw std::runtime_error("Capture write failed");
}
inline std::vector<uint8_t> load(const std::filesystem::path & path,size_t bytes) {
    if (bytes>1024*1024 || std::filesystem::file_size(path)!=bytes) throw std::runtime_error("Capture input extent differs");
    std::vector<uint8_t> data(bytes);std::ifstream file(path,std::ios::binary);file.read(reinterpret_cast<char *>(data.data()),bytes);
    if (!file) throw std::runtime_error("Capture read failed");return data;
}
inline void tensor(uint64_t step,const char * phase,const char * name,const ggml_tensor * t,const void * expected=nullptr) {
    const auto * root=std::getenv("STRATA_Q8_CAPTURE_DIR");
    if (!root || !std::filesystem::is_directory(root)) throw std::runtime_error("Owned capture directory not declared");
    const auto bytes=ggml_nbytes(t);if (bytes>1024*1024) throw std::runtime_error("Tensor capture exceeds bound");
    std::vector<uint8_t> data(bytes);ggml_backend_tensor_get(t,data.data(),0,bytes);
    const auto stem="step-"+std::to_string(step)+"-"+phase+"-"+name;
    save(std::filesystem::path(root)/(stem+".bin"),data.data(),data.size());
    const bool matches=!expected || std::memcmp(data.data(),expected,bytes)==0;
    const auto actual_hash=hash(data.data(),bytes),reference_hash=expected?hash(expected,bytes):0;
    char metadata[2048];
    const int count=std::snprintf(metadata,sizeof(metadata),"{\"step\":%llu,\"phase\":\"%s\",\"name\":\"%s\",\"bytes\":%zu,\"ne\":[%lld,%lld,%lld,%lld],\"nb\":[%zu,%zu,%zu,%zu],\"actual_hash\":%llu,\"expected_hash\":%llu,\"reference_present\":%s,\"matches\":%s}\n",
        (unsigned long long)step,phase,name,bytes,(long long)t->ne[0],(long long)t->ne[1],(long long)t->ne[2],(long long)t->ne[3],
        t->nb[0],t->nb[1],t->nb[2],t->nb[3],(unsigned long long)actual_hash,(unsigned long long)reference_hash,expected?"true":"false",matches?"true":"false");
    if (count<0 || size_t(count)>=sizeof(metadata)) throw std::runtime_error("Capture metadata truncated");
    save(std::filesystem::path(root)/(stem+".json"),metadata,count);
    std::fprintf(stderr,"ATTENTION_INPUT_CAPTURE %s",metadata);
    if (!matches) throw std::runtime_error("GPU input readback differs from original bytes");
}
}
