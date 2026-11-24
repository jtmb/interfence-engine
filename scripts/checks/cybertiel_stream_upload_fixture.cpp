#include "cybertiel_stream_expert_upload.hpp"
#include <vector>
#include <algorithm>
static std::vector<uint8_t> output;
static int uploads=0,syncs=0;
extern "C" void ggml_backend_tensor_set_async(ggml_backend_t,ggml_tensor *,const void * data,size_t offset,size_t bytes) {
    if (offset+bytes>output.size())std::abort();
    std::memcpy(output.data()+offset,data,bytes);++uploads;
}
extern "C" void ggml_backend_synchronize(ggml_backend_t) {++syncs;}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    const size_t bytes=32*1024*1024+65536,offset=64;
    std::vector<uint8_t> expected(bytes);
    for(size_t i=0;i<bytes;++i)expected[i]=(uint8_t)((i*17+i/4096)%251);
    HANDLE file=CreateFileA(argv[1],GENERIC_READ|GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(file==INVALID_HANDLE_VALUE)return 3;
    DWORD written=0;if(!WriteFile(file,expected.data(),(DWORD)bytes,&written,nullptr)||written!=bytes)return 4;
    HANDLE mapping=CreateFileMappingA(file,nullptr,PAGE_READONLY,0,0,nullptr);if(!mapping)return 5;
    auto data=(const uint8_t *)MapViewOfFile(mapping,FILE_MAP_READ,0,0,bytes);if(!data)return 6;
    output.assign(bytes+offset,0);
    cybertiel_stream_expert_upload(nullptr,nullptr,data,offset,bytes);
    if(uploads!=3||syncs!=3||std::memcmp(data,expected.data(),bytes)||
        std::memcmp(output.data()+offset,expected.data(),bytes))return 7;
    if(!std::all_of(output.begin(),output.begin()+offset,[](uint8_t v){return v==0;}))return 8;
    UnmapViewOfFile(data);CloseHandle(mapping);CloseHandle(file);
    std::printf("{\"passed\":true,\"bytes_preserved\":%zu,\"uploads\":%d,\"synchronizations\":%d,\"offset_preserved\":true,\"model_loaded\":false}\n",bytes,uploads,syncs);
    return 0;
}
