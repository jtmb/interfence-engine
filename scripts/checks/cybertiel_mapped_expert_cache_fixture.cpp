#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "cybertiel_mapped_expert_cache.hpp"
#include <vector>
#include <cstring>

static uint64_t hash(const unsigned char * data, size_t size) {
    uint64_t value = 1469598103934665603ull;
    for (size_t i=0;i<size;++i) value=(value^data[i])*1099511628211ull;
    return value;
}
int main(int argc,char **argv) {
    if (argc!=2) return 2;
    const size_t block=65536, count=32, bytes=block*count;
    std::vector<unsigned char> expected(bytes);
    for (size_t i=0;i<bytes;++i) expected[i]=(unsigned char)((i*31+i/4096)%251);
    HANDLE file=CreateFileA(argv[1],GENERIC_READ|GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if (file==INVALID_HANDLE_VALUE) return 3;
    DWORD written=0;
    if (!WriteFile(file,expected.data(),(DWORD)bytes,&written,nullptr) || written!=bytes) return 4;
    HANDLE mapping=CreateFileMappingA(file,nullptr,PAGE_READONLY,0,0,nullptr);
    if (!mapping) return 5;
    auto data=(const unsigned char *)MapViewOfFile(mapping,FILE_MAP_READ,0,0,bytes);
    if (!data) return 6;
    const auto before=hash(data,bytes);
    cybertiel_mapped_expert_cache cache(block*4);
    if (cache.touch(expected.data(),block)) return 7; // Never trim private heap or writable memory.
    for (int round=0;round<3;++round) for(size_t expert=0;expert<count;++expert) {
        if (std::memcmp(data+expert*block,expected.data()+expert*block,block)!=0) return 8;
        if (!cache.touch(data+expert*block,block) || cache.tracked_bytes()>block*4) return 9;
    }
    const auto after=hash(data,bytes);
    if (before!=after || !cache.trim_calls() || cache.tracked_bytes()!=block*4) return 10;
    UnmapViewOfFile(data);CloseHandle(mapping);CloseHandle(file);
    std::printf("{\"passed\":true,\"read_only_bytes_unchanged\":%zu,\"budget_bytes\":%zu,\"trims\":%llu,\"private_heap_rejected\":true}\n",
        bytes,block*4,(unsigned long long)cache.trim_calls());
    return 0;
}
